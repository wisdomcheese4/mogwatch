// MogWatch phone page: Records of Eminence, RoE > Records of Eminence
// (loaded by mogwatch_web.html, served as /roe.js).
//
// The objectives you've undertaken with their progress, a search box, and
// Accept / Cancel: one tap sends one request, once, like Lot and Pass
// (Cancel asks first). The PC checks the PIN and that this device is on
// the local network, and the addon (modules/roecmd.lua) checks it all again.
// Names, goals and rewards come from Windower's res folder, read by the PC
// (mogwatch_roe.py) and fetched here once. Tap an objective for what it
// asks of you. The roe addon by Cair inspired Accept and Cancel.
//
// Only functions and plain values at load time: the page calls initRoe()
// once its own helpers exist.

var ROE = { list: null, by: {}, cats: null, loading: false, open: {}, sig: '' };
var ROE_MAX = 30, ROE_LIMIT = 60;

function roeLoad() {
  if (ROE.list || ROE.loading) return;
  ROE.loading = true;
  api('/api/roe/list').then(function (r) { return r.json(); }).then(function (j) {
    ROE.loading = false;
    if (!j.list || !j.list.length) return;      // the PC hasn't found Windower's res folder yet: try again later
    ROE.list = j.list; ROE.by = {}; ROE.cats = j.cats || null;     // categories: mogwatch_web_roecat.js
    j.list.forEach(function (o) { ROE.by[o[0]] = o; });
    ROE.sig = ''; renderRoe(true);
  }).catch(function () { ROE.loading = false; });
}
function roeNum(v) { return Number(v || 0).toLocaleString('en-US'); }
function roeName(id) { var o = ROE.by[id]; return o ? o[1] : 'Objective #' + id; }
// 'Done: undertake objective #77' -> 'Done: undertake "Vanquish One Enemy"' (cmds.js)
function roeNames(text) {
  return String(text || '').replace(/objective #(\d+)/g, function (_m, id) { return ROE.by[id] ? '“' + ROE.by[id][1] + '”' : _m; });
}
function roeState() {
  var r = (S.payload || {}).roe;
  if (!r) return { known: false, active: [], limited: null, done: null, goals: {} };
  var pair = function (s) { var p = String(s).split(':'); return [Number(p[0]), Number(p[1])]; };
  return { known: !!r.known, active: String(r.a || '').split(' ').filter(function (s) { return s; }).map(pair),
           limited: r.lt ? pair(r.lt) : null, done: r.done || null, goals: roeGoals(r.g) };
}
function roeGoals(g) {
  var out = {};
  String(g || '').split(' ').forEach(function (s) { var p = s.split(':'); if (p.length === 2) out[p[0]] = Number(p[1]); });
  return out;
}
function roeDone(st, id) {
  var part = st.done && st.done[Math.floor(id / 1024)];
  if (!part) return null;
  var b = Math.floor((id % 1024) / 8);
  return !!(parseInt(part.substr(b * 2, 2), 16) >> (id % 8) & 1);
}
function roeMatch(id, words) {
  if (!words.length) return true;
  var o = ROE.by[id], hay = (o ? o[1] + ' ' + o[4] + ' ' + o[6] : 'objective #' + id).toLowerCase();
  return words.every(function (w) { return hay.indexOf(w) >= 0; });
}
function roeRow(id, progress, action, label, enabled, limited, st) {
  var o = ROE.by[id];
  var goal = st && st.goals[id] ? st.goals[id] : (o ? o[2] : null);
  var row = el('div', 'mrow roe-row' + (ROE.open[id] ? ' open' : ''));
  var top = el('div', 'top');
  var nm = el('span', 'nm', roeName(id));
  top.appendChild(nm);
  if (progress != null) {
    top.appendChild(el('span', 'dmg', goal ? roeNum(progress) + '/' + roeNum(goal) : roeNum(progress)));
  }
  row.appendChild(top);
  if (progress != null && goal) {
    var bar = el('div', 'share'), fill = el('i');
    fill.style.width = Math.min(100, 100 * progress / goal).toFixed(1) + '%';
    bar.appendChild(fill); row.appendChild(bar);
  }
  var sub = limited ? 'Limited-time (Unity)' : (o ? o[4] + (o[3] ? ' · repeatable' : '') : '');
  var line = el('div', 'stats');
  line.appendChild(el('span', null, sub));
  if (action) {
    var b = el('button', 'small roe-btn' + (action === 'cancel' ? ' toss' : ''), label);
    b.disabled = !enabled;
    b.onclick = function (e) {
      e.stopPropagation();
      if (action === 'cancel') roeConfirmCancel(id); else sendCmd('roe', ['accept', String(id)]);
    };
    line.appendChild(b);
  }
  row.appendChild(line);
  if (o && (o[5] || o[6])) {
    var more = el('div', 'ws', (o[6] || '') + (o[5] ? '  Rewards: ' + o[5] + '.' : ''));
    row.appendChild(more);
  }
  row.onclick = function () { ROE.open[id] = !ROE.open[id]; row.classList.toggle('open', !!ROE.open[id]); };
  return row;
}
function roeConfirmCancel(id) {
  var box = $('#sheet .box'); box.textContent = ''; box.dataset.kind = 'confirm';
  box.appendChild(el('div', 'title', 'Cancel “' + roeName(id) + '”?'));
  box.appendChild(el('div', 'sub', 'Its progress is lost.'));
  var row = el('div', 'row'), yes = el('button', 'toss', 'Cancel it'), no = el('button', null, 'Keep it');
  yes.onclick = function () { closeSheet(); sendCmd('roe', ['cancel', String(id)]); };
  no.onclick = closeSheet;
  row.appendChild(yes); row.appendChild(no); box.appendChild(row);
  $('#sheet').hidden = false; no.focus();
}
function renderRoe(force) {
  if (!paneShown('roe') && !force) return;
  roeLoad();
  var st = roeState(), q = $('#roe-q').value, on = cmdOn();
  var sig = JSON.stringify([st, q, on, !!ROE.list]);
  if (sig === ROE.sig && !force) return;
  ROE.sig = sig;
  $('#roe-count').textContent = st.known ? '  ' + st.active.length + '/' + ROE_MAX + ' objectives' : '';
  var box = $('#roe'); box.textContent = '';
  var words = q.toLowerCase().split(/\s+/).filter(function (w) { return w; });
  if (!ROE.list) box.appendChild(el('div', 'muted', 'Objective names come from Windower’s res folder on the PC; they show once MogWatch has found it.'));
  box.appendChild(el('div', 'label roe-h', 'Undertaken' + (st.known ? ' (' + st.active.length + '/' + ROE_MAX + ')' : '')));
  if (!st.known) {
    box.appendChild(el('div', 'muted', 'Waiting for the game to send your objectives: they come when you log in or zone, and whenever one makes progress. (Needs the MogWatch 1.6.0 addon.)'));
  } else {
    var any = false;
    if (st.limited && roeMatch(st.limited[0], words)) { box.appendChild(roeRow(st.limited[0], st.limited[1], null, null, false, true, st)); any = true; }
    st.active.forEach(function (a) {
      if (!roeMatch(a[0], words)) return;
      any = true;
      box.appendChild(roeRow(a[0], a[1], on ? 'cancel' : null, 'Cancel', true, false, st));
    });
    if (!any) box.appendChild(el('div', 'muted', words.length ? 'None match “' + q.trim() + '”.' : 'You haven’t undertaken any objectives.'));
  }
  box.appendChild(el('div', 'label roe-h', 'Undertake an objective'));
  var have = {};
  st.active.forEach(function (a) { have[a[0]] = true; });
  if (st.limited) have[st.limited[0]] = true;
  var full = st.known && st.active.length >= ROE_MAX, n = 0;
  if (!words.length) {
    // every objective by the game's categories (mogwatch_web_roecat.js)
    if (typeof roeCatalog === 'function' && roeCatalog(box, st, on, have, full)) return;
    box.appendChild(el('div', 'muted', 'Type in the search box to find objectives (by name or category, e.g. “subjugation”, “vanquish”, “ronfaure”).'));
    return;
  }
  if (!ROE.list) return;
  for (var i = 0; i < ROE.list.length && n < ROE_LIMIT; i++) {
    var o = ROE.list[i];
    if (have[o[0]] || !roeMatch(o[0], words)) continue;
    n++;
    var done = roeDone(st, o[0]) && !o[3];
    box.appendChild(roeRow(o[0], null, on ? 'accept' : null, done ? 'Done' : 'Accept', !done && !full));
  }
  if (!n) box.appendChild(el('div', 'muted', 'No objectives match “' + q.trim() + '”.'));
  else if (n >= ROE_LIMIT) box.appendChild(el('div', 'muted', 'Showing the first ' + ROE_LIMIT + '; type more to narrow it down.'));
}
function initRoe() {
  var q = $('#roe-q'), t = null;
  q.oninput = function () { clearTimeout(t); t = setTimeout(function () { renderRoe(true); }, 150); };
  $('#roe-x').onclick = function () { q.value = ''; renderRoe(true); };
}
