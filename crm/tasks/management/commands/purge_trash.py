"""ゴミ箱へ移してから30日を過ぎたタスクを、全社分まとめて完全に削除する（Issue #5）。

  python manage.py purge_trash

1日1回など定期的に動かす想定（定期実行の仕組みは公開先が決まってから）。
定期実行が無くても、一覧とゴミ箱を開いたときに、その会社の分は同じ決まりで消える。
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from tasks import services


class Command(BaseCommand):
    help = f"ゴミ箱へ移してから{services.TRASH_KEEP_DAYS}日を過ぎたタスクを完全に削除する"

    def handle(self, *args, **kw):
        n = services.purge_trash(timezone.now())
        self.stdout.write(f"完全に削除: {n}件")
