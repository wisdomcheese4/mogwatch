// MogWatch phone page: aggro on the map and your target's weaknesses
// (1.10.0; loaded by mogwatch_web.html, served as /mobs.js).
//
// The PC looks each mob up in its mob facts (mogwatch_mobinfo.py, from the
// LandSandBoat project's data) and sends, per map dot, whether it would
// aggro you at your level, how it detects you and whether it links
// (S.extra.mobAggro), and for your target its family, weaknesses,
// resistances and immunities (S.extra.targetMob).
//
// Map: a red ring = would aggro you; a dashed amber ring = may (depends on
// its level); small letters = how it detects you (S sight, H sound, M magic,
// Sc scent, B low HP, A job abilities; a leading t = true detection, sees
// through Sneak and Invisible); a trailing + = it links. Tap a dot for the
// full line. The letters can be hidden in Settings > Map: show > Aggro
// letters (the rings stay). Only reads: nothing here goes to the game.

(function () {
  var css = document.createElement('style');
  css.textContent = '#tip div { white-space: pre-line; }' +
    '#t-mob { margin-top: 6px; font-size: 13px; display: grid; grid-template-columns: auto 1fr; gap: 2px 8px; }' +
    '#t-mob .k { color: var(--muted, #93a2cc); font-size: 11px; padding-top: 1px; }';
  document.head.appendChild(css);
})();

var AGGRO_RING = { yes: '#ff5252', maybe: '#ffb74d' };

// Called by the map for each live dot before it's drawn; returns the extra tip line.
function mapDotHook(d, q, key) {
  if (d.t !== 'mob') return '';
  var a = ((S.extra || {}).mobAggro || {})[key];
  if (!a) return '';
  var v = a[0], mark = a[1];
  if (AGGRO_RING[v]) circle(q[0], q[1], 7, null, AGGRO_RING[v], 2, v === 'maybe' ? [3, 2] : null);
  if (mark && prefs.show.marks !== false) {    // Settings > Map: show > Aggro letters (1.11.0)
    // 1.11.0: white, bold, dark outline, set off to the right of the ring
    // (radius 7) so it's readable on the tan map and never on the red ring.
    var fs = typeof FS === 'number' ? FS : 1;
    ctx.save();
    ctx.font = 'bold ' + Math.round(12 * fs) + 'px system-ui, sans-serif';
    ctx.textBaseline = 'middle'; ctx.textAlign = 'left';
    ctx.lineJoin = 'round'; ctx.lineWidth = 3.5; ctx.strokeStyle = '#0b1530';
    ctx.fillStyle = '#ffffff';
    ctx.strokeText(mark, q[0] + 11, q[1] + 2); ctx.fillText(mark, q[0] + 11, q[1] + 2);
    ctx.restore();
  }
  return a[3] || '';
}

var tmobSig = '';
function renderTargetMob() {
  var box = $('#t-mob');
  if (!box) return;
  var rows = (S.payload || {}).target ? (S.extra || {}).targetMob : null;
  var sig = JSON.stringify(rows || null);
  if (sig === tmobSig) return;
  tmobSig = sig; box.textContent = '';
  box.hidden = !rows || !rows.length;
  (rows || []).forEach(function (r) {
    box.appendChild(el('span', 'k', r[0]));
    var v = el('span', null, r[1]);
    if (r[2]) v.style.color = r[2];
    box.appendChild(v);
  });
}
