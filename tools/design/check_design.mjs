// 共通の見た目（crm/consult/templates/shared/design.css、Issue #9）と計測のコード（shared/analytics.js、Issue #10）を、
// カレンダーが写して持つ分と比べる
// カレンダーは CRM と別の場所に置くので、ファイルを共有せずに写しを持つ。写しがずれたらここで止める
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const block = (text, where, name = 'design') => {
  const a = text.indexOf('/* ' + name + ':start');
  const b = text.indexOf('/* ' + name + ':end */');
  assert.ok(a >= 0 && b > a, where + ' に ' + name + ':start〜' + name + ':end が無い');
  return text.slice(a, b + ('/* ' + name + ':end */').length);
};
const calText = readFileSync('calendar/index.html', 'utf8');
const shared = block(readFileSync('crm/consult/templates/shared/design.css', 'utf8'), 'shared/design.css');
const cal = block(readFileSync('calendar/css/base.css', 'utf8'), 'calendar/css/base.css');
assert.equal(cal, shared, 'calendar/css/base.css の共通の見た目が shared/design.css と違う。shared/design.css の中身を写し直す');
assert.equal(block(readFileSync('calendar/external.html', 'utf8'), 'calendar/external.html'), shared, 'calendar/external.html の共通の見た目が shared/design.css と違う。写し直す');

// 計測のコード（Issue #10）。測定IDが無いと何も読まないことを、コードの中の決まった行で確かめる
const sharedJs = block(readFileSync('crm/consult/templates/shared/analytics.js', 'utf8'), 'shared/analytics.js', 'analytics');
assert.equal(block(calText, 'calendar/index.html', 'analytics'), sharedJs, 'calendar/index.html の計測のコードが shared/analytics.js と違う。写し直す');
assert.ok(sharedJs.includes("if (!/^G-[A-Z0-9]{4,20}$/.test(id)) return;"), '測定IDが無いときに止まる行が無い');
assert.ok(!/G-[A-Z0-9]{4,20}['"]/.test(calText + readFileSync('calendar/config.js', 'utf8')), '測定IDらしい値がリポジトリに入っている');

// 4つの画面に、デモの順路と注意書きがあること
const files = ['calendar/index.html', 'crm/consult/templates/consult/base.html', 'crm/tasks/templates/tasks/base.html'];
for (const f of files) {
  const t = readFileSync(f, 'utf8');
  assert.ok(t.includes('id="demo-notice"'), f + ' にデモの注意書きが無い');
  assert.ok(t.includes('class="flow"') || t.includes('shared/flow.html'), f + ' にデモの順路が無い');
}
console.log('OK 共通の見た目は一致（' + shared.length + '文字）、計測のコードも一致（' + sharedJs.length + '文字）');
