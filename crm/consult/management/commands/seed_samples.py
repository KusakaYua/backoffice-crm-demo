"""見本データを入れ直す。起動のたびに実行する（無料枠ではファイルが残らない前提。仕様 8章）。

使い方: python manage.py seed_samples
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from consult import demo_data
from consult.models import Consultation, ConsultationState

# (項目, 決算月, 従業員数の区分, 呼び名, 相談内容, 状態, 担当, メモ)。中身はすべて架空
SAMPLES = [
    ("d3", 3, "1-9", "総務A", "口座振替の残高が足りるか毎月不安です。確認の段取りを相談したいです。", "new", "", ""),
    ("d23", 3, "10-49", "経理B", "給与支払報告書の提出先の市区町村が複数あります。まとめ方を知りたいです。", "doing", "経理担当", "提出先の一覧を作成中"),
    ("d19", 12, "1-9", "", "決算後の申告まで何をいつまでに揃えればよいか、税理士さんに渡す前に整理したいです。", "new", "", ""),
    ("d14a", 3, "10-49", "人事C", "算定基礎届の4〜6月の報酬に、残業代を含めるのか確認したいです。", "new", "", ""),
    ("d18", 6, "50-100", "", "ストレスチェックの実施時期をどう決めるか、社内の段取りを相談したいです。", "new", "", ""),
    ("d22", 9, "1-9", "経理D", "年末調整の書類回収が毎年遅れます。回収の流れを見直したいです。", "done", "経理担当", "回収期限を1週間前倒し"),
    ("d25", 3, "10-49", "", "賞与を払った後の届出を忘れそうです。手続きの流れを確認したいです。", "new", "", ""),
    ("d38", 3, "1-9", "総務E", "役員の任期が近いと思います。重任でも登記が要るのか確認したいです。", "new", "", ""),
]


class Command(BaseCommand):
    help = "見本データを入れ直す"

    @transaction.atomic
    def handle(self, *args, **options):
        today = timezone.localdate()
        ConsultationState.objects.all().delete()
        Consultation.objects.filter(is_sample=True).delete()
        for item_id, fiscal, band, nick, body, status, assignee, memo in SAMPLES:
            it = demo_data.item(item_id)
            kind = demo_data.KIND_FOR_BUCKET[it["bucket"]]
            assert it in demo_data.acceptable_items(band, kind), item_id
            Consultation.objects.create(
                is_sample=True, fiscal_month=fiscal, employees=band, item_id=it["id"], item_title=it["title"],
                kind=kind, deadline=demo_data.next_due(it, fiscal, today), nickname=nick, body=body,
                field=it["field"], body_hints=",".join(demo_data.body_hints(body, it["field"])),
                status=status, assignee=assignee, memo=memo,
            )
        self.stdout.write(f"見本データ {len(SAMPLES)}件を入れ直しました（{today}）")
