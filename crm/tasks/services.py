"""法人タスクの計算と書き出し。画面（views）から呼ぶ。"""
import calendar as _cal
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone as dt_timezone

from django.db.models import Q

from consult import demo_data

from .models import ROLE_VIEWER, VISIBILITY_COMPANY, VISIBILITY_PRIVATE, Tag, Task

# ---- 見える範囲 -------------------------------------------------------------


TRASH_KEEP_DAYS = 30  # ゴミ箱へ移してから30日を過ぎたら自動で完全に削除する（Issue #5）


def trash_deadline(task):
    """この日時を過ぎると自動で完全に削除される。"""
    return task.deleted_at + timedelta(days=TRASH_KEEP_DAYS)


def purge_trash(now, company=None):
    """ゴミ箱へ移してから30日を過ぎたタスクを完全に削除する。消した件数を返す。

    company を渡せばその会社だけ（画面を開いたときに呼ぶ）。渡さなければ全社（管理コマンドから呼ぶ）。
    """
    qs = Task.objects.filter(deleted_at__isnull=False, deleted_at__lt=now - timedelta(days=TRASH_KEEP_DAYS))
    if company is not None:
        qs = qs.filter(company=company)
    return qs.delete()[1].get("tasks.Task", 0)


def trashed_tasks(membership):
    """ゴミ箱のタスク（編集者だけが見る）。会社全体のものと、自分が所有者のもの。"""
    return (Task.objects.filter(company=membership.company, deleted_at__isnull=False)
            .filter(Q(visibility=VISIBILITY_COMPANY) | Q(visibility=VISIBILITY_PRIVATE, owner=membership.user))
            .order_by("-deleted_at"))


def visible_tasks(membership):
    """その人に見えるタスク。会社をまたいでは見えない。

    法人閲覧は「会社全体」のタスクだけ。所有者だけのタスク（将来の個人タスク）は、
    所有者が誰であっても法人閲覧には出さない。編集者には、会社全体と自分が所有者のものが見える。
    """
    qs = Task.objects.filter(company=membership.company, deleted_at__isnull=True)
    if membership.role == ROLE_VIEWER:
        return qs.filter(visibility=VISIBILITY_COMPANY)
    return qs.filter(Q(visibility=VISIBILITY_COMPANY) | Q(visibility=VISIBILITY_PRIVATE, owner=membership.user))


# ---- 期限の近さと絞り込み ---------------------------------------------------

NEAR_CHOICES = [
    ("red", "30日以内（過ぎたものを含む）"),
    ("yellow", "31〜90日"),
    ("later", "91日以上"),
    ("none", "期限なし"),
]
STATUS_FILTERS = [("open", "未完了"), ("todo", "未着手"), ("doing", "対応中"), ("done", "完了"), ("all", "すべて")]


def near_code(due, today):
    u = demo_data.urgency(due, today)
    if due is None:
        return "none"
    if u.code == "gray":
        return "later"
    return u.code


def filter_tasks(qs, params, today):
    """一覧の絞り込み。分野・担当・状態・タグ・期限の近さ。値が範囲外なら無視する。"""
    chosen = {}
    field = params.get("field", "")
    if field in demo_data.fields():
        qs = qs.filter(field=field)
        chosen["field"] = field
    assignee = (params.get("assignee") or "").strip()[:30]
    if assignee == "-":
        qs = qs.filter(assignee="")
        chosen["assignee"] = assignee
    elif assignee:
        qs = qs.filter(assignee=assignee)
        chosen["assignee"] = assignee
    status = params.get("status", "open")
    if status not in dict(STATUS_FILTERS):
        status = "open"
    if status == "open":
        qs = qs.exclude(status="done")
    elif status != "all":
        qs = qs.filter(status=status)
    chosen["status"] = status
    tag = params.get("tag", "")
    if tag.isdigit():
        qs = qs.filter(tags__id=int(tag))
        chosen["tag"] = tag
    near = params.get("near", "")
    if near == "none":
        qs = qs.filter(due_date__isnull=True)
    elif near == "red":
        qs = qs.filter(due_date__lte=today + timedelta(days=30))
    elif near == "yellow":
        qs = qs.filter(due_date__gt=today + timedelta(days=30), due_date__lte=today + timedelta(days=90))
    elif near == "later":
        qs = qs.filter(due_date__gt=today + timedelta(days=90))
    if near in dict(NEAR_CHOICES):
        chosen["near"] = near
    return qs.distinct(), chosen


def sort_key(t):
    return (t.due_date is None, t.due_date or date.max, t.id)


# ---- タグ ----------------------------------------------------------------

TAG_MAX = 20
TAGS_PER_TASK = 10


def parse_tags(text):
    """「、」「,」「，」と空白で区切ったタグの名前。重複は1つにする。"""
    import re

    names = []
    for part in re.split(r"[、,，\s]+", text or ""):
        part = part.strip()[:TAG_MAX]
        if part and part not in names:
            names.append(part)
    return names[:TAGS_PER_TASK]


def set_tags(task, names):
    tags = [Tag.objects.get_or_create(company=task.company, name=n)[0] for n in names]
    task.tags.set(tags)


# ---- 繰り返し -------------------------------------------------------------


def add_month(d):
    """1か月後。月末の日付は翌月の月末にする。31日などが無い月は月末に寄せる。"""
    last = _cal.monthrange(d.year, d.month)[1]
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    new_last = _cal.monthrange(y, m)[1]
    return date(y, m, new_last if d.day == last else min(d.day, new_last))


def next_date(d, repeat):
    if repeat == "weekly":
        return d + timedelta(days=7)
    if repeat == "monthly":
        return add_month(d)
    return None


def complete(task):
    """完了にする。繰り返しのタスクなら、次の回を1つ作る（同じ series。二重には作らない）。"""
    task.status = "done"
    created = None
    if task.repeat != "none" and task.due_date and not task.next_created:
        created = Task.objects.create(
            company=task.company, owner=task.owner, visibility=task.visibility, assignee=task.assignee,
            kind=task.kind, source_item_id=task.source_item_id, title=task.title, field=task.field,
            due_date=next_date(task.due_date, task.repeat), status="todo", amount=task.amount, memo=task.memo,
            repeat=task.repeat, series=task.series,
        )
        created.tags.set(task.tags.all())
        task.next_created = True
    task.save()
    return created


# ---- 法定の期限の取り込み ---------------------------------------------------


def legal_title(it):
    return it["title"] + ("（確認日）" if it.get("dateLabel") == "確認日" else "")


def import_legal(company, today, owner=None):
    """会社の入力3つでカレンダーに出る年間一覧の項目を、法定の期限のタスクとして入れる。

    入れないもの（何度押しても重複しない。Issue #4）：
    - 同じ項目の未完了タスクがすでにある
    - 毎月の項目以外（年1回・期限なし）で、同じ項目・同じ年のタスクが、完了やゴミ箱を含めてすでにある。
      期限なしの項目は、同じ項目の期限なしのタスクがあれば入れない
    - 毎月の項目で、同じ項目・同じ日付のタスクがすでにある
    入れた後は自由に編集できる。
    """
    legal = Task.objects.filter(company=company, kind="legal")
    open_ids = set(legal.filter(deleted_at__isnull=True).exclude(status="done").values_list("source_item_id", flat=True))
    seen = set(legal.values_list("source_item_id", "due_date"))
    made = []
    for it in demo_data.load()["items"]:
        if it["bucket"] != "annual" or it["id"] in open_ids:
            continue
        if not demo_data.applies(it, company.employees, company.withholding_special):
            continue
        due = demo_data.next_due(it, company.fiscal_month, today)
        d = it.get("due") or {}
        repeat = "monthly" if d.get("type") == "monthly" and due else "none"
        if repeat == "monthly":
            if (it["id"], due) in seen:
                continue
        elif any(i == it["id"] and (x.year == due.year if (x and due) else x is due) for i, x in seen):
            continue
        made.append(Task.objects.create(
            company=company, owner=owner, kind="legal", source_item_id=it["id"], title=legal_title(it),
            field=it["field"], due_date=due, repeat=repeat,
        ))
    return made


def item_info(task):
    """法定の期限のタスクに、元の項目の「要確認」と注記を添える。"""
    if task.kind != "legal" or not task.source_item_id:
        return None
    return demo_data.item(task.source_item_id)


# ---- 会社データの書き出しと削除（Issue #6） ---------------------------------

EXPORT_VERSION = 1


def company_export(company, now):
    """会社のデータをまとめて書き出す（JSON にできる形）。

    会社全体のタスクは、完了したものとゴミ箱のものも入れる。所有者だけのタスク（将来の個人タスク）は入れない
    （本人以外が書き出せないようにするため。個人タスクの書き出しは、個人タスクを作るときに決める）。
    パスワード（ハッシュを含む）は入れない。
    """
    tasks = (Task.objects.filter(company=company, visibility=VISIBILITY_COMPANY)
             .prefetch_related("tags").order_by("id"))
    ns = getattr(company, "notification", None)
    return {
        "format": "backoffice-crm-demo/company-export",
        "version": EXPORT_VERSION,
        "exported_at": now.isoformat(),
        "company": {"name": company.name, "fiscal_month": company.fiscal_month, "employees": company.employees,
                    "withholding_special": company.withholding_special},
        "accounts": [{"username": m.user.get_username(), "role": m.role}
                     for m in company.members.select_related("user").order_by("id")],
        "tags": [t.name for t in company.tags.all()],
        "notification": ({"enabled": ns.enabled, "recipient": ns.recipient} if ns else None),
        "tasks": [{
            "kind": t.kind, "source_item_id": t.source_item_id, "title": t.title, "field": t.field,
            "due_date": t.due_date.isoformat() if t.due_date else None, "status": t.status,
            "assignee": t.assignee, "amount": t.amount, "memo": t.memo,
            "tags": [x.name for x in t.tags.all()], "repeat": t.repeat, "series": str(t.series),
            "deleted_at": t.deleted_at.isoformat() if t.deleted_at else None,
            "created_at": t.created_at.isoformat(), "updated_at": t.updated_at.isoformat(),
        } for t in tasks],
    }


def delete_company(company):
    """会社のデータをすべて消す。会社に入っているアカウントも消す。戻せない。"""
    from django.contrib.auth import get_user_model

    user_ids = list(company.members.values_list("user_id", flat=True))
    company.delete()  # タスク・タグ・通知の設定・会社とのつながりは一緒に消える
    get_user_model().objects.filter(pk__in=user_ids).delete()


def editors_left(company, excluding_user=None):
    qs = company.members.filter(role="editor")
    if excluding_user is not None:
        qs = qs.exclude(user=excluding_user)
    return qs.count()


# ---- CSV出力（Issue #4） -------------------------------------------------


def csv_rows(tasks, with_private):
    """見出しと行。with_private が False（法人閲覧）なら金額とメモの列を入れない。"""
    head = ["区分", "項目", "分野", "期限", "状態", "担当", "金額", "メモ", "タグ", "繰り返し"]
    out = []
    for t in tasks:
        row = [t.get_kind_display(), t.title, t.field, t.due_date.isoformat() if t.due_date else "",
               t.get_status_display(), t.assignee, "" if t.amount is None else str(t.amount), t.memo,
               "、".join(x.name for x in t.tags.all()), t.get_repeat_display()]
        out.append(row)
    if not with_private:
        drop = {head.index("金額"), head.index("メモ")}
        head = [h for i, h in enumerate(head) if i not in drop]
        out = [[v for i, v in enumerate(r) if i not in drop] for r in out]
    return [head] + out


# ---- カレンダー転記（.ics の書き出し。同期はしない） --------------------------

ICS_HORIZON_DAYS = 366
ICS_DOMAIN = "backoffice-crm-demo.invalid"


def _ics_escape(s):
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def _fold(line):
    """1行75バイトで折り返す（RFC 5545）。"""
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode("utf-8"))
            cur = b""
        cur += b
    out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def occurrences(task, today, horizon_days=ICS_HORIZON_DAYS):
    """書き出す日付。繰り返しのタスクは、今の回から1年先までの回を並べる。"""
    if task.due_date is None:
        return []
    days = [task.due_date]
    if task.repeat != "none":
        end = today + timedelta(days=horizon_days)
        d = next_date(task.due_date, task.repeat)
        while d and d <= end:
            days.append(d)
            d = next_date(d, task.repeat)
    return days


@dataclass
class IcsOptions:
    assignee: bool = False
    memo: bool = False
    amount: bool = False


def build_ics(tasks, today, options=None, now=None):
    """完了していないタスクを、終日の予定として書き出す。

    UID は「繰り返しの流れ（series）＋日付」で決める。同じファイルを取り込み直しても、
    同じ予定は同じ UID になる。担当・社内メモ・金額は、options で選んだときだけ入れる。
    """
    options = options or IcsOptions()
    now = now or datetime.now(dt_timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//backoffice-crm-demo//tasks//JA",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:法人タスク（書き出し）"]
    for t in tasks:
        if t.status == "done":
            continue
        for d in occurrences(t, today):
            desc = [f"分野：{t.field}", "法定の期限（目安）" if t.kind == "legal" else "自社のタスク"]
            info = item_info(t)
            if info and info.get("needsCheck"):
                desc.append("要確認")
            if options.assignee and t.assignee:
                desc.append(f"担当：{t.assignee}")
            if options.amount and t.amount is not None:
                desc.append(f"金額：{t.amount:,}円")
            if options.memo and t.memo:
                desc.append(f"メモ：{t.memo}")
            lines += [
                "BEGIN:VEVENT",
                f"UID:{t.series}-{d:%Y%m%d}@{ICS_DOMAIN}",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
                f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
                f"SUMMARY:{_ics_escape(t.title)}",
                f"DESCRIPTION:{_ics_escape(chr(10).join(desc))}",
                "TRANSP:TRANSPARENT",
                "END:VEVENT",
            ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"
