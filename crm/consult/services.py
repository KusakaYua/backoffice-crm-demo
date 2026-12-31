"""相談の作成・表示・変更で共通に使う処理。"""
import secrets
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from . import demo_data
from .models import STATUS_CHOICES, Consultation, ConsultationState

STATUS_LABELS = dict(STATUS_CHOICES)


def owner_key(request, create=False):
    """このブラウザを見分ける印。セッションに入れる（セッションIDそのものはDBに書かない）。"""
    key = request.session.get("owner")
    if not key and create:
        key = secrets.token_hex(16)
        request.session["owner"] = key
    return key or ""


def purge_expired():
    """残す時間を過ぎた自分の入力と、見本への変更を消す。"""
    limit = timezone.now() - timedelta(seconds=settings.CONSULT_KEEP_SECONDS)
    Consultation.objects.filter(is_sample=False, created_at__lt=limit).delete()
    ConsultationState.objects.filter(updated_at__lt=limit).delete()


def _hit(key, limit, window):
    """window 秒のあいだに limit 回を超えたら True。"""
    if cache.add(key, 1, timeout=window):
        return False
    try:
        count = cache.incr(key)
    except ValueError:  # ちょうど期限が切れた
        cache.add(key, 1, timeout=window)
        return False
    return count > limit


def rate_limited(owner):
    per, per_window = settings.CONSULT_RATE_PER_SESSION
    total, total_window = settings.CONSULT_RATE_GLOBAL
    return _hit(f"rate:owner:{owner}", per, per_window) or _hit("rate:global", total, total_window)


@dataclass
class Row:
    """一覧の1行。見本データには、このブラウザでの変更を重ねて見せる。"""

    c: Consultation
    status: str
    field: str
    assignee: str
    memo: str
    urgency: demo_data.Urgency
    days_left: int | None

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def kind_label(self):
        return demo_data.KIND_LABELS.get(self.c.kind, self.c.kind)

    @property
    def employees_label(self):
        b = demo_data.band(self.c.employees)
        return b["label"] if b else self.c.employees

    @property
    def deadline_text(self):
        if self.c.deadline is None:
            return "期限なし（起きたときの手続き）" if self.c.kind == "procedure" else "日付は会社による"
        d = self.c.deadline
        left = "今日" if self.days_left == 0 else (f"あと{self.days_left}日" if self.days_left > 0 else f"{-self.days_left}日過ぎ")
        mark = "確認日 " if self.date_label == "確認日" else ""
        return f"{mark}{d.year}/{d.month}/{d.day}（{left}）"

    @property
    def date_label(self):
        """法定の期限そのものではなく確認するための日を出す項目は「確認日」（data/items.json の dateLabel）。"""
        it = demo_data.item(self.c.item_id)
        return (it or {}).get("dateLabel", "")

    @property
    def due_note(self):
        it = demo_data.item(self.c.item_id)
        return (it or {}).get("dueNote", "")

    @property
    def hints(self):
        return [h for h in self.c.body_hints.split(",") if h]

    @property
    def handoff_text(self):
        """Slackやメールに貼る引き継ぎ文面（項目名・期限・担当・メモ）。"""
        return "\n".join([
            "【相談の引き継ぎ】",
            f"項目：{self.c.item_title}",
            f"期限：{self.deadline_text}",
            f"担当：{self.assignee or '未定'}",
            f"メモ：{self.memo or 'なし'}",
        ])


def visible_queryset(owner):
    q = Q(is_sample=True)
    if owner:
        q |= Q(owner_key=owner)
    return Consultation.objects.filter(q)


def get_visible(owner, pk):
    return visible_queryset(owner).filter(pk=pk).first()


def to_row(c, state, today):
    src = state or c
    days = (c.deadline - today).days if c.deadline else None
    return Row(c=c, status=src.status, field=src.field, assignee=src.assignee, memo=src.memo,
               urgency=demo_data.urgency(c.deadline, today), days_left=days)


def rows_for(owner, today):
    items = list(visible_queryset(owner))
    states = {}
    if owner:
        states = {s.consultation_id: s for s in ConsultationState.objects.filter(owner_key=owner)}
    rows = [to_row(c, states.get(c.pk), today) for c in items]
    # 期限が近い順。期限が無いものは最後
    rows.sort(key=lambda r: (r.c.deadline is None, r.c.deadline or today, r.c.pk))
    return rows


def update(owner, c, *, status, field, assignee, memo):
    """見本データはこのブラウザだけの変更として残し、自分の相談はそのまま書き換える。"""
    if c.is_sample:
        ConsultationState.objects.update_or_create(
            owner_key=owner, consultation=c,
            defaults=dict(status=status, field=field, assignee=assignee, memo=memo),
        )
    else:
        c.status, c.field, c.assignee, c.memo = status, field, assignee, memo
        c.save(update_fields=["status", "field", "assignee", "memo"])


def filter_rows(rows, params):
    """一覧の絞り込み（分野・緊急度・自分の相談だけ）。画面とCSV出力で同じ条件を使う。"""
    field = params.get("field", "")
    urgency = params.get("urgency", "")
    mine = params.get("mine", "")
    if field in demo_data.fields():
        rows = [r for r in rows if r.field == field]
    else:
        field = ""
    if urgency in ("red", "yellow", "gray"):
        rows = [r for r in rows if r.urgency.code == urgency]
    else:
        urgency = ""
    if mine == "1":
        rows = [r for r in rows if not r.c.is_sample]
    else:
        mine = ""
    return rows, {"field": field, "urgency": urgency, "mine": mine}


# Excel などで開いたときに式として動く先頭の文字。Issue #1 の = + - @ に、タブと改行（CR）も加える
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value):
    """先頭が式の始まりになる文字のセルは、頭に ' を付けて文字として扱わせる。"""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


CSV_COLUMNS = ["区分", "項目", "相談の種類", "期限日", "期限の目安", "緊急度", "分野", "状態",
               "担当", "メモ", "決算月", "従業員数", "呼び名", "相談内容", "受付日時"]


def csv_records(rows):
    for r in rows:
        created = timezone.localtime(r.c.created_at).strftime("%Y-%m-%d %H:%M") if r.c.created_at else ""
        yield [csv_safe(v) for v in [
            "見本" if r.c.is_sample else "あなたの相談",
            r.c.item_title, r.kind_label,
            r.c.deadline.isoformat() if r.c.deadline else "",
            r.deadline_text, r.urgency.label, r.field, r.status_label,
            r.assignee, r.memo, f"{r.c.fiscal_month}月", r.employees_label,
            r.c.nickname, r.c.body, created,
        ]]
