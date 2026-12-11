// MogWatch phone page: saved fights on the Damage meter (loaded by
// mogwatch_web.html, served as /fights.js). The PC saves each fight by mob
// for each character (mogwatch_fights.py); here the Show list picks the
// current meter (as always: Reset clears only that), all saved fights, a
// mob name (all its fights, or one level of it) or one fight, and Export
// downloads a CSV of the fights shown (opens in Excel or Google Sheets).
// The idea comes from Flippant's parse addon and the old kparser; the code
// is MogWatch's own.
//
// Only functions and plain values at load time: the page calls
// initFights() once its own helpers exist.

var FIGHTS = { key: 'now', rev: null, char: null, meter: null, loading: false, at: 0, timer: null };
function fightsQuery(extra) {
  return '?key=' + encodeURIComponent(FIGHTS.key) + (S.char ? '&char=' + encodeURIComponent(S.char) : '') + (extra || '');
}
function fightsFill(opts, key) {
  var sel = $('#m-show'); sel.textContent = '';
  (opts || [['now', 'Current meter (since Reset)']]).forEach(function (o) {
    var opt = document.createElement('option');
    opt.value = o[0];
    opt.textContent = String(o[1]).replace(/^ +/, function (sp) { return sp.replace(/ /g, ' '); });
    sel.appendChild(opt);
  });
  sel.value = key;
}
function fightsLoad() {
  if (FIGHTS.loading) return;
  FIGHTS.loading = true; FIGHTS.at = Date.now();
  var want = (S.extra || {}).fightsRev;
  api('/api/fights' + fightsQuery()).then(function (r) { return r.json(); }).then(function (j) {
    FIGHTS.loading = false;
    if (!j || !j.opts) return;
    FIGHTS.rev = want; FIGHTS.key = j.key; FIGHTS.meter = j.meter || null;
    fightsFill(j.opts, j.key);
    meterSig = ''; renderMeter(true);
  }).catch(function () { FIGHTS.loading = false; });
}
function fightsExport() {
  api('/api/fights/csv' + fightsQuery()).then(function (r) { return r.json(); }).then(function (j) {
    if (!j || !j.n) { alert('There are no saved fights to export here yet.'); return; }
    var url = URL.createObjectURL(new Blob([j.csv], { type: 'text/csv;charset=utf-8' }));
    var a = document.createElement('a');
    a.href = url; a.download = j.name || 'MogWatch fights.csv';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
  }).catch(function () { alert('Couldn’t export the fights.'); });
}
function initFights() {
  if (!$('#m-show') || initFights.done) return;
  initFights.done = true;
  $('#m-show').onchange = function () { FIGHTS.key = this.value; FIGHTS.meter = null; FIGHTS.rev = null; fightsLoad(); };
  $('#m-export').onclick = fightsExport;
  fightsFill(null, 'now');
  var plainRender = renderMeter;
  renderMeter = function (force) {
    if (S.char !== FIGHTS.char) { FIGHTS.char = S.char; FIGHTS.key = 'now'; FIGHTS.meter = null; FIGHTS.rev = null; fightsFill(null, 'now'); }
    var rev = (S.extra || {}).fightsRev;
    if (rev !== undefined && rev !== FIGHTS.rev && (paneShown('meter') || force)) {
      // a fight changed: the list (and a saved view) again, at most every 3 seconds while fighting
      var wait = 3000 - (Date.now() - FIGHTS.at);
      if (wait <= 0) fightsLoad();
      else if (!FIGHTS.timer) FIGHTS.timer = setTimeout(function () { FIGHTS.timer = null; renderMeter(); }, wait);
    }
    if (FIGHTS.key === 'now') return plainRender.apply(this, arguments);
    var live = S.extra.meter;
    S.extra.meter = FIGHTS.meter || { since: null, rows: [] };
    try { plainRender.call(this, force); } finally { S.extra.meter = live; }
    $('#m-since').textContent = FIGHTS.meter ? FIGHTS.meter.desc || '' : 'loading…';
  };
}
