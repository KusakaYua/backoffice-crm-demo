// data/items.json の検査。使い方: node data/check_items.mjs
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const data = JSON.parse(readFileSync(new URL('items.json', import.meta.url), 'utf8'));
const items = data.items;

// 元の52項目がすべて、どこかに入っている
assert.equal(data.sourceItemCount, 52);
const srcIds = new Set(items.map(i => i.sourceId));
assert.equal(srcIds.size, 52);
for (let n = 1; n <= 52; n++) assert.ok(srcIds.has('d' + n), 'd' + n + ' が無い');
assert.equal(new Set(items.map(i => i.id)).size, items.length, 'id の重複');

// 7/10 の合体項目は2つに分かれている
assert.ok(!items.some(i => i.id === 'd14'));
assert.deepEqual(items.filter(i => i.sourceId === 'd14').map(i => i.id), ['d14a', 'd14b']);

// 入力3つで年間一覧に出る項目
function visible(i, { employees, withholdingSpecial }) {
  if (i.bucket !== 'annual') return false;
  const c = i.conditions || {};
  if (c.employeesMin != null && employees < c.employeesMin) return false;
  if (c.employeesOver != null && employees <= c.employeesOver) return false;
  if (c.withholdingSpecial != null && c.withholdingSpecial !== withholdingSpecial) return false;
  return true;
}

// 源泉所得税は、特例あり=1/20と7/10の2行、特例なし=毎月の1行だけ。二重にならない
const gensen = ['d1', 'd9', 'd14b'];
for (const employees of [0, 1, 9, 10, 49, 50, 100, 101, 300]) {
  for (const withholdingSpecial of [true, false]) {
    const shown = items.filter(i => gensen.includes(i.id) && visible(i, { employees, withholdingSpecial })).map(i => i.id);
    assert.deepEqual(shown, withholdingSpecial ? ['d9', 'd14b'] : ['d1'], `employees=${employees} special=${withholdingSpecial}`);
  }
}
// 源泉を含む題名の行は上の3つだけ
assert.deepEqual(items.filter(i => i.title.includes('源泉')).map(i => i.id).sort(), [...gensen].sort());

const count = b => items.filter(i => i.bucket === b).length;
console.log('年間一覧', count('annual'), '/ 起きたら枠', count('event'), '/ 要確認', count('check'), '/ 法人デモでは外す', count('excluded'), '/ 計', items.length);
for (const [e, s] of [[0, false], [5, true], [10, false], [50, true], [101, false]]) {
  console.log(`従業員${e}人・特例${s ? 'あり' : 'なし'}: 年間一覧 ${items.filter(i => visible(i, { employees: e, withholdingSpecial: s })).length}行`);
}
console.log('OK');
