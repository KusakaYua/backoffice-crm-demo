import csv
import io
from datetime import date

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from . import demo_data, services
from .models import Consultation, ConsultationState


def new_url(**params):
    q = {"fiscal_month": "3", "employees": "10-49", "item": "d14a", "kind": "deadline", **params}
    return reverse("consult_new") + "?" + "&".join(f"{k}={v}" for k, v in q.items())


def post_data(**params):
    return {"fiscal_month": "3", "employees": "10-49", "item": "d14a", "kind": "deadline",
            "nickname": "テスト", "body": "算定基礎届の残業代について", **params}


class DemoDataTests(TestCase):
    def test_next_due_matches_calendar_rules(self):
        today = date(2026, 12, 17)
        it = demo_data.item
        self.assertEqual(demo_data.next_due(it("d1"), 3, today), date(2027, 1, 10))
        self.assertEqual(demo_data.next_due(it("d3"), 3, today), date(2026, 12, 31))
        self.assertEqual(demo_data.next_due(it("d8"), 3, today), date(2027, 1, 31))
        self.assertEqual(demo_data.next_due(it("d14a"), 3, today), date(2027, 7, 10))
        self.assertEqual(demo_data.next_due(it("d19"), 3, today), date(2027, 5, 31))
        self.assertEqual(demo_data.next_due(it("d19"), 12, today), date(2027, 2, 28))
        self.assertEqual(demo_data.next_due(it("d37"), 12, today), date(2026, 12, 31))
        self.assertEqual(demo_data.next_due(it("d13"), 3, today), date(2027, 7, 10))
        self.assertIsNone(demo_data.next_due(it("d4"), 3, today))
        self.assertIsNone(demo_data.next_due(it("d11"), 3, today))  # 起きたら枠は日付を計算しない

    def test_all_seven_fiscal_items_have_dates(self):
        """分類メモBの7項目は、すべて決算月から日付を出す（2026-12-18 Issue #1）。"""
        b_items = [i for i in demo_data.load()["items"] if i["memoClass"] == "B"]
        self.assertEqual(sorted(i["id"] for i in b_items), ["d19", "d33", "d34", "d35", "d36", "d37", "d52"])
        for i in b_items:
            self.assertEqual(i["due"]["type"], "fiscal", i["id"])
        # 該当する場合だけの項目・定款による項目には要確認を付ける
        for i in ("d33", "d34", "d36", "d52"):
            self.assertTrue(demo_data.item(i)["needsCheck"], i)
            self.assertTrue(demo_data.item(i)["dueNote"], i)
        self.assertEqual(demo_data.item("d33")["dateLabel"], "確認日")
        self.assertEqual(demo_data.item("d52")["dateLabel"], "確認日")

    def test_added_fiscal_dates(self):
        today = date(2026, 12, 17)
        it = demo_data.item
        # 3月決算：事業年度は4月開始
        self.assertEqual(demo_data.next_due(it("d34"), 3, today), date(2027, 11, 30))  # 決算月の8か月後の月末
        self.assertEqual(demo_data.next_due(it("d33"), 3, today), date(2027, 8, 31))   # 事業年度開始から5か月目の末日
        self.assertEqual(demo_data.next_due(it("d36"), 3, today), date(2027, 6, 30))   # 決算後3か月以内の月末
        self.assertEqual(demo_data.next_due(it("d52"), 3, today), date(2027, 2, 28))   # 決算日の1か月前
        # 12月決算
        self.assertEqual(demo_data.next_due(it("d34"), 12, today), date(2027, 8, 31))
        self.assertEqual(demo_data.next_due(it("d33"), 12, today), date(2027, 5, 31))
        self.assertEqual(demo_data.next_due(it("d36"), 12, today), date(2027, 3, 31))
        self.assertEqual(demo_data.next_due(it("d52"), 12, today), date(2027, 11, 30))
        # 1月決算：決算日の1か月前は前の年の12月末
        self.assertEqual(demo_data.next_due(it("d52"), 1, today), date(2026, 12, 31))
        # うるう年の2月
        self.assertEqual(demo_data.next_due(it("d52"), 3, date(2028, 1, 10)), date(2028, 2, 29))

    def test_urgency_thresholds(self):
        t = date(2026, 12, 17)
        self.assertEqual(demo_data.urgency(date(2027, 1, 16), t).code, "red")      # 30日
        self.assertEqual(demo_data.urgency(date(2027, 1, 17), t).code, "yellow")   # 31日
        self.assertEqual(demo_data.urgency(date(2027, 3, 17), t).code, "yellow")   # 90日
        self.assertEqual(demo_data.urgency(date(2027, 3, 18), t).code, "gray")     # 91日
        self.assertEqual(demo_data.urgency(None, t).code, "gray")
        self.assertEqual(demo_data.urgency(date(2026, 12, 1), t).code, "red")      # 過ぎている

    def test_four_field_labels(self):
        self.assertEqual(demo_data.fields(), ["税務", "労務", "社会保険", "総務"])
        soumu = sorted(i["id"] for i in demo_data.load()["items"] if i["field"] == "総務")
        self.assertEqual(soumu, sorted(["d7", "d21", "d36", "d38", "d39", "d40", "d41", "d42", "d43", "d49"]))
        self.assertFalse(any(i["field"] == "その他" for i in demo_data.load()["items"]))

    def test_body_hints_do_not_repeat_main_field(self):
        self.assertEqual(demo_data.body_hints("残業代と社会保険の扱い", "社会保険"), ["労務"])


class FormValidationTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_prefilled_form(self):
        r = self.client.get(new_url())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "算定基礎届")
        self.assertContains(r, "本物の情報")
        self.assertContains(r, "メールは送りません")

    def test_rejects_out_of_range_values(self):
        for bad in [dict(fiscal_month="0"), dict(fiscal_month="13"), dict(fiscal_month="x"),
                    dict(employees="5"), dict(employees="1000"),
                    dict(item="d10"),                      # 法人デモでは外す
                    dict(item="d12"),                      # 要確認（ボタンを付けていない）
                    dict(item="d999"), dict(item="<script>"),
                    dict(item="d11"),                      # 起きたら枠なのに期限の相談
                    dict(item="d51", employees="50-100"),  # その従業員数では一覧に出ない
                    dict(kind="other")]:
            with self.subTest(bad=bad):
                self.assertEqual(self.client.get(new_url(**bad)).status_code, 400)
                self.assertEqual(self.client.post(reverse("consult_new"), post_data(**bad)).status_code, 400)
        self.assertEqual(Consultation.objects.count(), 0)

    def test_body_length_limit_and_required(self):
        r = self.client.post(reverse("consult_new"), post_data(body="あ" * (settings.CONSULT_BODY_MAX + 1)))
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse("consult_new"), post_data(body="   "))
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse("consult_new"), post_data(nickname="名" * 31))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Consultation.objects.count(), 0)

    def test_csrf_required(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.post(reverse("consult_new"), post_data()).status_code, 403)


class FlowTests(TestCase):
    def setUp(self):
        cache.clear()
        call_command("seed_samples", stdout=open("/dev/null", "w"))

    def submit(self, client, **params):
        r = client.post(reverse("consult_new"), post_data(**params))
        self.assertEqual(r.status_code, 302, getattr(r, "content", b"")[:500])
        return Consultation.objects.filter(is_sample=False).latest("id")

    def test_submit_shows_labels(self):
        c = self.submit(self.client, body="残業代を含めるか")
        self.assertEqual(c.field, "社会保険")
        self.assertEqual(c.body_hints, "労務")
        r = self.client.get(reverse("sent", args=[c.pk]))
        self.assertContains(r, "分野：社会保険")
        self.assertContains(r, "緊急度：")
        self.assertContains(r, "本文から：労務？")

    def test_procedure_kind_has_no_deadline(self):
        c = self.submit(self.client, item="d25", kind="procedure")
        self.assertIsNone(c.deadline)
        r = self.client.get(reverse("inbox"))
        self.assertContains(r, "手続きの相談")

    def test_body_is_escaped(self):
        c = self.submit(self.client, body="<script>alert(1)</script>", nickname="<b>x</b>")
        for url in [reverse("sent", args=[c.pk]), reverse("inbox")]:
            r = self.client.get(url)
            self.assertNotContains(r, "<script>alert(1)</script>")
            self.assertContains(r, "&lt;script&gt;alert(1)&lt;/script&gt;")
            self.assertNotContains(r, "<b>x</b>")

    def test_other_browsers_cannot_see_my_input(self):
        a, b = Client(), Client()
        mine = self.submit(a, body="Aさんの相談です")
        self.assertContains(a.get(reverse("inbox")), "Aさんの相談です")
        self.assertNotContains(b.get(reverse("inbox")), "Aさんの相談です")
        self.assertEqual(b.get(reverse("sent", args=[mine.pk])).status_code, 404)
        self.assertEqual(b.post(reverse("update", args=[mine.pk]),
                                {"status": "done", "field": "税務"}).status_code, 404)
        mine.refresh_from_db()
        self.assertEqual(mine.status, "new")

    def test_sample_edits_stay_in_this_browser(self):
        a, b = Client(), Client()
        sample = Consultation.objects.filter(is_sample=True, item_id="d22").get()
        self.assertEqual(sample.field, "労務")
        r = a.post(reverse("update", args=[sample.pk]),
                   {"status": "doing", "field": "税務", "assignee": "経理", "memo": "源泉の話"})
        self.assertEqual(r.status_code, 302)
        sample.refresh_from_db()
        self.assertEqual((sample.status, sample.field), ("done", "労務"))  # 見本そのものは変わらない
        self.assertEqual(ConsultationState.objects.count(), 1)
        ra = a.get(reverse("inbox") + "?field=税務")
        self.assertContains(ra, "年末調整")
        rb = b.get(reverse("inbox") + "?field=税務")
        self.assertNotContains(rb, "年末調整")

    def test_update_own_status_label_and_handoff(self):
        c = self.submit(self.client)
        self.client.post(reverse("update", args=[c.pk]),
                         {"status": "doing", "field": "労務", "assignee": "人事", "memo": "社労士に確認"})
        c.refresh_from_db()
        self.assertEqual((c.status, c.field, c.assignee, c.memo), ("doing", "労務", "人事", "社労士に確認"))
        r = self.client.get(reverse("inbox"))
        self.assertContains(r, "項目：算定基礎届")
        self.assertContains(r, "担当：人事")
        self.assertContains(r, "メモ：社労士に確認")

    def test_update_rejects_unknown_values(self):
        c = self.submit(self.client)
        self.client.post(reverse("update", args=[c.pk]), {"status": "deleted", "field": "税務"})
        self.client.post(reverse("update", args=[c.pk]), {"status": "done", "field": "経営"})
        c.refresh_from_db()
        self.assertEqual((c.status, c.field), ("new", "社会保険"))

    def test_inbox_summary_and_order(self):
        r = self.client.get(reverse("inbox"))
        rows = r.context["rows"]
        self.assertEqual(r.context["summary"]["total"], len(rows))
        self.assertEqual(r.context["summary"]["urgent"], sum(x.urgency.code == "red" for x in rows))
        dated = [x.c.deadline for x in rows if x.c.deadline]
        self.assertEqual(dated, sorted(dated))
        self.assertTrue(all(x.c.deadline is None for x in rows[len(dated):]))  # 期限なしは最後
        self.assertContains(r, "相談 <b>")

    def test_filters(self):
        r = self.client.get(reverse("inbox") + "?urgency=red")
        self.assertTrue(all(x.urgency.code == "red" for x in r.context["rows"]))
        r = self.client.get(reverse("inbox") + "?field=総務")
        self.assertTrue(r.context["rows"])
        self.assertTrue(all(x.field == "総務" for x in r.context["rows"]))

    @override_settings(CONSULT_RATE_PER_SESSION=(2, 600))
    def test_rate_limit(self):
        self.submit(self.client)
        self.submit(self.client)
        r = self.client.post(reverse("consult_new"), post_data())
        self.assertEqual(r.status_code, 429)
        self.assertEqual(Consultation.objects.filter(is_sample=False).count(), 2)

    def test_expired_input_is_purged(self):
        c = self.submit(self.client)
        Consultation.objects.filter(pk=c.pk).update(created_at=c.created_at.replace(year=2020))
        self.client.get(reverse("inbox"))
        self.assertFalse(Consultation.objects.filter(pk=c.pk).exists())

    def test_seed_is_idempotent(self):
        call_command("seed_samples", stdout=open("/dev/null", "w"))
        self.assertEqual(Consultation.objects.filter(is_sample=True).count(), 8)


class CsvExportTests(TestCase):
    def setUp(self):
        cache.clear()
        call_command("seed_samples", stdout=open("/dev/null", "w"))

    def read_csv(self, client, query=""):
        r = client.get(reverse("inbox_csv") + query)
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r["Content-Type"])
        self.assertIn("attachment", r["Content-Disposition"])
        text = r.content.decode("utf-8")
        self.assertTrue(text.startswith("\ufeff"))  # Excel 向けの BOM
        return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))

    def test_header_and_all_rows(self):
        rows = self.read_csv(self.client)
        self.assertEqual(rows[0], services.CSV_COLUMNS)
        self.assertEqual(len(rows) - 1, Consultation.objects.filter(is_sample=True).count())

    def test_follows_current_filters(self):
        rows = self.read_csv(self.client, "?field=総務")
        self.assertTrue(len(rows) > 1)
        col = services.CSV_COLUMNS.index("分野")
        self.assertTrue(all(r[col] == "総務" for r in rows[1:]))
        page = self.client.get(reverse("inbox") + "?field=総務")
        self.assertEqual(len(rows) - 1, len(page.context["rows"]))
        self.assertContains(page, "export.csv?field=")

    def test_only_this_browser_and_samples(self):
        a, b = Client(), Client()
        a.post(reverse("consult_new"), post_data(body="Aさんだけの相談"))
        body_col = services.CSV_COLUMNS.index("相談内容")
        self.assertIn("Aさんだけの相談", [r[body_col] for r in self.read_csv(a)])
        self.assertNotIn("Aさんだけの相談", [r[body_col] for r in self.read_csv(b)])
        mine = self.read_csv(a, "?mine=1")
        self.assertEqual([r[body_col] for r in mine[1:]], ["Aさんだけの相談"])

    def test_formula_cells_are_neutralized(self):
        self.client.post(reverse("consult_new"), post_data(body="=HYPERLINK(\"http://example.invalid\")", nickname="@SUM(A1)"))
        c = Consultation.objects.filter(is_sample=False).get()
        self.client.post(reverse("update", args=[c.pk]),
                         {"status": "new", "field": "労務", "assignee": "+担当", "memo": "-1, \"引用\"\n2行目"})
        rows = self.read_csv(self.client, "?mine=1")
        rec = dict(zip(rows[0], rows[1]))
        self.assertEqual(rec["相談内容"], "'=HYPERLINK(\"http://example.invalid\")")
        self.assertEqual(rec["呼び名"], "'@SUM(A1)")
        self.assertEqual(rec["担当"], "'+担当")
        self.assertEqual(rec["メモ"], "'-1, \"引用\"\n2行目")  # カンマ・引用符・改行も壊れずに戻る

    def test_csv_safe(self):
        for raw, want in [("=1+1", "'=1+1"), ("+1", "'+1"), ("-1", "'-1"), ("@a", "'@a"),
                          ("\tx", "'\tx"), ("\rx", "'\rx"), ("普通", "普通"), ("a=b", "a=b"), ("", ""), (None, "")]:
            self.assertEqual(services.csv_safe(raw), want)

    def test_confirm_date_label_in_text(self):
        today = date(2026, 12, 17)
        c = Consultation(fiscal_month=3, employees="1-9", item_id="d33", item_title="x", kind="deadline",
                         deadline=demo_data.next_due(demo_data.item("d33"), 3, today), field="税務")
        row = services.to_row(c, None, today)
        self.assertTrue(row.deadline_text.startswith("確認日 2027/8/31"))
        self.assertIn("年1回", row.due_note)


class SecuritySettingsTests(TestCase):
    def test_admin_is_not_exposed(self):
        self.assertEqual(self.client.get("/admin/").status_code, 404)
        self.assertNotIn("django.contrib.admin", settings.INSTALLED_APPS)

    def test_debug_off_by_default(self):
        self.assertFalse(settings.DEBUG)

    def test_404_does_not_show_settings(self):
        r = self.client.get("/no-such-page/")
        self.assertEqual(r.status_code, 404)
        self.assertNotContains(r, "SECRET_KEY", status_code=404)
        self.assertNotContains(r, "urlpatterns", status_code=404)


class HomeTests(TestCase):
    """公開デモの入口（Issue #7）。"""

    def test_home(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        for text in ("切り替え回数を減らす", "制作事例", "パッケージ納品", "完全月額", "相談の受付先は準備中", "デモを始める"):
            self.assertContains(r, text)
        for text in ("導入実績", "円"):
            self.assertNotContains(r, text)

    @override_settings(PUBLIC_CONTACT_URL="https://example.com/contact", PUBLIC_CALENDAR_URL="https://example.com/cal")
    def test_home_links(self):
        r = self.client.get("/")
        self.assertContains(r, 'href="https://example.com/contact"')
        self.assertContains(r, 'href="https://example.com/cal"')


class DesignTests(TestCase):
    """見た目をそろえた画面の共通部分（Issue #9）。"""

    def test_flow_and_note_on_pages(self):
        pages = {"/": "1</b>このデモについて", "/inbox/": "4</b>仕分けを見る",
                 "/consult/new/?fiscal_month=3&employees=10-49&item=d19&kind=deadline": "3</b>相談する",
                 "/accounts/login/": "5</b>法人タスク"}
        for url, now in pages.items():
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            body = r.content.decode()
            self.assertIn('aria-label="デモの順路"', body, url)
            # いまいる段だけが強調される
            self.assertEqual(body.count('aria-current="page"'), 1, url)
            i = body.index('aria-current="page"')
            self.assertIn(now, body[i:i + 80], url)
            self.assertIn('id="demo-notice"', body, url)
            self.assertIn("制作事例のデモです", body, url)
            self.assertIn("個人情報", body, url)
            self.assertIn("design:start", body, url)

    def test_calendar_step_without_url(self):
        r = self.client.get("/inbox/")
        self.assertContains(r, "期限を見る（準備中）")

    @override_settings(PUBLIC_CALENDAR_URL="https://example.com/cal")
    def test_calendar_step_with_url(self):
        r = self.client.get("/inbox/")
        self.assertContains(r, '<a href="https://example.com/cal"><b>2</b>期限を見る</a>', html=False)

    def test_consult_note_says_not_delivered(self):
        self.assertContains(self.client.get("/inbox/"), "だれにも届きません")


class AnalyticsTests(TestCase):
    """計測（Issue #10）。測定IDがあるときだけ計測タグを出し、送る値は決まった名前だけにする。"""

    PAGES = {"/": ("intro", "入口"), "/inbox/": ("inbox", "相談一覧"),
             "/consult/new/?fiscal_month=3&employees=10-49&item=d19&kind=deadline": ("consult_form", "相談フォーム"),
             "/accounts/login/": ("tasks_login", "法人タスク（ログイン）")}

    def setUp(self):
        cache.clear()

    def tasks_client(self):
        c = Client()
        self.assertEqual(c.post(reverse("tasks:demo_start")).status_code, 302)
        return c

    @override_settings(GA_MEASUREMENT_ID="")
    def test_no_tag_without_id(self):
        pages = [self.client.get(u) for u in self.PAGES] + [self.tasks_client().get(reverse("tasks:dashboard"))]
        for r in pages:
            self.assertEqual(r.status_code, 200)
            body = r.content.decode()
            for word in ("googletagmanager", "GA_MEASUREMENT_ID", "analytics:start", "data-analytics-note", "Google アナリティクス"):
                self.assertNotIn(word, body)

    @override_settings(GA_MEASUREMENT_ID="G-TEST1234")
    def test_tag_with_id_and_fixed_screen_names(self):
        for url, (screen, title) in self.PAGES.items():
            body = self.client.get(url).content.decode()
            self.assertIn('window.GA_MEASUREMENT_ID="G-TEST1234"', body, url)
            self.assertIn("analytics:start", body, url)
            self.assertIn(f'data-screen="{screen}" data-screen-title="{title}"', body, url)
            self.assertIn("Google アナリティクスを使っています", body, url)
        body = self.tasks_client().get(reverse("tasks:dashboard")).content.decode()
        self.assertIn('data-screen="tasks" data-screen-title="法人タスク"', body)

    @override_settings(GA_MEASUREMENT_ID="G-TEST1234")
    def test_tracked_buttons(self):
        self.assertContains(self.client.get("/inbox/"), 'data-track="csv_export"')
        self.assertContains(self.client.get(new_url()), 'data-track="consult_submit"')
        body = self.tasks_client().get(reverse("tasks:dashboard")).content.decode()
        self.assertIn('id="ics" data-track="ics_export"', body)
        self.assertIn('data-track="csv_export"', body)

    @override_settings(GA_MEASUREMENT_ID="G-TEST1234")
    def test_no_consultation_or_company_data_in_tag(self):
        self.client.post(new_url(), post_data(nickname="秘密の呼び名", body="秘密の相談本文です"))
        body = self.client.get("/inbox/").content.decode()
        self.assertIn("秘密の相談本文です", body)  # 画面には出る
        head = body[:body.index("</head>")]
        script = head[head.index("window.GA_MEASUREMENT_ID"):]
        for word in ("秘密の相談本文です", "秘密の呼び名", "@"):
            self.assertNotIn(word, script)
        # 法人タスク：会社名・担当名は画面の上部に出るが、計測のコードと画面名には入らない
        c = self.tasks_client()
        body = c.get(reverse("tasks:dashboard")).content.decode()
        company = body.split('<span class="who">', 1)[1].split("／", 1)[0]
        head = body[:body.index("</head>")]
        self.assertTrue(company)
        self.assertNotIn(company, head)

    @override_settings(GA_MEASUREMENT_ID="")
    def test_external_page_without_id(self):
        """測定IDが無い間は、計測していないことが分かる形で出し、どの画面からもリンクしない（Issue #11）。"""
        r = self.client.get(reverse("external"))
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertIn('id="external-off"', body)
        self.assertIn("計測をしていません", body)
        self.assertNotIn('id="external-on"', body)
        self.assertNotIn("googletagmanager", body)
        pages = [self.client.get(u) for u in self.PAGES] + [self.tasks_client().get(reverse("tasks:dashboard"))]
        for page in pages:
            self.assertNotIn('href="/about/external/"', page.content.decode())

    @override_settings(GA_MEASUREMENT_ID="G-TEST1234")
    def test_external_page_with_id(self):
        body = self.client.get(reverse("external")).content.decode()
        self.assertIn('id="external-on"', body)
        self.assertNotIn('id="external-off"', body)
        for word in ("送信先", "Google（サービスの名前：Google アナリティクス）", "送る情報", "目的", "送らない情報",
                     "相談の内容", "会社名", "メールアドレス", "_ga", "オプトアウト"):
            self.assertIn(word, body)
        self.assertIn('data-screen="external" data-screen-title="外部送信について"', body)
        # フッターと注意書きから辿れる
        pages = [self.client.get(u) for u in self.PAGES] + [self.tasks_client().get(reverse("tasks:dashboard"))]
        for page in pages:
            text = page.content.decode()
            self.assertIn('<footer class="site-foot"><a href="/about/external/">外部送信について</a></footer>', text)
            self.assertIn('くわしくは<a href="/about/external/">外部送信について</a>', text)

    def test_clean_ga_id(self):
        from config.settings import clean_ga_id
        self.assertEqual(clean_ga_id(" G-ABC1234 "), "G-ABC1234")
        for bad in ("", None, "UA-12345-1", "g-abc1234", 'G-1234"</script><script>alert(1)', "G-12", "GTM-ABCD12"):
            self.assertEqual(clean_ga_id(bad), "", bad)


class DatabaseUrlTests(TestCase):
    """DATABASE_URL の読み取り（Issue #10）。Render・Google Cloud・Azure で同じ形で渡す。"""

    def test_postgres_url(self):
        from config.settings import database_from_url
        db = database_from_url("postgres://crm:p%40ss%2Fw@db.example.jp:5433/crm_demo?sslmode=require")
        self.assertEqual(db["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual((db["NAME"], db["USER"], db["PASSWORD"], db["HOST"], db["PORT"]),
                         ("crm_demo", "crm", "p@ss/w", "db.example.jp", "5433"))
        self.assertEqual(db["OPTIONS"], {"sslmode": "require"})
        self.assertTrue(db["CONN_HEALTH_CHECKS"])

    def test_unix_socket(self):
        from config.settings import database_from_url
        db = database_from_url("postgresql://crm:pw@/crm_demo?host=/cloudsql/proj:region:inst")
        self.assertEqual(db["HOST"], "/cloudsql/proj:region:inst")
        self.assertEqual(db["PORT"], "")
        self.assertEqual(db["OPTIONS"], {})

    def test_rejects_other_forms(self):
        from django.core.exceptions import ImproperlyConfigured
        from config.settings import database_from_url
        for bad in ("mysql://u:p@h/db", "sqlite:///x.db", "postgres://u:p@h:5432/"):
            with self.assertRaises(ImproperlyConfigured, msg=bad):
                database_from_url(bad)
