"""会社のデータを JSON で書き出す（提供側の手順。解約後の書き出し期間などに使う。Issue #6）。

  python manage.py export_company 会社のid > company.json
"""
import json

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from tasks import services
from tasks.models import Company


class Command(BaseCommand):
    help = "会社のデータを JSON で標準出力に書き出す"

    def add_arguments(self, parser):
        parser.add_argument("company_id", type=int)

    def handle(self, company_id, **kw):
        c = Company.objects.filter(pk=company_id).first()
        if c is None:
            raise CommandError("その id の会社はありません")
        self.stdout.write(json.dumps(services.company_export(c, timezone.now()), ensure_ascii=False, indent=1))
