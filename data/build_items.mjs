// 公開直前版HTML（calendar/）の52項目を読み、デモ用データ data/items.json を作る。
// 分け方は docs/calendar-52-classification.md と docs/spec.md の3章に従う。
// 使い方: node data/build_items.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import vm from 'node:vm';

const here = new URL('.', import.meta.url);
const html = readFileSync(new URL('../calendar/backoffice-calendar-publish-ready-2026-12-16.html', here), 'utf8');
const m = /const defaults=(\[[\s\S]*?\n\]);/.exec(html);
if (!m) throw new Error('defaults が見つかりません');
const src = vm.runInNewContext(m[1]);
const byId = Object.fromEntries(src.map(i => [i.id, i]));

// 要確認の項目のうち、一覧に並べる月と日が決まっているもの（day:'end' は月末）
const CHECK_DUE = {
  d12: { type: 'fixed', month: 5, day: 'end' },
  d26: { type: 'fixed', month: 10, day: 31 },
  d27: { type: 'fixed', month: 1, day: 31 },
  d45: { type: 'fixed', month: 7, day: 15 },
};

// 人数は役員を除く従業員の数。役員の給与にも要る項目は ANY にする（根拠は docs/official-check.md）
// 条件: employees は「この人数ならこの項目を出す」の下限（min）か超過（over）。
const ANY = {};
const EMP = { employeesMin: 1 };

// 納期の特例の対象外の報酬は、毎月の納付が残る（国税庁 No.2505）
const SPECIAL_NOTE = '特例の対象は、給与・退職金と、税理士などの一定の報酬の源泉所得税です。それ以外の報酬の分は、翌月10日が期限です';

// bucket: annual=年間一覧 / event=起きたら枠 / check=要確認 / excluded=法人デモでは外す
// memoClass: 分類メモの A〜F
// due: 日付の決め方。null は日付を計算しない
const plan = {
  // A. 毎月（条件なし）
  d5: { bucket: 'annual', memoClass: 'A', due: { type: 'monthly', day: null }, cond: ANY },
  d6: { bucket: 'annual', memoClass: 'A', due: { type: 'monthly', day: null }, cond: ANY },
  d7: { bucket: 'annual', memoClass: 'A', due: { type: 'monthly', day: null }, cond: ANY },
  // A. 固定月日（条件なし）
  // dueNote・checkNote のうち公式情報で足したもの（2026-12-18 Issue #8。根拠は docs/official-check.md）
  d8: { bucket: 'annual', memoClass: 'A', due: { type: 'fixed', month: 1, day: 31 }, cond: ANY,
        dueNote: '令和9年1月1日以後は、市区町村に給与支払報告書を出すと、給与所得の源泉徴収票は税務署に出したものとみなされます（国税庁の案内）' },
  d23: { bucket: 'annual', memoClass: 'A', due: { type: 'fixed', month: 1, day: 31 }, cond: ANY },
  d24: { bucket: 'annual', memoClass: 'A', due: { type: 'fixed', month: 1, day: 31 }, cond: ANY },
  // A. 従業員がいる場合・毎月
  d2: { bucket: 'annual', memoClass: 'A', due: { type: 'monthly', day: 10 }, cond: ANY,
        dueNote: '給与を受ける人が常時10人未満の事業所は、市町村の承認を受けていれば、年2回（12月10日と6月10日）の納付にできます' },
  d3: { bucket: 'annual', memoClass: 'A', due: { type: 'monthly', day: 'end' }, cond: ANY, title: '社会保険料の納付' },
  d4: { bucket: 'annual', memoClass: 'A', due: { type: 'monthly', day: null }, cond: ANY },
  // A. 従業員がいる場合・固定/時期固定
  d22: { bucket: 'annual', memoClass: 'A', due: { type: 'period', from: { month: 12 }, to: { month: 1 } }, cond: ANY },
  // 画面の p.html に合わせ、締め切りの 7/10 で並べる（2026-12-24）
  d13: { bucket: 'annual', memoClass: 'A', due: { type: 'fixed', month: 7, day: 10 }, cond: EMP, when: '6月1日〜7月10日' },
  d28: { bucket: 'annual', memoClass: 'A', due: { type: 'month', month: 5 }, cond: ANY },
  d29: { bucket: 'annual', memoClass: 'A', due: { type: 'month', month: 3 }, cond: ANY,
         dueNote: '健康保険組合に加入している場合は、組合に確認してください' },
  d30: { bucket: 'annual', memoClass: 'A', due: { type: 'fixed', month: 4, day: 1 }, cond: EMP },
  d31: { bucket: 'annual', memoClass: 'A', due: { type: 'month', month: 9 }, cond: ANY },
  d32: { bucket: 'annual', memoClass: 'A', due: { type: 'month', month: 10 }, cond: EMP },
  // B. 決算月で計算（決算月からの月数。day:'end' は月末）。7項目とも日付を出す（2026-12-18 Issue #1）
  // dateLabel が '確認日' の項目は、法定の期限そのものではなく、確認するための日を出す。dueNote はその注記
  d19: { bucket: 'annual', memoClass: 'B', due: { type: 'fiscal', monthsAfterFiscalEnd: 2, day: 'end' }, cond: ANY,
         dueNote: '申告期限の延長の特例を受けている会社は、法人税は延長された期限になり、消費税は届出をしていれば1か月延びます（国税庁の案内）' },
  d35: { bucket: 'annual', memoClass: 'B', due: { type: 'fiscal', monthsAfterFiscalEnd: 2, day: 'end' }, cond: ANY },
  d36: { bucket: 'annual', memoClass: 'B', due: { type: 'fiscal', monthsAfterFiscalEnd: 3, day: 'end' }, cond: ANY, needsCheck: true,
         checkNote: '開催時期は定款の定めによります',
         dueNote: '決算後3か月以内の月末を目安として出しています。定款の定めが優先します' },
  d37: { bucket: 'annual', memoClass: 'B', due: { type: 'fiscal', monthsAfterFiscalEnd: 0, day: 'end' }, cond: ANY },
  d34: { bucket: 'annual', memoClass: 'B', due: { type: 'fiscal', monthsAfterFiscalEnd: 8, day: 'end' }, cond: ANY, needsCheck: true,
         checkNote: '該当する場合だけ必要な項目です',
         dueNote: '決算月の8か月後の月末を目安として出しています。前期実績による中間税額が10万円以下なら不要です' },
  d33: { bucket: 'annual', memoClass: 'B', due: { type: 'fiscal', monthsAfterFiscalEnd: 5, day: 'end' }, cond: ANY, needsCheck: true,
         dateLabel: '確認日', checkNote: '該当する場合だけ必要な項目です',
         dueNote: '年3回の場合の最初の期限（事業年度開始から5か月目の末日）を確認日として出しています。回数は前期の確定消費税額で決まります。年1回の場合の期限は事業年度開始から8か月目の末日です' },
  d52: { bucket: 'annual', memoClass: 'B', due: { type: 'fiscal', monthsAfterFiscalEnd: -1, day: 'end' }, cond: ANY, needsCheck: true,
         dateLabel: '確認日', checkNote: '届出が要るかどうかは会社ごとに違います',
         dueNote: '決算日の1か月前を確認日として出しています。法定の期限は決算日です（例外があります）' },
  // C. 入力で出し入れ
  d1: { bucket: 'annual', memoClass: 'C', due: { type: 'monthly', day: 10 }, cond: { withholdingSpecial: false },
        title: '源泉所得税の納付', note: '元の題名「源泉所得税の納付（納期の特例なら 7/10・1/20）」から特例の注記を外した（特例ありは d9・d14b で出す）' },
  d9: { bucket: 'annual', memoClass: 'C', due: { type: 'fixed', month: 1, day: 20 }, cond: { withholdingSpecial: true }, dueNote: SPECIAL_NOTE },
  d48: { bucket: 'annual', memoClass: 'C', due: null, cond: { employeesMin: 10 }, needsCheck: true,
         checkNote: '常時10人以上かは事業場ごとに数えるため、会社全体の人数だけでは決まらない' },
  d18: { bucket: 'annual', memoClass: 'C', due: null, cond: { employeesMin: 50 }, needsCheck: true,
         checkNote: '50人以上かは事業場ごとに数えるため、会社全体の人数だけでは決まらない。令和10年4月1日からは50人未満の事業場も実施が義務になります（改正労働安全衛生法）' },
  d51: { bucket: 'annual', memoClass: 'C', due: { type: 'period', from: { month: 4, day: 1 }, to: { month: 5, day: 15 } }, cond: { employeesOver: 100 }, needsCheck: true,
         checkNote: '数えるのは常用雇用労働者のため、従業員数の区分だけでは決まらない' },
  d16: { bucket: 'annual', memoClass: 'C', due: null, cond: EMP },
  d17: { bucket: 'annual', memoClass: 'C', due: null, cond: EMP },
  d50: { bucket: 'annual', memoClass: 'C', due: null, cond: EMP },
  // D. 起きたら枠（日付は計算しない）
  ...Object.fromEntries(['d20', 'd25', 'd21', 'd38', 'd39', 'd40', 'd41', 'd42', 'd43', 'd46', 'd47']
    .map(id => [id, { bucket: 'event', memoClass: 'D', due: null, cond: ANY }])),
  d11: { bucket: 'event', memoClass: 'D', due: null, cond: ANY, when: '入社・退社のたび' },
  // E. 要確認（判定しない）
  // due は一覧に並べる月と日だけに使う。要確認の項目は「あなたの会社の目安」も次の期限も出さない
  // checkNote は公式情報で確かめた範囲（2026-12-18 Issue #8）。日付は会社・自治体・条件で変わるため出さない
  ...Object.fromEntries(Object.entries({
    d12: '納期は原則5月中で、日は都道府県の条例で決まります。「月末」は公式情報で確かめていない目安です',
    d44: '納期は原則4月・7月・12月・2月中で、日は市町村の条例で決まります',
    d26: '分割できるのは、概算保険料が40万円以上（労災保険か雇用保険の一方だけなら20万円以上）か、労働保険事務組合に委託している場合です。第2期の納期限は原則10月31日（事務組合に委託している場合は原則11月14日）',
    d27: '分割できるのは、概算保険料が40万円以上（労災保険か雇用保険の一方だけなら20万円以上）か、労働保険事務組合に委託している場合です。第3期の納期限は原則1月31日（事務組合に委託している場合は原則2月14日）',
    d49: '点検は機器点検が6か月に1回、総合点検が1年に1回。報告は特定防火対象物（飲食店・宿泊施設など）が1年に1回、それ以外（事務所など）が3年に1回です',
    d45: '毎年6月1日現在の状況を、7月15日までに報告します。障害者は従業員37.5人以上の会社が対象です。高年齢者の報告は、法令上、会社の人数で限られていません。用紙が届かない場合は、ハローワークに確認してください',
  }).map(([id, checkNote]) => [id, { bucket: 'check', memoClass: 'E', due: CHECK_DUE[id] || null, cond: id === 'd26' || id === 'd27' ? EMP : ANY, needsCheck: true, checkNote }])),
  // F. 法人デモでは外す（個人の手続き）。CRMと法人タスクは読み飛ばす。カレンダーは「個人事業」を選んだときだけ出す
  // 日付は国税庁のタックスアンサー No.2024・No.6601・No.2040 で確認（2026-12-24。docs/official-check.md）
  d10: { bucket: 'excluded', memoClass: 'F', due: { type: 'fixed', month: 3, day: 15 }, cond: ANY,
         title: '個人の確定申告（所得税）', when: '3月15日' },
  d15: { bucket: 'excluded', memoClass: 'F', due: { type: 'fixed', month: 7, day: 31 }, cond: ANY,
         title: '個人の所得税 予定納税 第1期（該当者のみ）', when: '7月31日' },
};
// 元の項目から分けて足す個人向けの行（画面の p.html にある2件）
const added = {
  d10: { id: 'd10b', title: '個人事業者の消費税申告', when: '3月31日', due: { type: 'fixed', month: 3, day: 31 },
         note: '元の d10「個人の確定申告／消費税申告」から分割' },
  d15: { id: 'd15b', title: '個人の所得税 予定納税 第2期（該当者のみ）', when: '11月30日', due: { type: 'fixed', month: 11, day: 30 },
         note: '元の d15「個人の所得税 予定納税」から第2期を分割' },
};

const pick = (i, over = {}) => ({
  id: i.id, sourceId: i.id, title: i.title, category: i.category, when: i.when,
  subtasks: i.subtasks, ...over,
});

const items = [];
for (const s of src) {
  if (s.id === 'd14') {
    // 7/10 の合体項目を2つに分ける
    items.push(pick(s, {
      id: 'd14a', title: '算定基礎届', subtasks: ['4〜6月の報酬を確認', '算定基礎届を提出'],
      bucket: 'annual', memoClass: 'A', due: { type: 'fixed', month: 7, day: 10 }, conditions: ANY, needsCheck: false,
      note: '元の d14「算定基礎届／源泉 納期特例分（1〜6月分）」から分割',
    }));
    items.push(pick(s, {
      id: 'd14b', title: '源泉所得税 納期特例分（1〜6月分）', category: 'keiri', subtasks: ['源泉を納付'],
      bucket: 'annual', memoClass: 'C', due: { type: 'fixed', month: 7, day: 10 }, conditions: { withholdingSpecial: true }, needsCheck: false, dueNote: SPECIAL_NOTE,
      note: '元の d14 から分割。分類は d9 に合わせ経理にした（元は労務）',
    }));
    continue;
  }
  const p = plan[s.id];
  if (!p) throw new Error('分類が無い項目: ' + s.id);
  const { cond, title, when, note, needsCheck = false, ...rest } = p;
  items.push(pick(s, { ...(title ? { title } : {}), ...(when ? { when } : {}), ...rest, conditions: cond, needsCheck, ...(note ? { note } : {}) }));
  const a = added[s.id];
  if (a) items.push(pick(s, { subtasks: s.id === 'd10' ? s.subtasks : ['通知額を確認', '納付'], ...a, bucket: 'excluded', memoClass: 'F', conditions: ANY, needsCheck: false }));
}

// 従業員数の入力は5区分から選ぶ（カレンダーとCRMで同じ区分を使う）。
// 境目は 1人・10人・50人・100人超 の4つだけなので、区分はこの5つで足りる。
const employeeBands = [
  { code: '0', label: '0人（役員のみ）', min: 0, max: 0 },
  { code: '1-9', label: '1〜9人', min: 1, max: 9 },
  { code: '10-49', label: '10〜49人', min: 10, max: 49 },
  { code: '50-100', label: '50〜100人', min: 50, max: 100 },
  { code: '101+', label: '101人以上', min: 101, max: null },
];

// CRMの分野ラベル。項目名と分類（経理・労務・総務）から機械的に決める。
// 税務・労務・社会保険に当たらない総務系の項目は「総務」にする（2026-12-17 決定。4ラベル）。
const SOCIAL = /社会保険|健康保険|介護保険|雇用保険|労働保険|算定基礎|賞与支払届|月額変更|定時改定|被扶養者/;
function fieldOf(i) {
  if (SOCIAL.test(i.title)) return '社会保険';
  if (i.category === 'keiri' || /税/.test(i.title)) return '税務';
  if (i.category === 'roumu') return '労務';
  return '総務';
}
for (const i of items) i.field = fieldOf(i);

const out = {
  source: 'calendar/backoffice-calendar-publish-ready-2026-12-16.html',
  sourceItemCount: src.length,
  generatedBy: 'data/build_items.mjs',
  buckets: { annual: '年間一覧', event: '起きたら枠', check: '要確認', excluded: '法人デモでは外す' },
  employeeBands,
  fields: ['税務', '労務', '社会保険', '総務'],
  items,
};
writeFileSync(new URL('items.json', here), JSON.stringify(out, null, 2) + '\n');
// カレンダー（静的HTML）から file:// でも読めるように、同じ中身を JS としても書き出す
writeFileSync(new URL('../calendar/items.js', here),
  '// data/build_items.mjs が生成。手で直さない\nwindow.DEMO_DATA = ' + JSON.stringify(out) + ';\n');
console.log(`source ${src.length} -> items ${items.length}`);
