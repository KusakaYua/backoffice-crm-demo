# 公開の準備（本番設定と起動手順）

2026-12-18 Issue #6。**まだ公開していない。** Render・Cloudflare への登録もしていない。ここに書いた手順は、ローカルで動くことだけを確かめた（確かめた範囲は各節に書く）。Render と Cloudflare Pages の画面・設定の名前・動きは、公式文書と照らし合わせていない（未確認）。登録の前に確かめる。

置き場所はA案（2026-12-17 確定）：カレンダー（無料版）は Cloudflare Pages、CRM（相談CRMデモと法人タスク）は Render。

2026-12-18 の運用決定（Issue #10）：個人事業のうちは Render を使い、法人化の際に Google Cloud か Azure へ移す。Django と Postgres の標準の形に寄せ、Render だけの機能を増やさない。移す時の手順は `docs/migration.md`、計測は `docs/analytics.md`。

## 1. 公開の前に決めること（ゆあさんの判断）

- **法人タスクのデータをどこに保存するか。** 後で決める（2026-12-18 ゆあさん）。それまでは「見本だけのデモ」として公開する形にした（Issue #7、下の「見本だけのデモ」）。 Render の無料枠ではファイルが残らない前提（仕様書8章。Museの情報で、Claudeは公式では未確認）。今のCRMは SQLite（ファイル1つ）にデータを置くので、再起動や再デプロイのたびに、法人タスクの会社・アカウント・タスクが消える。相談CRMデモは「起動のたびに見本を入れ直す」前提なので困らないが、月1,000円版として会社のデータを預かるなら、消えない保存先（有料のディスクか、データベースのサービス）が要る。お金がかかる可能性があり、会社データの預かり範囲に関わるので、ここで止めている
  - 無料枠のまま公開する場合は、法人タスクは「見本の会社で触るだけのデモ」にとどめ、本物の会社のデータを入れない
- 定期実行（毎週月曜の通知、ゴミ箱の30日後の削除）を、どこで動かすか
- 公開URL（Render の名前、独自ドメインを使うか）

## 2. CRM（Render）

### 起動手順

`crm/bin/start.sh` が次を順に行う。

1. `migrate`：データベースの形をそろえる
2. `reset_demo`：法人タスクの見本の会社（訪問者ごとに作ったもの）と、訪問者が送った相談を消し、相談CRMの見本8件を入れ直す。本物の会社（`is_demo` でない会社）には触らない。パスワードや秘密の値は使わない
3. `TASKS_SEED_DEMO=True` のときだけ `seed_company_demo --require-env-passwords`：名前とパスワードの決まった見本の会社。ローカルで試す用で、**公開デモでは使わない**（`render.yaml` にも入れていない）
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
| `TASKS_DEMO_MODE` | `True` | 法人タスクのログイン画面に「デモを始める」を出す（既定でオン） |
| `PUBLIC_CALENDAR_URL` | カレンダーの公開URL | 入口ページのリンク。未設定なら「公開先の準備中」 |
| `PUBLIC_CONTACT_URL` | 入れない | 本当の相談の受付先。未決なので入れない。未設定なら「相談の受付先は準備中です。」 |
| `TASKS_SEED_DEMO` | 入れない | ローカルで試す用の見本の会社。公開デモでは使わない |
| `DATABASE_URL` | 入れない（今は） | 入れると Postgres を使う（`postgres://ユーザー:パスワード@ホスト:ポート/DB名?sslmode=require`）。無ければ SQLite。保存先を決めるまでは入れない（1の判断。Issue #10） |
| `DJANGO_DB_CONN_MAX_AGE` | 入れない | Postgres の接続を使い回す秒数。既定60 |
| `DJANGO_DB_PATH` | 入れない | SQLite の置き場所。1の判断で保存先が決まったら変える |
| `GA_MEASUREMENT_ID` | 公開時に入れる | Google アナリティクス 4 の測定ID（`G-`）。無ければ計測しない（`docs/analytics.md`）。リポジトリには入れない |
| `RUN_MIGRATIONS_ON_START` | 入れない | 既定 `True`。`False` にすると起動時に `migrate` をしない（複数の台で動かす事業者向け。`docs/migration.md`） |
| `DEMO_RESET_ON_START` | 入れない | 既定 `True`。`False` にすると起動時に `reset_demo` をしない（同上） |
| `DJANGO_STATIC_ROOT` | 入れない | `collectstatic` の置き場所。既定 `crm/staticfiles/`（今は集めるファイルが無い） |
| `DEMO_ITEMS_PATH` | 入れない | `data/items.json` を読めないときだけ |
| `GUNICORN_THREADS` | 入れない | 既定4 |
| `DJANGO_LOG_LEVEL` | 入れない | 既定 `WARNING` |
| `TASKS_DIGEST_SEND` | 入れない | 通知を送らない（既定）。本番送信はしない |

秘密の値はリポジトリに入れない。`.env` はローカル専用で `.gitignore` 済み。

### 見本だけのデモ（Issue #7）

保存先が決まるまでは、本物の会社のデータを預からず、見本だけを公開する。

- 入口は `/`（一行説明・何をしたか・デモへのリンク・2つの形の説明。料金は出さない）
- 法人タスクは、ログイン画面の「デモを始める」で、**そのブラウザ専用の見本の会社**（架空）を作り、編集者でログインする。画面上で法人閲覧に切り替えられる。アカウントにパスワードは無い（ログインはそのブラウザのセッションだけ）
  - 他のブラウザからは見えない。同じブラウザでもう一度始めると、前の見本の会社は消える
  - 24時間で消える（画面を開いたときに期限切れを消す）。再起動でも `reset_demo` で消える
  - 作りすぎ対策：ブラウザごとに10分3回、全体で1時間60回（プロセスの中で数える）
- 相談CRMの見本8件は全員に共通。訪問者が送った相談は、そのブラウザにだけ見え、24時間か再起動で消える。だれにも届かない
- 画面の上に「制作事例のデモ・中身は架空・入力は消える・本物の会社のデータや金額・社内メモ・個人情報を入れない」を出す

ローカルで確かめたこと：`docs/release-checklist.md` の「Issue #7 の確認」。

### 静的ファイル

使っていない。画面のCSSはHTMLの中に書いてあり、画像もない。`django.contrib.staticfiles` は入れていないので、`collectstatic` は要らない。事業者によってはビルドのときに `collectstatic` を動かすので、失敗しないよう置き場所（`STATIC_ROOT`）だけ決めてある（Issue #10）。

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

- `calendar/build_pages.sh` を動かすと、公開するファイルだけを `dist/pages/` に集める（`index.html`、`external.html`（外部送信の説明、Issue #11）、`evidence.html`（期限の根拠。`tools/evidence/build.py` で作る）、`css/`、`items.js`、`config.js`、`_headers`）。元の公開直前版のコピーと検査用のファイルは入れない
- 公開先の値は、`build_pages.sh` を動かすときの環境変数で渡す（Issue #10。リポジトリの `calendar/config.js` はローカル用で、値を書かない）。`dist/pages/config.js` と、`index.html` の canonical・og:url が作られる
  - `CRM_PUBLIC_ORIGIN`：CRM の公開URL（`https://ホスト名`）。相談ボタンと順路のリンク先。入れないと相談ボタンが `http://127.0.0.1:8000` を開く
  - `CALENDAR_PUBLIC_URL`：カレンダーの公開URL（`https://ホスト名/`）
  - `GA_MEASUREMENT_ID`：計測の測定ID。無ければ計測しない
  - 形が違う値（`https://` で始まらない、パスや記号が付いている、`G-` で始まらない）は止まる
- `_headers` は Cloudflare Pages の応答ヘッダーの下書き（`nosniff`、`DENY`、`same-origin`）。Pages がこのファイルを読むかは未確認
- ログインは無い。入力はそのブラウザにだけ保存する

ローカルで確かめたこと：`build_pages.sh` で4ファイルが集まること、`config.js` を足したあともカレンダー検査が通ること。2026-12-18（Issue #10）：環境変数なしで空の `config.js` ができること、3つ入れると `CRM_FORM_URL`・`GA_MEASUREMENT_ID`・canonical・og:url が入ること、`'` を含む値で止まること。

## 4. CI

`.github/workflows/ci.yml`。PR と main への push で動く。秘密の値は使わない（秘密鍵は実行のたびに使い捨てを作る）。

1. Django のテスト（相談CRM・法人タスク）
2. 本番向け設定の検査（`check --deploy --fail-level WARNING`。https・クッキー・HSTS などの警告が出たら失敗）
3. データ検査（`data/check_items.mjs`）
4. 共通の見た目と計測のコードの写しの検査（`tools/design/check_design.mjs`、Issue #9・#10）
5. カレンダー検査（`calendar/check_calendar.cjs`、Playwright）
6. 期限計算の突き合わせ（`tools/due_parity/`）
7. 別の段階（`postgres`）：Postgres 16 を立てて、Django のテストを Postgres で通す（Issue #10）

2026-12-18 に PR #2 で全段階が成功した（突き合わせ 4284件で違い0件）。
