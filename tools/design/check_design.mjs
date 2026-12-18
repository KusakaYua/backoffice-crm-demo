// 共通の見た目（crm/consult/templates/shared/design.css）と、カレンダーが写して持つ分が同じかを確かめる（Issue #9）
// カレンダーは CRM と別の場所に置くので、ファイルを共有せずに写しを持つ。写しがずれたらここで止める
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const block = (text, where) => {
  const a = text.indexOf('/* design:start');
  const b = text.indexOf('/* design:end */');
  assert.ok(a >= 0 && b > a, where + ' に design:start〜design:end が無い');
  return text.slice(a, b + '/* design:end */'.length);
};
const shared = block(readFileSync('crm/consult/templates/shared/design.css', 'utf8'), 'shared/design.css');
const cal = block(readFileSync('calendar/index.html', 'utf8'), 'calendar/index.html');
assert.equal(cal, shared, 'calendar/index.html の共通の見た目が shared/design.css と違う。shared/design.css の中身を写し直す');

// 4つの画面に、デモの順路と注意書きがあること
const files = ['calendar/index.html', 'crm/consult/templates/consult/base.html', 'crm/tasks/templates/tasks/base.html'];
for (const f of files) {
  const t = readFileSync(f, 'utf8');
  assert.ok(t.includes('id="demo-notice"'), f + ' にデモの注意書きが無い');
  assert.ok(t.includes('class="flow"') || t.includes('shared/flow.html'), f + ' にデモの順路が無い');
}
console.log('OK 共通の見た目は一致（' + shared.length + '文字）');
