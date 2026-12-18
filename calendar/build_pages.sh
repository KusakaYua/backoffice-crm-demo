#!/usr/bin/env bash
# Cloudflare Pages に置くファイルだけを dist/pages/ に集める（Issue #6）。まだ公開はしていない。
# 元の公開直前版のコピー（backoffice-calendar-publish-ready-*.html）と検査用のファイルは入れない。
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="$here/../dist/pages"
rm -rf "$out" && mkdir -p "$out"
cp "$here/index.html" "$here/items.js" "$here/config.js" "$here/_headers" "$out/"
echo "$out に $(ls "$out" | wc -l) ファイルを置きました"
