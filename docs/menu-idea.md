# 案：上の帯のメニュー（保留。画面には入れていない）

2026-12-31に一度試して、案として残すだけにした。

## 形
- 上の青い帯に、ノートの別ページに貼ったインデックスのような札を並べる
- 選んでいない札は下に線が入り、マウスを乗せると入れ替わる
- 帯の左に組織名（Just a nap）

## 行き先（別ページに飛ぶ前提の案）
| 札 | 行き先 |
|---|---|
| カレンダー | 今のページ |
| 使い方 | 別ページ（まだ無い） |
| 問い合わせ | 別ページ、または Googleフォーム（まだ無い） |

個人タスクと書き出しは、今のページの STEP のボタンで移動できる。

## 試したときのコード
行き先はページ内（個人タスク・書き出し・公式の情報源）だった。

```html
<nav class="topnav" aria-label="ページ内メニュー"><a href="#yearTitle">カレンダー</a><a href="#addTask">個人タスク</a><a href="#outTitle">書き出し</a><a href="#sources">問い合わせ</a></nav>
```

```css
/* 上の帯のメニュー。ノートのインデックス風：選んでいない札は下に線が入り、ホバーで入れ替わる */
html:root body main .asofbar{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:0 16px;padding-top:10px!important;padding-bottom:0!important}
html:root body main .asofbar p{margin:0 0 0 auto!important;min-height:42px;display:flex;align-items:center}
html:root body main .topnav{display:flex;gap:4px}
html:root body main .topnav a{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:0 18px;background:var(--bg) padding-box!important;color:var(--ink,#14181f)!important;font-size:14px;font-weight:700;text-decoration:none;border-bottom:5px solid transparent;border-radius:8px 8px 0 0}
html:root body main .topnav a:first-child{border-bottom-width:0}
html:root body main .topnav:has(a:hover,a:focus-visible) a{border-bottom-width:5px}
html:root body main .topnav a:hover,html:root body main .topnav a:focus-visible{border-bottom-width:0!important}
@media(max-width:640px){html:root body main .asofbar p{order:-1;width:100%;justify-content:flex-end;min-height:32px} html:root body main .topnav{width:100%;gap:3px} html:root body main .topnav a{flex:1;padding:0 2px;font-size:13px}}
@media print{html:root body main .topnav{display:none}}
@media(min-width:641px){#addTask,#outTitle{scroll-margin-top:80px}}
```
