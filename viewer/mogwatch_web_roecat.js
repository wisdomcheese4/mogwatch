// MogWatch phone page: the full Records of Eminence catalog (loaded by
// mogwatch_web.html, served as /roecat.js).
//
// With the search box empty, RoE > Records of Eminence lists every
// objective under the game's own categories (Tutorial, Combat (Wide Area),
// ... Other) and their groups, in the game's order. Tap a category, then a
// group; each objective has Accept (one tap, one request), Done for one
// you've finished that can't be repeated, or its progress if you've
// undertaken it. The categories come from Windower's res folder, read on
// the PC (mogwatch_roecatalog.py) and fetched with the objective list.
//
// Only functions and plain values at load time: renderRoe() (in /roe.js)
// calls roeCatalog().

var ROECAT_OPEN = {};
function roeFold(text, count, level, key) {
  var open = !!ROECAT_OPEN[key];
  var r = el('div', 'roe-fold l' + level + (open ? ' open' : ''));
  r.appendChild(el('span', 'arrow', open ? '▾' : '▸'));
  r.appendChild(el('span', 'nm', text));
  r.appendChild(el('span', 'c', Number(count).toLocaleString('en-US')));
  r.onclick = function () { ROECAT_OPEN[key] = !ROECAT_OPEN[key]; renderRoe(true); };
  return r;
}
// Adds the catalog to the box; false when there's none (no res folder yet).
function roeCatalog(box, st, on, have, full) {
  var cats = ROE.cats;
  if (!cats || !cats.length || !ROE.list) return false;
  box.appendChild(el('div', 'muted', 'Every objective, by the game’s categories. Tap one to open it, or search above.'));
  var progress = {};
  st.active.forEach(function (a) { progress[a[0]] = a[1]; });
  if (st.limited) progress[st.limited[0]] = st.limited[1];
  cats.forEach(function (top) {
    var tkey = 'c|' + top[0], n = 0;
    top[1].forEach(function (g) { n += g[1].length; });
    box.appendChild(roeFold(top[0], n, 0, tkey));
    if (!ROECAT_OPEN[tkey]) return;
    top[1].forEach(function (g) {
      var gkey = 'g|' + top[0] + '|' + g[0];
      box.appendChild(roeFold(g[0], g[1].length, 1, gkey));
      if (!ROECAT_OPEN[gkey]) return;
      g[1].forEach(function (id) {
        var o = ROE.by[id];
        if (!o) return;
        if (have[id]) { box.appendChild(roeRow(id, progress[id], null, null, false, false, st)); return; }
        var done = roeDone(st, id) && !o[3];
        box.appendChild(roeRow(id, null, on ? 'accept' : null, done ? 'Done' : 'Accept', !done && !full, false, st));
      });
    });
  });
  return true;
}
