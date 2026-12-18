import csv
import io
from datetime import date, datetime, timezone as dt_timezone
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from . import notify, services
from .models import (ROLE_EDITOR, ROLE_VIEWER, VISIBILITY_PRIVATE, Company, Membership, NotificationSetting, Tag,
                     Task)

PW = "correct-horse-battery-1"
TODAY = date(2026, 12, 18)  # 金曜


def make_company(name="A社", **kw):
    return Company.objects.create(name=name, **kw)


def make_user(company, username, role):
    u = get_user_model().objects.create_user(username=username, password=PW)
    Membership.objects.create(user=u, company=company, role=role)
    return u


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.c = make_company(fiscal_month=3, employees="10-49", withholding_special=False)
        self.editor = make_user(self.c, "ed", ROLE_EDITOR)
        self.viewer = make_user(self.c, "vw", ROLE_VIEWER)
        self.t1 = Task.objects.create(company=self.c, owner=self.editor, title="請求書", field="総務",
                                      due_date=date(2026, 12, 25), assignee="佐藤", amount=50000, memo="社内だけ")

    def login(self, user):
        self.client.force_login(user)


class AccessTests(Base):
    def test_login_required(self):
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])

    def test_viewer_sees_list_without_edit_controls(self):
        self.login(self.viewer)
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, "請求書")
        self.assertContains(r, "閲覧専用")
        self.assertNotContains(r, 'id="quick"')
        self.assertNotContains(r, reverse("tasks:edit", args=[self.t1.id]))
        self.assertNotContains(r, "社内だけ")  # 社内メモは閲覧では一覧に出さない

    def test_viewer_cannot_change_anything(self):
        self.login(self.viewer)
        posts = [
            (reverse("tasks:quick_add"), {"title": "x", "field": "総務", "repeat": "none"}),
            (reverse("tasks:new"), {"title": "x"}),
            (reverse("tasks:edit", args=[self.t1.id]), {"title": "x"}),
            (reverse("tasks:delete", args=[self.t1.id]), {}),
            (reverse("tasks:status", args=[self.t1.id]), {"status": "done"}),
            (reverse("tasks:import_legal"), {}),
            (reverse("tasks:settings"), {"which": "company"}),
        ]
        for url, data in posts:
            self.assertEqual(self.client.post(url, data).status_code, 403, url)
        for url in (reverse("tasks:new"), reverse("tasks:edit", args=[self.t1.id]), reverse("tasks:settings")):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.t1.refresh_from_db()
        self.assertEqual((self.t1.title, self.t1.status), ("請求書", "todo"))
        self.assertEqual(Task.objects.count(), 1)

    def test_private_tasks_hidden_from_viewer(self):
        """将来の個人タスク（所有者だけ）は、法人閲覧には誰のものでも見えない。編集者は自分のものだけ見える。"""
        other_editor = make_user(self.c, "ed2", ROLE_EDITOR)
        Task.objects.create(company=self.c, owner=self.editor, title="私のメモA", field="総務", visibility=VISIBILITY_PRIVATE)
        Task.objects.create(company=self.c, owner=self.viewer, title="私のメモB", field="総務", visibility=VISIBILITY_PRIVATE)
        vm, em, e2 = self.viewer.membership, self.editor.membership, other_editor.membership
        self.assertEqual({t.title for t in services.visible_tasks(vm)}, {"請求書"})
        self.assertEqual({t.title for t in services.visible_tasks(em)}, {"請求書", "私のメモA"})
        self.assertEqual({t.title for t in services.visible_tasks(e2)}, {"請求書"})
        self.login(self.viewer)
        self.assertNotContains(self.client.get(reverse("tasks:dashboard")), "私のメモ")
        self.assertNotIn("私のメモ", self.client.get(reverse("tasks:export_ics")).content.decode())

    def test_other_company_invisible(self):
        c2 = make_company("B社")
        e2 = make_user(c2, "b-ed", ROLE_EDITOR)
        self.login(e2)
        self.assertNotContains(self.client.get(reverse("tasks:dashboard")), "請求書")
        self.assertEqual(self.client.get(reverse("tasks:edit", args=[self.t1.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse("tasks:delete", args=[self.t1.id])).status_code, 404)
        self.assertTrue(Task.objects.filter(pk=self.t1.pk).exists())

    def test_user_without_company_forbidden(self):
        u = get_user_model().objects.create_user(username="lone", password=PW)
        self.login(u)
        self.assertEqual(self.client.get(reverse("tasks:dashboard")).status_code, 403)


class ViewerPrivacyTests(Base):
    """法人閲覧には、金額と社内メモを一覧・書き出しのどこにも出さない（Issue #4）。"""

    def setUp(self):
        super().setUp()
        self.t1.tags.add(Tag.objects.create(company=self.c, name="請求"))
        self.login(self.viewer)

    def test_list_hides_amount_and_memo(self):
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, "請求書")
        self.assertContains(r, "</span>佐藤</td>", html=False)  # 担当は見せる（Issue #5）
        for x in ("社内だけ", "50,000", "50000", "金額："):
            self.assertNotContains(r, x)
        self.assertNotContains(r, 'name="with_amount"')
        self.assertNotContains(r, 'name="with_memo"')

    def test_detail_pages_closed(self):
        # 法人閲覧には詳細（編集）画面もゴミ箱も無い
        for url in (reverse("tasks:edit", args=[self.t1.id]), reverse("tasks:trash")):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_ics_ignores_amount_memo_options(self):
        body = self.client.get(reverse("tasks:export_ics"), {"with_amount": "1", "with_memo": "1", "with_assignee": "1"}).content.decode().replace("\r\n ", "")
        self.assertIn("請求書", body)
        self.assertIn("担当：佐藤", body)
        for x in ("社内だけ", "50\\,000", "金額"):
            self.assertNotIn(x, body)

    def test_csv_without_amount_memo_columns(self):
        rows = list(csv.reader(io.StringIO(self.client.get(reverse("tasks:export_csv")).content.decode("utf-8-sig"))))
        self.assertEqual(rows[0], ["区分", "項目", "分野", "期限", "状態", "担当", "タグ", "繰り返し"])
        self.assertEqual(rows[1], ["自社のタスク", "請求書", "総務", "2026-12-25", "未着手", "佐藤", "請求", "なし"])

    def test_viewer_cannot_delete_or_restore(self):
        self.assertEqual(self.client.post(reverse("tasks:delete", args=[self.t1.id])).status_code, 403)
        Task.objects.filter(pk=self.t1.pk).update(deleted_at=datetime(2026, 12, 18, tzinfo=dt_timezone.utc))
        self.assertEqual(self.client.post(reverse("tasks:restore", args=[self.t1.id])).status_code, 403)
        self.assertEqual(self.client.post(reverse("tasks:purge", args=[self.t1.id]), {"confirm_title": "請求書"}).status_code, 403)
        self.t1.refresh_from_db()
        self.assertIsNotNone(self.t1.deleted_at)


class CsvTests(Base):
    def setUp(self):
        super().setUp()
        self.login(self.editor)

    def rows(self, **params):
        r = self.client.get(reverse("tasks:export_csv"), params)
        self.assertEqual(r["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment;", r["Content-Disposition"])
        self.assertTrue(r.content.startswith("\ufeff".encode("utf-8")))  # BOM
        return list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))

    def test_editor_columns_include_amount_memo(self):
        self.t1.tags.add(Tag.objects.create(company=self.c, name="請求"), Tag.objects.create(company=self.c, name="月次"))
        rows = self.rows()
        self.assertEqual(rows[0], ["区分", "項目", "分野", "期限", "状態", "担当", "金額", "メモ", "タグ", "繰り返し"])
        self.assertEqual(rows[1], ["自社のタスク", "請求書", "総務", "2026-12-25", "未着手", "佐藤", "50000", "社内だけ", "月次、請求", "なし"])

    def test_follows_filters(self):
        Task.objects.create(company=self.c, title="給与計算", field="労務", due_date=date(2027, 1, 10), kind="legal", repeat="monthly")
        rows = self.rows(field="労務")
        self.assertEqual([r[1] for r in rows[1:]], ["給与計算"])
        self.assertEqual((rows[1][0], rows[1][9]), ("法定の期限", "毎月"))
        self.assertEqual(len(self.rows(status="done")), 1)  # 見出しだけ

    def test_formula_cells_neutralized(self):
        for i, v in enumerate(["=1+1", "+cmd", "-2", "@SUM(A1)", "\tx", "\rx"]):
            Task.objects.create(company=self.c, title=v, field="総務", memo=v, assignee=v[:30], due_date=date(2027, 1, i + 1))
        rows = self.rows()
        for r in rows[2:]:
            for col in (1, 5, 7):
                self.assertTrue(r[col].startswith("'"), r)


class TrashPurgeTests(Base):
    """ゴミ箱へ移してから30日を過ぎたら自動で完全に削除する（Issue #5）。"""

    NOW = datetime(2027, 1, 31, 12, 0, tzinfo=dt_timezone.utc)

    def trashed(self, title, ago):
        return Task.objects.create(company=self.c, title=title, field="総務", deleted_at=self.NOW - ago)

    def test_purge_boundary(self):
        from datetime import timedelta as td
        keep = [self.trashed("29日", td(days=29)), self.trashed("29日23時間", td(days=29, hours=23, minutes=59)),
                self.trashed("ちょうど30日", td(days=30))]
        gone = [self.trashed("30日と1分", td(days=30, minutes=1)), self.trashed("45日", td(days=45))]
        self.assertEqual(services.purge_trash(self.NOW), 2)
        for t in keep:
            self.assertTrue(Task.objects.filter(pk=t.pk).exists(), t.title)
        for t in gone:
            self.assertFalse(Task.objects.filter(pk=t.pk).exists(), t.title)
        self.assertTrue(Task.objects.filter(pk=self.t1.pk).exists())  # ゴミ箱に入っていないものは消さない

    def test_purge_only_given_company(self):
        from datetime import timedelta as td
        c2 = make_company("B社")
        other = Task.objects.create(company=c2, title="B社の古いゴミ", field="総務", deleted_at=self.NOW - td(days=40))
        mine = self.trashed("A社の古いゴミ", td(days=40))
        services.purge_trash(self.NOW, self.c)
        self.assertFalse(Task.objects.filter(pk=mine.pk).exists())
        self.assertTrue(Task.objects.filter(pk=other.pk).exists())

    def test_trash_page_purges_and_shows_deadline(self):
        from datetime import timedelta as td
        from django.utils import timezone as dj_tz
        now = dj_tz.now()
        old = Task.objects.create(company=self.c, title="古いゴミ", field="総務", deleted_at=now - td(days=31))
        new = Task.objects.create(company=self.c, title="新しいゴミ", field="総務", deleted_at=now - td(days=1))
        self.login(self.editor)
        r = self.client.get(reverse("tasks:trash"))
        self.assertContains(r, "30日")
        self.assertContains(r, "自動で削除される日時")
        self.assertContains(r, "新しいゴミ")
        self.assertNotContains(r, "古いゴミ")
        self.assertFalse(Task.objects.filter(pk=old.pk).exists())
        self.assertTrue(Task.objects.filter(pk=new.pk).exists())

    def test_restore_within_30_days(self):
        from datetime import timedelta as td
        from django.utils import timezone as dj_tz
        t = Task.objects.create(company=self.c, title="戻すゴミ", field="総務", deleted_at=dj_tz.now() - td(days=29))
        self.login(self.editor)
        self.client.post(reverse("tasks:restore", args=[t.id]))
        t.refresh_from_db()
        self.assertIsNone(t.deleted_at)

    def test_command(self):
        from datetime import timedelta as td
        from io import StringIO

        from django.core.management import call_command
        from django.utils import timezone as dj_tz
        Task.objects.create(company=self.c, title="古いゴミ", field="総務", deleted_at=dj_tz.now() - td(days=31))
        out = StringIO()
        call_command("purge_trash", stdout=out)
        self.assertIn("完全に削除: 1件", out.getvalue())
        self.assertFalse(Task.objects.filter(title="古いゴミ").exists())


class DataHandlingTests(Base):
    """会社データの書き出しと削除（Issue #6）。"""

    def test_export_contents(self):
        import json
        Task.objects.create(company=self.c, title="済", field="総務", status="done")
        Task.objects.create(company=self.c, title="ゴミ", field="総務", deleted_at=datetime(2026, 12, 1, tzinfo=dt_timezone.utc))
        Task.objects.create(company=self.c, owner=self.editor, title="私の件", field="総務", visibility=VISIBILITY_PRIVATE)
        self.login(self.editor)
        r = self.client.get(reverse("tasks:export_company"))
        self.assertEqual(r["Content-Type"], "application/json; charset=utf-8")
        data = json.loads(r.content)
        self.assertEqual(data["company"]["name"], "A社")
        self.assertEqual({t["title"] for t in data["tasks"]}, {"請求書", "済", "ゴミ"})
        self.assertEqual({a["username"] for a in data["accounts"]}, {"ed", "vw"})
        body = r.content.decode()
        self.assertNotIn("pbkdf2", body)
        self.assertNotIn("password", body)
        self.assertEqual(next(t for t in data["tasks"] if t["title"] == "請求書")["amount"], 50000)

    def test_viewer_cannot_export_or_delete(self):
        self.login(self.viewer)
        self.assertEqual(self.client.get(reverse("tasks:export_company")).status_code, 403)
        m = self.editor.membership
        self.assertEqual(self.client.post(reverse("tasks:account_delete", args=[m.id]), {"confirm_username": "ed"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("tasks:company_delete"), {"confirm_company": "A社"}).status_code, 403)
        self.assertTrue(Company.objects.filter(pk=self.c.pk).exists())

    def test_account_delete_needs_name_and_keeps_an_editor(self):
        self.login(self.editor)
        vm = self.viewer.membership
        self.client.post(reverse("tasks:account_delete", args=[vm.id]), {"confirm_username": "v"})
        self.assertTrue(get_user_model().objects.filter(username="vw").exists())
        self.client.post(reverse("tasks:account_delete", args=[vm.id]), {"confirm_username": "vw"})
        self.assertFalse(get_user_model().objects.filter(username="vw").exists())
        em = self.editor.membership
        r = self.client.post(reverse("tasks:account_delete", args=[em.id]), {"confirm_username": "ed"}, follow=True)
        self.assertContains(r, "編集者が1人もいなくなる")
        self.assertTrue(get_user_model().objects.filter(username="ed").exists())

    def test_delete_own_account_logs_out(self):
        make_user(self.c, "ed2", ROLE_EDITOR)
        self.login(self.editor)
        r = self.client.post(reverse("tasks:account_delete", args=[self.editor.membership.id]), {"confirm_username": "ed"})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(get_user_model().objects.filter(username="ed").exists())
        self.assertEqual(self.client.get(reverse("tasks:dashboard")).status_code, 302)
        self.assertTrue(Task.objects.filter(pk=self.t1.pk).exists())  # タスクは会社のものなので残る

    def test_cannot_delete_other_company_account(self):
        c2 = make_company("B社")
        b = make_user(c2, "b-vw", ROLE_VIEWER)
        self.login(self.editor)
        self.assertEqual(self.client.post(reverse("tasks:account_delete", args=[b.membership.id]), {"confirm_username": "b-vw"}).status_code, 404)

    def test_company_delete(self):
        c2 = make_company("B社")
        b = make_user(c2, "b-ed", ROLE_EDITOR)
        Task.objects.create(company=c2, title="B社の件", field="総務")
        self.login(self.editor)
        self.client.post(reverse("tasks:company_delete"), {"confirm_company": "A"})
        self.assertTrue(Company.objects.filter(pk=self.c.pk).exists())
        r = self.client.post(reverse("tasks:company_delete"), {"confirm_company": "A社"})
        self.assertContains(r, "削除しました")
        self.assertFalse(Company.objects.filter(pk=self.c.pk).exists())
        self.assertFalse(Task.objects.filter(company_id=self.c.pk).exists())
        self.assertFalse(get_user_model().objects.filter(username__in=["ed", "vw"]).exists())
        self.assertTrue(Task.objects.filter(title="B社の件").exists())  # 他社は残る
        self.assertTrue(get_user_model().objects.filter(pk=b.pk).exists())

    def test_commands(self):
        import json
        from io import StringIO

        from django.core.management import CommandError, call_command
        out = StringIO()
        call_command("create_company", "C社", "--editor", "c-ed", "--viewer", "c-vw", "--fiscal-month", "9", stdout=out)
        c = Company.objects.get(name="C社")
        self.assertEqual((c.fiscal_month, c.members.count()), (9, 2))
        pw = next(l.split("パスワード: ")[1] for l in out.getvalue().splitlines() if l.startswith("c-ed"))
        self.assertTrue(self.client.login(username="c-ed", password=pw))
        with self.assertRaises(CommandError):
            call_command("create_company", "D社", "--editor", "c-ed", "--viewer", "d-vw", stdout=StringIO())
        out = StringIO()
        call_command("export_company", str(c.pk), stdout=out)
        self.assertEqual(json.loads(out.getvalue())["company"]["name"], "C社")
        with self.assertRaises(CommandError):
            call_command("delete_company", str(c.pk), "--confirm", "違う", stdout=StringIO())
        call_command("delete_company", str(c.pk), "--confirm", "C社", stdout=StringIO())
        self.assertFalse(Company.objects.filter(name="C社").exists())
        self.assertFalse(get_user_model().objects.filter(username="c-ed").exists())

    def test_seed_requires_env_passwords_flag(self):
        from io import StringIO

        from django.core.management import CommandError, call_command
        with mock.patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("TASKS_DEMO_EDITOR_PASSWORD", None)
            os.environ.pop("TASKS_DEMO_VIEWER_PASSWORD", None)
            with self.assertRaises(CommandError):
                call_command("seed_company_demo", "--require-env-passwords", stdout=StringIO())


class DemoTests(TestCase):
    """公開デモ：訪問したブラウザごとの見本の会社（Issue #7）。"""

    def setUp(self):
        cache.clear()

    def start(self, client=None):
        client = client or self.client
        r = client.post(reverse("tasks:demo_start"))
        self.assertEqual(r.status_code, 302)
        return client

    def test_login_page_offers_demo(self):
        r = self.client.get(reverse("login"))
        self.assertContains(r, "デモを始める")
        self.assertContains(r, "24時間")

    def test_start_creates_private_company_and_logs_in(self):
        self.start()
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, "見本株式会社（架空）")
        self.assertContains(r, "制作事例のデモです")
        self.assertContains(r, "編集者")
        c = Company.objects.get(is_demo=True)
        self.assertGreater(c.tasks.count(), 20)
        self.assertFalse(c.tasks.exclude(amount=None).exists())  # 見本に金額・社内メモは入れない
        self.assertFalse(c.tasks.exclude(memo="").exists())
        for m in c.members.all():
            self.assertFalse(m.user.has_usable_password())

    def test_two_browsers_do_not_see_each_other(self):
        from django.test import Client
        a, b = self.start(Client()), self.start(Client())
        a.post(reverse("tasks:quick_add"), {"title": "Aさんだけのタスク", "field": "総務", "repeat": "none"})
        self.assertContains(a.get(reverse("tasks:dashboard")), "Aさんだけのタスク")
        self.assertNotContains(b.get(reverse("tasks:dashboard")), "Aさんだけのタスク")
        self.assertEqual(Company.objects.filter(is_demo=True).count(), 2)

    def test_restart_replaces_previous_demo(self):
        self.start()
        first = Company.objects.get(is_demo=True).pk
        self.start()
        self.assertEqual(list(Company.objects.filter(is_demo=True).values_list("pk", flat=True)) != [first], True)
        self.assertEqual(Company.objects.filter(is_demo=True).count(), 1)

    def test_switch_to_viewer_and_back(self):
        self.start()
        t = Task.objects.filter(company__is_demo=True, kind="own").first()
        Task.objects.filter(pk=t.pk).update(amount=12345, memo="社内のメモ")
        self.client.post(reverse("tasks:demo_switch"))
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, "法人閲覧")
        self.assertNotContains(r, "12,345")
        self.assertNotContains(r, "社内のメモ")
        self.assertNotContains(r, 'id="quick"')
        self.client.post(reverse("tasks:demo_switch"))
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, 'id="quick"')
        self.assertContains(r, "12,345")

    def test_switch_only_for_own_demo(self):
        c = make_company("本物の会社")
        u = make_user(c, "real-ed", ROLE_EDITOR)
        make_user(c, "real-vw", ROLE_VIEWER)
        self.client.force_login(u)
        self.assertEqual(self.client.post(reverse("tasks:demo_switch")).status_code, 403)

    def test_expired_demo_purged(self):
        from datetime import timedelta as td

        from django.utils import timezone as dj_tz

        from . import demo
        self.start()
        c = Company.objects.get(is_demo=True)
        Company.objects.filter(pk=c.pk).update(demo_expires_at=dj_tz.now() - td(minutes=1))
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Company.objects.filter(pk=c.pk).exists())
        self.assertFalse(get_user_model().objects.filter(username__startswith="demo-").exists())
        real = make_company("本物の会社")
        self.assertEqual(demo.purge_expired(dj_tz.now()), 0)
        self.assertTrue(Company.objects.filter(pk=real.pk).exists())

    def test_rate_limit(self):
        for _ in range(3):
            self.start()
        self.assertEqual(self.client.post(reverse("tasks:demo_start")).status_code, 429)

    @override_settings(TASKS_DEMO_MODE=False)
    def test_demo_off(self):
        self.assertNotContains(self.client.get(reverse("login")), "デモを始める")
        self.assertEqual(self.client.post(reverse("tasks:demo_start")).status_code, 403)

    def test_consult_inputs_survive_demo_login(self):
        """相談CRMで送った「自分の相談」は、デモを始めたり切り替えたりしても見え続ける。"""
        r = self.client.post("/consult/new/?fiscal_month=3&employees=10-49&item=d19&kind=deadline",
                             {"fiscal_month": "3", "employees": "10-49", "item": "d19", "kind": "deadline",
                              "nickname": "", "body": "デモ前に送った相談"})
        self.assertEqual(r.status_code, 302)
        self.start()
        self.client.post(reverse("tasks:demo_switch"))
        self.assertContains(self.client.get("/inbox/"), "デモ前に送った相談")

    def test_reset_demo_command(self):
        from io import StringIO

        from django.core.management import call_command

        from consult.models import Consultation
        self.start()
        real = make_company("本物の会社")
        Consultation.objects.create(fiscal_month=3, employees="1-9", item_id="d19", item_title="x", kind="deadline",
                                    body="訪問者の相談", field="税務", owner_key="abc")
        call_command("reset_demo", stdout=StringIO())
        self.assertFalse(Company.objects.filter(is_demo=True).exists())
        self.assertTrue(Company.objects.filter(pk=real.pk).exists())
        self.assertFalse(Consultation.objects.filter(is_sample=False).exists())
        self.assertEqual(Consultation.objects.filter(is_sample=True).count(), 8)


class LoginTests(Base):
    def test_login_and_throttle(self):
        url = reverse("login")
        r = self.client.post(url, {"username": "vw", "password": PW})
        self.assertEqual(r.status_code, 302)
        self.client.logout()
        for _ in range(5):
            self.assertEqual(self.client.post(url, {"username": "ed", "password": "wrong"}).status_code, 200)
        r = self.client.post(url, {"username": "ed", "password": PW})
        self.assertEqual(r.status_code, 429)  # 正しいパスワードでも、しばらくは受け付けない
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_is_post(self):
        self.login(self.editor)
        self.client.post(reverse("logout"))
        self.assertEqual(self.client.get(reverse("tasks:dashboard")).status_code, 302)


class EditTests(Base):
    def setUp(self):
        super().setUp()
        self.login(self.editor)

    def test_quick_add(self):
        r = self.client.post(reverse("tasks:quick_add"), {"title": "棚の整理", "due_date": "2027-01-10", "field": "総務",
                                                          "repeat": "none", "back": "field=総務&evil=1"})
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("evil", r["Location"])
        t = Task.objects.get(title="棚の整理")
        self.assertEqual((t.company, t.owner, t.due_date, t.kind), (self.c, self.editor, date(2027, 1, 10), "own"))

    def test_quick_add_repeat_needs_due(self):
        self.client.post(reverse("tasks:quick_add"), {"title": "x", "field": "総務", "repeat": "weekly"})
        self.assertFalse(Task.objects.filter(title="x").exists())

    def test_full_add_with_tags_and_edit(self):
        data = {"title": "保険の更新", "kind": "own", "field": "総務", "due_date": "2027-02-01", "status": "todo",
                "assignee": "", "amount": "120000", "memo": "見積を2社", "repeat": "none", "tags_text": "保険、車 保険"}
        self.assertEqual(self.client.post(reverse("tasks:new"), data).status_code, 302)
        t = Task.objects.get(title="保険の更新")
        self.assertEqual(sorted(x.name for x in t.tags.all()), ["保険", "車"])
        self.assertEqual(t.amount, 120000)
        data.update(title="保険の更新（2社比較）", tags_text="保険", assignee="田中")
        self.client.post(reverse("tasks:edit", args=[t.id]), data)
        t.refresh_from_db()
        self.assertEqual((t.title, t.assignee, [x.name for x in t.tags.all()]), ("保険の更新（2社比較）", "田中", ["保険"]))

    def test_legal_task_is_freely_editable(self):
        services.import_legal(self.c, TODAY, owner=self.editor)
        t = Task.objects.get(source_item_id="d19")
        data = {"title": "決算の申告（税理士へ依頼）", "kind": "legal", "field": "税務", "due_date": "2027-05-20",
                "status": "doing", "assignee": "", "amount": "", "memo": "", "repeat": "none", "tags_text": "決算"}
        self.client.post(reverse("tasks:edit", args=[t.id]), data)
        t.refresh_from_db()
        self.assertEqual((t.title, t.due_date, t.status), ("決算の申告（税理士へ依頼）", date(2027, 5, 20), "doing"))

    def test_delete_goes_to_trash_and_undo(self):
        self.client.post(reverse("tasks:delete", args=[self.t1.id]))
        self.t1.refresh_from_db()
        self.assertIsNotNone(self.t1.deleted_at)  # 行は残っている（論理削除）
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, 'id="undo"')
        self.assertNotContains(r, "請求書</strong>")
        self.assertEqual(self.client.get(reverse("tasks:edit", args=[self.t1.id])).status_code, 404)
        self.assertNotIn("請求書", self.client.get(reverse("tasks:export_ics")).content.decode())
        self.assertNotIn("請求書", self.client.get(reverse("tasks:export_csv")).content.decode("utf-8-sig"))
        self.assertContains(self.client.get(reverse("tasks:trash")), "請求書")
        self.client.post(reverse("tasks:restore", args=[self.t1.id]))
        self.t1.refresh_from_db()
        self.assertIsNone(self.t1.deleted_at)
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, "請求書</strong>")
        self.assertNotContains(r, 'id="undo"')
        self.assertEqual(self.client.get(reverse("tasks:delete", args=[self.t1.id])).status_code, 405)

    def test_purge_needs_exact_title(self):
        self.client.post(reverse("tasks:delete", args=[self.t1.id]))
        self.client.post(reverse("tasks:purge", args=[self.t1.id]), {"confirm_title": "請求"})
        self.assertTrue(Task.objects.filter(pk=self.t1.pk).exists())
        self.client.post(reverse("tasks:purge", args=[self.t1.id]), {"confirm_title": "請求書"})
        self.assertFalse(Task.objects.filter(pk=self.t1.pk).exists())

    def test_purge_only_from_trash(self):
        self.assertEqual(self.client.post(reverse("tasks:purge", args=[self.t1.id]), {"confirm_title": "請求書"}).status_code, 404)
        self.assertTrue(Task.objects.filter(pk=self.t1.pk).exists())

    def test_trash_of_other_company_invisible(self):
        c2 = make_company("B社")
        e2 = make_user(c2, "b-ed", ROLE_EDITOR)
        self.client.post(reverse("tasks:delete", args=[self.t1.id]))
        self.client.force_login(e2)
        self.assertNotContains(self.client.get(reverse("tasks:trash")), "請求書")
        self.assertEqual(self.client.post(reverse("tasks:restore", args=[self.t1.id])).status_code, 404)

    def test_status_inline(self):
        self.client.post(reverse("tasks:status", args=[self.t1.id]), {"status": "doing"})
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.status, "doing")
        self.assertEqual(self.client.post(reverse("tasks:status", args=[self.t1.id]), {"status": "zzz"}).status_code, 400)

    def test_tag_rename_merge_delete(self):
        a, b = Tag.objects.create(company=self.c, name="経費"), Tag.objects.create(company=self.c, name="けいひ")
        self.t1.tags.add(b)
        self.client.post(reverse("tasks:tag_rename", args=[b.id]), {"name": "経費"})
        self.assertFalse(Tag.objects.filter(pk=b.pk).exists())
        self.assertEqual([x.name for x in self.t1.tags.all()], ["経費"])
        self.client.post(reverse("tasks:tag_delete", args=[a.id]))
        self.assertTrue(Task.objects.filter(pk=self.t1.pk).exists())
        self.assertEqual(self.t1.tags.count(), 0)

    def test_settings_company_and_notification(self):
        url = reverse("tasks:settings")
        self.client.post(url, {"which": "company", "c-name": "A社", "c-fiscal_month": "9", "c-employees": "50-100"})
        self.c.refresh_from_db()
        self.assertEqual((self.c.fiscal_month, self.c.employees), (9, "50-100"))
        r = self.client.post(url, {"which": "notify", "n-enabled": "on", "n-recipient": ""})
        self.assertContains(r, "宛先を入れてください")
        self.client.post(url, {"which": "notify", "n-enabled": "on", "n-recipient": "office@example.com"})
        self.assertTrue(NotificationSetting.objects.get(company=self.c).enabled)


class FilterTests(Base):
    def setUp(self):
        super().setUp()
        tag = Tag.objects.create(company=self.c, name="月次")
        self.t2 = Task.objects.create(company=self.c, title="給与計算", field="労務", due_date=date(2027, 2, 10))
        self.t2.tags.add(tag)
        self.t3 = Task.objects.create(company=self.c, title="規程の見直し", field="総務", due_date=None)
        self.t4 = Task.objects.create(company=self.c, title="終わった件", field="税務", due_date=date(2026, 12, 1), status="done")
        self.t5 = Task.objects.create(company=self.c, title="過ぎた件", field="税務", due_date=date(2026, 12, 1))
        self.t6 = Task.objects.create(company=self.c, title="来年の件", field="税務", due_date=date(2027, 6, 1), status="doing")
        self.tag = tag

    def titles(self, **params):
        qs, _ = services.filter_tasks(services.visible_tasks(self.editor.membership), params, TODAY)
        return {t.title for t in qs}

    def test_default_hides_done(self):
        self.assertEqual(self.titles(), {"請求書", "給与計算", "規程の見直し", "過ぎた件", "来年の件"})
        self.assertIn("終わった件", self.titles(status="all"))
        self.assertEqual(self.titles(status="done"), {"終わった件"})
        self.assertEqual(self.titles(status="doing"), {"来年の件"})

    def test_field_assignee_tag(self):
        self.assertEqual(self.titles(field="労務"), {"給与計算"})
        self.assertEqual(self.titles(assignee="佐藤"), {"請求書"})
        self.assertNotIn("請求書", self.titles(assignee="-"))
        self.assertEqual(self.titles(tag=str(self.tag.id)), {"給与計算"})

    def test_near(self):
        self.assertEqual(self.titles(near="red"), {"請求書", "過ぎた件"})
        self.assertEqual(self.titles(near="yellow"), {"給与計算"})
        self.assertEqual(self.titles(near="later"), {"来年の件"})
        self.assertEqual(self.titles(near="none"), {"規程の見直し"})

    def test_bad_values_ignored(self):
        self.assertEqual(self.titles(field="zzz", near="x", tag="abc", status="??"), self.titles())

    def test_dashboard_page(self):
        self.login(self.editor)
        r = self.client.get(reverse("tasks:dashboard"), {"field": "労務"})
        self.assertContains(r, "給与計算")
        self.assertNotContains(r, "請求書</strong>")


class RepeatTests(Base):
    def test_add_month(self):
        cases = [(date(2027, 1, 31), date(2027, 2, 28)), (date(2027, 2, 28), date(2027, 3, 31)),
                 (date(2027, 1, 30), date(2027, 2, 28)), (date(2027, 1, 10), date(2027, 2, 10)),
                 (date(2027, 12, 15), date(2028, 1, 15)), (date(2028, 1, 31), date(2028, 2, 29))]
        for a, b in cases:
            self.assertEqual(services.add_month(a), b, a)

    def test_complete_creates_next_once(self):
        t = Task.objects.create(company=self.c, title="週報", field="総務", due_date=date(2026, 12, 21), repeat="weekly")
        t.tags.add(Tag.objects.create(company=self.c, name="定例"))
        nxt = services.complete(t)
        self.assertEqual((nxt.due_date, nxt.status, nxt.series), (date(2026, 12, 28), "todo", t.series))
        self.assertEqual([x.name for x in nxt.tags.all()], ["定例"])
        t.status = "todo"
        t.save()
        self.assertIsNone(services.complete(t))  # 完了を付け外ししても二重に作らない
        self.assertEqual(Task.objects.filter(series=t.series).count(), 2)

    def test_complete_monthly_via_inline_status(self):
        self.login(self.editor)
        t = Task.objects.create(company=self.c, title="月末締め", field="税務", due_date=date(2027, 1, 31), repeat="monthly")
        self.client.post(reverse("tasks:status", args=[t.id]), {"status": "done"})
        self.assertTrue(Task.objects.filter(series=t.series, due_date=date(2027, 2, 28), status="todo").exists())

    def test_non_repeating_complete(self):
        self.assertIsNone(services.complete(self.t1))
        self.assertEqual(Task.objects.count(), 1)


class ImportLegalTests(Base):
    def test_import_is_idempotent_and_uses_profile(self):
        made = services.import_legal(self.c, TODAY, owner=self.editor)
        self.assertTrue(made)
        self.assertEqual(services.import_legal(self.c, TODAY), [])
        ids = set(Task.objects.filter(kind="legal").values_list("source_item_id", flat=True))
        self.assertIn("d19", ids)
        # 法人デモでは外す・要確認・起きたら枠の項目は入れない
        from consult import demo_data
        for i in ids:
            self.assertEqual(demo_data.item(i)["bucket"], "annual")
        d33 = Task.objects.get(source_item_id="d33")
        self.assertTrue(d33.title.endswith("（確認日）"))
        self.assertEqual(d33.due_date, date(2027, 8, 31))
        self.assertEqual(Task.objects.get(source_item_id="d19").due_date, date(2027, 5, 31))

    def test_monthly_items_repeat(self):
        services.import_legal(self.c, TODAY)
        monthly = Task.objects.filter(kind="legal", repeat="monthly")
        self.assertTrue(monthly.exists())

    def test_done_yearly_item_not_imported_twice_same_year(self):
        """年1回の項目を期限前に完了にして取り込み直しても、同じ年の分は二重に入らない（Issue #4）。"""
        services.import_legal(self.c, TODAY)
        Task.objects.filter(source_item_id__in=["d19", "d4"]).update(status="done")  # d4 は期限なしの項目
        self.assertEqual(services.import_legal(self.c, TODAY), [])
        self.assertEqual(Task.objects.filter(source_item_id="d19").count(), 1)
        # 期限が過ぎて次の年になれば、次の年の分が入る
        again = services.import_legal(self.c, date(2027, 6, 1))
        d19 = [t for t in again if t.source_item_id == "d19"]
        self.assertEqual([t.due_date for t in d19], [date(2028, 5, 31)])
        self.assertNotIn("d4", [t.source_item_id for t in again])

    def test_trashed_item_not_imported_again(self):
        services.import_legal(self.c, TODAY)
        Task.objects.filter(source_item_id="d19").update(deleted_at=datetime(2026, 12, 18, tzinfo=dt_timezone.utc))
        self.assertEqual(services.import_legal(self.c, TODAY), [])

    def test_monthly_item_next_month_after_done(self):
        services.import_legal(self.c, TODAY)
        m = Task.objects.filter(kind="legal", repeat="monthly", due_date__isnull=False).first()
        Task.objects.filter(pk=m.pk).update(status="done")  # 次の回を作らずに完了にした場合
        self.assertEqual(services.import_legal(self.c, TODAY), [])  # 同じ日付は入れない
        nxt = services.import_legal(self.c, services.add_month(m.due_date))
        self.assertIn(m.source_item_id, [t.source_item_id for t in nxt])

    def test_withholding_special_changes_items(self):
        services.import_legal(self.c, TODAY)
        normal = set(Task.objects.values_list("source_item_id", flat=True))
        c2 = make_company("C社", fiscal_month=3, employees="10-49", withholding_special=True)
        services.import_legal(c2, TODAY)
        special = set(Task.objects.filter(company=c2).values_list("source_item_id", flat=True))
        self.assertNotEqual(normal - {""}, special)


class IcsTests(Base):
    NOW = datetime(2026, 12, 18, 0, 0, tzinfo=dt_timezone.utc)

    def ics(self, tasks, **opts):
        return services.build_ics(tasks, TODAY, services.IcsOptions(**opts), now=self.NOW)

    def test_basic_event_and_privacy_default(self):
        s = self.ics([self.t1])
        self.assertIn("BEGIN:VCALENDAR\r\n", s)
        self.assertIn("DTSTART;VALUE=DATE:20261225", s)
        self.assertIn("DTEND;VALUE=DATE:20261226", s)
        self.assertIn(f"UID:{self.t1.series}-20261225@", s)
        for secret in ("社内だけ", "50,000", "佐藤"):
            self.assertNotIn(secret, s)

    def test_opt_in_fields(self):
        s = self.ics([self.t1], assignee=True, memo=True, amount=True).replace("\r\n ", "")
        for v in ("担当：佐藤", "メモ：社内だけ", "金額：50\\,000円"):
            self.assertIn(v, s)

    def test_done_and_undated_skipped(self):
        done = Task.objects.create(company=self.c, title="済", field="総務", due_date=date(2027, 1, 5), status="done")
        nodue = Task.objects.create(company=self.c, title="日付なし", field="総務")
        s = self.ics([done, nodue])
        self.assertNotIn("BEGIN:VEVENT", s)

    def test_uid_stable_across_completion(self):
        """繰り返しの次の回は同じ series なので、書き出し直しても同じ日の予定は同じ UID になる。"""
        t = Task.objects.create(company=self.c, title="週報", field="総務", due_date=date(2026, 12, 21), repeat="weekly")
        before = self.ics([t])
        self.assertEqual(before.count("BEGIN:VEVENT"), len(services.occurrences(t, TODAY)))
        self.assertGreater(before.count("BEGIN:VEVENT"), 50)
        nxt = services.complete(t)
        after = self.ics([t, nxt])
        uid = f"UID:{t.series}-20261228@"
        self.assertIn(uid, before)
        self.assertIn(uid, after)
        self.assertNotIn(f"UID:{t.series}-20261221@", after)

    def test_escape_and_fold(self):
        t = Task.objects.create(company=self.c, title="A,B;C\\D\n改行" + "あ" * 40, field="総務", due_date=date(2027, 1, 5))
        s = self.ics([t])
        for line in s.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75)
        self.assertIn("A\\,B\\;C\\\\D\\n改行", s.replace("\r\n ", ""))

    def test_export_view_follows_filters(self):
        Task.objects.create(company=self.c, title="給与計算", field="労務", due_date=date(2027, 1, 10))
        self.login(self.viewer)
        r = self.client.get(reverse("tasks:export_ics"), {"field": "労務"})
        self.assertEqual(r["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn("attachment;", r["Content-Disposition"])
        body = r.content.decode()
        self.assertIn("給与計算", body)
        self.assertNotIn("請求書", body)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class NotifyTests(Base):
    MONDAY = date(2026, 12, 21)

    def setUp(self):
        super().setUp()
        self.ns = NotificationSetting.objects.create(company=self.c, enabled=True, recipient="office@example.com")
        Task.objects.create(company=self.c, title="遠い件", field="総務", due_date=date(2027, 3, 1))
        Task.objects.create(company=self.c, title="済んだ件", field="総務", due_date=date(2026, 12, 22), status="done")
        Task.objects.create(company=self.c, title="過ぎた件", field="総務", due_date=date(2026, 12, 1))
        Task.objects.create(company=self.c, owner=self.editor, title="私の件", field="総務", due_date=date(2026, 12, 22),
                            visibility=VISIBILITY_PRIVATE)

    def test_digest_content(self):
        subject, body = notify.build_digest(self.c, self.MONDAY)
        self.assertIn("2件", subject)
        self.assertIn("請求書", body)
        self.assertIn("過ぎた件", body)
        for x in ("遠い件", "済んだ件", "私の件", "社内だけ", "50000", "50,000", "佐藤"):
            self.assertNotIn(x, body)
        self.assertIn("止めるには", body)

    def test_monday_only_and_dry_run_by_default(self):
        self.assertFalse(notify.run_weekly(TODAY).previews)  # 金曜は何もしない
        res = notify.run_weekly(self.MONDAY)
        self.assertEqual(len(res.previews), 1)
        self.assertEqual(len(mail.outbox), 0)  # 既定では送らない
        self.ns.refresh_from_db()
        self.assertIsNone(self.ns.last_sent_on)

    def test_send_once_per_week(self):
        res = notify.run_weekly(self.MONDAY, send=True)
        self.assertEqual(res.sent, [self.c])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["office@example.com"])
        res = notify.run_weekly(date(2026, 12, 23), send=True, force=True)
        self.assertEqual(res.skipped[0][1], "今週は送信済み")
        self.assertEqual(len(mail.outbox), 1)

    def test_disabled_or_no_recipient(self):
        self.ns.enabled = False
        self.ns.save()
        self.assertFalse(notify.run_weekly(self.MONDAY, send=True).sent)
        self.ns.enabled, self.ns.recipient = True, ""
        self.ns.save()
        self.assertEqual(notify.run_weekly(self.MONDAY, send=True).skipped[0][1], "宛先が空")

    def test_failures_recorded_then_auto_off(self):
        with mock.patch("tasks.notify.send_mail", side_effect=OSError("smtp down")):
            for i, monday in enumerate([date(2026, 12, 21), date(2026, 12, 28), date(2027, 1, 4)], 1):
                res = notify.run_weekly(monday, send=True)
                self.assertEqual(len(res.failed), 1)
                self.ns.refresh_from_db()
                self.assertEqual(self.ns.fail_count, i)
                # 同じ週は再送しない
                self.assertFalse(notify.run_weekly(monday, send=True, force=True).failed)
        self.assertFalse(self.ns.enabled)
        self.assertIn("OSError", self.ns.last_error)

    def test_command_dry_run(self):
        from io import StringIO

        from django.core.management import call_command
        out = StringIO()
        call_command("send_weekly_digest", "--force", "--send", stdout=out)
        self.assertIn("TASKS_DIGEST_SEND が False", out.getvalue())
        self.assertEqual(len(mail.outbox), 0)


class SeedTests(TestCase):
    def test_seed(self):
        from io import StringIO

        from django.core.management import call_command
        with mock.patch.dict("os.environ", {"TASKS_DEMO_EDITOR_PASSWORD": "editor-pass-123456", "TASKS_DEMO_VIEWER_PASSWORD": "viewer-pass-123456"}):
            call_command("seed_company_demo", stdout=StringIO())
            call_command("seed_company_demo", stdout=StringIO())
        self.assertEqual(Company.objects.count(), 1)
        self.assertTrue(self.client.login(username="demo-viewer", password="viewer-pass-123456"))
        r = self.client.get(reverse("tasks:dashboard"))
        self.assertContains(r, "見本株式会社")
