"""公開デモの見本の会社（Issue #7）。

公開時は「見本だけのデモ」にする。訪問した人が「デモを始める」を押すと、そのブラウザ専用の見本の会社
（架空）と、編集者・法人閲覧のアカウントを作る。ほかの訪問者からは見えない。一定時間で会社ごと消す。
パスワードは使わない（ログインはこのブラウザのセッションだけ）ので、リポジトリにも環境変数にも要らない。
"""
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from . import services
from .models import ROLE_EDITOR, ROLE_VIEWER, Company, Membership, NotificationSetting, Task

DEMO_COMPANY_NAME = "見本株式会社（架空）"

# (タスク名, 分野, 今日から何日後, 繰り返し, 担当, タグ)。中身はすべて架空。金額・社内メモは入れない
SAMPLE_TASKS = [
    ("月次の請求書発行", "総務", 3, "monthly", "", ["請求"]),
    ("経費精算のとりまとめ", "税務", 5, "weekly", "経理担当", ["経費"]),
    ("社用車の保険更新", "総務", 40, "none", "", ["車"]),
    ("健康診断の日程調整", "労務", 75, "none", "総務担当", ["健診"]),
]


def seed_tasks(company, owner, today):
    """法定の期限（会社の入力3つから）と、自社のタスクの見本を入れる。"""
    services.import_legal(company, today, owner=owner)
    for title, field, days, repeat, who, tags in SAMPLE_TASKS:
        t = Task.objects.create(company=company, owner=owner, title=title, field=field,
                                due_date=today + timedelta(days=days), repeat=repeat, assignee=who)
        services.set_tags(t, tags)


@transaction.atomic
def create_demo(now, today):
    """そのブラウザ専用の見本の会社と、編集者・法人閲覧のアカウントを作る。"""
    User = get_user_model()
    c = Company.objects.create(name=DEMO_COMPANY_NAME, fiscal_month=3, employees="10-49", withholding_special=True,
                               is_demo=True, demo_expires_at=now + timedelta(hours=settings.TASKS_DEMO_KEEP_HOURS))
    NotificationSetting.objects.create(company=c)
    tag = secrets.token_hex(4)
    users = {}
    for role, label in ((ROLE_EDITOR, "editor"), (ROLE_VIEWER, "viewer")):
        u = User(username=f"demo-{tag}-{label}")
        u.set_unusable_password()  # パスワードでは入れない。デモの入口からだけ入る
        u.save()
        Membership.objects.create(user=u, company=c, role=role)
        users[role] = u
    seed_tasks(c, users[ROLE_EDITOR], today)
    return c, users[ROLE_EDITOR], users[ROLE_VIEWER]


def purge_expired(now):
    """期限を過ぎた見本の会社を、アカウントごと消す。消した数を返す。"""
    n = 0
    for c in Company.objects.filter(is_demo=True, demo_expires_at__lt=now):
        services.delete_company(c)
        n += 1
    return n


def reset_all():
    """見本の会社をすべて消す（起動のたびに呼ぶ）。消した数を返す。"""
    n = 0
    for c in Company.objects.filter(is_demo=True):
        services.delete_company(c)
        n += 1
    return n
