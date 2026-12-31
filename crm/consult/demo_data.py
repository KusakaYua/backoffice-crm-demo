"""デモ用データ（data/items.json）の読み込みと、期限・緊急度・分野ラベルの計算。

期限の計算はカレンダー（calendar/index.html の nextDue）と同じ決め方にする。
"""
import calendar as _cal
import json
import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=1)
def load():
    with open(settings.DEMO_ITEMS_PATH, encoding="utf-8") as f:
        return json.load(f)


def bands():
    return load()["employeeBands"]


def band(code):
    return next((b for b in bands() if b["code"] == code), None)


def fields():
    return load()["fields"]


def item(item_id):
    return next((i for i in load()["items"] if i["id"] == item_id), None)


# 相談の種類。年間一覧の項目は「期限の相談」、起きたら枠の項目は「手続きの相談」
KIND_FOR_BUCKET = {"annual": "deadline", "event": "procedure"}
KIND_LABELS = {"deadline": "期限の相談", "procedure": "手続きの相談"}


def applies(it, band_code, withholding_special=None):
    """入力の条件で、その項目がカレンダーに出るか。特例の有無はCRMでは受け取らないので判定しない。"""
    b = band(band_code)
    if b is None:
        return False
    c = it.get("conditions") or {}
    n = b["min"]
    if c.get("employeesMin") is not None and n < c["employeesMin"]:
        return False
    if c.get("employeesOver") is not None and n <= c["employeesOver"]:
        return False
    if withholding_special is not None and c.get("withholdingSpecial") is not None:
        if c["withholdingSpecial"] != withholding_special:
            return False
    return True


def acceptable_items(band_code, kind=None):
    """相談フォームで受け付ける項目（年間一覧と起きたら枠のうち、その従業員数で出るもの）。"""
    out = []
    for it in load()["items"]:
        k = KIND_FOR_BUCKET.get(it["bucket"])
        if k is None or (kind and k != kind):
            continue
        if applies(it, band_code):
            out.append(it)
    return out


def _date_of(y, m0, day):
    """m0 は 0 始まりの月（はみ出しは年に繰り上げる）。day は数字か 'end'。"""
    y += m0 // 12
    m = m0 % 12 + 1
    last = _cal.monthrange(y, m)[1]
    return date(y, m, last if day == "end" else min(day, last))


def next_due(it, fiscal_month, today):
    """次に来る期限（原則の日付）。日付を決められない項目は None。"""
    d = it.get("due")
    if not d or it.get("bucket") != "annual":
        return None

    def yearly(month, day):
        x = _date_of(today.year, month - 1, day)
        return x if x >= today else _date_of(today.year + 1, month - 1, day)

    t = d["type"]
    if t == "monthly":
        if d.get("day") is None:
            return None
        x = _date_of(today.year, today.month - 1, d["day"])
        return x if x >= today else _date_of(today.year, today.month, d["day"])
    if t == "fixed":
        return yearly(d["month"], d["day"])
    if t == "period":
        to = d.get("to") or {}
        return yearly(to["month"], to["day"]) if to.get("day") else None
    if t == "fiscal":
        month = (fiscal_month - 1 + d["monthsAfterFiscalEnd"]) % 12 + 1
        return yearly(month, d["day"])
    return None


@dataclass(frozen=True)
class Urgency:
    code: str
    label: str


URGENT = Urgency("red", "急ぎ（30日以内）")
SOON = Urgency("yellow", "90日以内")
LATER = Urgency("gray", "91日以上")
NO_DUE = Urgency("gray", "期限なし")


def urgency(deadline, today):
    """期限までの日数で緊急度を決める。30日以内は赤、90日以内は黄、それ以外（期限なしを含む）は灰。"""
    if deadline is None:
        return NO_DUE
    days = (deadline - today).days
    if days <= 30:
        return URGENT
    if days <= 90:
        return SOON
    return LATER


# 本文の言葉からの補助ラベル。主ラベル（項目名から決めたもの）は変えず、候補として見せるだけ
_BODY_HINTS = [
    ("税務", re.compile(r"税|申告|納付|インボイス|源泉|決算|税理士")),
    ("社会保険", re.compile(r"社会保険|社保|健康保険|厚生年金|雇用保険|労働保険|扶養|年金事務所")),
    ("労務", re.compile(r"給与|残業|勤怠|有給|就業規則|労基|労働基準|入社|退職|社労士")),
]


def body_hints(body, main_field):
    return [name for name, pat in _BODY_HINTS if name != main_field and pat.search(body or "")]
