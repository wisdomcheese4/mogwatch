// MogWatch phone page: Currency, RoE > Currency (loaded by mogwatch_web.html,
// served as /currency.js).
//
// Sparks of eminence, Unity accolades and the other currencies, kept on the
// PC (mogwatch_currency.py) from the lines the game prints when you gain
// them. Totals show once the game has printed one. The search box filters
// the list.
//
// Only functions and plain values at load time: the page calls
// initCurrency() once its own helpers exist.

var curSig = '';
function curWords(q) { return (q || '').toLowerCase().split(/\s+/).filter(function (w) { return w; }); }
function curWhen(at) {
  if (!at) return '';
  var d = new Date(at * 1000), now = new Date();
  if (d.toDateString() === now.toDateString()) return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}
var curAsked = 0;
function renderCurrency(force) {
  if (!paneShown('currency') && !force) return;
  // the page is open: ask for the game's full lists (mogwatch_currencymenu.py; the PC and addon limit it too)
  if (paneShown('currency') && Date.now() - curAsked > 30000) {
    curAsked = Date.now();
    api('/api/currency/refresh', { char: S.char || undefined }).catch(function () {});
  }
  var rows = (S.extra || {}).currency, q = $('#cur-q').value, box = $('#currency');
  var sig = JSON.stringify(rows) + '|' + q;
  if (sig === curSig && !force) return;
  curSig = sig;
  box.textContent = '';
  if (!rows) { box.appendChild(el('div', 'muted', 'Waiting for the game…')); return; }
  var words = curWords(q);
  var shown = rows.filter(function (r) {
    var n = r[1].toLowerCase();
    return words.every(function (w) { return n.indexOf(w) >= 0; });
  });
  shown.sort(function (a, b) { return ((!a[2] && !a[3]) ? 1 : 0) - ((!b[2] && !b[3]) ? 1 : 0); });
  if (!shown.length) { box.appendChild(el('div', 'muted', 'No currency matches “' + q.trim() + '”.')); return; }
  shown.forEach(function (r) {
    var row = el('div', 'mrow crow');
    var top = el('div', 'top');
    top.appendChild(el('span', 'nm', r[1]));
    top.appendChild(el('span', 'dmg', r[2] == null ? '—' : Number(r[2]).toLocaleString('en-US')));
    row.appendChild(top);
    var stats = el('div', 'stats');
    if (r[3]) { var g = el('span', null, 'This session '); g.appendChild(el('b', null, '+' + Number(r[3]).toLocaleString('en-US'))); stats.appendChild(g); }
    if (r[4]) stats.appendChild(el('span', null, 'Updated ' + curWhen(r[4])));
    if (stats.childNodes.length) row.appendChild(stats);
    box.appendChild(row);
  });
}
function initCurrency() {
  var q = $('#cur-q');
  q.oninput = function () { renderCurrency(true); };
  $('#cur-x').onclick = function () { q.value = ''; renderCurrency(true); };
}
