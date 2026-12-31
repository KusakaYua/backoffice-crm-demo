# 期限計算の突き合わせ

カレンダー（`calendar/index.html` の `nextDue`、JavaScript）とCRM（`crm/consult/demo_data.py` の `next_due`、Python）が、同じ項目・決算月・基準日で同じ「次の期限」を出すかを確かめる。

- 対象：`data/items.json` のうち「法人デモでは外す」以外の全項目 × 決算月12通り × 基準日（`days.json`）
- 基準日：月末・2月末・うるう年（2028年）を含む7日。足すときは `days.json` だけ直す

## 動かし方

Node.js と Playwright（Chromium）、CRMの仮想環境（`crm/.venv`。作り方は `crm/README.md`）が要る。

```bash
node tools/due_parity/js_dates.cjs /tmp/js_due.json
```

```bash
crm/.venv/bin/python tools/due_parity/compare.py /tmp/js_due.json
```

違いが無ければ「違い 0件」と出て終了コード0。違いがあれば組み合わせを表示して終了コード1。
