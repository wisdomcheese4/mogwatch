// MogWatch phone page: your bazaar (loaded by mogwatch_web.html, served as
// /bazaar.js).
//
// Loot > Bazaar sales has two parts. For sale: what's in your bazaar now
// (from your inventory); tap one to change its price or take it out. Sold:
// one row per item and price with how many sold and the gil it made, the
// list's total, and Clear sold. In Loot > Inventory, an item's sheet has
// Bazaar…: type a price (gil each) and tap Set. An item in another bag goes
// to your inventory first and is priced there, all from that one tap
// (modules/bazaarcmd.lua). Setting a price is a game command: the PC checks
// the PIN and sends it once. Clear sold only changes MogWatch's own list.

function bzData() { var c = mkCraft(); return c && c.bazaar; }
function bzPrice(entry) { return entry && typeof entry[6] === 'number' && entry[6] > 0 ? entry[6] : 0; }
function bzCanFrom(bag) { return bag === 'inventory' || moveBags().indexOf(bag) >= 0; }

// The price sheet: Set (and Take out, for an item already in your bazaar).
function bazaarSheet(name, bag, spec, have, now) {
  var box = $('#sheet .box'); box.textContent = ''; box.dataset.kind = 'confirm';
  var what = name + (have > 1 ? ' ×' + have : '');
  box.appendChild(el('div', 'title', now ? 'Change the price of ' + what : 'Put ' + what + ' in your bazaar'));
  box.appendChild(el('div', 'sub', 'Price for each one, in gil.' + (bag === 'inventory' ? ''
    : ' It goes to your inventory first (only your inventory can be in a bazaar).')));
  var row = el('div', 'row mv-count');
  var input = el('input'); input.type = 'text'; input.inputMode = 'numeric'; input.id = 'bz-price';
  input.value = now ? mkGil(now) : ''; input.placeholder = 'gil each'; input.style.width = '9em';
  var set = el('button', null, 'Set price'); set.id = 'bz-set';
  row.appendChild(input); row.appendChild(el('span', 'sub', 'gil')); row.appendChild(set);
  box.appendChild(row);
  var note = el('div', 'sub mv-note', ''); box.appendChild(note);
  var row2 = el('div', 'row');
  if (now) {
    var out = el('button', 'toss', 'Take out of bazaar'); out.id = 'bz-out';
    out.onclick = function () { closeSheet(); sendCmd('bazaar', [bag, spec, '0']); };
    row2.appendChild(out);
  }
  var no = el('button', null, 'Cancel'); no.onclick = closeSheet; row2.appendChild(no);
  box.appendChild(row2);
  set.onclick = function () {
    var t = String(input.value).replace(/[\s,]/g, ''), n = /^\d{1,9}$/.test(t) ? parseInt(t, 10) : 0;
    if (n < 1) { note.textContent = 'Type a price from 1 to 999,999,999 gil.'; return; }
    closeSheet(); sendCmd('bazaar', [bag, spec, String(n)]);
  };
  input.onkeydown = function (e) { if (e.key === 'Enter') set.onclick(); };
  $('#sheet').hidden = false; input.focus(); input.select();
}

// Adds Bazaar… to an item's sheet (wraps lootItemSheet: mogwatch_web_loot.js).
function bazaarItemButton(box, name, bag, entry) {
  var spec = entrySpec(entry);
  if (!spec || !bzCanFrom(bag)) return false;
  var now = bag === 'inventory' ? bzPrice(entry) : 0;
  var have = typeof entry[1] === 'number' ? entry[1] : 1;
  if (isFav(favEntryId(entry))) {        // a favorite can't be sold; one already in the bazaar can only come out
    if (!now) return false;
    var o = el('button', null, 'Take out of bazaar (' + mkGil(now) + ' gil each)'); o.id = 'bz-fav-out';
    o.onclick = function () { closeSheet(); sendCmd('bazaar', [bag, spec, '0']); };
    box.appendChild(o);
    return true;
  }
  var b = el('button', null, now ? 'Bazaar: ' + mkGil(now) + ' gil each (change…)' : 'Bazaar…');
  b.onclick = function () { bazaarSheet(name, bag, spec, have, now); };
  box.appendChild(b);
  return true;
}

// MogWatch's own bazaar mark (a tied coin pouch), drawn where the favorite star goes.
var BZ_BAG = '<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M8.3 1.3 12.2 2.9 16 1.3l3.8 1.6 3.9-1.6-4.5 8.3h-6.4z" fill="#d6a056" stroke="#5c3a1a" stroke-width="1.6" stroke-linejoin="round"/>' +
  '<ellipse cx="16" cy="20.2" rx="12.8" ry="10.6" fill="#d6a056" stroke="#5c3a1a" stroke-width="2.2"/>' +
  '<rect x="9.6" y="7.4" width="12.8" height="3.8" rx="1.6" fill="#f0ce5c" stroke="#5c3a1a" stroke-width="1.6"/>' +
  '<text x="16" y="25.4" text-anchor="middle" font-size="13" font-weight="bold" font-family="Georgia,serif" fill="#5c3a1a">G</text></svg>';
function bzMark(entry) {
  var s = el('span', 'fav-star bz-bag'); s.innerHTML = BZ_BAG; s.title = 'In your bazaar: ' + mkGil(bzPrice(entry)) + ' gil each';
  return s;
}

function bazaarClear() {
  var box = $('#sheet .box'); box.textContent = ''; box.dataset.kind = 'confirm';
  box.appendChild(el('div', 'title', 'Clear the sold list?'));
  box.appendChild(el('div', 'sub', 'Its total starts again from 0. What’s for sale stays.'));
  var row = el('div', 'row'), yes = el('button', 'toss', 'Clear'), no = el('button', null, 'Keep it');
  yes.id = 'bz-clear-yes';
  yes.onclick = function () {
    closeSheet();
    api('/api/bazaar/clear', { char: S.char || undefined }).then(function (r) { return r.json(); })
      .then(function (j) { $('#baz-msg').textContent = j.msg || ''; })
      .catch(function () { $('#baz-msg').textContent = 'No connection to the PC.'; });
  };
  no.onclick = closeSheet;
  row.appendChild(yes); row.appendChild(no); box.appendChild(row);
  $('#sheet').hidden = false; no.focus();
}

function renderBazaar(force) {
  var b = bzData(), box = $('#bazaar');
  if (!mkChanged('baz', [b, cmdOn()], force)) return;
  $('#baz-sum').textContent = b ? 'This session ' + mkGil(b.session) + ' gil' : '';
  box.textContent = '';
  if (!b) { box.appendChild(el('div', 'muted', 'Waiting for the game…')); return; }
  var sale = b.sale || [];
  var worth = sale.reduce(function (t, r) { return t + r.p * r.n; }, 0);
  box.appendChild(el('div', 'q-head bz-head', 'For sale (' + sale.length + ')' + (sale.length ? ' · ' + mkGil(worth) + ' gil' : '')));
  if (b.sale == null) box.appendChild(el('div', 'muted', 'Waiting for your inventory…'));
  else if (!sale.length) box.appendChild(el('div', 'muted', 'Nothing in your bazaar. Put items in from Inventory: tap an item, then Bazaar….'));
  sale.forEach(function (r) {
    var row = mkRow(r.name + (r.n > 1 ? ' x' + r.n : ''), mkGil(r.p) + ' gil', null, r.it, true);
    row.classList.add('bz-sale');
    mkStats(row, ['each', r.n > 1 ? mkGil(r.p * r.n) + ' for all' : '']);
    var acts = el('button', 'small', 'Change'); acts.style.marginLeft = 'auto';
    acts.onclick = function () {
      if (!cmdOn()) { cmdShow('Turn on game commands on the PC (Menu > Game commands) to change your bazaar.', false); return; }
      bazaarSheet(r.name, 'inventory', r.spec, r.n, r.p);
    };
    row.appendChild(acts);
    box.appendChild(row);
  });
  var head = el('div', 'q-head bz-head bz-sold-head', 'Sold (' + (b.soldN || 0) + ')' + (b.sold && b.sold.length ? ' · ' + mkGil(b.soldTotal) + ' gil total' : ''));
  box.appendChild(head);
  if (!b.sold || !b.sold.length) { box.appendChild(el('div', 'muted', 'Nothing sold yet.')); return; }
  b.sold.forEach(function (g) {
    var row = mkRow(g.name + ' ×' + g.n, g.g == null ? '?' : mkGil(g.g) + ' gil', 'hq', g.it, true);
    row.classList.add('bz-sold');
    mkStats(row, [g.p ? mkGil(g.p) + ' each' : 'price unknown', g.at ? 'last ' + mkWhen(g.at) : '', g.by ? 'to ' + g.by : '']);
    box.appendChild(row);
  });
}

function initBazaar() {
  $('#baz-clear').onclick = bazaarClear;
  var star = favMark;      // inventory rows: the bazaar bag instead of the star for what's in your bazaar
  favMark = function (entry, bag) { return bag === 'inventory' && bzPrice(entry) ? bzMark(entry) : star(entry); };
  var inner = lootItemSheet;
  lootItemSheet = function (box, name, bag, entry, close) {
    var any = inner(box, name, bag, entry, close);
    return bazaarItemButton(box, name, bag, entry) || any;
  };
}
