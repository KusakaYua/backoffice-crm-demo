"""毎週月曜の通知を作る。既定では送らず、中身を表示するだけ。

  python manage.py send_weekly_digest            # 月曜だけ動く。送らずに表示
  python manage.py send_weekly_digest --force    # 曜日に関係なく試す
  python manage.py send_weekly_digest --send     # 実際に送る（本番送信はしない方針。今は使わない）
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from tasks import notify


class Command(BaseCommand):
    help = "今後30日以内の未完了期限のまとめを、通知がオンの会社ごとに作る（既定は送らない）"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="月曜以外でも動かす")
        parser.add_argument("--send", action="store_true", help="実際に送る（設定 TASKS_DIGEST_SEND も必要）")

    def handle(self, *args, force=False, send=False, **kw):
        from django.conf import settings

        really = send and settings.TASKS_DIGEST_SEND
        if send and not really:
            self.stdout.write("TASKS_DIGEST_SEND が False のため送りません。中身だけ表示します。")
        res = notify.run_weekly(timezone.localdate(), send=really, force=force)
        for to, subject, body in res.previews:
            self.stdout.write(f"--- 宛先: {to}\n件名: {subject}\n{body}\n")
        for c in res.sent:
            self.stdout.write(f"送信: {c}")
        for c, why in res.skipped:
            self.stdout.write(f"見送り: {c}（{why}）")
        for c, err in res.failed:
            self.stdout.write(f"失敗: {c}（{err}）")
        if not (res.previews or res.sent or res.skipped or res.failed):
            self.stdout.write("対象なし（月曜以外か、通知がオンの会社がありません）")
