#!/usr/bin/env bash
# Cloudflare Pages に置くファイルだけを dist/pages/ に集める（Issue #6）。まだ公開はしていない。
# 元の公開直前版のコピー（backoffice-calendar-publish-ready-*.html）と検査用のファイルは入れない。
# 公開先の値は環境変数で渡す（Issue #10）。リポジトリには入れない。ドメインを変えるときは値を変えて作り直すだけ
#   CRM_PUBLIC_ORIGIN     CRM の公開URL（https://ホスト名。末尾の / は付けない）。相談フォームと順路のリンク先
#   CALENDAR_PUBLIC_URL   このカレンダーの公開URL（https://ホスト名/）。canonical と og:url に入れる
#   GA_MEASUREMENT_ID     Google アナリティクス 4 の測定ID（G- で始まる）。無ければ計測しない
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="$here/../dist/pages"
rm -rf "$out" && mkdir -p "$out"
cp "$here/index.html" "$here/external.html" "$here/evidence.html" "$here/news.html" "$here/usage.html" "$here/items.js" "$here/links.js" "$here/_headers" "$out/"
cp -r "$here/css" "$here/fonts" "$here/img" "$out/"

crm="${CRM_PUBLIC_ORIGIN:-}"
cal="${CALENDAR_PUBLIC_URL:-}"
ga="${GA_MEASUREMENT_ID:-}"
if [ -n "$crm" ] && ! [[ "$crm" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]]; then
  echo "CRM_PUBLIC_ORIGIN は https://ホスト名 の形で入れてください（末尾の / やパスは付けない）" >&2; exit 1
fi
if [ -n "$cal" ] && ! [[ "$cal" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/([A-Za-z0-9._~/-]*)$ ]]; then
  echo "CALENDAR_PUBLIC_URL は https://ホスト名/ の形で入れてください" >&2; exit 1
fi
if [ -n "$ga" ] && ! [[ "$ga" =~ ^G-[A-Z0-9]{4,20}$ ]]; then
  echo "GA_MEASUREMENT_ID は G- で始まる測定IDを入れてください" >&2; exit 1
fi
{
  echo "// build_pages.sh が作った公開用の設定（$(date -u +%Y-%m-%dT%H:%MZ)）"
  [ -n "$crm" ] && echo "window.CRM_FORM_URL='$crm/consult/new/';"
  [ -n "$ga" ] && echo "window.GA_MEASUREMENT_ID='$ga';"
  true
} > "$out/config.js"
if [ -n "$cal" ]; then
  python3 - "$out/index.html" "$cal" <<'PY'
import sys
p, url = sys.argv[1], sys.argv[2]
s = open(p, encoding="utf-8").read()
mark = "<!-- 公開時に差し替え: canonical / og:url / og:image を公開URLに合わせる -->"
assert s.count(mark) == 1, "canonical の差し替え位置が見つからない"
s = s.replace(mark, f'<link rel="canonical" href="{url}">\n<meta property="og:url" content="{url}">\n<!-- og:image は未設定 -->')
open(p, "w", encoding="utf-8").write(s)
PY
fi
echo "$out に $(find "$out" -type f | wc -l) ファイルを置きました（CRM：${crm:-ローカル}、計測：$([ -n "$ga" ] && echo あり || echo なし)）"
