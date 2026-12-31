"""毎週月曜の通知（今後30日以内の未完了期限のまとめ）。

本番送信はしない。設定 TASKS_DIGEST_SEND が True のときだけ Django のメール送信を呼び、
既定では送らずに中身を返すだけにする。設計は docs/notification-design.md。
"""
from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail

from .models import VISIBILITY_COMPANY, NotificationSetting, Task

DIGEST_DAYS = 30
MAX_FAILS = 3  # 続けて3回失敗したら通知を止める（個別に追いかけない）


def week_start(today):
    return today - timedelta(days=today.weekday())


def digest_tasks(company, today):
    """会社全体のタスクのうち、未完了で、期限が今日から30日以内のもの（過ぎたものを含む）。所有者だけのタスクは入れない。"""
    return list(Task.objects.filter(company=company, visibility=VISIBILITY_COMPANY, deleted_at__isnull=True, due_date__isnull=False,
                                    due_date__lte=today + timedelta(days=DIGEST_DAYS))
                .exclude(status="done").order_by("due_date", "id"))


def build_digest(company, today):
    """件名と本文。金額・社内メモ・担当は入れない。"""
    tasks = digest_tasks(company, today)
    subject = f"［法人タスク］今後{DIGEST_DAYS}日以内の未完了 {len(tasks)}件（{today:%Y/%m/%d}）"
    lines = [f"{company.name} の、今後{DIGEST_DAYS}日以内に期限がある未完了のタスクです。", ""]
    if not tasks:
        lines.append("ありません。")
    for t in tasks:
        left = (t.due_date - today).days
        when = "今日" if left == 0 else (f"あと{left}日" if left > 0 else f"{-left}日過ぎ")
        lines.append(f"- {t.due_date:%Y/%m/%d}（{when}） {t.title} ［{t.field}・{t.get_status_display()}］")
    lines += ["", "期限は目安です。土日祝の調整はしていません。",
              "この通知を止めるには、編集者のアカウントでログインし、設定の「毎週月曜の通知」をオフにしてください。",
              "このメールに返信されても、個別のお答えはしていません。"]
    return subject, "\n".join(lines)


@dataclass
class RunResult:
    sent: list = field(default_factory=list)      # 送った（または送る予定の）会社
    skipped: list = field(default_factory=list)   # (会社, 理由)
    failed: list = field(default_factory=list)    # (会社, エラー)
    previews: list = field(default_factory=list)  # (宛先, 件名, 本文)


def run_weekly(today, send=None, force=False):
    """月曜に1回、通知がオンの会社ごとにまとめを作る。

    - 月曜以外は何もしない（force で試せる）
    - 同じ週にすでに送った会社には送らない（二重送信しない）
    - send が False（既定は設定の TASKS_DIGEST_SEND）のときは送らず、中身を previews に入れるだけ
    - 失敗したら last_error と fail_count を残し、その週は再送しない。続けて MAX_FAILS 回失敗したら通知をオフにする
    """
    send = settings.TASKS_DIGEST_SEND if send is None else send
    res = RunResult()
    if today.weekday() != 0 and not force:
        return res
    monday = week_start(today)
    for ns in NotificationSetting.objects.select_related("company").filter(enabled=True):
        c = ns.company
        if not ns.recipient:
            res.skipped.append((c, "宛先が空"))
            continue
        if ns.last_sent_on and ns.last_sent_on >= monday:
            res.skipped.append((c, "今週は送信済み"))
            continue
        subject, body = build_digest(c, today)
        if not send:
            res.previews.append((ns.recipient, subject, body))
            continue
        try:
            send_mail(subject, body, settings.TASKS_DIGEST_FROM, [ns.recipient], fail_silently=False)
        except Exception as e:  # 送信の失敗はすべて記録して次の会社へ進む
            ns.fail_count += 1
            ns.last_error = f"{today:%Y-%m-%d} {type(e).__name__}"[:200]
            if ns.fail_count >= MAX_FAILS:
                ns.enabled = False
            ns.last_sent_on = monday  # その週は再送しない
            ns.save()
            res.failed.append((c, ns.last_error))
            continue
        ns.last_sent_on = today
        ns.last_error = ""
        ns.fail_count = 0
        ns.save()
        res.sent.append(c)
    return res
