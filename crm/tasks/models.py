"""法人タスク（月1,000円版の画面の試作。公開・課金はしない）。

個人タスクへ後から広げられるよう、タスクは会社・所有者・担当者・公開範囲を持つ。
ただし個人アカウントと個人タスクの画面は作らない（Issue #3）。
"""
import uuid

from django.conf import settings
from django.db import models

ROLE_EDITOR = "editor"
ROLE_VIEWER = "viewer"
ROLE_CHOICES = [(ROLE_EDITOR, "編集者"), (ROLE_VIEWER, "法人閲覧")]

STATUS_CHOICES = [("todo", "未着手"), ("doing", "対応中"), ("done", "完了")]
KIND_CHOICES = [("legal", "法定の期限"), ("own", "自社のタスク")]
REPEAT_CHOICES = [("none", "なし"), ("weekly", "毎週"), ("monthly", "毎月")]

# 公開範囲。company＝会社の全員（法人閲覧を含む）に見える。private＝所有者だけ（将来の個人タスク用。画面は作らない）
VISIBILITY_COMPANY = "company"
VISIBILITY_PRIVATE = "private"
VISIBILITY_CHOICES = [(VISIBILITY_COMPANY, "会社全体"), (VISIBILITY_PRIVATE, "所有者だけ")]


class Company(models.Model):
    name = models.CharField(max_length=60)
    # カレンダーと同じ入力3つ。法定の期限を取り込むときに使う
    fiscal_month = models.PositiveSmallIntegerField(default=3)
    employees = models.CharField(max_length=10, default="1-9")
    withholding_special = models.BooleanField(default=False)
    # 公開デモで、訪問したブラウザごとに作る見本の会社（Issue #7）。期限を過ぎたら会社ごと消す
    is_demo = models.BooleanField(default=False)
    demo_expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    """ログインする人と会社のつながり。1人は1社だけに入る（今回の仮決め）。"""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership")
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="members")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)

    @property
    def can_edit(self):
        return self.role == ROLE_EDITOR


class Tag(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="tags")
    name = models.CharField(max_length=20)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["company", "name"], name="tag_name_per_company")]

    def __str__(self):
        return self.name


class Task(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="tasks")
    # 所有者（作った人）。将来の個人タスクで「誰のものか」を決める。会社全体のタスクでは記録だけ
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    visibility = models.CharField(max_length=10, choices=VISIBILITY_CHOICES, default=VISIBILITY_COMPANY)
    # 担当は任意。従業員ごとのアカウントは作らないので、名前の文字だけ持つ
    assignee = models.CharField(max_length=30, blank=True)

    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default="own")
    source_item_id = models.CharField(max_length=10, blank=True)  # 法定の期限を取り込んだときの元の項目（d19 など）
    title = models.CharField(max_length=120)
    field = models.CharField(max_length=10)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="todo")
    amount = models.PositiveBigIntegerField(null=True, blank=True)  # 円。書き出しと通知には初期設定で入れない
    memo = models.TextField(max_length=1000, blank=True)  # 社内メモ。書き出しと通知には初期設定で入れない
    tags = models.ManyToManyField(Tag, blank=True, related_name="tasks")

    repeat = models.CharField(max_length=10, choices=REPEAT_CHOICES, default="none")
    # 繰り返しの同じ流れのタスクは同じ series を持つ。カレンダーへ書き出すときの UID に使い、再取り込みで重複しにくくする
    series = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)
    next_created = models.BooleanField(default=False)  # 完了にして次の回を作ったか（完了を付け外ししても二重に作らない）

    # 削除はゴミ箱へ移すだけ（論理削除。Issue #4）。入っている間は一覧・書き出し・通知に出さず、編集者が戻せる
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "id"]

    def __str__(self):
        return self.title


class NotificationSetting(models.Model):
    """毎週月曜の通知の設定（本番送信はしない。docs/notification-design.md）。"""

    company = models.OneToOneField(Company, on_delete=models.CASCADE, related_name="notification")
    enabled = models.BooleanField(default=False)
    recipient = models.EmailField(blank=True)  # 会社で1つの宛先（個人ごとの宛先は持たない）
    last_sent_on = models.DateField(null=True, blank=True)
    last_error = models.CharField(max_length=200, blank=True)
    fail_count = models.PositiveSmallIntegerField(default=0)
