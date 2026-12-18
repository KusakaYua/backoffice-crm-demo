"""全画面で使う、デモの順路のリンク（Issue #9）。"""
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse

# 相談フォームの見本（本来はカレンダーの各期限から開く）
SAMPLE_QUERY = {"fiscal_month": 3, "employees": "10-49", "item": "d19", "kind": "deadline"}


def demo_links(request):
    return {
        "demo_calendar_url": settings.PUBLIC_CALENDAR_URL,
        "demo_consult_url": reverse("consult_new") + "?" + urlencode(SAMPLE_QUERY),
    }
