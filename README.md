# backoffice-crm-demo
バックオフィスカレンダー＋問い合わせ管理（CRM）のデモ

まだ公開していない（公開デプロイ・本番課金はしていない）。

| 場所 | 中身 |
|---|---|
| `calendar/` | カレンダー（無料版）。静的なHTML。`calendar/README.md` |
| `crm/` | 相談CRMデモと法人タスク（月1,000円版の試作）。Django。`crm/README.md` |
| `data/` | 52項目を分け直したデモ用データ。`data/README.md` |
| `tools/due_parity/` | カレンダーとCRMの期限計算の突き合わせ |
| `docs/spec.md` | 仕様書 |
| `docs/deploy.md` | 公開の準備（本番設定・起動手順・環境変数・定期実行） |
| `docs/data-handling.md` | データの持ち方・書き出し・削除・バックアップ |
| `docs/notification-design.md` | 毎週月曜の通知の設計（本番送信はしない） |
| `docs/legal/` | 利用規約・プライバシーポリシー・特定商取引法に基づく表示の下書き |
| `docs/release-checklist.md` | 公開前チェックリスト |
| `docs/worklog.md` | 作業時間の記録 |

CI（`.github/workflows/ci.yml`）で、Django のテスト・本番向け設定の検査・データ検査・カレンダー検査・期限計算の突き合わせを回す。
