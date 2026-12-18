# 公開の準備（本番設定と起動手順）

2026-12-18 Issue #6。**まだ公開していない。** Render・Cloudflare への登録もしていない。ここに書いた手順は、ローカルで動くことだけを確かめた（確かめた範囲は各節に書く）。Render と Cloudflare Pages の画面・設定の名前・動きは、公式文書と照らし合わせていない（未確認）。登録の前に確かめる。

置き場所はA案（2026-12-17 確定）：カレンダー（無料版）は Cloudflare Pages、CRM（相談CRMデモと法人タスク）は Render。

## 1. 公開の前に決めること（ゆあさんの判断）

- **法人タスクのデータをどこに保存するか。** Render の無料枠ではファイルが残らない前提（仕様書8章。Museの情報で、Claudeは公式では未確認）。今のCRMは SQLite（ファイル1つ）にデータを置くので、再起動や再デプロイのたびに、法人タスクの会社・アカウント・タスクが消える。相談CRMデモは「起動のたびに見本を入れ直す」前提なので困らないが、月1,000円版として会社のデータを預かるなら、消えない保存先（有料のディスクか、データベースのサービス）が要る。お金がかかる可能性があり、会社データの預かり範囲に関わるので、ここで止めている
  - 無料枠のまま公開する場合は、法人タスクは「見本の会社で触るだけのデモ」にとどめ、本物の会社のデータを入れない
- 定期実行（毎週月曜の通知、ゴミ箱の30日後の削除）を、どこで動かすか
- 公開URL（Render の名前、独自ドメインを使うか）

## 2. CRM（Render）

### 起動手順

`crm/bin/start.sh` が次を順に行う。

1. `migrate`：データベースの形をそろえる
2. `seed_samples`：相談CRMの見本8件を入れ直す
3. `TASKS_SEED_DEMO=True` のときだけ `seed_company_demo --require-env-passwords`：法人タスクの見本の会社（架空）を入れ直す。パスワードは環境変数から読み、無ければ止める（ログにパスワードを出さない）
4. gunicorn（本番用のWebサーバー）を1プロセスで起動する

Render の設定の下書きは `render.yaml`（未登録）。ビルドは `pip install -r crm/requirements.txt`、起動は `crm/bin/start.sh`。リポジトリ全体を置く前提（`data/items.json` を読むため）。

ローカルで確かめたこと（2026-12-18）：本番に近い環境変数で `start.sh` を動かし、gunicorn が起動して `/inbox/` が200、`/tasks/` がログインへ302、`/admin/` が404、許可していないホスト名が400になった。ログにはパスワードの値が出ず、環境変数の名前だけが出た。

### 環境変数

| 名前 | 値 | 説明 |
|---|---|---|
| `DJANGO_SECRET_KEY` | 新しく作る | **`.env` の値を使い回さない。** `render.yaml` では Render に作らせる（`generateValue`、未確認）。手で作るなら `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DJANGO_ALLOWED_HOSTS` | 公開ホスト名 | 例：`xxxx.onrender.com`。カンマ区切り |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://公開ホスト名` | フォームの送信に要る |
| `DJANGO_BEHIND_HTTPS_PROXY` | `True` | 前段が https を受けて `X-Forwarded-Proto` を付ける前提。http を https へ転送する。Render がこのヘッダーを付けるかは未確認 |
| `DJANGO_HSTS_SECONDS` | 最初は `0` | https で問題なく動くのを確かめてから、短い値（例：`3600`）で始め、様子を見て延ばす。サブドメインへの適用と preload は使わない |
| `DJANGO_DEBUG` | 入れない | 既定でオフ |
| `DJANGO_SECURE_COOKIES` | 入れない | 既定でオン（https だけでクッキーを送る） |
| `TASKS_SEED_DEMO` | `True` か入れない | 見本の会社を入れ直すか |
| `TASKS_DEMO_EDITOR_PASSWORD`、`TASKS_DEMO_VIEWER_PASSWORD` | 新しく作る | 見本の会社のパスワード。12文字以上 |
| `DJANGO_DB_PATH` | 入れない | SQLite の置き場所。1の判断で保存先が決まったら変える |
| `DEMO_ITEMS_PATH` | 入れない | `data/items.json` を読めないときだけ |
| `GUNICORN_THREADS` | 入れない | 既定4 |
| `DJANGO_LOG_LEVEL` | 入れない | 既定 `WARNING` |
| `TASKS_DIGEST_SEND` | 入れない | 通知を送らない（既定）。本番送信はしない |

秘密の値はリポジトリに入れない。`.env` はローカル専用で `.gitignore` 済み。

### 静的ファイル

使っていない。画面のCSSはHTMLの中に書いてあり、画像もない。`django.contrib.staticfiles` は入れていないので、`collectstatic` は要らない。

### プロセスの数と定期実行で変わる所

- **プロセスは1つにする**（`--workers 1`）。次の回数をプロセスの中のキャッシュで数えているため、2つ以上にすると共有されず、上限が実質的に増える
  - 相談の連打対策：ブラウザごとに10分5件、全体で1時間300件
  - 法人タスクのログイン失敗：同じ名前と接続元で10分5回
  - 再起動すると回数は0に戻る
- **毎週月曜の通知**：`manage.py send_weekly_digest` を月曜に動かす想定。定期実行はまだ設定していない。本番送信もしない（`docs/notification-design.md`）
- **ゴミ箱の30日後の削除**：一覧かゴミ箱を開いたとき、その会社の分が消える。全社の分は `manage.py purge_trash` を1日1回動かす想定だが、定期実行はまだ設定していない。**決まるまでは、誰も画面を開かない会社では、30日を過ぎたタスクがゴミ箱に残る**（2026-12-18 Muse確認で論点として残すことになった）
- **相談CRMの自分の入力（24時間で消す）**：画面を開いたときに消える。定期実行は要らない
- 無料枠は、しばらくアクセスが無いと止まり、次の表示に時間がかかる（仕様書8章。Museの情報で、Claudeは公式では未確認）。止まっている間は、上の定期実行も画面を開いたときの削除も動かない

### 管理画面

Django の管理画面は入れていない（`/admin/` は404）。会社とアカウントは、提供側が管理コマンドで扱う（`docs/data-handling.md`）。

## 3. カレンダー（Cloudflare Pages）

- `calendar/build_pages.sh` を動かすと、公開するファイルだけを `dist/pages/` に集める（`index.html`、`items.js`、`config.js`、`_headers`）。元の公開直前版のコピーと検査用のファイルは入れない
- 公開する前に `calendar/config.js` の `window.CRM_FORM_URL` を、Render のCRMの `https://…/consult/new/` に書き換える。書き換えないと、相談ボタンが `http://127.0.0.1:8000` を開く
- `_headers` は Cloudflare Pages の応答ヘッダーの下書き（`nosniff`、`DENY`、`same-origin`）。Pages がこのファイルを読むかは未確認
- ログインは無い。入力はそのブラウザにだけ保存する

ローカルで確かめたこと：`build_pages.sh` で4ファイルが集まること、`config.js` を足したあともカレンダー検査が通ること。

## 4. CI

`.github/workflows/ci.yml`。PR と main への push で動く。秘密の値は使わない（秘密鍵は実行のたびに使い捨てを作る）。

1. Django のテスト（相談CRM・法人タスク）
2. 本番向け設定の検査（`check --deploy --fail-level WARNING`。https・クッキー・HSTS などの警告が出たら失敗）
3. データ検査（`data/check_items.mjs`）
4. カレンダー検査（`calendar/check_calendar.cjs`、Playwright）
5. 期限計算の突き合わせ（`tools/due_parity/`）

2026-12-18 に PR #2 で全段階が成功した（突き合わせ 4284件で違い0件）。
