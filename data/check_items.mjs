// data/items.json の検査。使い方: node data/check_items.mjs
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const data = JSON.parse(readFileSync(new URL('items.json', import.meta.url), 'utf8'));
const { items, employeeBands: bands } = data;

// 元の52項目がすべて、どこかに入っている
assert.equal(data.sourceItemCount, 52);
const srcIds = new Set(items.map(i => i.sourceId));
assert.equal(srcIds.size, 52);
for (let n = 1; n <= 52; n++) assert.ok(srcIds.has('d' + n), 'd' + n + ' が無い');
assert.equal(new Set(items.map(i => i.id)).size, items.length, 'id の重複');

// 7/10 の合体項目は2つに分かれている
assert.ok(!items.some(i => i.id === 'd14'));
assert.deepEqual(items.filter(i => i.sourceId === 'd14').map(i => i.id), ['d14a', 'd14b']);

// 個人向けの4行は、法人の一覧・相談・タスクに入らない（bucket が excluded）
assert.deepEqual(items.filter(i => i.bucket === 'excluded').map(i => i.id), ['d10', 'd10b', 'd15', 'd15b']);

// 従業員数の区分は5つ。どの人数条件も、区分の途中で切れない（区分全体が入るか、全体が外れる）
assert.deepEqual(bands.map(b => b.code), ['0', '1-9', '10-49', '50-100', '101+']);
const top = b => b.max ?? Infinity;
for (const i of items) {
  const c = i.conditions || {};
  for (const b of bands) {
    if (c.employeesMin != null) assert.ok(b.min >= c.employeesMin || top(b) < c.employeesMin, `${i.id} が区分 ${b.code} の途中で切れる`);
    if (c.employeesOver != null) assert.ok(b.min > c.employeesOver || top(b) <= c.employeesOver, `${i.id} が区分 ${b.code} の途中で切れる`);
  }
}

// 入力3つで年間一覧に出る項目（区分の下限の人数で判定すれば足りる）
function visible(i, { band, withholdingSpecial }) {
  if (i.bucket !== 'annual') return false;
  const c = i.conditions || {};
  const n = band.min;
  if (c.employeesMin != null && n < c.employeesMin) return false;
  if (c.employeesOver != null && n <= c.employeesOver) return false;
  if (c.withholdingSpecial != null && c.withholdingSpecial !== withholdingSpecial) return false;
  return true;
}

// 源泉所得税は、特例あり=1/20と7/10の2行、特例なし=毎月の1行だけ。二重にならない
const gensen = ['d1', 'd9', 'd14b'];
for (const band of bands) {
  for (const withholdingSpecial of [true, false]) {
    const shown = items.filter(i => gensen.includes(i.id) && visible(i, { band, withholdingSpecial })).map(i => i.id);
    assert.deepEqual(shown, withholdingSpecial ? ['d9', 'd14b'] : ['d1'], `band=${band.code} special=${withholdingSpecial}`);
  }
}
// 源泉を含む題名の行は上の3つだけ
assert.deepEqual(items.filter(i => i.title.includes('源泉')).map(i => i.id).sort(), [...gensen].sort());

// 区分ごとに、境目の項目が順に加わる
const ids = (band, s = false) => items.filter(i => visible(i, { band, withholdingSpecial: s })).map(i => i.id);
const [b0, b1, b10, b50, b101] = bands;
// 役員の給与に要る項目は0人でも出る。従業員がいる場合だけの項目は出ない
assert.ok(['d2', 'd3', 'd4', 'd14a', 'd22', 'd28', 'd29', 'd31'].every(id => ids(b0).includes(id)));
assert.ok(!ids(b0).includes('d13') && ids(b1).includes('d13'));
assert.ok(!ids(b1).includes('d48') && ids(b10).includes('d48'));
assert.ok(!ids(b10).includes('d18') && ids(b50).includes('d18'));
assert.ok(!ids(b50).includes('d51') && ids(b101).includes('d51'));

// 分類メモBの7項目は、すべて決算月から日付を出す。d33・d52 は「確認日」（2026-12-18 Issue #1）
const bItems = items.filter(i => i.memoClass === 'B');
assert.deepEqual(bItems.map(i => i.id).sort(), ['d19', 'd33', 'd34', 'd35', 'd36', 'd37', 'd52']);
for (const i of bItems) assert.equal(i.due?.type, 'fiscal', i.id);
for (const id of ['d33', 'd34', 'd36', 'd52']) {
  const i = items.find(x => x.id === id);
  assert.ok(i.needsCheck && i.dueNote, id + ' に要確認と注記が無い');
}
assert.deepEqual(items.filter(i => i.dateLabel === '確認日').map(i => i.id).sort(), ['d33', 'd52']);

const count = b => items.filter(i => i.bucket === b).length;
console.log('年間一覧', count('annual'), '/ 起きたら枠', count('event'), '/ 要確認', count('check'), '/ 法人デモでは外す', count('excluded'), '/ 計', items.length);
for (const band of bands) {
  console.log(`従業員${band.label}: 年間一覧 特例なし${ids(band, false).length}行・特例あり${ids(band, true).length}行`);
}
// 「要確認」を付けた項目には、理由（checkNote）を必ず入れる（2026-12-18 Issue #8）
for (const i of items.filter(i => i.needsCheck)) assert.ok(i.checkNote, i.id + ' に要確認の理由（checkNote）が無い');

console.log('OK');
