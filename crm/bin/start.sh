#!/usr/bin/env bash
# 本番での起動手順（今は Render を想定。Google Cloud・Azure へ移すときも同じものを使う）。docs/deploy.md・docs/migration.md
# 1. データベースの形をそろえる  2. 公開デモの見本を入れ直す  3. 本番用Webサーバーを1プロセスで起動する
# 公開時は「見本だけのデモ」（Issue #7）。本物の会社のデータは預からない
set -euo pipefail
cd "$(dirname "$0")/.."

# 複数の台数で動かす事業者（Google Cloud の Cloud Run など）では、台が増えるたびにこの2つが走ると困るので、
# 環境変数で止められるようにしてある（Issue #10、docs/migration.md）。止めたときは、公開の前に1回だけ別に実行する
if [ "${RUN_MIGRATIONS_ON_START:-True}" = "True" ]; then
  python manage.py migrate --noinput
fi
if [ "${DEMO_RESET_ON_START:-True}" = "True" ]; then
  # 訪問者ごとの見本の会社を消し、相談CRMの見本8件を入れ直す（パスワード・秘密の値は使わない）
  python manage.py reset_demo
fi
if [ "${TASKS_SEED_DEMO:-False}" = "True" ]; then
  # 名前とパスワードの決まった見本の会社（ローカルで試す用。公開デモでは使わない）
  python manage.py seed_company_demo --require-env-passwords
fi

# プロセスは1つ（連打対策・ログイン失敗の回数をプロセスの中で数えているため）。スレッドで同時に受ける
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers 1 --threads "${GUNICORN_THREADS:-4}" \
  --timeout 60 --access-logfile - --error-logfile -
