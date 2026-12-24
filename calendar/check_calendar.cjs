// カレンダー（calendar/index.html）をブラウザで開いて、仕様書4章と10章のカレンダー側の条件を確かめる。
// 使い方: node calendar/check_calendar.cjs   （Playwright が必要）
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  // 日付を固定して、次の期限の計算を確かめられるようにする
  await page.clock.setFixedTime(new Date('2026-12-17T10:00:00+09:00'));
  await page.goto('file://' + path.join(__dirname, 'index.html'));

  const set = async (fiscal, employees, special) => {
    await page.selectOption('#pfFiscal', String(fiscal));
    await page.selectOption('#pfEmployees', employees);
    await page.selectOption('#pfSpecial', special ? 'yes' : 'no');
  };
  const state = async () => {
    const summary = await page.textContent('#summary');
    const next = await page.textContent('#nextDue');
    const count = Number(/全55件中 (\d+)件/.exec(summary)[1]);
    // 畳んであるグループも含めて数えるため、データの判定結果を直接読む
    const ids = await page.evaluate(() => shownItems().filter(i => i.bucket === 'annual').map(i => i.id));
    return { count, next, ids };
  };

  // 条件を変えると、項目数と次の期限が変わる
  await set(3, '0', false);
  const a = await state();
  await set(3, '101+', false);
  const b = await state();
  assert.ok(b.count > a.count, '従業員数で項目数が変わらない');
  await set(12, '101+', false);
  const c = await state();
  assert.match(c.next, /実地棚卸/, '12月決算で実地棚卸（12/31）が次の期限に出ない');
  await set(6, '101+', false);
  const d = await state();
  assert.notEqual(c.next, d.next, '決算月で次の期限が変わらない');

  // 源泉所得税が二重に表示されない（すべての区分と特例の組み合わせ）
  for (const band of ['0', '1-9', '10-49', '50-100', '101+']) {
    for (const special of [false, true]) {
      await set(3, band, special);
      const { ids } = await state();
      const gensen = ids.filter(id => ['d1', 'd9', 'd14b'].includes(id));
      assert.deepEqual(gensen, special ? ['d9', 'd14b'] : ['d1'], `${band} 特例${special}`);
    }
  }

  // 境目の項目が区分で加わる
  const has = async (band, id) => { await set(3, band, false); return (await state()).ids.includes(id); };
  assert.ok(!(await has('0', 'd2')) && (await has('1-9', 'd2')));
  assert.ok(!(await has('1-9', 'd48')) && (await has('10-49', 'd48')));
  assert.ok(!(await has('10-49', 'd18')) && (await has('50-100', 'd18')));
  assert.ok(!(await has('50-100', 'd51')) && (await has('101+', 'd51')));

  // 畳んであるグループの中の相談ボタンも数えるため、全部開く
  await page.click('#toggleAll');
  // 相談ボタン：年間一覧は「期限の相談」、起きたら枠は「手続きの相談」。URLに決算月・従業員数・項目・種類が載る
  await set(9, '10-49', false);
  const links = await page.$$eval('.consult-btn', es => es.map(e => [e.textContent, e.getAttribute('href')]));
  const deadline = links.filter(([t]) => t === '期限の相談');
  const procedure = links.filter(([t]) => t === '手続きの相談');
  assert.equal(procedure.length, 12);
  assert.ok(deadline.length > 0);
  const u = new URL(deadline[0][1]);
  assert.equal(u.searchParams.get('fiscal_month'), '9');
  assert.equal(u.searchParams.get('employees'), '10-49');
  assert.equal(u.searchParams.get('kind'), 'deadline');
  assert.ok(/^d\d+[ab]?$/.test(u.searchParams.get('item')));
  assert.equal(new URL(procedure[0][1]).searchParams.get('kind'), 'procedure');

  // 分類メモBの7項目は日付が出る。d33・d52 は「確認日」で、注記が出る（2026-12-18 Issue #1）
  await set(3, '1-9', false);
  const due = await page.evaluate(() => Object.fromEntries(['d19', 'd33', 'd34', 'd35', 'd36', 'd37', 'd52']
    .map(id => { const x = nextDue(defaults.find(i => i.id === id)); return [id, x && fmtDate(x)]; })));
  assert.deepEqual(due, { d19: '2027/5/31', d33: '2027/8/31', d34: '2027/11/30', d35: '2027/5/31', d36: '2027/6/30', d37: '2027/3/31', d52: '2027/2/28' });
  const d52 = await page.evaluate(() => { const i = defaults.find(x => x.id === 'd52'); return dueHtml(i); });
  assert.match(d52, /確認日：2027\/2\/28/);
  assert.match(d52, /法定の期限は決算日/);
  // 1月決算：決算日の1か月前は12月末（マイナスの月数）
  await set(1, '1-9', false);
  assert.equal(await page.evaluate(() => fmtDate(nextDue(defaults.find(i => i.id === 'd52')))), '2026/12/31');
  await set(9, '10-49', false); // 後ろの「再読み込みしても入力が残る」確認の条件に戻す

  // 個人向けの4項目は、法人では出ない
  const personal = ['d10', 'd10b', 'd15', 'd15b'];
  const shownIds = () => page.evaluate(() => shownItems().map(i => i.id));
  assert.ok(!(await shownIds()).some(id => personal.includes(id)));
  // 個人事業：4項目が出て、決算月は12月に固定。法人だけの項目は外れる
  await page.selectOption('#pfEntity', 'sole');
  const sole = await shownIds();
  assert.ok(personal.every(id => sole.includes(id)));
  assert.ok(!['d19', 'd34', 'd36', 'd38', 'd39', 'd40', 'd41', 'd42', 'd43'].some(id => sole.includes(id)));
  assert.equal(await page.inputValue('#pfFiscal'), '12');
  assert.ok(await page.isDisabled('#pfFiscal'));
  assert.deepEqual(await page.evaluate(() => ['d10', 'd10b', 'd15', 'd15b'].map(id => fmtDate(nextDue(defaults.find(i => i.id === id))))),
    ['2027/3/15', '2027/3/31', '2027/7/31', '2027/11/30']);
  // 個人向けの項目に相談ボタンは出さない（CRMは受け付けない）
  assert.equal(await page.locator('#row-d10 .consult-btn').count(), 0);
  // 法人に戻すと、決算月は元の値に戻る
  await page.selectOption('#pfEntity', 'corp');
  assert.equal(await page.inputValue('#pfFiscal'), '9');

  // 要確認の項目には印が付き、日付の目安は出さない
  assert.equal(await page.locator('#row-d12 .tag.check').count(), 1);
  assert.equal(await page.locator('#row-d12 .est').count(), 0);

  // 入力は再読み込みしても残る
  await page.reload();
  assert.equal(await page.inputValue('#pfFiscal'), '9');
  assert.equal(await page.inputValue('#pfEmployees'), '10-49');

  // 書き出しがエラーにならない
  await page.evaluate(() => { window.alert = () => {}; exportIcs(); exportExcel(); exportJson(); });

  assert.deepEqual(errors, []);
  console.log('OK', { '0人': a.count, '101人以上': b.count });
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
