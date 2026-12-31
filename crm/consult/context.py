"""全画面で使う、デモの順路のリンク（Issue #9）と計測の設定（Issue #10）。"""
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse

# 相談フォームの見本（本来はカレンダーの各期限から開く）
SAMPLE_QUERY = {"fiscal_month": 3, "employees": "10-49", "item": "d19", "kind": "deadline"}

# 計測で送る画面の種類と名前（Issue #10）。実際のページ名やURLの中身ではなく、この決まった名前だけを送る
SCREENS = {
    "index": ("intro", "入口"),
    "external": ("external", "外部送信について"),
    "consult_new": ("consult_form", "相談フォーム"),
    "sent": ("consult_sent", "相談の送信完了"),
    "inbox": ("inbox", "相談一覧"),
    "login": ("tasks_login", "法人タスク（ログイン）"),
    "tasks:dashboard": ("tasks", "法人タスク"),
}
TASKS_OTHER = ("tasks_other", "法人タスク（その他の画面）")
OTHER = ("other", "その他")


def screen_of(request):
    match = getattr(request, "resolver_match", None)
    if match is None:
        return OTHER
    if match.view_name in SCREENS:
        return SCREENS[match.view_name]
    return TASKS_OTHER if match.namespace == "tasks" else OTHER


def demo_links(request):
    screen, title = screen_of(request)
    return {
        "demo_calendar_url": settings.PUBLIC_CALENDAR_URL,
        "demo_consult_url": reverse("consult_new") + "?" + urlencode(SAMPLE_QUERY),
        "ga_measurement_id": settings.GA_MEASUREMENT_ID,
        "analytics_screen": screen,
        "analytics_title": title,
    }
