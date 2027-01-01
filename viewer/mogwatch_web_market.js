// MogWatch phone page: Craft (Synth log, Craft skills, Recipes, Bazaar sales,
// AH listings) and the AH price sheet (loaded by mogwatch_web.html, served
// as /market.js).
//
// The logs and skills are kept on the PC for each character
// (mogwatch_synthlog.py, _craftskills.py, _bazaarlog.py, _ahlistings.py) and
// arrive in each frame as S.extra.craft (mogwatch_webmarket.py). Prices,
// sales and recipes come from FFXIAH through the PC, only when you tap.
// Synth is one game command per tap (PIN, local network, game commands on).
//
// Only functions and plain values at load time: the page calls initMarket()
// once its own helpers exist.

var MK = { sig: {}, recipes: null, item: null, pick: 0, haveAsked: '', ahlAsked: 0, searchTimer: null };
function mkCraft() { return (S.extra || {}).craft || null; }
function mkGil(n) { return num(n) ? Number(n).toLocaleString('en-US') : '—'; }
function mkWhen(at) {
  if (!at) return '';
  var d = new Date(at * 1000), now = new Date();
  var hm = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  if (d.toDateString() === now.toDateString()) return hm;
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) + ' ' + hm;
}
function mkAgo(at) {
  if (!at) return '';
  var gap = Math.max(0, Date.now() / 1000 - at);
  if (gap < 3600) return Math.max(1, Math.floor(gap / 60)) + ' min ago';
  if (gap < 86400) return Math.floor(gap / 3600) + ' h ago';
  if (gap < 86400 * 60) return Math.floor(gap / 86400) + ' days ago';
  return new Date(at * 1000).toLocaleDateString();
}
function mkChanged(key, value, force) {
  var sig = JSON.stringify(value);
  if (sig === MK.sig[key] && !force) return false;
  MK.sig[key] = sig; return true;
}
// withIcon: the item's picture at the left, as in Inventory (itemIcon in /loot.js)
function mkRow(name, right, rightCls, item, withIcon) {
  var row = el('div', 'mrow'), top = el('div', 'top'), nm = el('span', 'nm', name), body = row;
  if (num(item) && item > 0) nm.onclick = function () { ahSheet(item, name.replace(/ x\d+$/, '')); };   // tap a name: AH price
  else nm.classList.add('plain');
  if (withIcon) {
    var ico = num(item) && item > 0 && item !== 0xFFFF ? itemIcon(item, 'mk-ico') : null;
    if (!ico) ico = el('span', 'mk-ico blank');
    if (num(item) && item > 0) { ico.onclick = nm.onclick; ico.style.cursor = 'pointer'; }
    row.classList.add('has-ico');
    row.appendChild(ico);
    body = el('div', 'mk-body'); row.appendChild(body); row.mkBody = body;
  }
  top.appendChild(nm);
  if (right != null) top.appendChild(el('span', 'dmg' + (rightCls ? ' ' + rightCls : ''), right));
  body.appendChild(top);
  return row;
}
function mkStats(row, parts) {
  var st = el('div', 'stats');
  parts.forEach(function (p) { if (p) st.appendChild(el('span', null, p)); });
  if (st.childNodes.length) (row.mkBody || row).appendChild(st);
}

// ------------------------------------------------------------------ pages
function renderSynthLog(force) {
  var c = mkCraft(), syn = c && c.synth, box = $('#synthlog');
  if (!mkChanged('syn', syn, force)) return;
  $('#syn-sum').textContent = syn ? syn.sum : '';
  box.textContent = '';
  if (!syn) { box.appendChild(el('div', 'muted', 'Waiting for the game…')); return; }
  if (!syn.rows.length) { box.appendChild(el('div', 'muted', 'No synths yet.')); return; }
  syn.rows.forEach(function (e) {
    var row = mkRow(e.made || e.res, e.res, e.ok ? (e.q > 0 ? 'hq' : '') : 'brk', e.it, true);
    mkStats(row, [mkWhen(e.at), e.lost ? 'Lost: ' + e.lost : '', e.su]);
    box.appendChild(row);
  });
}
function renderSkills(force) {
  var c = mkCraft(), rows = c && c.skills, box = $('#skills');
  if (!mkChanged('skills', rows, force)) return;
  box.textContent = '';
  if (!rows) { box.appendChild(el('div', 'muted', 'Waiting for the game…')); return; }
  rows.forEach(function (r) {
    var row = mkRow(r.n, r.lv == null ? '—' : (r.cap ? String(r.lv) : r.lv + '.' + r.p));
    if (r.lv != null && !r.cap) {
      var bar = el('div', 'share'), fill = el('i'); fill.style.width = (r.p * 10) + '%';
      bar.appendChild(fill); row.appendChild(bar);
    }
    mkStats(row, [r.rk, r.cap ? 'capped (rank)' : '', r.s ? 'This session +' + (r.s / 10).toFixed(1) : '']);
    box.appendChild(row);
  });
}
// renderBazaar: the Bazaar page (mogwatch_web_bazaar.js)
function renderAhList(force) {
  var c = mkCraft(), rows = c && c.ah, box = $('#ahlist');
  if (!mkChanged('ahl', rows, force)) return;
  box.textContent = '';
  if (!rows || !rows.length) { box.appendChild(el('div', 'muted', 'No listings yet: put something up, or open Sales status at an Auction House counter.')); return; }
  rows.forEach(function (l) {
    var row = mkRow(l.name + (l.n > 1 ? ' x' + l.n : ''), mkGil(l.p) + ' gil', null, l.it, true);
    mkStats(row, [l.st + (l.sold && l.buyer ? ' to ' + l.buyer : ''), l.how ? 'from ' + l.how : '', l.t ? 'Listed ' + mkWhen(l.t) : '']);
    if (l.c) row.classList.add('ahs-' + l.c);    // sold green, not sold yet yellow, didn't sell orange, returned red
    if (l.k) {     // for one the game no longer has (taken down while MogWatch wasn't looking)
      var rm = el('button', 'small ahl-rm', 'Remove from list');
      rm.onclick = function () { ahlRemove(l.k); };
      (row.mkBody || row).appendChild(rm);
    }
    box.appendChild(row);
  });
}
function ahlRemove(k) {
  $('#ahl-msg').textContent = '';
  api('/api/ahlist/remove', { char: S.char || undefined, k: k }).then(function (r) { return r.json(); })
    .then(function (j) { $('#ahl-msg').textContent = j.msg || ''; })
    .catch(function () { $('#ahl-msg').textContent = 'No connection to the PC.'; });
}
function ahlClear() {
  $('#ahl-msg').textContent = '';
  api('/api/ahlist/clear', { char: S.char || undefined }).then(function (r) { return r.json(); })
    .then(function (j) { $('#ahl-msg').textContent = j.msg || ''; })
    .catch(function () { $('#ahl-msg').textContent = 'No connection to the PC.'; });
}
function ahlRefresh() {
  MK.ahlAsked = Date.now();
  $('#ahl-msg').textContent = 'Checking FFXIAH…';
  api('/api/ahlist/refresh', { char: S.char || undefined }).then(function (r) { return r.json(); })
    .then(function (j) { $('#ahl-msg').textContent = j.msg || ''; })
    .catch(function () { $('#ahl-msg').textContent = 'No connection to the PC.'; });
}

// ------------------------------------------------------------------ recipes
function rcSearch() {
  var q = $('#rc-q').value.trim(), box = $('#recipes');
  MK.item = null; MK.recipes = null; MK.sig.rc = null;
  if (q.length < 2) { box.textContent = ''; return; }
  api('/api/recipes/search?q=' + encodeURIComponent(q)).then(function (r) { return r.json(); }).then(function (j) {
    if ($('#rc-q').value.trim() !== q || MK.item) return;
    box.textContent = '';
    if (j.error) { box.appendChild(el('div', 'muted', j.error)); return; }
    if (j.loading) { box.appendChild(el('div', 'muted', 'Reading item names on the PC…')); setTimeout(rcSearch, 1500); return; }
    if (!j.hits.length) { box.appendChild(el('div', 'muted', 'No item called “' + q + '”.')); return; }
    j.hits.forEach(function (h) {
      var b = el('button', 'mk-hit'), ic = itemIcon(h[0], 'mk-ico');
      if (ic) { ic.loading = 'lazy'; b.appendChild(ic); }
      b.appendChild(el('span', null, h[1]));
      b.onclick = function () { rcPick(h[0], h[1]); };
      box.appendChild(b);
    });
  }).catch(function () {});
}
function rcPick(id, name) {
  MK.item = [id, name]; MK.recipes = null; MK.pick = 0; MK.sig.rc = null;
  $('#rc-q').value = name;
  var box = $('#recipes'); box.textContent = '';
  box.appendChild(el('div', 'muted', 'Asking FFXIAH…'));
  api('/api/recipes/item?item=' + id).then(function (r) { return r.json(); }).then(function (j) {
    if (!MK.item || MK.item[0] !== id) return;
    MK.recipes = j.error ? { error: j.error } : j.recipes; MK.note = j.note || '';
    rcAskHave(); renderRecipe(true);
  }).catch(function () { MK.recipes = { error: 'No connection to the PC.' }; renderRecipe(true); });
}
function rcRecipe() { return Array.isArray(MK.recipes) ? MK.recipes[MK.pick] || null : null; }
function rcAskHave() {
  var r = rcRecipe(); if (!r) return;
  var ids = [r.crystal.id].concat(r.ingredients.map(function (i) { return i.id; })).filter(function (i) { return i; });
  MK.haveAsked = ids.join(',');
  api('/api/have', { char: S.char || undefined, ids: ids }).catch(function () {});
}
function renderRecipe(force) {
  if (!MK.item) return;
  var have = (mkCraft() || {}).have || {};
  if (!mkChanged('rc', [MK.recipes, MK.pick, have, cmdOn()], force)) return;
  var box = $('#recipes'); box.textContent = '';
  var title = el('div', 'label mk-title'), tic = itemIcon(MK.item[0], 'mk-ico');
  if (tic) title.appendChild(tic);
  title.appendChild(el('span', null, MK.item[1])); box.appendChild(title);
  if (!MK.recipes) { box.appendChild(el('div', 'muted', 'Asking FFXIAH…')); return; }
  if (MK.recipes.error) { box.appendChild(el('div', 'muted', MK.recipes.error)); return; }
  if (!MK.recipes.length) { box.appendChild(el('div', 'muted', 'No recipe found that makes ' + MK.item[1] + '.')); return; }
  if (MK.recipes.length > 1) {
    var sel = el('select'); sel.style.width = '100%';
    MK.recipes.forEach(function (r, i) { var o = el('option', null, (i + 1) + '. ' + r.skill); o.value = i; sel.appendChild(o); });
    sel.value = MK.pick;
    sel.onchange = function () { MK.pick = +sel.value; rcAskHave(); renderRecipe(true); };
    box.appendChild(sel);
  }
  var r = rcRecipe();
  box.appendChild(el('div', 'muted', 'Skill: ' + r.skill));
  box.appendChild(el('div', 'muted', 'Makes: ' + r.results.map(function (m) { return m.name + (m.n > 1 ? ' x' + m.n : ''); }).join(' / ')));
  if (MK.note) box.appendChild(el('div', 'muted', MK.note));
  var known = true, shop = [], total = 0, priced = true, move = [];
  [Object.assign({}, r.crystal, { n: 1 })].concat(r.ingredients).forEach(function (it) {
    var h = have[String(it.id)], line = el('div', 'mk-ing tap');
    var cls = !h ? '' : h.inv >= it.n ? 'ok' : 'miss';     // Synth takes them from the inventory only
    if (cls) line.classList.add(cls);
    var pic = itemIcon(it.id, 'mk-ico'); if (pic) line.appendChild(pic);
    line.appendChild(el('span', 'nm', (cls === 'ok' ? '✓ ' : '') + it.name + (it.n > 1 ? ' x' + it.n : '')));
    var txt = h ? h.inv + ' in inventory' + (h.all > h.inv ? ' (+' + (h.all - h.inv) + ' elsewhere)' : '') : '?';
    line.appendChild(el('span', 'have', txt + (it.median ? ' · ' + mkGil(it.median) : '')));
    line.onclick = function () { ahSheet(it.id, it.name); };
    box.appendChild(line);
    if (!h) known = false;
    else if (h.inv < it.n && h.all >= it.n) move.push(it.name);
    else if (h.all < it.n) {
      shop.push([it.name, it.n - h.all, it.median, it.id]);
      if (it.median) total += it.median * (it.n - h.all); else priced = false;
    }
  });
  if (known && shop.length) {
    box.appendChild(el('div', 'label', 'Shopping list'));
    shop.forEach(function (s) { var row = mkRow(s[0] + ' x' + s[1], s[2] ? mkGil(s[2]) + ' each' : 'no price', null, s[3], true); box.appendChild(row); });
    box.appendChild(el('div', 'xtotals', priced ? 'About ' + mkGil(total) + ' gil (FFXIAH medians)' : 'Some prices unknown'));
  }
  if (move.length) box.appendChild(el('div', 'muted', 'Move to your inventory first: ' + move.join(', ')));
  var go = el('button', 'cmd-only', 'Synth (one)');
  go.style.marginTop = '8px';
  go.onclick = function () {
    sendCmd('synth', [String(r.crystal.id), r.spec], $('#tab-recipes .cmd-msg'));
  };
  box.appendChild(go);
  box.appendChild(el('div', 'mk-credit', 'Recipes from FFXIAH.com, LandSandBoat and BG-Wiki, prices from FFXIAH.com. Each recipe needs one synthesis done by hand in game first. Tap an ingredient for its AH price.'));
}

// ------------------------------------------------------------------ AH price sheet
function ahSheet(id, name, note) {
  var box = $('#sheet .box'); box.textContent = ''; delete box.dataset.kind;
  box.appendChild(el('div', 'title', name || 'Item'));
  if (note) box.appendChild(el('div', 'sub', note));
  var tabs = el('div', 'mk-tabs'), body = el('div'), stack = false;
  var single = el('button', 'small on', 'Single'), st = el('button', 'small', 'Stack');
  tabs.appendChild(single); tabs.appendChild(st);
  box.appendChild(tabs); box.appendChild(body);
  box.appendChild(el('div', 'mk-credit', 'Prices and sales from FFXIAH.com'));
  var c = el('button', null, 'Close'); c.onclick = closeSheet; box.appendChild(c);
  function load() {
    single.classList.toggle('on', !stack); st.classList.toggle('on', stack);
    body.textContent = ''; body.appendChild(el('div', 'sub', 'Asking FFXIAH…'));
    var want = stack;
    api('/api/ahprice?item=' + id + (stack ? '&stack=1' : '')).then(function (r) { return r.json(); }).then(function (j) {
      if (want !== stack) return;
      body.textContent = '';
      if (j.stack != null && j.stack <= 1) tabs.hidden = true;
      else if (j.stack > 1) st.textContent = 'Stack (' + j.stack + ')';
      if (j.error) { body.appendChild(el('div', 'sub', j.error)); return; }
      if (j.stockText) body.appendChild(el('div', 'mk-stock', j.stockText));     // for sale now (FFXIAH's Stock row)
      body.appendChild(el('div', 'sub', 'Last ' + j.sales.length + ' ' + (stack ? 'stack' : 'single') + ' sales on ' + j.server));
      if (!j.sales.length) return;
      var t = el('table', 'mk-sales'), hr = el('tr');
      ['Price', 'When', 'Seller', 'Buyer'].forEach(function (h) { hr.appendChild(el('th', null, h)); });
      t.appendChild(hr);
      j.sales.forEach(function (s) {
        var tr = el('tr');
        tr.appendChild(el('td', 'p', mkGil(s.price)));
        tr.appendChild(el('td', null, mkAgo(s.at)));
        tr.appendChild(el('td', null, s.seller));
        tr.appendChild(el('td', null, s.buyer));
        t.appendChild(tr);
      });
      body.appendChild(t);
    }).catch(function () { body.textContent = ''; body.appendChild(el('div', 'sub', 'No connection to the PC.')); });
  }
  single.onclick = function () { stack = false; load(); };
  st.onclick = function () { stack = true; load(); };
  $('#sheet').hidden = false;
  load();
}

// ------------------------------------------------------------------ hooks
function renderMarket(force) {
  if (paneShown('synthlog')) renderSynthLog(force);
  if (paneShown('skills')) renderSkills(force);
  if (paneShown('bazaar')) renderBazaar(force);
  if (paneShown('ahlist')) renderAhList(force);
  if (paneShown('recipes')) renderRecipe(force);
}
function marketOpened(t) {
  if (t === 'synthlog') renderSynthLog(true);
  if (t === 'skills') renderSkills(true);
  if (t === 'bazaar') renderBazaar(true);
  if (t === 'recipes') renderRecipe(true);
  if (t === 'ahlist') {
    renderAhList(true);
    if (Date.now() - MK.ahlAsked > 60000) ahlRefresh();     // opening the page checks FFXIAH (at most once a minute)
  }
}
function initMarket() {
  $('#ahl-refresh').onclick = ahlRefresh;
  $('#ahl-clear').onclick = ahlClear;
  var q = $('#rc-q');
  q.oninput = function () { clearTimeout(MK.searchTimer); MK.searchTimer = setTimeout(rcSearch, 300); };
  $('#rc-x').onclick = function () { q.value = ''; MK.item = null; $('#recipes').textContent = ''; };
  // Treasure pool: an AH Price button on each item, next to Lot and Pass.
  var plainCard = lootTreasureCard;
  lootTreasureCard = function (card, top, e) {
    plainCard(card, top, e);
    if (!num(e.item) || e.item <= 0) return;
    var row = card.querySelector('.tr-act');
    var b = el('button', 'small', 'AH Price');
    b.onclick = function () { ahSheet(e.item, e.name); };
    if (row && cmdOn()) row.insertBefore(b, row.firstChild);
    else { var r2 = el('div', 'tr-act tr-ah'); r2.appendChild(b); card.appendChild(r2); }
  };
  // Inventory: "AH price" on an item's sheet; with game commands off, the sheet only has that.
  var plainSheet = itemSheet;
  itemSheet = function (name, bag, a, entry) {
    var id = entry && num(entry[2]) ? entry[2] : null;
    if (!cmdOn()) {
      plainSheet(name, bag, a, entry);          // says how to turn game commands on
      if (id) ahSheet(id, name);
      return;
    }
    plainSheet(name, bag, a, entry);
    if (id) {
      var box = $('#sheet .box'), b = el('button', null, 'AH price');
      b.onclick = function () { closeSheet(); ahSheet(id, name); };
      box.insertBefore(b, box.lastChild);
    }
  };
}
