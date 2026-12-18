#!/usr/bin/env bash
# 本番（Render を想定）での起動手順。docs/deploy.md
# 1. データベースの形をそろえる  2. 見本データを入れ直す  3. 本番用Webサーバーを1プロセスで起動する
set -euo pipefail
cd "$(dirname "$0")/.."

python manage.py migrate --noinput
python manage.py seed_samples
if [ "${TASKS_SEED_DEMO:-False}" = "True" ]; then
  # 見本の会社。パスワードは環境変数から読む（無ければ止める。ログにパスワードを出さないため）
  python manage.py seed_company_demo --require-env-passwords
fi

# プロセスは1つ（連打対策・ログイン失敗の回数をプロセスの中で数えているため）。スレッドで同時に受ける
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers 1 --threads "${GUNICORN_THREADS:-4}" \
  --timeout 60 --access-logfile - --error-logfile -
