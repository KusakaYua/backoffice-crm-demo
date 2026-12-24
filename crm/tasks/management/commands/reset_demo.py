"""公開デモを初期の状態に戻す（起動のたびに実行する。Issue #7）。

  python manage.py reset_demo

- 訪問者ごとに作った見本の会社（法人タスク）を、アカウントごとすべて消す
- 相談CRMの見本8件を入れ直し、訪問者の相談と見本への変更を消す（seed_samples と同じ）
- 本物の会社（is_demo でない会社）には触れない
パスワードや秘密の値は使わない。
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand

from consult.models import Consultation
from tasks import demo


class Command(BaseCommand):
    help = "公開デモの見本（法人タスクの見本の会社と、相談CRMの見本）を入れ直す"

    def handle(self, *args, **kw):
        n = demo.reset_all()
        Consultation.objects.filter(is_sample=False).delete()  # 訪問者が送った相談
        call_command("seed_samples", stdout=self.stdout)
        self.stdout.write(f"見本の会社を {n} 社消しました")
