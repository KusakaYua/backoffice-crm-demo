"""会社のデータをすべて消す（提供側の手順。解約後の削除時期に使う。Issue #6）。戻せない。

  python manage.py delete_company 会社のid --confirm "会社名"
"""
from django.core.management.base import BaseCommand, CommandError

from tasks import services
from tasks.models import Company


class Command(BaseCommand):
    help = "会社のデータ（タスク・タグ・設定・アカウント）をすべて消す"

    def add_arguments(self, parser):
        parser.add_argument("company_id", type=int)
        parser.add_argument("--confirm", required=True, help="確認のため会社名をそのまま書く")

    def handle(self, company_id, confirm, **kw):
        c = Company.objects.filter(pk=company_id).first()
        if c is None:
            raise CommandError("その id の会社はありません")
        if confirm != c.name:
            raise CommandError("--confirm が会社名と一致しません。消していません")
        name = c.name
        services.delete_company(c)
        self.stdout.write(f"会社「{name}」のデータをすべて消しました")
