// MogWatch phone page: Live hits (loaded by mogwatch_web.html, served as
// /livehits.js). Your own hits as bars at the top of the Damage meter tab,
// with the biggest hit and hit rate on the enemy you're fighting; and when
// one of your actions HEALS the enemy (it absorbs that element), a red
// alert over any tab until you tap it. The PC sends it all with each
// update (S.extra.liveHits, mogwatch_livehits.py).
//
// The idea of a live chart of your swings with heals in their own color
// comes from the AAEV addon ("Auto Attacks Easily Visualized", by
// darkwaffle); asked for by macy85 on FFXIAH. The code is MogWatch's own.

(function () {
  var css = document.createElement('style');
  css.textContent =
    '#lh { margin: 0 0 8px; }' +
    '#lh .lh-head { font-size: 12px; color: var(--muted, #93a2cc); margin-bottom: 2px; }' +
    '#lh .lh-chart { display: flex; align-items: stretch; height: 86px; gap: 2px; background: rgba(19,32,74,.7); border-radius: 6px; padding: 4px; }' +
    '#lh .lh-col { flex: 1; display: flex; flex-direction: column; min-width: 0; }' +
    '#lh .lh-up { flex: 3; display: flex; flex-direction: column; justify-content: flex-end; border-bottom: 1px solid #5b6584; }' +
    '#lh .lh-down { flex: 1; display: flex; flex-direction: column; justify-content: flex-start; }' +
    '#lh .lh-bar { border-radius: 2px 2px 0 0; min-height: 2px; }' +
    '#lh .lh-down .lh-bar { border-radius: 0 0 2px 2px; }' +
    '#lh .lh-stats { font-size: 12px; margin-top: 3px; }' +
    '#lh-alert { position: fixed; left: 8px; right: 8px; top: 8px; z-index: 9999; background: #d83a3a; color: #fff;' +
    ' font-weight: 700; font-size: 15px; padding: 10px 12px; border-radius: 8px; box-shadow: 0 4px 16px rgba(0,0,0,.5); }' +
    '#lh-alert small { display: block; font-weight: 400; font-size: 11px; opacity: .85; margin-top: 2px; }';
  document.head.appendChild(css);
})();

var LH_COLORS = { m: '#6ea8fe', r: '#5fd3c6', w: '#f0d27a', s: '#b48cff', a: '#7bd88f', e: '#9fd8ff', c: '#ff9f43',
                  crit: '#c9a227', pet: '#9aa7c7', heal: '#ff4d4d', miss: '#5b6584' };
var lhSig = '', lhDismissed = null;

function lhColor(b) {
  if (b.h) return LH_COLORS.heal;
  if (b.x) return LH_COLORS.miss;
  if (b.p) return LH_COLORS.pet;
  if (b.cr) return LH_COLORS.crit;
  return LH_COLORS[b.k] || LH_COLORS.m;
}

function lhBox() {
  var box = document.getElementById('lh');
  if (box) return box;
  var meter = document.getElementById('meter');
  if (!meter || !meter.parentNode) return null;
  box = document.createElement('div');
  box.id = 'lh';
  meter.parentNode.insertBefore(box, meter);
  return box;
}

function lhAlert(a) {
  var box = document.getElementById('lh-alert');
  if (!a || a.id === lhDismissed) { if (box) box.remove(); return; }
  if (!box) {
    box = document.createElement('div');
    box.id = 'lh-alert';
    box.onclick = function () { lhDismissed = box.getAttribute('data-id'); box.remove(); };
    document.body.appendChild(box);
  }
  if (box.getAttribute('data-id') === a.id) return;
  box.setAttribute('data-id', a.id);
  box.textContent = '⚠ ' + a.text;
  var s = document.createElement('small');
  s.textContent = 'Your attack healed the enemy. Tap to hide.';
  box.appendChild(s);
}

function renderLiveHits() {
  var v = (S.extra || {}).liveHits || null;
  lhAlert(v && v.alert);
  var sig = JSON.stringify(v && [v.tn, v.bars, v.stats]);
  if (sig === lhSig) return;
  lhSig = sig;
  var box = lhBox();
  if (!box) return;
  box.textContent = '';
  box.hidden = !v;
  if (!v) return;
  var head = document.createElement('div');
  head.className = 'lh-head';
  head.textContent = 'Live hits' + (v.tn ? ' on ' + v.tn : '');
  box.appendChild(head);
  var chart = document.createElement('div');
  chart.className = 'lh-chart';
  var up = 1, down = 1;
  v.bars.forEach(function (b) { if (b.h) down = Math.max(down, b.v || 0); else up = Math.max(up, b.v || 0); });
  v.bars.forEach(function (b) {
    var col = document.createElement('div'); col.className = 'lh-col';
    var u = document.createElement('div'); u.className = 'lh-up';
    var d = document.createElement('div'); d.className = 'lh-down';
    var bar = document.createElement('div'); bar.className = 'lh-bar';
    bar.style.background = lhColor(b);
    bar.title = (b.h ? 'HEALED +' : '') + (b.x ? 'miss' : (b.v || 0)) + (b.w ? ' ' + b.w : '');
    if (b.h) { bar.style.height = Math.max(4, 100 * (b.v || 0) / down) + '%'; d.appendChild(bar); }
    else { bar.style.height = (b.x ? 3 : Math.max(3, 100 * (b.v || 0) / up)) + '%'; u.appendChild(bar); }
    col.appendChild(u); col.appendChild(d); chart.appendChild(col);
  });
  box.appendChild(chart);
  if (v.stats) {
    var st = document.createElement('div');
    st.className = 'lh-stats';
    st.textContent = v.stats;
    box.appendChild(st);
  }
}
