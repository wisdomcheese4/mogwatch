// MogWatch phone page: EXP tracker, Battle > EXP (loaded by mogwatch_web.html,
// served as /exp.js).
//
// Experience, limit, merit, capacity and job points gained and per hour,
// worked out on the PC (mogwatch_exp.py) from the game's own "gains ...
// points" messages. Reset starts it again from now, on the PC too.
//
// Only functions and plain values at load time: the page calls initExp()
// once its own helpers ($, el, api, S...) exist.

var expSig = '';
function expNum(v) { return Number(v || 0).toLocaleString('en-US'); }
function expElapsed(s) {
  var m = Math.floor((s || 0) / 60);
  return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + ('0' + (m % 60)).slice(-2) + ' min';
}
function renderExp(force) {
  if (!paneShown('exp') && !force) return;
  var x = (S.extra || {}).exp, box = $('#exp');
  var sig = JSON.stringify(x) + Math.floor(Date.now() / 60000);
  if (sig === expSig && !force) return;
  expSig = sig;
  box.textContent = '';
  if (!x || !x.active) {
    $('#x-since').textContent = '';
    box.appendChild(el('div', 'muted', 'Waiting for the game. (The EXP tracker needs the MogWatch 1.6.0 addon.)'));
    return;
  }
  var since = x.since ? new Date(x.since * 1000) : null;
  $('#x-since').textContent = since ? '  since ' + ('0' + since.getHours()).slice(-2) + ':' + ('0' + since.getMinutes()).slice(-2)
    + ' (' + expElapsed(x.elapsed) + ')' : '';
  (x.rows || []).forEach(function (r) {
    var row = el('div', 'mrow xrow');
    var top = el('div', 'top');
    top.appendChild(el('span', 'nm', r[1]));
    top.appendChild(el('span', 'dmg', expNum(r[2])));
    row.appendChild(top);
    var stats = el('div', 'stats');
    var ph = el('span', null, 'Per hour '); ph.appendChild(el('b', null, expNum(r[3])));
    stats.appendChild(ph);
    row.appendChild(stats);
    box.appendChild(row);
  });
  var parts = [];
  if (x.meritTotal != null) parts.push('Merit points: ' + expNum(x.meritTotal));
  if (x.jpTotal != null) parts.push('Job points: ' + expNum(x.jpTotal));
  if (x.chain) parts.push('Chain #' + x.chain);
  if (parts.length) box.appendChild(el('div', 'xtotals', parts.join('  ·  ')));
}
function initExp() {
  $('#x-reset').onclick = function () {
    if (!confirm('Reset the EXP tracker? It starts again from now, on the PC too.')) return;
    api('/api/exp/reset', { char: S.char || undefined }).then(function () { expSig = ''; }).catch(function () {});
  };
  setInterval(function () { renderExp(false); }, 30000);
}
