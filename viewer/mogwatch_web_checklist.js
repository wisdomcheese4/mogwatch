// MogWatch phone page: Checklist, RoE > Checklist (1.12.0; loaded by
// mogwatch_web.html, served as /checklist.js).
//
// Quests, missions, key items, every job's spells, trusts, and your own
// daily and weekly to-dos, with search, a status filter and progress for
// each area. The PC works the lists out (mogwatch_checklist.py) from what
// the addon reads from the game (modules/checklist.lua); this page asks
// for one section at a time (GET /api/checklist) and again when the PC
// says something changed ('chkRev' in each frame).
//
// Only functions and plain values at load time: the page calls
// initChecklist() once its own helpers exist.

(function () {
  var css = document.createElement('style');
  css.textContent =
    'body[data-tab=checklist] #tab-checklist { display: flex; }' +
    '#chk-list { flex: 1; overflow-y: auto; -webkit-overflow-scrolling: touch; }' +
    '#chk-bar { display: flex; gap: 6px; flex: none; }' +
    '#chk-bar select { flex: 1; min-width: 0; }' +
    '#chk-sum { font-size: 13px; color: var(--muted); flex: none; }' +
    '.chk-area { cursor: pointer; }' +
    '.chk-area .nm:before { content: "\\25B8  "; color: var(--muted); }' +
    '.chk-area.open .nm:before { content: "\\25BE  "; }' +
    '.chk-item { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; padding: 6px 4px 6px 14px;' +
    ' border-bottom: 1px solid var(--inset-b); }' +
    '.chk-item .n { min-width: 0; overflow-wrap: anywhere; }' +
    '.chk-item .d { display: block; color: var(--muted); font-size: 12px; }' +
    '.chk-item .s { white-space: nowrap; font-size: 13px; }' +
    '.chk-item.done .s { color: var(--hp); } .chk-item.prog .s { color: var(--gold-l); }' +
    '.chk-item.todo .s, .chk-item.unk .s { color: var(--muted); }' +
    '.chk-item.todo.dim .n { color: var(--muted); }' +
    '.chk-items { margin: -2px 0 8px; }' +
    '#chk-add { display: flex; gap: 6px; flex: none; } #chk-add[hidden] { display: none; }' +
    '#chk-add { flex-wrap: wrap; } #chk-add input { flex: 1; min-width: 0; } #chk-add #chk-ki { flex: 1 1 100%; }' +
    '#chk-list .chk-area .nm { text-decoration: none; }';
  document.head.appendChild(css);
})();

var CHK_SECTIONS = [['quests', 'Quests'], ['missions', 'Missions'], ['keyitems', 'Key items'],
                    ['spells', 'Spells'], ['trusts', 'Trusts'], ['todos', 'Daily & weekly']];
var CHK_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
var chkData = null, chkRev = null, chkSec = localStorage.getItem('mw-chk-sec') || 'quests', chkOpen = {}, chkShut = {}, chkLastQ = '',
    chkAsking = false, chkAskedAt = 0, chkSig = '';

function chkWords(q) { return (q || '').toLowerCase().split(/\s+/).filter(function (w) { return w; }); }

var chkAgain = false;
function chkFetch() {
  if (chkAsking) { chkAgain = true; return; }     // one at a time; ask again when this one is back
  chkAsking = true; chkAgain = false; chkAskedAt = Date.now();
  var sec = chkSec;
  api('/api/checklist?sec=' + encodeURIComponent(sec) + (S.char ? '&char=' + encodeURIComponent(S.char) : ''))
    .then(function (r) { return r.json(); })
    .then(function (j) {
      chkAsking = false;
      if (j.sec === chkSec) { chkData = j; chkSig = ''; renderChecklist(true); }
      if (chkAgain || j.sec !== chkSec) chkFetch();
    })
    .catch(function () { chkAsking = false; });
}

function chkPost(path, body) {
  body.char = S.char || undefined;
  return api(path, body).then(function (r) { return r.json(); }).then(function (j) {
    var msg = $('#chk-msg');
    if (j && j.ok === false && msg) { msg.textContent = j.error || 'Couldn’t do that.'; msg.className = 'cmd-msg bad'; }
    chkFetch();
    return j;
  }).catch(function () {});
}

function renderChecklist(force) {
  if (!paneShown('checklist') && !force) return;
  var rev = (S.extra || {}).chkRev;
  // ask again when the PC says it changed, when the section changes, and each minute (resets, "resets in")
  if (paneShown('checklist') && (!chkData || chkData.sec !== chkSec || rev !== chkRev || Date.now() - chkAskedAt > 60000)) {
    chkRev = rev;
    chkFetch();
  }
  var box = $('#chk-list');
  if (!box) return;
  var q = $('#chk-q').value, status = $('#chk-st').value;
  if (q !== chkLastQ) { chkLastQ = q; chkShut = {}; }   // a new search opens every area with matches again
  var sig = JSON.stringify([chkData && chkData.rev, chkData && chkData.sec, chkSec, q, status, chkOpen, chkShut, chkAskedAt]);
  if (sig === chkSig && !force) return;
  chkSig = sig;
  $('#chk-add').hidden = chkSec !== 'todos';
  box.textContent = '';
  if (!chkData || chkData.sec !== chkSec) { box.appendChild(el('div', 'muted', 'Asking the PC…')); return; }
  if (chkData.waiting) { box.appendChild(el('div', 'muted', 'Waiting for the game…')); return; }
  var words = chkData.words || {};
  if ($('#chk-wd')) $('#chk-wd').value = String(chkData.weekday || 0);
  var ws = chkWords(q), searching = ws.length > 0 || status !== 'all';
  var all = 0, done = 0, unk = 0, counts = {};
  chkData.areas.forEach(function (a) { a.i.forEach(function (it) { all++; counts[it[2]] = (counts[it[2]] || 0) + 1; }); });
  done = counts.done || 0; unk = counts.unk || 0;
  var sum = $('#chk-sum');
  if (all && unk === all) sum.textContent = (chkSec === 'quests' || chkSec === 'missions') ? 'Zone once with the addon loaded to read your log.' : 'Waiting for the game…';
  else sum.textContent = [done + ' of ' + all + ' ' + (words.done || 'done').toLowerCase()].concat(Object.keys(words)
    .filter(function (k) { return k !== 'done' && counts[k]; })
    .map(function (k) { return counts[k] + ' ' + words[k].toLowerCase(); })).join(' · ');
  var shownAny = false;
  chkData.areas.forEach(function (a) {
    var items = a.i.filter(function (it) {
      if (status !== 'all' && it[2] !== status) return false;
      var text = (it[1] + ' ' + it[3] + ' ' + a.n).toLowerCase();
      return ws.every(function (w) { return text.indexOf(w) >= 0; });
    });
    if (searching && !items.length) return;
    shownAny = true;
    var c = { done: 0, prog: 0, unk: 0 };
    a.i.forEach(function (it) { c[it[2]] = (c[it[2]] || 0) + 1; });
    // the status filter leaves each area open or closed as it was; typing a search opens the ones with
    // matches (tap one to close it again)
    var key = chkSec + '/' + a.k, typed = ws.length > 0;
    var open = chkSec === 'todos' || (typed ? !chkShut[key] : !!chkOpen[key]);
    var row = el('div', 'mrow chk-area' + (open ? ' open' : ''));
    var top = el('div', 'top');
    top.appendChild(el('span', 'nm', a.n));
    top.appendChild(el('span', 'dmg', (a.i.length && c.unk === a.i.length && chkSec !== 'todos') ? 'Zone to read'
                                       : c.done + ' / ' + a.i.length));
    row.appendChild(top);
    var share = el('div', 'share'), fill = el('i');
    fill.style.width = (a.i.length ? Math.round(100 * c.done / a.i.length) : 0) + '%';
    share.appendChild(fill); row.appendChild(share);
    var stats = el('div', 'stats');
    if (c.prog && words.prog) stats.appendChild(el('span', null, c.prog + ' ' + words.prog.toLowerCase()));
    if (a.r) stats.appendChild(el('span', null, a.r));
    if (searching) stats.appendChild(el('span', null, items.length + ' shown'));
    if (stats.childNodes.length) row.appendChild(stats);
    if (chkSec !== 'todos') row.onclick = function () {
      var m = typed ? chkShut : chkOpen;
      m[key] = !m[key];
      renderChecklist(true);
    };
    box.appendChild(row);
    if (!open) return;
    var list = el('div', 'chk-items');
    items.forEach(function (it) {
      var r = el('div', 'chk-item ' + it[2] + (chkSec !== 'todos' ? ' dim' : ''));
      var left = el('span', 'n', it[1]);
      if (it[3]) left.appendChild(el('span', 'd', it[3]));
      r.appendChild(left);
      if (chkSec === 'todos') {
        var right = el('span');
        if (!it[4]) {
          var b = el('button', 'small', it[2] === 'done' ? 'Untick' : 'Tick');
          b.onclick = function (e) { e.stopPropagation(); chkPost('/api/checklist/tick', { id: it[0], on: it[2] !== 'done' }); };
          right.appendChild(b);
        } else right.appendChild(el('span', 's', 'Done'));
        r.appendChild(right);
        var hold = null;
        r.addEventListener('contextmenu', function (e) { e.preventDefault(); chkRemove(it); });
        r.addEventListener('touchstart', function () { hold = setTimeout(function () { chkRemove(it); }, 700); }, { passive: true });
        ['touchend', 'touchmove', 'touchcancel'].forEach(function (n) { r.addEventListener(n, function () { clearTimeout(hold); }); });
      } else {
        r.appendChild(el('span', 's', it[2] === 'unk' ? 'Zone to read' : (words[it[2]] || '')));
      }
      list.appendChild(r);
    });
    if (chkSec === 'todos' && !a.i.length) list.appendChild(el('div', 'muted', 'Nothing here yet: type a name below and tap Add.'));
    box.appendChild(list);
  });
  if (!shownAny) box.appendChild(el('div', 'muted', q.trim() ? 'Nothing matches “' + q.trim() + '”.' : 'Nothing to show.'));
  $('#chk-note').textContent = chkData.note || '';
}

function chkRemove(it) {
  if (confirm('Remove “' + it[1] + '” from your list?')) chkPost('/api/checklist/todo', { op: 'remove', id: it[0] });
}

function chkSetSection(sec) {
  chkSec = sec; localStorage.setItem('mw-chk-sec', sec);
  var st = $('#chk-st'), words = { quests: ['Done', 'In progress', 'Not started'], missions: ['Done', 'Current', 'Not started'],
    keyitems: ['Owned', null, 'Missing'], spells: ['Learned', null, 'Missing'], trusts: ['Learned', null, 'Missing'],
    todos: ['Done', null, 'To do'] }[sec];
  st.textContent = '';
  st.appendChild(new Option('All', 'all'));
  ['done', 'prog', 'todo'].forEach(function (k, n) { if (words[n]) st.appendChild(new Option(words[n], k)); });
  chkData = null;
  renderChecklist(true);
}

function initChecklist() {
  var sec = $('#chk-sec');
  if (!sec) return;
  CHK_SECTIONS.forEach(function (s) { sec.appendChild(new Option(s[1], s[0])); });
  if (!CHK_SECTIONS.some(function (s) { return s[0] === chkSec; })) chkSec = 'quests';
  sec.value = chkSec;
  sec.onchange = function () { chkSetSection(sec.value); };
  $('#chk-st').onchange = function () { renderChecklist(true); };
  var q = $('#chk-q');
  q.oninput = function () { renderChecklist(true); };
  $('#chk-x').onclick = function () { q.value = ''; renderChecklist(true); };
  var wd = $('#chk-wd');
  CHK_DAYS.forEach(function (d, i) { wd.appendChild(new Option('Weekly: ' + d, String(i))); });
  wd.onchange = function () { chkPost('/api/checklist/weekday', { day: Number(wd.value) }); };
  $('#chk-add-b').onclick = function () {
    var n = $('#chk-new');
    if (!n.value.trim()) return;
    var msg = $('#chk-msg'); msg.textContent = ''; msg.className = 'cmd-msg';
    chkPost('/api/checklist/todo', { op: 'add', name: n.value.trim(), every: $('#chk-every').value, ki: $('#chk-ki').value.trim() })
      .then(function (j) { if (j && j.ok) { n.value = ''; $('#chk-ki').value = ''; } });
  };
  chkSetSection(chkSec);
}
