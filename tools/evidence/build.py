"""docs/official-check.md の一覧から、根拠ページ calendar/evidence.html を作る。
使い方: python3 tools/evidence/build.py
"""
import html
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[2]
doc = (root / 'docs/official-check.md').read_text(encoding='utf-8')
items = {i['id']: i for i in json.loads((root / 'data/items.json').read_text(encoding='utf-8'))['items']}


def section(name):
    body = doc.split('\n## ' + name, 1)[1]
    return body.split('\n## ', 1)[0]


def rows(text):
    for line in text.split('\n'):
        if line.startswith('| ') and not line.startswith('| ---') and not line.startswith('|---'):
            yield [c.strip() for c in line.strip('|').split('|')]


def inline(s):
    out = html.escape(s, quote=False)
    return re.sub(r'\[([^\]]+)\]\((https://[^)\s]+)\)',
                  lambda m: f'<a href="{m.group(2)}" target="_blank" rel="noopener">{m.group(1)}</a>', out)


cards, inhouse, links = [], [], {}
for r in rows(section('一覧')):
    if not r[0].startswith('d') or r[0] not in items or items[r[0]]['bucket'] == 'excluded':
        continue
    title, source = items[r[0]]['title'], r[4]
    if source == '—':
        inhouse.append(html.escape(title))
    else:
        found = re.findall(r'\[([^\]]+)\]\((https://[^)\s]+)\)', source)
        if found:
            links[r[0]] = found
        cards.append(f'<li><h3>{html.escape(title)}</h3><p>{inline(source)}</p></li>')

shift = []
for r in rows(section('土日祝でずれる期限')):
    if r[0] == 'ずらし方':
        continue
    names = '、'.join(html.escape(items[i]['title']) for i in r[1].split()
                     if i in items and items[i]['bucket'] != 'excluded')
    shift.append(f'<li><h3>{html.escape(r[0])}</h3><p>対象：{names}</p><p>根拠：{inline(r[2])}</p></li>')

page = f'''<!doctype html>
<!-- tools/evidence/build.py が docs/official-check.md から生成。手で直さない -->
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>期限の根拠｜バックオフィス期限カレンダー</title>
<link rel="stylesheet" href="fonts/noto-sans-jp.css">
<style>
body{{margin:0;background:#e7eaee;color:#14181f;font-family:"Noto Sans JP Variable",system-ui,-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif;font-size:16px;line-height:1.55}}
main{{max-width:785px;margin:auto;padding:16px 16px 64px;overflow-wrap:anywhere}}
h1{{font-size:22px;margin:12px 0 8px}}
h2{{font-size:18px;margin:28px 0 8px;padding-left:10px;border-left:4px solid #14181f}}
h3{{font-size:18px;margin:0 0 2px}}
ul{{list-style:none;margin:0;padding:0;background:#fff;border:1px solid #4a5058;border-radius:2px}}
li{{padding:10px 14px}}
li+li{{border-top:1px solid #c5cbd2}}
p{{margin:4px 0}}
a{{color:#1f4e8c}}
</style></head>
<body><main>
<p><a href="index.html">← カレンダーへ戻る</a></p>
<h1>期限の根拠</h1>
<p>このカレンダーの日付と対象の条件を、公式の情報と照らし合わせた記録です（2026年12月18日〜31日に確認）。</p>
<p>期限は目安で、正確さを保証するものではありません。年ごとに変わる日付は、書いてある年の値です。最新の内容はリンク先で確認してください。</p>
<h2>土日祝でずれる期限</h2>
<p>「次の期限」、各項目の目安、カレンダー表示、.icsに反映しています。画面の「期限が土日祝の場合は次の平日を表示」のチェックを外すとずらしません。Excel・PDFは「毎月末」などの決まりの言葉のままです。祝日は内閣府の一覧で、2027年まで反映しています。</p>
<ul>
{chr(10).join(shift)}
</ul>
<h2>項目ごとの根拠</h2>
<ul>
{chr(10).join(cards)}
</ul>
<h2>公的な根拠がない項目</h2>
<p>次は社内の作業です。法令で決まった期限ではありません。</p>
<ul><li>{'、'.join(inhouse)}</li></ul>
</main></body></html>
'''
(root / 'calendar/evidence.html').write_text(page, encoding='utf-8')
(root / 'calendar/links.js').write_text(
    '// tools/evidence/build.py が docs/official-check.md から生成。手で直さない\n'
    'window.OFFICIAL_LINKS=' + json.dumps(links, ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
print(f'根拠 {len(cards)}件、社内の作業 {len(inhouse)}件、ずらし方 {len(shift)}件')
