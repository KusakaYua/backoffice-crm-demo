// カレンダー（calendar/index.html）の nextDue で、全項目×決算月12通り×基準日の「次の期限」を出す。
// 使い方: node tools/due_parity/js_dates.cjs 出力先.json   （Playwright が必要）
// 基準日は compare.py の DAYS と同じにする。ブラウザの時計を各基準日の 10:00（日本時間）に固定する。
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const DAYS = require('./days.json');

(async () => {
  const out = process.argv[2];
  if (!out) { console.error('出力先のファイル名を指定してください'); process.exit(2); }
  const browser = await chromium.launch();
  const result = {};
  const errors = [];
  for (const day of DAYS) {
    const page = await browser.newPage({ timezoneId: 'Asia/Tokyo' });
    page.on('pageerror', e => errors.push(e.message));
    await page.clock.setFixedTime(new Date(day + 'T10:00:00+09:00'));
    await page.goto('file://' + path.resolve(__dirname, '../../calendar/index.html'));
    result[day] = await page.evaluate(() => {
      const pad = n => String(n).padStart(2, '0');
      const r = {};
      for (let m = 1; m <= 12; m++) {
        profile.fiscalMonth = m;
        for (const i of defaults) {
          const x = nextDue(i);
          r[m + ':' + i.id] = x ? `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}` : null;
        }
      }
      return r;
    });
    await page.close();
  }
  await browser.close();
  if (errors.length) { console.error('ページのエラー:', errors); process.exit(1); }
  fs.writeFileSync(out, JSON.stringify(result, null, 0));
  console.log(`${out} に書き出しました（基準日 ${DAYS.length}つ）`);
})();
