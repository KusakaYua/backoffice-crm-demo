"""法人タスクの見本の会社（架空）と、名前・パスワードの決まった編集者・法人閲覧のアカウントを入れる（ローカルで試す用）。

公開デモでは使わない（訪問者ごとの見本の会社を tasks/demo.py で作る。Issue #7）。何度実行しても1社だけ。

パスワードは環境変数（.env）の TASKS_DEMO_EDITOR_PASSWORD と TASKS_DEMO_VIEWER_PASSWORD から読む。
無ければその場で作って1回だけ表示する（リポジトリには書かない）。
"""
import os
import secrets
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tasks import demo
from tasks.models import ROLE_EDITOR, ROLE_VIEWER, Company, Membership, NotificationSetting, Task

COMPANY_NAME = "見本株式会社（架空）"
EDITOR = "demo-editor"
VIEWER = "demo-viewer"


class Command(BaseCommand):
    help = "法人タスクの見本の会社と、編集者・法人閲覧のアカウントを入れ直す"

    def add_arguments(self, parser):
        parser.add_argument("--require-env-passwords", action="store_true",
                            help="パスワードの環境変数が無ければ止める（本番の起動で使う。ログにパスワードを出さない）")

    @transaction.atomic
    def handle(self, *args, require_env_passwords=False, **kw):
        from django.core.management.base import CommandError
        if require_env_passwords:
            missing = [e for e in ("TASKS_DEMO_EDITOR_PASSWORD", "TASKS_DEMO_VIEWER_PASSWORD") if not os.environ.get(e)]
            if missing:
                raise CommandError(f"環境変数がありません: {', '.join(missing)}")
        User = get_user_model()
        Company.objects.filter(name=COMPANY_NAME).delete()
        User.objects.filter(username__in=[EDITOR, VIEWER]).delete()
        c = Company.objects.create(name=COMPANY_NAME, fiscal_month=3, employees="10-49", withholding_special=True)
        NotificationSetting.objects.create(company=c)
        for name, role, env in [(EDITOR, ROLE_EDITOR, "TASKS_DEMO_EDITOR_PASSWORD"),
                                (VIEWER, ROLE_VIEWER, "TASKS_DEMO_VIEWER_PASSWORD")]:
            pw = os.environ.get(env, "")
            shown = not pw
            pw = pw or secrets.token_urlsafe(12)
            u = User.objects.create_user(username=name, password=pw)
            Membership.objects.create(user=u, company=c, role=role)
            self.stdout.write(f"{name}（{dict([(ROLE_EDITOR, '編集者'), (ROLE_VIEWER, '法人閲覧')])[role]}）"
                              + (f" パスワード: {pw}" if shown else f" パスワードは {env} の値"))
        editor = User.objects.get(username=EDITOR)
        today = timezone.localdate()
        demo.seed_tasks(c, editor, today)
        self.stdout.write(f"{c.name}：タスク {c.tasks.count()}件")
