# 期限情報を更新する予定と手順

公式ページで確かめたことだけを書く。確かめていないものは「未確認」。確認日は 2027-01-01。

## いつ何を見るか

| 見る時期 | 中身 | 公式で確かめたこと | 直す場所 | 情報元 |
|---|---|---|---|---|
| **2027年2月**（最初の更新） | 2028年の祝日 | 令和10年の祝日は、令和9年2月に掲載される | `calendar/index.html` の `HOLIDAY_NAMES`・`HOLIDAY_YEARS` | [内閣府](https://www8.cao.go.jp/chosei/shukujitsu/gaiyou.html) |
| 4月の前 | 雇用保険料率 | 年度は4月1日〜翌年3月31日。次の年度分の掲載月は未確認 | 料率は画面に出していないので、期日や注記が変わる場合だけ | [厚生労働省](https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/0000108634.html) |
| 6月 | 算定基礎届 | 用紙は6月中旬以降に届く。提出は7月10日まで | 期日が変わる場合だけ | [日本年金機構](https://www.nenkin.go.jp/service/kounen/hokenryo/hoshu/20121017.html) |
| 10月の前 | 最低賃金 | 2026年度の発効日は、2026年10月1日〜12月2日（都道府県で違う） | 注記が必要な場合だけ | [厚生労働省](https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/minimumichiran/) |
| 時期は未確認 | 社会保険料の納付日 | 年金機構の一覧は、今は令和9年2月分（納付期限3月31日）まで | ずらし方が合っているかの確認 | [日本年金機構](https://www.nenkin.go.jp/service/kounen/hokenryo/nofu/nofu.html) |
| 時期は未確認 | 労働保険の年度更新の日程 | 次の年度の公表時期は未確認 | `data/build_items.mjs` の d13 | [厚生労働省](https://www.mhlw.go.jp/bunya/roudoukijun/roudouhoken21/index.html) |
| 時期は未確認 | 健康保険料率、年末調整、税制改正 | 未確認（協会けんぽはこの作業場所から読まない） | 該当する項目 | 未確認 |

## 反映の手順

1. 公式ページで確かめ、`docs/official-check.md` に根拠を書く
2. `data/build_items.mjs`（項目）か `calendar/index.html`（祝日）を直し、`node data/build_items.mjs` と `python3 tools/evidence/build.py` を実行する
3. 検査する（`node calendar/check_calendar.cjs`、`node data/check_items.mjs`、`node tools/design/check_design.mjs`）
4. `calendar/news.html` のいちばん上に、日付・変わった内容・根拠のリンクを足す
5. 最終更新の日付を直す（`calendar/index.html` の上の帯と下の欄、`calendar/usage.html` の上の帯と注意の中、`calendar/news.html` の上の帯）
6. 指示があれば main に入れて公開し直し、X に同じ内容を投稿する

公開する日には、お知らせに「公開しました」を足す。

## 案（未確認の前提なし。運用の提案）

月の初めに1回、上の表の情報元を見る。自動の通知やサーバーは作らない。
