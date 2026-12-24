/* analytics:start — 計測（Issue #10）。元はこのファイル。カレンダー（calendar/index.html）は同じ中身を写して持つ。tools/design/check_design.mjs で一致を確かめる。
   window.GA_MEASUREMENT_ID に G- で始まる測定IDがあるときだけ Google アナリティクス 4 を読む。無ければ何も読まず、何も送らない。
   送るのは「画面の種類」と「押したボタンの種類」だけ。相談内容・会社名・担当名・金額・社内メモ・メールアドレスは送らない。
   ページのURLは ? 以降（絞り込みの条件など）を落とし、数字のID（/123/）を :id に置き換えてから送る。ページ名は画面ごとの決まった名前にする */
(function(){
  var id = String(window.GA_MEASUREMENT_ID || '');
  window.bcTrack = function(){};
  if (!/^G-[A-Z0-9]{4,20}$/.test(id)) return;
  var root = document.documentElement;
  var screen = root.getAttribute('data-screen') || 'other';
  var title = root.getAttribute('data-screen-title') || 'その他';
  function clean(u){
    try { var x = new URL(u, location.href); return x.origin + x.pathname.replace(/\/[0-9]+(?=\/|$)/g, '/:id'); }
    catch (e) { return ''; }
  }
  var page = { page_location: clean(location.href), page_referrer: document.referrer ? clean(document.referrer) : '', page_title: title };
  window.dataLayer = window.dataLayer || [];
  function gtag(){ window.dataLayer.push(arguments); }
  gtag('js', new Date());
  // 設定の名前と書き方は、公式の設定一覧（GA4 Configuration reference）にある gtag('set', 名前, 値) の形にそろえる。
  // gtag('config') に値を渡す書き方は、同じ文書で非推奨とされている（Issue #11 で照合）。文字数の上限も同じ文書のもの
  gtag('set', 'page_location', page.page_location.slice(0, 1000));
  gtag('set', 'page_referrer', page.page_referrer.slice(0, 420));
  gtag('set', 'page_title', page.page_title.slice(0, 300));
  gtag('set', 'allow_google_signals', false);
  gtag('set', 'allow_ad_personalization_signals', false);
  gtag('config', id);
  var s = document.createElement('script');
  s.async = true;
  s.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(id);
  document.head.appendChild(s);
  var EVENTS = { consult_click: 1, consult_submit: 1, csv_export: 1, excel_export: 1, ics_export: 1 };
  window.bcTrack = function(name){ if (EVENTS[name] === 1) gtag('event', name, { screen: screen }); };
  document.addEventListener('click', function(e){
    var el = e.target && e.target.closest ? e.target.closest('[data-track]') : null;
    if (el && el.tagName !== 'FORM') window.bcTrack(el.getAttribute('data-track'));
  }, true);
  document.addEventListener('submit', function(e){
    var f = e.target;
    if (f && f.getAttribute && f.getAttribute('data-track')) window.bcTrack(f.getAttribute('data-track'));
  }, true);
  var notes = document.querySelectorAll('[data-analytics-note]');
  for (var i = 0; i < notes.length; i++) notes[i].hidden = false;
})();
/* analytics:end */
