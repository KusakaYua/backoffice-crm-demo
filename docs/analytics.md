# 計測（Google アナリティクス 4）

2026-12-18 Issue #10。**まだ公開していない。** Google アナリティクスのアカウント・プロパティは作っていない。測定IDはリポジトリに入れない。

## 1. 決まっていること（2026-12-18 ゆあさんの運用決定、Issue #10）

- デモ公開は1か月で反応を見る。1か月で100人フォローに届かなければ無理と見る。登録率2％なら2社が境目
- Google のトラッカーを付け、閲覧数と、相談ボタン・CSV出力のクリック数を見る。個人情報や会社データは送らない

「100人フォロー」と「登録」は、この計測では数えない（SNS のフォローと、有料版への登録は、このデモの画面の外）。判定の数字の残し方は `docs/launch-metrics.md`（Issue #11）。デモの間は、相談ボタンのクリック数と相談件数を代わりの数字として残す。

## 2. 入れ方

| 置き場所 | 測定IDの渡し方 | 測定IDが無いとき |
|---|---|---|
| CRM（入口・相談CRM・法人タスク） | 環境変数 `GA_MEASUREMENT_ID` | 計測のタグを出さない（ページに何も入らない） |
| カレンダー | `calendar/build_pages.sh` を動かすときの環境変数 `GA_MEASUREMENT_ID`。`dist/pages/config.js` に入る | 計測のコードはページに入っているが、Google のスクリプトを読まず、何も送らない |

- 測定IDは `G-` で始まる形だけを受け付ける。違う形の値は、CRM では捨て（計測しない）、`build_pages.sh` では止まる
- 計測のコードは `crm/consult/templates/shared/analytics.js` が元で、カレンダーは同じ中身を写して持つ。ずれたら CI（`tools/design/check_design.mjs`）で止まる
- 測定IDがあるときだけ、各画面の注意書きに「閲覧数とボタンの押された回数を数えるため Google アナリティクスを使っている。相談の中身などは送らない」と出す

## 3. 送るもの

| 種類 | 名前 | いつ | 一緒に送る値 |
|---|---|---|---|
| 閲覧 | `page_view`（Google のタグが送る） | 画面を開いたとき | ページのURL（下の形に直したもの）、前のページのURL（同じ形）、画面の名前（下の表） |
| 相談ボタン | `consult_click` | カレンダーの「期限の相談」「手続きの相談」 | `screen`（画面の種類）だけ |
| 相談の送信 | `consult_submit` | 相談フォームの送信ボタン | `screen` だけ |
| CSV出力 | `csv_export` | 相談一覧・法人タスクの「CSVで書き出す」 | `screen` だけ |
| Excel出力 | `excel_export` | カレンダーの「Excel出力（社内作業表）」 | `screen` だけ |
| .ics書き出し | `ics_export` | カレンダーの「カレンダー出力（.ics）」、法人タスクの「書き出す」 | `screen` だけ |

画面の名前（`page_title` と `screen`）は、実際のページの題名ではなく、次の決まった名前だけを送る。

| screen | 画面の名前 | 画面 |
|---|---|---|
| `intro` | 入口 | `/` |
| `external` | 外部送信について | `/about/external/`（Issue #11） |
| `calendar` | カレンダー | カレンダー |
| `consult_form` | 相談フォーム | `/consult/new/` |
| `consult_sent` | 相談の送信完了 | `/consult/<id>/sent/` |
| `inbox` | 相談一覧 | `/inbox/` |
| `tasks_login` | 法人タスク（ログイン） | `/accounts/login/` |
| `tasks` | 法人タスク | `/tasks/` |
| `tasks_other` | 法人タスク（その他の画面） | タスクの追加・編集、ゴミ箱、設定など |

ページのURLは、`?` から後ろ（決算月・従業員数・分野などの絞り込みの条件）を落とし、数字のID（`/123/`）を `/:id/` に置き換えてから送る。例：`https://crm.example.jp/tasks/:id/edit/`。

## 4. 送らないもの

相談内容、呼び名、会社名、担当名、金額、社内メモ、メールアドレス、タスクの名前、絞り込みの条件、カレンダーに入れた決算月・従業員数・特例・追加した項目。ユーザーIDも送らない。Google シグナルと広告のパーソナライズは、タグの設定で切る（`allow_google_signals`・`allow_ad_personalization_signals` を `false`）。

### 設定の名前の照合（Issue #11、2026-12-18）

公式の設定一覧（[GA4 Configuration reference](https://developers.google.com/analytics/devguides/collection/ga4/reference/config)）と、[Manage privacy settings](https://developers.google.com/tag-platform/security/guides/privacy) を読んで照らし合わせた。

| 名前 | 照合 | 公式文書に書いてあること |
|---|---|---|
| `page_location` | 一致 | ページのURL。既定は `document.location`。1000文字まで |
| `page_referrer` | 一致 | 参照元のURL。既定は `document.referrer`。420文字まで |
| `page_title` | 一致 | ページの題名。既定は `document.title`。300文字まで |
| `allow_google_signals` | 一致 | `false` で、第三者の広告識別子に基づくユーザー属性・インタレストのレポートを止める。Manage privacy settings では「広告向けの機能を全部切る」設定として出てくる |
| `allow_ad_personalization_signals` | 一致 | `false` で、広告のパーソナライズに使われない（ユーザー属性・インタレストのレポートには使われうる） |
| `send_page_view` | 一致（Issue #10 で照合） | 使っていない（既定の `true` のまま） |

**照合で分かって直したこと：** 同じ設定一覧では、`gtag('config', ID, {…})` に値を渡す書き方は非推奨（今も動く）で、コードで書く場合は `gtag('set', 名前, 値)` の形が載っている。Issue #10 の実装は `gtag('set', {…})` と `gtag('config', ID, {…})` の両方を使っていたので、`gtag('set', 名前, 値)` を1つずつ呼び、`gtag('config', ID)` には値を渡さない形に直した。文字数の上限も切り詰めるようにした。

**未確認のまま残るもの：** `gtag('set')` で入れた値が、最初の自動の `page_view` に実際に使われるか（Google に届く値は、この作業環境では見られない）。公開前に DebugView で確かめる。

## 5. 確かめたこと（2026-12-18、ローカル）

- テスト（`crm/consult/tests.py` の `AnalyticsTests`）：測定IDが無いと4画面と法人タスクにタグが出ない／あると出る／画面の名前が決まった名前になる／ボタンに印がある／相談本文・呼び名・会社名がタグに入らない／形の違う測定ID（`UA-`、`GTM-`、`"` を含むものなど）を捨てる
- ブラウザ（Playwright）：試しの測定ID `G-TEST1234` を入れ、Google への通信は止めたうえで、ページに積まれた値（`dataLayer`）を見た。カレンダー→相談フォーム→送信→相談一覧→CSV→法人タスク→CSV・.ics→タスクの編集まで通して、
  - イベントは上の5種類だけで、中身は `screen` だけ
  - URL に `?` が無く、数字のIDは `:id` になっていた
  - 相談本文・呼び名・メールアドレス・電話番号らしい文字・決算月・従業員数・分野・会社名は、どこにも入っていなかった
- 測定IDなしでは、ページに何も積まれず、Google への通信も無かった

**Google に実際に届く値は確かめていない（未確認）。** この作業環境から Google のタグのスクリプト（www.googletagmanager.com）を読めないため。公開前に、GA の DebugView（リアルタイムでイベントを見る画面）で確かめる。

## 6. Google アナリティクスの管理画面で、公開前にすること（ゆあさんの作業。未実施）

公式のヘルプ（2026-12-18 に読んだ：拡張計測機能イベント https://support.google.com/analytics/answer/9216061?hl=ja 、データの除去 https://support.google.com/analytics/answer/13544947?hl=ja ）によると、ウェブのデータストリームの「拡張計測機能」は、コードとは別に、次のようなイベントを自動で送る。

- 離脱クリック：他のドメインへのリンクのURL（`link_url`）。カレンダーの「相談」ボタンは CRM（別のドメイン）へのリンクで、URL に決算月・従業員数が入る
- サイト内検索：URL の `q`・`s`・`search`・`query`・`keyword` などの値
- ファイルのダウンロード：`.csv` などへのリンクのURL（`link_url`）。CSV のリンクには絞り込みの条件が入る
- フォームの操作：フォームの id・name・送信先のURL・送信ボタンの文字

このデモでは必要なものをコードで送っているので、**拡張計測機能のうち「離脱クリック」「サイト内検索」「フォームの操作」「ファイルのダウンロード」は切る。** ページビューは切れない（ヘルプに「収集をオフにすることはできません」とある）。そのため、ページのURLはコードの側で直してから渡している。

あわせて「データの除去」で、メールアドレスの除去を入れ、URL のクエリパラメータ `fiscal_month`・`employees`・`item`・`kind`（相談フォーム）、`field`・`urgency`・`mine`（相談一覧）、`field`・`status`・`tag`・`assignee`・`near`・`with_assignee`・`with_memo`・`with_amount`（法人タスク）を除くよう指定しておく（二重の備え。名前は 2026-12-18 にコードから拾った。管理画面での設定の名前と手順は未確認）。絞り込みを足したら、ここにも足す。

## 7. 法律・表示で確かめること（未確認）

- プライバシーポリシーの下書き（`docs/legal/privacy.md`）に、Google アナリティクスを使うこと・クッキーのことを足した。外部にデータを送ることを利用者に知らせる決まり（電気通信事業法の外部送信規律など）が、このデモに当てはまるかは確かめていない
- 同意のバナーは必須にしない（2026-12-18 ゆあさん、Issue #11）。知らせ方は下の「外部送信の説明ページ」

## 8. 外部送信の説明ページ（Issue #11）

| 置き場所 | ページ | 辿り方 |
|---|---|---|
| CRM（入口・相談CRM・法人タスク） | `/about/external/` | 全画面のフッターの「外部送信について」、デモの注意書きの「くわしくは」 |
| カレンダー | `external.html`（`build_pages.sh` で一緒に置く） | フッターの「外部送信について」、デモの注意書きの末尾 |

- 書いてあること：送信先（Google。サービスの名前は Google アナリティクス）、送る情報、目的、送らない情報、広告への利用（切っている）、送らないようにしたいとき（Cookie の削除・拒否、Google の[オプトアウト アドオン](https://support.google.com/analytics/answer/181881?hl=ja)）
- 「Google のタグが自動で付ける情報」は、公式ヘルプ（[自動的に収集されるイベント](https://support.google.com/analytics/answer/9234069?hl=ja)：ウェブでは言語・`page_location`・`page_referrer`・`page_title`・`screen_resolution` をすべてのイベントで既定で集める）と、Cookie は（[ウェブサイトでの Cookie の使用](https://developers.google.com/analytics/devguides/collection/ga4/cookie-usage?hl=ja)：`_ga` はユーザーを区別、`_ga_<container-id>` はセッション状態の保持、どちらも既定2年）に合わせて書いた。IPアドレスの扱いは確かめていないので、ページには書いていない（未確認）
- **測定IDが無い間：** フッターと注意書きのリンクは出さない。ページを直接開くと「今、計測をしていません。計測のために外部へ情報を送ることはありません」と出す
- **測定IDがある時：** リンクを出し、ページに説明を出す
- 送信先の正式な会社名・国は書いていない（未確認。プライバシーポリシーの下書きの【　】と同じ）
