// MogWatch phone page: RoE "Hide done" (loaded by mogwatch_web.html, served
// as /roehide.js). The same switch as the PC (mogwatch_roehide.py), saved on
// the PC for each character, so turning it on here turns it on there too.
//
// While it's on, objectives the game says you've finished that can't be
// repeated (the ones showing Done) leave the category lists; the search box
// still finds them, and repeatable objectives never hide. Done is only what
// the game sent this session, never saved: an objective the game hands back
// (monthly reset, an update) shows Accept again and comes back at once.
//
// Only functions and plain values at load time: the page calls
// initRoeHide() after initRoeFiling().

var ROEH = { local: null, last: null };
function roehOn() {
  var pc = !!(S.extra || {}).roeHide;
  if (ROEH.local !== null && ROEH.local === pc) ROEH.local = null;      // the PC has it now
  return ROEH.local !== null ? ROEH.local : pc;
}
function roehHides(id, st, have) {
  var o = ROE.by[id];
  return roeDone(st, id) === true && !(o && o[3]) && !(have && have[id]);
}
function initRoeHide() {
  var cb = $('#roe-hide');
  if (!cb || typeof roeCatalog !== 'function' || initRoeHide.done) return;
  initRoeHide.done = true;
  cb.onchange = function () {
    ROEH.local = cb.checked;
    api('/api/roe/hidedone', { char: S.char || undefined, on: cb.checked })
      .catch(function () { ROEH.local = null; renderRoe(true); });
    renderRoe(true);
  };
  var plainCatalog = roeCatalog, plainRender = renderRoe;
  roeCatalog = function (box, st, on, have) {
    var cats = ROE.cats;
    if (!roehOn() || !cats || !cats.length) return plainCatalog.apply(this, arguments);
    var left = cats.map(function (top) {
      return [top[0], top[1].map(function (g) {
        return [g[0], g[1].filter(function (id) { return !roehHides(id, st, have); })];
      }).filter(function (g) { return g[1].length; })];
    }).filter(function (t) { return t[1].length; });
    if (!left.length) {
      box.appendChild(el('div', 'muted', 'Every objective you can still do is done. Search above still finds the finished ones.'));
      return true;
    }
    ROE.cats = left;
    try { return plainCatalog.apply(this, arguments); } finally { ROE.cats = cats; }
  };
  renderRoe = function (force) {
    var on = roehOn();
    cb.checked = on;
    if (on !== ROEH.last) { ROEH.last = on; force = true; }
    return plainRender.call(this, force);
  };
}
