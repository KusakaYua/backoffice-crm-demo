// 公開先ごとの設定（Issue #6・#10）。リポジトリのこのファイルはローカル用で、公開用の値は書かない。
// 公開用は calendar/build_pages.sh が環境変数から dist/pages/config.js を作る（docs/deploy.md「独自ドメイン」）。
//   CRM_PUBLIC_ORIGIN … CRM の公開URL（例：https://crm.example.jp）。相談フォームと順路のリンク先になる
//   GA_MEASUREMENT_ID … Google アナリティクス 4 の測定ID（G- で始まる）。無ければ計測しない
// 何も書かなければ、相談はローカルの http://127.0.0.1:8000/consult/new/ を開き、計測はしない。
