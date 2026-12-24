"""会社と、編集者・法人閲覧のアカウントを1つずつ作る（提供側の手順。Issue #6）。

  python manage.py create_company "会社名" --editor 名前 --viewer 名前 [--fiscal-month 3] [--employees 1-9] [--withholding-special]

パスワードはその場で作って1回だけ表示する。どこにも保存しない（ハッシュだけ保存する）。
画面からの申し込み（新規登録）は作っていない。課金の形が決まってから決める。
"""
import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from consult import demo_data
from tasks.models import ROLE_EDITOR, ROLE_VIEWER, Company, Membership, NotificationSetting


class Command(BaseCommand):
    help = "会社と、編集者・法人閲覧のアカウントを作る"

    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("--editor", required=True)
        parser.add_argument("--viewer", required=True)
        parser.add_argument("--fiscal-month", type=int, default=3)
        parser.add_argument("--employees", default="1-9")
        parser.add_argument("--withholding-special", action="store_true")

    @transaction.atomic
    def handle(self, name, editor, viewer, fiscal_month, employees, withholding_special, **kw):
        User = get_user_model()
        if not 1 <= fiscal_month <= 12:
            raise CommandError("決算月は1〜12")
        if demo_data.band(employees) is None:
            raise CommandError(f"従業員数は {', '.join(b['code'] for b in demo_data.bands())} のどれか")
        if editor == viewer:
            raise CommandError("編集者と法人閲覧は別の名前にしてください")
        taken = User.objects.filter(username__in=[editor, viewer]).values_list("username", flat=True)
        if taken:
            raise CommandError(f"すでに使われている名前: {', '.join(taken)}")
        c = Company.objects.create(name=name, fiscal_month=fiscal_month, employees=employees,
                                   withholding_special=withholding_special)
        NotificationSetting.objects.create(company=c)
        for username, role in ((editor, ROLE_EDITOR), (viewer, ROLE_VIEWER)):
            pw = secrets.token_urlsafe(12)
            u = User.objects.create_user(username=username, password=pw)
            Membership.objects.create(user=u, company=c, role=role)
            self.stdout.write(f"{username}（{dict(((ROLE_EDITOR, '編集者'), (ROLE_VIEWER, '法人閲覧')))[role]}） パスワード: {pw}")
        self.stdout.write(f"会社「{c.name}」を作りました（id={c.pk}）。パスワードはこの1回しか表示しません")
