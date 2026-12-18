"""法人タスクの見本の会社（架空）と、編集者・法人閲覧のアカウントを入れる。何度実行しても1社だけ。

パスワードは環境変数（.env）の TASKS_DEMO_EDITOR_PASSWORD と TASKS_DEMO_VIEWER_PASSWORD から読む。
無ければその場で作って1回だけ表示する（リポジトリには書かない）。
"""
import os
import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tasks import services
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
        services.import_legal(c, today, owner=editor)
        samples = [
            ("月次の請求書発行", "総務", today + timedelta(days=3), "monthly", "", ["請求"], None),
            ("経費精算のとりまとめ", "税務", today + timedelta(days=5), "weekly", "経理担当", ["経費"], None),
            ("社用車の保険更新", "総務", today + timedelta(days=40), "none", "", ["車"], 85000),
            ("健康診断の日程調整", "労務", today + timedelta(days=75), "none", "総務担当", ["健診"], None),
        ]
        for title, field, due, repeat, who, tags, amount in samples:
            t = Task.objects.create(company=c, owner=editor, title=title, field=field, due_date=due, repeat=repeat,
                                    assignee=who, amount=amount, memo="見本のメモです（架空）")
            services.set_tags(t, tags)
        self.stdout.write(f"{c.name}：タスク {c.tasks.count()}件")
