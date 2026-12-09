// MogWatch phone page: the RoE catalog, tidied (loaded by mogwatch_web.html,
// served as /roefiling.js). The same rules as the PC (mogwatch_roefiling.py),
// which already files the catalog it sends:
//
// - the limited-time challenges (the game rotates them and undertakes them
//   for you) come first, in the catalog and in Undertaken, with "Auto" in
//   place of Accept;
// - Vanabout objectives are hidden, in the catalog and in search, while
//   Vanabout isn't on (MogWatch counts it as on while you have one of them
//   undertaken).
//
// Only functions and plain values at load time: the page calls
// initRoeFiling() after initRoe().

var ROEF_LIMITED = 'Limited-time challenges', ROEF_VANABOUT = 'Vanabout';
function roefIds(name) {
  var ids = {};
  (ROE.cats || []).forEach(function (top) {
    if (top[0] === name) top[1].forEach(function (g) { g[1].forEach(function (id) { ids[id] = true; }); });
  });
  return ids;
}
function roefVanaboutOn(st) {
  var vb = roefIds(ROEF_VANABOUT);
  return (st.active || []).some(function (a) { return vb[a[0]]; }) || !!(st.limited && vb[st.limited[0]]);
}
function initRoeFiling() {
  if (typeof roeCatalog !== 'function' || roeCatalog.filed) return;
  var plainState = roeState, plainMatch = roeMatch, plainCatalog = roeCatalog;
  roeState = function () {
    var st = plainState.apply(this, arguments), auto = roefIds(ROEF_LIMITED);
    if (st && st.active && st.active.length) {
      // limited-time first (a stable sort: the game's order otherwise)
      st.active = st.active.map(function (a, i) { return [a, i]; })
        .sort(function (x, y) { return (auto[x[0][0]] ? 0 : 1) - (auto[y[0][0]] ? 0 : 1) || x[1] - y[1]; })
        .map(function (x) { return x[0]; });
    }
    return st;
  };
  roeMatch = function (id, words) {
    if (words && words.length && roefIds(ROEF_VANABOUT)[id] && !roefVanaboutOn(plainState())) return false;
    return plainMatch.apply(this, arguments);
  };
  roeCatalog = function (box, st) {
    var cats = ROE.cats, row = roeRow, auto = roefIds(ROEF_LIMITED);
    if (cats && !roefVanaboutOn(st)) ROE.cats = cats.filter(function (t) { return t[0] !== ROEF_VANABOUT; });
    roeRow = function (id, progress, action, label, enabled, limited, s) {
      if (label === 'Accept' && auto[id]) return row(id, progress, action, 'Auto', false, limited, s);
      return row.apply(this, arguments);
    };
    try { return plainCatalog.apply(this, arguments); } finally { ROE.cats = cats; roeRow = row; }
  };
  roeCatalog.filed = true;
}
