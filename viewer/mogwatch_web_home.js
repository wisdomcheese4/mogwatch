// MogWatch phone page: the tablet front page (loaded by mogwatch_web.html,
// served as /home.js).
//
// On a tablet (and the PC's browser) a "Home" tab comes first: four panels
// side by side, and you pick the page each one shows from the box above it.
// The picks are kept on this device. Phones keep their normal layout: the
// Home tab isn't there.
//
// The panels are the pages themselves, moved into the four boxes while Home
// is open and put back when you leave it, so each page works exactly as it
// does on its own tab.
//
// The idea of a front page you lay out yourself comes from Asura.Hinox on
// FFXIAH.
//
// Only functions and plain values at load time: the page calls initHome()
// once its own helpers ($, el, GROUPS, setTab, prefs...) exist.

var HOME = { picks: [], built: false, lastPane: null };
var HOME_DEFAULT = ['map', 'party', 'treasure', 'chat'];

// Is page t on screen (its own tab, or a Home panel)?
function paneShown(t) {
  var cur = document.body.dataset.tab;
  return cur === t || (cur === 'home' && HOME.picks.indexOf(t) >= 0);
}
function homePages() {
  var out = [];
  GROUPS.forEach(function (g) { if (g[0] !== 'home') g[1].forEach(function (p) { out.push(p); }); });
  return out;
}
function homePicks() {
  var keys = homePages().map(function (p) { return p[0]; });
  var saved = Array.isArray(prefs.home) ? prefs.home : [];
  var out = [];
  for (var i = 0; i < 4; i++) {
    var k = saved[i];
    if (keys.indexOf(k) < 0 || out.indexOf(k) >= 0) k = HOME_DEFAULT.filter(function (d) { return out.indexOf(d) < 0; })[0];
    out.push(k);
  }
  return out;
}
// The message line for a result: the panel you last tapped in.
function homePaneMsg() {
  var p = HOME.lastPane;
  return p && p.querySelector('.cmd-msg');
}
function homeBuild() {
  if (HOME.built) return;
  HOME.built = true;
  var grid = el('div'); grid.id = 'home';
  for (var i = 0; i < 4; i++) {
    var cell = el('div', 'home-cell'), head = el('div', 'home-head'), sel = document.createElement('select');
    sel.setAttribute('aria-label', 'Page for panel ' + (i + 1));
    homePages().forEach(function (p) { var o = el('option', null, p[1]); o.value = p[0]; sel.appendChild(o); });
    (function (n, box) { box.onchange = function () { homePick(n, box.value); }; })(i, sel);
    head.appendChild(sel); cell.appendChild(head);
    var slot = el('div', 'home-slot'); cell.appendChild(slot);
    grid.appendChild(cell);
  }
  $('.pane-wrap').appendChild(grid);
}
function homePick(n, key) {
  var picks = homePicks(), other = picks.indexOf(key);
  if (other >= 0 && other !== n) picks[other] = picks[n];      // a page can only be in one panel: swap them
  picks[n] = key;
  prefs.home = picks; savePrefs();
  homeArrange();
}
// Put the picked pages into the four panels (and every other page back).
function homeArrange() {
  homeBuild();
  var wrap = $('.pane-wrap'), cells = $$('#home .home-cell');
  HOME.picks = homePicks();
  $$('.pane-wrap .home-slot > .pane').forEach(function (p) {
    if (HOME.picks.indexOf(p.id.replace('tab-', '')) < 0) wrap.appendChild(p);
  });
  HOME.picks.forEach(function (k, i) {
    var pane = $('#tab-' + k), slot = cells[i].querySelector('.home-slot');
    cells[i].querySelector('select').value = k;
    if (pane && pane.parentNode !== slot) slot.appendChild(pane);
  });
  HOME.picks.forEach(function (k) { paneOpened(k); });
}
function homeLeave() {
  var wrap = $('.pane-wrap');
  $$('.pane-wrap .home-slot > .pane').forEach(function (p) { wrap.appendChild(p); });
  HOME.picks = [];
}
// setTab hooks: before (phones have no Home tab) and after.
function homeBefore(t) {
  if (t === 'home' && isPhone()) return 'map';
  if (t !== 'home') homeLeave();
  return t;
}
function homeAfter(t) {
  document.body.classList.toggle('home-tab', t === 'home');
  if (t === 'home') homeArrange();
}
function initHome() {
  GROUPS.unshift(['home', [['home', 'Home']]]);
  var b = el('button', null, 'Home'); b.dataset.group = 'home';
  b.onclick = function () { setGroup('home'); };
  var tabs = $('.tabs'); tabs.insertBefore(b, tabs.firstChild);
  document.addEventListener('pointerdown', function (e) {
    var p = e.target.closest && e.target.closest('.home-slot > .pane');
    if (p) HOME.lastPane = p;
  }, true);
}
