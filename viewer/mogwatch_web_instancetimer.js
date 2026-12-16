// MogWatch phone page: Instance timer (1.11.0; loaded by mogwatch_web.html,
// served as /instancetimer.js). A big countdown of the time left in
// Dynamis, Sortie, Odyssey and Ambuscade across the top of every tab, from
// the game's own timer or time messages (modules/instancetimer.lua, through the PC:
// mogwatch_instancetimer.py). It counts down here between updates.

(function () {
  var css = document.createElement('style');
  css.textContent =
    '#itm { display: flex; align-items: baseline; gap: 10px; justify-content: center; padding: 4px 10px; margin: 0 0 6px;' +
    ' background: rgba(19,32,74,.9); border: 1px solid #c9a227; border-radius: 6px; }' +
    '#itm .k { font-size: 14px; font-weight: 700; color: var(--muted, #93a2cc); }' +
    '#itm .t { font-size: 34px; font-weight: 800; color: #f0d27a; font-variant-numeric: tabular-nums; line-height: 1.1; }' +
    '#itm .t.warn { color: #ff4d4d; }' +
    '#itm .l { font-size: 13px; color: var(--muted, #93a2cc); }';
  document.head.appendChild(css);
})();

var itmEnd = null, itmKind = '', itmTimer = null;

function itmText(secs) {
  secs = Math.max(0, Math.ceil(secs));
  var h = Math.floor(secs / 3600), m = Math.floor(secs % 3600 / 60), s = secs % 60;
  return (h ? h + ':' + (m < 10 ? '0' : '') + m : m) + ':' + (s < 10 ? '0' : '') + s;
}

function itmBox() {
  var box = document.getElementById('itm');
  if (box) return box;
  var main = document.querySelector('main');
  if (!main) return null;
  box = el('div');
  box.id = 'itm';
  box.hidden = true;
  box.innerHTML = '<span class="k"></span><span class="t"></span><span class="l">left</span>';
  main.insertBefore(box, main.firstChild);
  return box;
}

function itmDraw() {
  var box = itmBox();
  if (!box) return;
  if (itmEnd === null) { box.hidden = true; return; }
  var left = (itmEnd - Date.now()) / 1000;
  box.hidden = false;
  box.querySelector('.k').textContent = itmKind;
  var t = box.querySelector('.t');
  t.textContent = itmText(left);
  t.className = 't' + (left < 300 ? ' warn' : '');
}

function renderInstanceTimer() {
  var v = (S.extra || {}).instTimer || null;
  if (v && typeof v.left === 'number') {
    var end = Date.now() + v.left * 1000;
    // small differences are just the update's own delay: keep it smooth
    if (itmEnd === null || Math.abs(end - itmEnd) > 1500 || v.kind !== itmKind) itmEnd = end;
    itmKind = v.kind || 'Time left';
  } else {
    itmEnd = null;
  }
  if (!itmTimer) itmTimer = setInterval(itmDraw, 250);
  itmDraw();
}
