# 移しやすさの点検と、移す時の手順

2026-12-18 Issue #10。**移す作業も、Render・Google Cloud・Azure への登録もしていない。** 決まっていること（ゆあさん、2026-12-18）：個人事業のうちは Render を使い、法人化の際に Google Cloud か Azure へ移す。Django と Postgres の標準の形に寄せ、Render だけの機能を増やさない。

公式文書で確かめた所には出典を付けた（2026-12-18 に読んだ）。付いていない事業者の動きは未確認。Google Cloud（Cloud Run）の文書は、この作業環境から読めなかった（別のホストへ転送され、通信が許可されていなかった）ので、Cloud Run については全部未確認。

## 1. 点検の結果

| 項目 | 今の形 | Render だけのものか | Issue #10 でしたこと |
|---|---|---|---|
| データベース | SQLite（ファイル1つ）だけだった | いいえ | `DATABASE_URL` を入れると Postgres を使う形にした（Django 標準の `django.db.backends.postgresql` と `psycopg`）。無ければ今までどおり SQLite。`?sslmode=require` などはそのまま接続に渡し、`?host=/cloudsql/...` のようにホストを省くと Unix ソケットで接続する |
| 環境変数 | 設定はすべて環境変数から読む。`.env` はローカル専用 | いいえ | `RENDER_` で始まる変数などは、コードのどこでも読んでいない（`grep` で確認） |
| 起動 | `crm/bin/start.sh`：`migrate` → `reset_demo` → gunicorn を `0.0.0.0:$PORT` で起動 | いいえ | 複数の台で動く事業者向けに、`RUN_MIGRATIONS_ON_START=False`・`DEMO_RESET_ON_START=False` で前の2つを止められるようにした（下の「台数」） |
| https | 前段が `X-Forwarded-Proto` を付ける前提（`DJANGO_BEHIND_HTTPS_PROXY=True`） | いいえ | 変えていない |
| 静的ファイル | 無い（CSSはテンプレートの中） | — | `collectstatic` を動かす事業者でも失敗しないよう、`STATIC_ROOT`（既定 `crm/staticfiles/`）だけ決めた |
| ログ | 標準出力（gunicorn のアクセスログとエラー） | いいえ | 変えていない |
| 回数の制限 | 連打対策・ログイン失敗の回数を、プロセスの中のキャッシュで数える | いいえ。ただし台が1つの前提 | 変えていない（下の「台数」） |
| 定期実行 | 決めていない（毎週の通知、ゴミ箱の削除） | — | 変えていない。どちらも `manage.py` のコマンドなので、どの事業者の定期実行からでも呼べる |
| `render.yaml` | Render の設定の下書き（未登録） | **はい**（Render の Blueprint） | 変えていない。アプリはこのファイルを読まないので、移す時は使わないだけ。`generateValue` は Render の機能で、移す先では秘密鍵を自分で作って入れる |
| カレンダーの公開先の値 | `calendar/config.js` を手で書き換える形だった | いいえ（Cloudflare Pages の `_headers` だけは Pages 向け） | `build_pages.sh` が環境変数から作る形にした（下の「独自ドメイン」） |

確かめたこと（2026-12-18、ローカル）：

- Postgres 16 をこの作業環境に入れ、`DATABASE_URL=postgres://…@127.0.0.1:5432/crm` で Django のテスト 124件がすべて通った（SQLite でも 124件通る）
- 同じ `DATABASE_URL` で `start.sh` を動かし、`migrate`・`reset_demo`（見本8件）・gunicorn の起動まで通り、`/inbox/` が200を返した。再起動すると、前に作った見本の会社が `reset_demo` で消えた（SQLite のときと同じ動き）
- CI に Postgres 16 でテストする段階を足した（`.github/workflows/ci.yml` の `postgres`）

## 2. 事業者ごとに分かっていること

| | Render（今） | Google Cloud（Cloud Run を想定） | Azure（App Service を想定） |
|---|---|---|---|
| 待ち受けのポート | 環境変数 `PORT`。既定は 10000（[Render: Default Environment Variables](https://render.com/docs/environment-variables)） | 未確認 | App Service は既定で gunicorn を `--bind=0.0.0.0 --timeout 600` で動かし、起動コマンドを差し替えられる（[Azure: Configure Linux Python apps](https://learn.microsoft.com/en-us/azure/app-service/configure-language-python)）。`PORT` を渡すかは未確認 |
| https | 未確認 | 未確認 | TLS は前段で終わり、アプリには http で届く。`X-Forwarded-Proto` を見る。Django では `SECURE_PROXY_SSL_HEADER` を使う（同上） |
| 公開ホスト名 | `RENDER_EXTERNAL_HOSTNAME` がある（同上）。使っていない | 未確認 | `WEBSITE_HOSTNAME` に入る（同上）。使っていない。`DJANGO_ALLOWED_HOSTS` に手で入れる |
| Postgres の渡し方 | Blueprint の `fromDatabase` で `connectionString` を `DATABASE_URL` に入れられる（[Render: Blueprint YAML Reference](https://render.com/docs/blueprint-spec)） | 未確認 | 接続の値をアプリの設定（環境変数）で渡す（Azure の同じ文書） |
| collectstatic | 未確認 | 未確認 | リポジトリ直下に `manage.py` があると、ビルドで動かす（同上）。このリポジトリは `crm/manage.py` なので、そのままでは動かない見込み（未確認） |
| SQLite | 無料枠ではファイルが残らない前提（仕様書8章、Museの情報。未確認） | 未確認 | SQLite を使うと `database is locked` が出ることがあり、クラウドのデータベースを使うよう書かれている（同上） |

アプリの側では、どの事業者専用の変数も読まないことにしている。事業者ごとに違う所は、環境変数の値と起動コマンドで合わせる。

## 3. 台数（未確認前提の案）

今は1台・1プロセス（`--workers 1`）で動かす前提。次の2つが、台が増えると困る。

1. **回数の制限が台ごとになる。** 連打対策とログイン失敗の回数は、プロセスの中で数えている。台が2つになれば上限も実質2倍になる。移す先でも最大1台に決めるか、回数を共有の置き場所（Django のデータベースキャッシュなど）に移す
2. **起動のたびに `migrate` と `reset_demo` が走る。** 台が増えるたびに `reset_demo` が走ると、ほかの台で使っている見本の会社まで消える。複数の台で動かすなら、`RUN_MIGRATIONS_ON_START=False`・`DEMO_RESET_ON_START=False` にして、公開の前に1回だけ別に実行する

Cloud Run・App Service が台を自動で増やすか、最大1台に決められるかは未確認。この前提が違えば、上の案も変わる。

## 4. 移す時の手順（下書き）

1. 移す先で Postgres を用意する（いつ・どの事業者で・いくらかかるかは、ゆあさんが決める。お金がかかる判断なので、ここでは決めない）
2. 秘密鍵を新しく作る（`python -c "import secrets; print(secrets.token_urlsafe(50))"`）。Render の値を使い回さない
3. 環境変数を入れる：`DJANGO_SECRET_KEY`、`DATABASE_URL`、`DJANGO_ALLOWED_HOSTS`、`DJANGO_CSRF_TRUSTED_ORIGINS`、`DJANGO_BEHIND_HTTPS_PROXY=True`、`PUBLIC_CALENDAR_URL`、`GA_MEASUREMENT_ID`（`docs/deploy.md` の表）
4. 依存を入れる（`pip install -r crm/requirements.txt`）。起動は `crm/bin/start.sh`。台が増える設定なら3章のとおり `migrate` と `reset_demo` を分ける
5. データを移す。見本だけのデモのうちは移すものが無い（起動時に見本を入れ直す）。会社のデータを預かるようになってからは、Postgres の標準の書き出し（`pg_dump`）と読み込み（`pg_restore`）で移す（手順は未確認）。会社ごとには `manage.py export_company` の JSON もある（読み込むコマンドはまだ無い）
6. 新しい公開URLで、`docs/release-checklist.md` の確認をやり直す
7. 独自ドメインの向き先を変える（5章）
8. 定期実行を移す先で設定する（毎週の通知は本番送信しない、ゴミ箱の削除）

## 5. 独自ドメイン

コードに公開ホスト名は書いていない（`onrender`・`pages.dev` などで `grep` して0件）。ドメインを変える時に変える所は次の5つだけ。

| どこ | 何を | 例 |
|---|---|---|
| CRM の環境変数 | `DJANGO_ALLOWED_HOSTS` | `crm.example.jp` |
| CRM の環境変数 | `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://crm.example.jp` |
| CRM の環境変数 | `PUBLIC_CALENDAR_URL`（入口と順路のカレンダーへのリンク） | `https://calendar.example.jp/` |
| カレンダーを作る時の環境変数 | `CRM_PUBLIC_ORIGIN`（相談ボタン・順路のリンク）、`CALENDAR_PUBLIC_URL`（canonical・og:url） | `https://crm.example.jp`、`https://calendar.example.jp/` |
| Google アナリティクスの管理画面 | ウェブのデータストリームのURL | 未設定 |

- 移す途中は、古いホスト名と新しいホスト名をカンマ区切りで両方入れておける
- HSTS は、サブドメインへの適用と preload を使わない（`docs/deploy.md`）。独自ドメインを持った後も、長い期間にする前にゆあさんが決める
- カレンダーの .ics の UID（`…@justanap.local`）はドメインに関係しないので、変えない
