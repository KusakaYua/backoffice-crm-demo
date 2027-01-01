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
  const url = 'file://' + path.join(__dirname, 'index.html');
  // 行き先が未設定の時は、相談ボタン・順路・相談入口・メール送信を出さない
  await page.goto(url);
  await page.click('#toggleAll');
  assert.equal(await page.locator('.consult-btn').count(), 0);
  for (const sel of ['#demoNav', '#demoConsultNote', '.card.consult']) assert.ok(await page.locator(sel).isHidden(), sel);
  // カレンダーは最初から出ていて、先頭は曜日
  assert.equal((await page.locator('.calgrid .wd').allTextContents()).join(''), '日月火水木金土');
  // 印刷・PDF（1枚版と詳しい版）。画面と同じ条件の項目を全部出し、入力した文字はそのまま文字として出す
  await page.evaluate(() => { window.print = () => {}; custom.push({ id: 'pt1', title: '<b>試し</b>', category: 'soumu', date: '2027-03-05' }); });
  const expected = await page.evaluate(() => shownItems().length);
  await page.click('[data-print="one"]');
  assert.equal(await page.locator('#printArea .ln').count(), expected);
  assert.equal(await page.locator('#printArea .ln b b').count(), 0);
  assert.ok((await page.locator('#printArea').textContent()).includes('<b>試し</b>'));
  await page.click('[data-print="detail"]');
  assert.equal(await page.locator('#printArea tbody tr').count(), expected);
  await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
  assert.equal(await page.evaluate(() => document.body.className.includes('printing')), false);
  // 行き先を設定した場合の相談ボタンと順路を確かめる
  await page.addInitScript(() => { window.CRM_FORM_URL = 'http://127.0.0.1:8000/consult/new/'; });
  await page.evaluate(() => localStorage.clear());
  await page.goto(url);
  assert.ok(await page.locator('#demoNav').isVisible());
  // 会社の条件は、最初は折りたたんで1行で見せる
  assert.ok(await page.locator('#pfFiscal').isHidden());
  assert.equal(await page.locator('#pfLine').textContent(), '3月決算1〜9人特例なし'); // 条件は1つずつの札で並べる
  await page.click('#pfBox>summary');
  assert.ok(await page.locator('#pfFiscal').isVisible());

  const set = async (fiscal, employees, special) => {
    await page.selectOption('#pfFiscal', String(fiscal));
    await page.selectOption('#pfEmployees', employees);
    await page.selectOption('#pfSpecial', special ? 'yes' : 'no');
  };
  const state = async () => {
    const summary = await page.textContent('#summary');
    const next = await page.textContent('#nextDue');
    const count = Number(/(\d+)件（全51件中）/.exec(summary)[1]);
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
  // 役員の給与に要る項目は0人でも出る。従業員がいる場合だけの項目は出ない
  assert.ok((await has('0', 'd2')) && (await has('0', 'd3')) && (await has('0', 'd22')));
  assert.ok(!(await has('0', 'd13')) && (await has('1-9', 'd13')));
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

  // 分類メモBのうち6項目は日付が出る。d52 は「確認日」。d33（消費税の中間申告）は回数で期限が変わるので、月も日付も出さない
  await set(3, '1-9', false);
  const due = await page.evaluate(() => Object.fromEntries(['d19', 'd33', 'd34', 'd35', 'd36', 'd37', 'd52']
    .map(id => { const x = nextDue(defaults.find(i => i.id === id)); return [id, x && fmtDate(x)]; })));
  assert.deepEqual(due, { d19: '2027/5/31', d33: null, d34: '2027/11/30', d35: '2027/5/31', d36: '2027/6/30', d37: '2027/3/31', d52: '2027/2/28' });
  assert.deepEqual(await page.evaluate(() => { const i = shownItems().find(x => x.id === 'd33'); return [i.group, i.day, dueHtml(i), icsDateFor(i)]; }),
    ['時期は会社による', '', '', null]);
  const notes = await page.evaluate(() => Object.fromEntries(['d29', 'd34'].map(id => [id, dueHtml(shownItems().find(i => i.id === id))])));
  assert.match(notes.d29, /健康保険組合に加入している場合は、組合に確認/);
  assert.match(notes.d34, /10万円以下なら不要/);
  const d52 = await page.evaluate(() => { const i = defaults.find(x => x.id === 'd52'); return dueHtml(i); });
  assert.match(d52, /確認日：2月28日/);
  assert.match(d52, /法定の期限は決算日/);
  // 1月決算：決算日の1か月前は12月末（マイナスの月数）
  await set(1, '1-9', false);
  assert.equal(await page.evaluate(() => fmtDate(nextDue(defaults.find(i => i.id === 'd52')))), '2026/12/31');
  await set(9, '10-49', false); // 後ろの「再読み込みしても入力が残る」確認の条件に戻す

  // 個人向けの4項目は出さない（データには残る）。個人事業の選択は無い
  const personal = ['d10', 'd10b', 'd15', 'd15b'];
  const shown = await page.evaluate(() => shownItems().map(i => i.id));
  assert.ok(!shown.some(id => personal.includes(id)));
  assert.equal(await page.evaluate(ids => DEMO_DATA.items.filter(i => ids.includes(i.id)).length, personal), 4);
  assert.equal(await page.locator('#pfEntity').count(), 0);

  // 相談ボタンは行を開くまで見えない
  assert.ok(await page.evaluate(() => !document.querySelector('.head .consult-btn') && !!document.querySelector('.children .consult-btn')));
  // 赤くするのは残り7日以内だけ
  const soon = await page.evaluate(() => shownItems().filter(i => dueHtml(i).includes('est soon')).map(i => daysUntil(dueDates(i).date)));
  assert.ok(soon.every(n => n <= 7));

  // 要確認の項目には印が付き、日付の目安は出さない
  assert.equal(await page.locator('#row-d12 .tag.check').count(), 1);
  assert.equal(await page.locator('#row-d12 .est').count(), 0);

  // 入力は再読み込みしても残る
  await page.reload();
  assert.equal(await page.inputValue('#pfFiscal'), '9');
  assert.equal(await page.inputValue('#pfEmployees'), '10-49');

  // 開発用のメモ（項目データの note）は持ち込まない。前に保存された分も消し、利用者の補足は残す
  assert.equal(await page.evaluate(() => defaults.filter(i => 'note' in i).length), 0);
  await page.evaluate(() => localStorage.setItem(KEY, JSON.stringify([
    { id: 'd1', note: DEMO_DATA.items.find(i => i.id === 'd1').note }, { id: 'd14a', note: '自分で入れた補足' }])));
  await page.reload();
  assert.deepEqual(await page.evaluate(() => ['d1', 'd14a'].map(id => allItems().find(i => i.id === id).note || '')), ['', '自分で入れた補足']);

  // 社内の日を入れた項目は、.ics でも公的な期限の日ではなく社内の日になる。1枚版の印刷にも出る
  const own = await page.evaluate(() => {
    const list = shownItems().filter(i => groupOf(i) === '毎月' || /^\d+月$/.test(groupOf(i)));
    list.forEach(i => { ensureCustom(i.id).ownDay = '5'; });
    window.print = () => {}; printList('one');
    const print = document.getElementById('printArea').textContent;
    window.dispatchEvent(new Event('afterprint'));
    const now = shownItems().filter(i => list.some(x => x.id === i.id));
    return { n: now.length, days: [...new Set(now.map(i => (icsOwnFor(i) || { date: '' }).date.slice(8)))], inner: print.split('（社内 ').length - 1 };
  });
  assert.deepEqual(own.days, ['05']);
  assert.equal(own.inner, own.n);

  // 社内の日が月末の時は「毎月末」「5月末」と出る
  assert.deepEqual(await page.evaluate(() => ['毎月', '5月', 'その他'].map(group => dueText({ group }, '', '末'))), ['毎月末', '5月末', '月末']);

  // Excel に使えない制御文字を入れない。スクリプトになるリンクは作らない
  assert.equal(await page.evaluate(() => xesc('a\u000Bb\u0001c')), 'a\nbc');
  assert.deepEqual(await page.evaluate(() => [' JavaScript:x', 'java\nscript:x', 'data:text/html,x', 'https://example.com/', '\\\\server\\share'].map(isScriptUrl)), [true, true, true, false, false]);
  // 全項目を入力した状態のバックアップは読み込める。形が違うものは読み込まない
  assert.equal(await page.evaluate(() => {
    const keep = JSON.stringify(custom);
    defaults.forEach(d => ensureCustom(d.id));
    const n = checkBackup(JSON.parse(JSON.stringify(custom))).length - defaults.length;
    custom = JSON.parse(keep);
    return n >= 0;
  }), true);
  for (const bad of [{ a: 1 }, [null], [1, 2], [{ x: 1 }], [{ id: "a');alert(1)//", title: 't' }], [{ id: 'c1' }], [{ id: 'c1', title: 't', category: 'x" onclick="' }], [{ id: 'c1', title: 't', subtasks: [1] }]]) {
    assert.equal(await page.evaluate(d => { try { checkBackup(d); return true; } catch { return false; } }, bad), false, JSON.stringify(bad));
  }
  // 保存に失敗したら知らせる
  assert.match(await page.evaluate(() => {
    const set = Storage.prototype.setItem, show = window.alert; let msg = '';
    Storage.prototype.setItem = () => { throw new Error('full'); };
    window.alert = m => { msg = m; };
    save();
    Storage.prototype.setItem = set; window.alert = show;
    return msg;
  }), /保存できませんでした/);

  // .ics：予定ごとに DTSTAMP があり、行は75バイト以内。折り返しを戻すと元の文字になる
  const [dl] = await Promise.all([page.waitForEvent('download'), page.evaluate(() => { window.alert = () => {}; exportIcs(); })]);
  const ics = require('node:fs').readFileSync(await dl.path(), 'utf8');
  assert.equal(ics.split('DTSTAMP:').length, ics.split('BEGIN:VEVENT').length);
  assert.ok(ics.split('\r\n').every(l => Buffer.byteLength(l) <= 75));
  assert.ok(!ics.includes('\uFFFD') && ics.endsWith('END:VCALENDAR\r\n'));
  assert.ok(ics.replaceAll('\r\n ', '').includes('SUMMARY:社会保険料の納付'));
  // 保存内容が壊れていても一覧が出て、元の内容は残る
  for (const raw of ['{壊れ', '{"a":1}', '[null]']) {
    const c = await browser.newContext();
    const q = await c.newPage();
    const messages = [];
    q.on('dialog', d => { messages.push(d.message()); d.accept(); });
    await q.addInitScript(r => { localStorage.setItem('backoffice-calendar-selfuse-v06', r); localStorage.setItem('backoffice-calendar-demo-profile-v1', '{'); }, raw);
    await q.goto(url);
    await q.waitForTimeout(200);
    assert.ok(await q.locator('[id^="row-"]').count() > 0, raw);
    assert.equal(await q.evaluate(() => localStorage.getItem('backoffice-calendar-selfuse-v06-broken')), raw);
    assert.match(messages.join(), /読み込めなかった/);
    await c.close();
  }

  // 毎月29〜31日は、その日がない月は末日（飛ばさない）。問い合わせ先の番号
  assert.deepEqual(await page.evaluate(() => [5, 29, 31, 'end'].map(monthlyRule)), [
    'RRULE:FREQ=MONTHLY;BYMONTHDAY=5', 'RRULE:FREQ=MONTHLY;BYMONTHDAY=28,29;BYSETPOS=-1',
    'RRULE:FREQ=MONTHLY;BYMONTHDAY=28,29,30,31;BYSETPOS=-1', 'RRULE:FREQ=MONTHLY;BYMONTHDAY=-1']);
  assert.ok((await page.content()).includes('0570-783-744'));

  // 土日祝でずれる期限。原則の日が過ぎていても、ずらした日がまだなら次の期限に出す
  const dueOn = async (day, id) => {
    await page.clock.setFixedTime(new Date(day + 'T10:00:00+09:00'));
    return page.evaluate(id => { const o = dueDates(defaults.find(i => i.id === id)); return [fmtDate(o.raw), fmtDate(o.date), !!o.noHoliday]; }, id);
  };
  assert.deepEqual(await dueOn('2026-12-31', 'd3'), ['2026/12/31', '2027/1/4', false]);
  assert.deepEqual(await dueOn('2027-01-02', 'd3'), ['2026/12/31', '2027/1/4', false]);
  assert.deepEqual(await dueOn('2027-01-05', 'd3'), ['2027/1/31', '2027/2/1', false]);
  assert.deepEqual(await dueOn('2027-07-01', 'd14a'), ['2027/7/10', '2027/7/12', false]);
  assert.deepEqual(await dueOn('2027-07-01', 'd13'), ['2027/7/10', '2027/7/12', false]);
  assert.deepEqual(await dueOn('2027-01-01', 'd1'), ['2027/1/10', '2027/1/12', false]); // 1/10は日曜、1/11は祝日
  assert.deepEqual(await dueOn('2027-05-01', 'd51'), ['2027/5/15', '2027/5/17', false]);
  assert.deepEqual(await dueOn('2028-01-05', 'd1'), ['2028/1/10', '2028/1/10', true]);
  // 休みの判定：税金と労働保険は 1/2・1/3 と祝日も休み。社会保険は 12/29・30 は営業日
  assert.deepEqual(await page.evaluate(() => ['tax', 'labor', 'social'].map(r => [new Date(2026, 0, 2), new Date(2027, 0, 11), new Date(2026, 11, 29)].map(x => isClosed(x, r)))),
    [[true, true, true], [true, true, true], [true, true, false]]);
  await page.evaluate(() => { profile.fiscalMonth = 1; });
  assert.deepEqual(await dueOn('2026-12-31', 'd52'), ['2026/12/31', '2026/12/31', false]); // 選択届出は休日でも延びない

  // .ics もカレンダー表示も、ずらした日に置き、ずれた時だけ理由を添える
  await page.clock.setFixedTime(new Date('2026-12-31T10:00:00+09:00'));
  const [dl2] = await Promise.all([page.waitForEvent('download'), page.evaluate(() => { window.alert = () => {}; exportIcs(); })]);
  const moved = require('node:fs').readFileSync(await dl2.path(), 'utf8').replaceAll('\r\n ', '');
  assert.ok(moved.includes('UID:d3-20270104@') && !moved.includes('UID:d3@'));
  assert.ok(moved.includes('SUMMARY:社会保険料の納付（12月31日が年末年始のため後ろ倒し）'));
  assert.ok(moved.includes('（1月31日が日曜日のため後ろ倒し）'));
  const uids = moved.match(/^UID:.*$/gm);
  assert.equal(new Set(uids).size, uids.length);
  const onDay = await page.evaluate(() => ({
    jan: pubEventsIn(2027, 1).filter(o => o.i.id === 'd3').map(o => [o.day, o.why]),
    dec: pubEventsIn(2026, 12).filter(o => o.i.id === 'd3').map(o => o.day),
  }));
  assert.deepEqual(onDay, { jan: [[4, '（12月31日が年末年始）']], dec: [] });

  // チェックを外すと、次の期限・カレンダー表示・.ics がまとめて決まりの日になる
  const byMode = await page.evaluate(() => ['rule', 'real'].map(m => { setDateMode(m); const o = dueDates(defaults.find(i => i.id === 'd3'));
    return [fmtDate(o.date), pubEventsIn(2026, 12).filter(e => e.i.id === 'd3').map(e => e.day), shiftedEvents(defaults.find(i => i.id === 'd3')).length > 0]; }));
  assert.deepEqual(byMode, [['2026/12/31', [31], false], ['2027/1/4', [], true]]);
  // 上の「次の期限」は、日付・曜日・何日後の順。ずれたときだけ理由の行が出る
  await page.evaluate(() => { profile.fiscalMonth = 3; renderSummary(); });
  assert.match(await page.textContent('#nextDue'), /次の期限1月4日（月）4日後社会保険料.*12月31日が年末年始のため、この日になります/);
  // 毎月の箱は決まりの日、右の1行はずれた時の次回の日と理由。「・」は使わない
  const row = await page.evaluate(() => { const i = defaults.find(i => i.id === 'd1'); return dueHtml(i) + boxHtml(i); });
  assert.ok(row.includes('>次回は1/12（期限が休日のため）<') && row.includes('>10日<'), row);
  await page.uncheck('#dateMode');
  assert.match(await page.textContent('#nextDue'), /次の期限12月31日（木）今日社会保険料/);
  await page.reload();
  assert.equal(await page.isChecked('#dateMode'), false); // 外した状態を覚えている
  await page.check('#dateMode');

  // 書き出しがエラーにならない
  await page.evaluate(() => { window.alert = () => {}; exportIcs(); exportExcel(); exportJson(); });

  assert.deepEqual(errors, []);
  console.log('OK', { '0人': a.count, '101人以上': b.count });
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
