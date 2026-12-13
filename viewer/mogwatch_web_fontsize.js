// MogWatch phone page: Settings > Text size (loaded by mogwatch_web.html,
// served as /fontsize.js).
//
// The page can't be pinch-zoomed (that would fight the map), so this makes
// its text bigger or smaller instead: every font size in the page's own
// style sheet, and in the few places the page sets one itself, is scaled by
// the chosen percent, and so is each size's line height. Boxes, bars and
// icons keep their size; the text in them grows. It's kept for this device
// only (each phone or tablet picks its own), kept every time the page
// opens until another is picked, and it changes at once. Reset goes back to
// the default size (Normal, 100%).
//
// Asked for on the FFXIAH forums by Asura.Hinox.
//
// Only functions and plain values at load time, except that the saved size
// is put on as soon as this file loads, so the page never shows at the
// wrong size first.

var FS_SIZES = [[80, '80%'], [90, '90%'], [100, 'Normal (100%)'], [115, '115%'], [130, '130%'],
                [150, '150%'], [175, '175%'], [200, '200%'], [250, '250%'], [300, '300%']];
var FS_STORE = 'mwFontSize';
var FS = 1;                 // the factor in use (the map's own labels read it)
var fsRules = null;         // [style, font size px, line height px or null] as the page set them

function fsSaved() {
  var n = parseInt(localStorage.getItem(FS_STORE), 10);
  return FS_SIZES.some(function (s) { return s[0] === n; }) ? n : 100;
}

function fsPx(v) { var m = /^(-?[\d.]+)px$/.exec(v || ''); return m ? parseFloat(m[1]) : null; }

function fsCollect() {
  // what the page set, read once (before any scaling), so sizes never compound
  var out = [];
  function walk(rules) {
    for (var i = 0; i < rules.length; i++) {
      var r = rules[i];
      if (r.cssRules && !r.style) { walk(r.cssRules); continue; }
      if (!r.style) continue;
      var f = fsPx(r.style.fontSize);
      if (f !== null) out.push([r.style, f, fsPx(r.style.lineHeight)]);
    }
  }
  for (var s = 0; s < document.styleSheets.length; s++) {
    var rules;
    try { rules = document.styleSheets[s].cssRules; } catch (e) { continue; }
    if (rules) walk(rules);
  }
  document.querySelectorAll('[style*="font-size"]').forEach(function (el) {
    var f = fsPx(el.style.fontSize);
    if (f !== null) out.push([el.style, f, fsPx(el.style.lineHeight)]);
  });
  return out;
}

function fsApply(pct) {
  if (!fsRules) fsRules = fsCollect();
  FS = pct / 100;
  // text with no size of its own follows the page's (16px)
  document.documentElement.style.fontSize = pct === 100 ? '' : (16 * FS) + 'px';
  fsRules.forEach(function (r) {
    r[0].fontSize = Math.round(r[1] * FS * 10) / 10 + 'px';
    if (r[2] !== null) r[0].lineHeight = Math.round(r[2] * FS * 10) / 10 + 'px';
  });
  document.documentElement.dataset.fs = pct;
  fsCaps();
  if (typeof dirty !== 'undefined') dirty = true;      // the map redraws its labels
  window.dispatchEvent(new Event('resize'));
}

// The bars around the pages have only a phone's width: their text grows a
// little (or not at all), so they never run off the screen. The pages
// themselves get the full size, and wrap long words instead of running off.
var FS_CAPS = [
  // [the most it grows, css]
  [1, '#bottombar button { font-size: 13px } #bottombar button .ic { font-size: 20px }'],
  [1.3, 'header { font-size: 16px } header h1 { font-size: 18px } #status { font-size: 13px }' +
        ' #strip .top { font-size: 15px } #strip .tgt { font-size: 13px } #strip .job { font-size: 13px } #strip .charsw { font-size: 15px }' +
        ' .bar { height: 18px } .bar span { font-size: 12px; line-height: 16px }' +
        ' .bars3 .bar { height: 15px } .bars3 .bar span { font-size: 11px; line-height: 13px }'],
  [1.5, '.maptools, .maptools button, .maptools select { font-size: 13px } .zoombox button { font-size: 16px }' +
        ' .subtabs button { font-size: 14px } .chatbar button { font-size: 13px } .chips button, .chipbar button { font-size: 13px } .chipbar .lbl { font-size: 12px }'],
  [1.15, '.mk-sales { font-size: 13px }']
];
function fsCaps() {
  var tag = document.getElementById('fs-caps');
  if (!tag) { tag = document.createElement('style'); tag.id = 'fs-caps'; document.head.appendChild(tag); }
  if (FS <= 1) { tag.textContent = ''; return; }
  var css = FS_CAPS.map(function (c) {
    var f = Math.min(FS, c[0]);
    return c[1].replace(/(\d+(?:\.\d+)?)px/g, function (_m, n) { return Math.round(n * f * 10) / 10 + 'px'; })
               .replace(/;/g, ' !important;').replace(/px }/g, 'px !important }');
  }).join('\n');
  // crowded rows flow onto a second line; only a word too long for a whole line is broken
  css += '\n.pane, #sheet { overflow-wrap: break-word } .pane *, #sheet * { flex-wrap: wrap }' +
         ' .subtabs, .chatbar, .chipbar { flex-wrap: nowrap !important }' +
         ' .pane select, .pane input, #sheet select, #sheet input, .pane div, #sheet div { max-width: 100%; min-width: 0 }' +
         ' .pane, .pane > *, #sheet .box, #sheet .box > * { min-width: 0; max-width: 100% }' +
         // a name that would get squeezed moves to its own line instead (whole words)
         ' .pane * > *, #sheet .box * > * { flex-basis: auto !important }' +
         ' .inv-row .b { white-space: normal; text-align: right }' +
         // the AH sales table keeps to the screen: fixed columns, a long name wraps in its own column
         ' .mk-sales { table-layout: fixed } .mk-sales td, .mk-sales th { padding-left: 2px; padding-right: 2px }' +
         ' .mk-sales th:nth-child(1) { width: 20% } .mk-sales th:nth-child(2) { width: 22% } .mk-sales th:nth-child(3), .mk-sales th:nth-child(4) { width: 29% }' +
         // a page with more than fits scrolls as a whole, and its main list keeps room to read
         '\n.pane { overflow-y: auto } .pane > * { flex-shrink: 0 }' +
         ' #chat, #battle, #meter, #timers, #treasure, #stats, #healer, #party-host, #inv-items, #tl-thread, #quick, #c-body' +
         ' { flex-shrink: 1; min-height: 45vh }';
  tag.textContent = css;
}

function initFontSize() {
  var card = document.querySelector('#opts .card'), head = card && card.querySelector('h2');
  if (!head) return;
  var label = el('div', 'label', 'Text size'); label.style.marginTop = '10px';
  var sel = el('select'); sel.id = 'o-fontsize';
  FS_SIZES.forEach(function (s) { var o = el('option', null, s[1]); o.value = s[0]; sel.appendChild(o); });
  sel.value = String(fsSaved());
  sel.onchange = function () {
    var n = parseInt(sel.value, 10);
    localStorage.setItem(FS_STORE, String(n));
    fsApply(n);
  };
  var reset = el('button', 'small', 'Reset'); reset.id = 'o-fontsize-reset';
  reset.onclick = function () {          // back to the default size
    localStorage.removeItem(FS_STORE); sel.value = '100'; fsApply(100);
  };
  var row = el('div', 'row'); row.style.marginTop = '6px'; row.appendChild(sel); row.appendChild(reset);
  var note = el('div', 'muted fs-note', 'Kept on this phone or tablet until you change it. The PC has its own, in Menu › Font size.');
  head.parentNode.insertBefore(note, head.nextSibling);
  head.parentNode.insertBefore(row, head.nextSibling);
  head.parentNode.insertBefore(label, head.nextSibling);
}

if (fsSaved() !== 100) fsApply(fsSaved());
