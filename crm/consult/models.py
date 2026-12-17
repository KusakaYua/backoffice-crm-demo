from django.db import models

STATUS_CHOICES = [("new", "新規"), ("doing", "対応中"), ("done", "完了")]


class Consultation(models.Model):
    """相談1件。見本データ（is_sample）は全員に見せ、それ以外は送ったブラウザ（owner_key）だけに見せる。"""

    is_sample = models.BooleanField(default=False)
    owner_key = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # カレンダーから受け取る値（入力の検査済み）
    fiscal_month = models.PositiveSmallIntegerField()
    employees = models.CharField(max_length=10)
    item_id = models.CharField(max_length=10)
    item_title = models.CharField(max_length=200)
    kind = models.CharField(max_length=10)
    deadline = models.DateField(null=True, blank=True)

    # 相手が書くもの
    nickname = models.CharField(max_length=30, blank=True)
    body = models.TextField()

    # 自動仕分けの結果（初期値）
    field = models.CharField(max_length=10)
    body_hints = models.CharField(max_length=60, blank=True)

    # 一覧で変えられるもの（初期値。見本データへの変更は ConsultationState に持つ）
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="new")
    assignee = models.CharField(max_length=30, blank=True)
    memo = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["deadline", "id"]


class ConsultationState(models.Model):
    """見本データに対して、そのブラウザだけで加えた変更。他の人には見えない。"""

    owner_key = models.CharField(max_length=64, db_index=True)
    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name="states")
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    field = models.CharField(max_length=10)
    assignee = models.CharField(max_length=30, blank=True)
    memo = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner_key", "consultation"], name="one_state_per_browser")]
