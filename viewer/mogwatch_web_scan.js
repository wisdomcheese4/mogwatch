// MogWatch phone page: the Widescan button on the map, and the results list
// (loaded by mogwatch_web.html, served as /scan.js).
//
// Widescan asks the game for one widescan, like its own Widescan menu. It's a
// game command (PIN, local network only), and it never scans again by
// itself. The results show on the map as rings, and in a list (List button):
// name, hex ID, level and how far away, nearest first. The list also shows scans you
// do in the game yourself.
//
// Only functions and plain values at load time: the page calls initScan()
// once its own helpers exist.

var WS_KINDS = { 0: '', 1: '', 2: 'enemy' };
// A mob's hex ID as players write it: its zone index in hex, like 0C7 ('' when unknown).
function wsHex(i) {
  if (typeof i !== 'number' || i < 0 || i % 1) return '';
  var h = i.toString(16).toUpperCase();
  return h.length < 3 ? ('00' + h).slice(-3) : h;
}
// Only while Hex ID is ticked (Settings > Map: show), as on the PC. Suggested by Quetzalcoatl.Mrsnafu.
function wsHexOn(i) { return prefs.show.hex ? wsHex(i) : ''; }
var wsAsked = 0;
function wsRows(q) {
  var p = S.payload || {}, ws = p.widescan, me = p.player || {};
  var mx = typeof me.locationX === 'number' ? me.locationX : null, my = typeof me.locationY === 'number' ? me.locationY : null;
  q = (q || '').trim().toLowerCase();
  var out = ((ws && ws.d) || []).filter(function (e) { return e && (!q || String(e.n || '?').toLowerCase().indexOf(q) >= 0); })
    .map(function (e) {
      var d = mx !== null && typeof e.x === 'number' ? Math.hypot(e.x - mx, e.y - my) : null;
      return { n: String(e.n || '?'), h: wsHexOn(e.i), l: e.l > 0 ? e.l : '', d: d, k: WS_KINDS[e.k] || '' };
    });
  out.sort(function (a, b) { return (a.d === null) - (b.d === null) || (a.d || 0) - (b.d || 0) || (a.n < b.n ? -1 : 1); });
  return out;
}
var wsSig = '';
function wsFill() {
  var box = $('#sheet .box');
  if ($('#sheet').hidden || box.dataset.kind !== 'ws') return;
  var ws = (S.payload || {}).widescan, list = box.querySelector('.ws-list'), q = box.querySelector('input').value;
  var rows = wsRows(q), head = box.querySelector('.title');
  var age = ws && typeof ws.s === 'number' ? ws.s : null;
  head.textContent = ws ? 'Widescan · ' + (ws.d || []).length + ' found · ' + (age < 60 ? age + 's' : Math.floor(age / 60) + 'm') + ' ago'
    : (performance.now() - wsAsked < 10000 ? 'Widescan · scanning…' : 'Widescan');
  var sig = JSON.stringify([rows.map(function (r) { return [r.n, r.h, r.l, r.d === null ? null : Math.round(r.d)]; }), !!ws]);
  if (sig === wsSig) return;
  wsSig = sig; list.textContent = '';
  if (!ws) list.appendChild(el('div', 'muted', 'No widescan results. Press Widescan (or scan in the game).'));
  rows.forEach(function (r) {
    var row = el('div', 'ws-row' + (r.k ? ' ' + r.k : ''));
    var n = row.appendChild(el('span', 'n', r.n));
    if (r.h) n.appendChild(el('span', 'hx', r.h));    // the hex ID, just after the name
    row.appendChild(el('span', 'l', r.l ? 'Lv.' + r.l : ''));
    row.appendChild(el('span', 'd', r.d === null ? '' : Math.round(r.d) + ' y'));
    list.appendChild(row);
  });
}
function wsOpen() {
  var box = $('#sheet .box'); box.textContent = ''; box.dataset.kind = 'ws';
  box.appendChild(el('div', 'title', 'Widescan'));
  var q = el('input'); q.type = 'search'; q.placeholder = 'Find a name'; q.autocomplete = 'off'; q.className = 'ws-q';
  q.oninput = function () { wsSig = ''; wsFill(); };
  box.appendChild(q);
  box.appendChild(el('div', 'ws-list'));
  box.appendChild(el('div', 'sub', 'Nearest first. The rings on the map show where each one was when scanned.'));
  var c = el('button', null, 'Close'); c.onclick = closeSheet; box.appendChild(c);
  wsSig = ''; $('#sheet').hidden = false; wsFill();
}
function initScan() {
  var tools = $('#tab-map .maptools'), watch = $('#m-watch');
  var scan = el('button', 'small cmd-only', 'Widescan'); scan.id = 'm-scan';
  var list = el('button', 'small', 'List'); list.id = 'm-wslist';
  tools.insertBefore(scan, watch); tools.insertBefore(list, watch);
  var msg = el('div', 'cmd-msg'); msg.id = 'm-cmdmsg'; tools.parentNode.insertBefore(msg, tools.nextSibling);
  scan.onclick = function () {
    prefs.show.ws = true; savePrefs();
    var cb = document.querySelector('[data-show=ws]'); if (cb) cb.checked = true;
    wsAsked = performance.now();
    sendCmd('widescan', [], msg);   // the list opens only from List
  };
  list.onclick = wsOpen;
  setInterval(wsFill, 1000);
}
