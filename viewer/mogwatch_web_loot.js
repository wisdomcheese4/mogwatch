// MogWatch phone page: item icons, Lot / Pass, moving items between bags and
// tossing them (loaded by mogwatch_web.html, served as /loot.js).
//
// Icons: the PC reads each item's icon from your FFXI game files once and
// hands it out as /icon/<item number>.png; an item without one just shows
// its name. Lot, Pass, Move and Toss are game commands: the PC checks the PIN
// and that this device is on the local network, and the addon checks it all
// again. One tap is one request; Lot all / Pass all go through the items
// once each. Toss always asks first. Nothing repeats or runs by itself.
//
// Only functions and plain values at load time: the page calls initLoot()
// once its own helpers ($, el, api, S...) and /cmds.js exist.

// ------------------------------------------------------------------ icons
function itemIcon(id, cls) {
  if (typeof id !== 'number' || id <= 0) return null;
  var img = document.createElement('img');
  img.className = 'ico' + (cls ? ' ' + cls : ''); img.alt = ''; img.decoding = 'async';
  img.width = img.height = 32;
  img.onerror = function () { img.style.visibility = 'hidden'; };
  img.src = '/icon/' + id + '.png';
  return img;
}

// ------------------------------------------------------------------ treasure pool: Lot / Pass
function myName() {
  var p = S.payload || {};
  return (p.player && p.player.name) || p.charName || '';
}
function myChoice(e) {
  var me = myName().toLowerCase(), out = null;
  (e.lots || []).forEach(function (l) { if (l && l.n && l.n.toLowerCase() === me) out = l.pass ? 'pass' : 'lot'; });
  return out;
}
// Called by fillTreasure for each item: the icon before the name, and the
// Lot / Pass buttons under it.
function lootTreasureCard(card, top, e) {
  var ic = itemIcon(e.item, 'tr-ico');
  if (ic) top.insertBefore(ic, top.firstChild);
  if (typeof e.slot !== 'number') return;
  var mine = myChoice(e), row = el('div', 'tr-act cmd-only');
  [['lot', 'Lot', 'Lotted'], ['pass', 'Pass', 'Passed']].forEach(function (a) {
    var done = mine === a[0] || (a[0] === 'lot' && mine === 'pass');
    var b = el('button', 'small' + (done ? ' done' : ''), mine === a[0] ? a[2] : a[1]);
    b.disabled = done;
    if (!done) b.onclick = function () { sendCmd(a[0], [String(e.slot)]); };
    row.appendChild(b);
  });
  card.appendChild(row);
}
function lootTreasureSig() { return [cmdOn(), myName()]; }

// ------------------------------------------------------------------ inventory: Move to, Toss
var MOVE_BAGS = ['inventory', 'satchel', 'sack', 'case', 'wardrobe', 'wardrobe2', 'wardrobe3', 'wardrobe4',
  'wardrobe5', 'wardrobe6', 'wardrobe7', 'wardrobe8'];
var BAG_NAMES = { inventory: 'Inventory', satchel: 'Mog Satchel', sack: 'Mog Sack', case: 'Mog Case', wardrobe: 'Mog Wardrobe' };
for (var wi = 2; wi <= 8; wi++) BAG_NAMES['wardrobe' + wi] = 'Mog Wardrobe ' + wi;
function isWardrobe(b) { return /^wardrobe\d?$/.test(b); }
function entrySpec(entry) {
  return entry && entry.length > 5 && typeof entry[2] === 'number' && typeof entry[5] === 'number'
    ? entry[2] + ':' + entry[5] : null;
}
function moveTargets(bag, entry) {
  if (MOVE_BAGS.indexOf(bag) < 0 || !entrySpec(entry)) return [];
  var gear = String(entry[3] || '').indexOf('e') >= 0;
  var have = ((INV.data || {}).bags || []).filter(function (b) { return b.it; }).map(function (b) { return b.b; });
  return MOVE_BAGS.filter(function (k) {
    return k !== bag && have.indexOf(k) >= 0 && (gear || (!isWardrobe(k) && !isWardrobe(bag)));
  });
}
// Can this inventory row be tapped for Move or Toss?
function lootCanAct(bag, entry) { return !!entrySpec(entry) && (bag === 'inventory' || moveTargets(bag, entry).length > 0); }
// Adds Move to ... and Toss... to an item's sheet (itemSheet in /cmds.js).
function lootItemSheet(box, name, bag, entry, close) {
  var spec = entrySpec(entry);
  if (!spec) return false;
  var any = false, targets = moveTargets(bag, entry);
  if (targets.length) {
    box.appendChild(el('div', 'sub', 'Move to'));
    var grid = el('div', 'mv-grid');
    targets.forEach(function (k) {
      var through = bag !== 'inventory' && k !== 'inventory';
      var b = el('button', null, BAG_NAMES[k] + (through ? ' ⤳' : ''));
      if (through) b.title = 'Goes through your inventory';
      b.onclick = function () {
        var have = typeof entry[1] === 'number' ? entry[1] : 1;
        if (have > 1) askMoveCount(name, have, BAG_NAMES[k], function (n) { sendCmd('move', [bag, k, spec, n]); });
        else { close(); sendCmd('move', [bag, k, spec]); }
      };
      grid.appendChild(b); any = true;
    });
    box.appendChild(grid);
    if (bag !== 'inventory' && targets.some(function (k) { return k !== 'inventory'; }))
      box.appendChild(el('div', 'sub', '⤳ goes through your inventory (it needs a free slot).'));
  }
  if (bag === 'inventory' && !isFav(entry[2])) {      // favorites can't be tossed (mogwatch_web_favorites.js)
    var t = el('button', 'toss', 'Toss…'); any = true;
    t.onclick = function () { confirmToss(name, entry, spec); };
    box.appendChild(t);
  }
  return any;
}
function confirmToss(name, entry, spec) {
  var box = $('#sheet .box'); box.textContent = ''; box.dataset.kind = 'confirm';
  var n = typeof entry[1] === 'number' && entry[1] > 1 ? ' ×' + entry[1] : '';
  box.appendChild(el('div', 'title', 'Toss ' + name + n + '?'));
  box.appendChild(el('div', 'sub', 'It’s dropped for good and can’t be got back.'));
  var row = el('div', 'row'), yes = el('button', 'toss', 'Toss'), no = el('button', null, 'Keep it');
  yes.onclick = function () { closeSheet(); sendCmd('toss', ['inventory', spec]); };
  no.onclick = closeSheet;
  row.appendChild(yes); row.appendChild(no); box.appendChild(row);
  $('#sheet').hidden = false; no.focus();
}

function initLoot() {
  $('#tr-lotall').onclick = function () { sendCmd('lot', ['all']); };
  $('#tr-passall').onclick = function () { sendCmd('pass', ['all']); };
}
