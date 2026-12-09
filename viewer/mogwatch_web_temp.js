// MogWatch phone page: temporary items in Loot > Inventory (loaded by
// mogwatch_web.html, served as /temp.js).
//
// Temporary items have a bag of their own that doesn't use your inventory's
// slots, so they're listed apart, at the top, in orange (gold stays for
// your own usable and equippable items), and never counted in a bag's
// used/free. Each one you can use has a Use button: one tap, one /item
// (a game command: PIN and local network). Tap the row for the rest
// (Add to quick use, favorites). The PC sends them with the bags
// (mogwatch_tempitems.py; the addon's modules/tempitems.lua).
//
// Only functions at load time: renderInventory() calls tempSection().

function tempItems() { return ((INV.data || {}).temp || []).filter(function (e) { return e && e.length >= 2; }); }
function tempUsable(e) { return String(e[3] || '').indexOf('u') >= 0 && typeof e[2] === 'number'; }
// Adds the section to the list box; returns how many rows it showed.
function tempSection(box, q, bag) {
  if (!q && bag && bag !== 'inventory') return 0;
  var list = tempItems().filter(function (e) { return !q || String(e[0]).toLowerCase().indexOf(q) >= 0; });
  if (!list.length) return 0;
  box.appendChild(el('div', 'inv-head', 'Temporary items · not in your bag slots'));
  list.forEach(function (e) {
    var name = String(e[0]), acts = itemActs(e);
    var row = el('div', 'inv-row temp tap');
    row.onclick = function () { if (acts) itemSheet(name, 'temporary', acts, e); };
    row.appendChild(favMark(e));
    var ic = itemIcon(e[2]); if (ic) row.appendChild(ic);
    row.appendChild(el('span', 'n', name));
    row.appendChild(el('span', 'c', e[1] > 1 ? '×' + e[1] : ''));
    if (tempUsable(e)) {
      var use = el('button', 'small temp-use', 'Use');
      use.disabled = !cmdOn();
      use.onclick = function (ev) { ev.stopPropagation(); sendCmd('use', ['temporary', String(e[2])]); };
      row.appendChild(use);
    }
    box.appendChild(row);
  });
  return list.length;
}
