"""カレンダー（JavaScript）とCRM（Python、consult/demo_data.next_due）の「次の期限」を突き合わせる。

使い方:
  node tools/due_parity/js_dates.cjs /tmp/js_due.json
  crm/.venv/bin/python tools/due_parity/compare.py /tmp/js_due.json

違いが1件でもあれば、違った組み合わせを表示して終了コード1で終わる。
"""
import json
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "crm"))

from django.conf import settings  # noqa: E402

settings.configure(DEMO_ITEMS_PATH=REPO / "data" / "items.json")

from consult import demo_data  # noqa: E402

# カレンダーだけ、わざと日付を出さない項目（消費税の中間申告は回数で期限が変わり、画面では回数を選べない）。
# CRM は今も年3回の場合の日付を出す（2026-12-24。CRM の作業を再開するときに直す）
CALENDAR_NO_DATE = {"d33"}

DAYS = json.loads((Path(__file__).parent / "days.json").read_text(encoding="utf-8"))


def main(path):
    js = json.loads(Path(path).read_text(encoding="utf-8"))
    if sorted(js) != sorted(DAYS):
        print(f"基準日が合いません: JS={sorted(js)} days.json={sorted(DAYS)}")
        return 1
    items = [i for i in demo_data.load()["items"] if i["bucket"] != "excluded"]
    total = dated = 0
    diffs = []
    for day in DAYS:
        today = date.fromisoformat(day)
        for m in range(1, 13):
            for it in items:
                key = f"{m}:{it['id']}"
                if key not in js[day]:
                    diffs.append((day, key, "JSに無い", None))
                    continue
                py = demo_data.next_due(it, m, today)
                py = py.isoformat() if py else None
                if it["id"] in CALENDAR_NO_DATE:
                    py = None  # カレンダー側は、日付なしであることを確かめる
                total += 1
                dated += py is not None
                if py != js[day][key]:
                    diffs.append((day, key, js[day][key], py))
    for d in diffs[:50]:
        print("違い: 基準日 {} 決算月:項目 {} JS={} Python={}".format(*d))
    print(f"突き合わせ {total}件（日付あり {dated}件）、違い {len(diffs)}件")
    return 1 if diffs else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
