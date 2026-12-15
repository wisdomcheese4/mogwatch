// MogWatch phone page: Auto loot / pass and Auto toss (1.10.0; loaded by
// mogwatch_web.html, served as /autoloot.js). Suggested by Row75 (GitHub
// issue #1).
//
// Loot > Treasure pool > "Auto loot / pass": the loot list on top, the pass
// list below. Loot > Inventory > "Auto toss": its own list. Per character,
// with each item's picture; add items from your inventory, the Counter or
// the Treasure pool; tap ✕ to take one off. Saved sets keep the lists under
// a name (Load, Save as…, Delete, Clear lists). Saving over a name asks
// first; taking an item off a list never changes a saved set.
//
// Turning one on asks first, then goes to the game as a game command (PIN).
// In game the addon lots / passes once on each listed item that drops into
// the treasure pool, or drops every toss-list item in the Inventory bag (only
// that bag). Lists live on the PC (mogwatch_autoloot.py).

var AL = { open: null, sig: '' };
var AL_TITLE = { loot: 'Auto loot / pass', toss: 'Auto toss' };

function alData() { return (S.extra || {}).autoLists || null; }
function alOn(group) { var d = alData(); return !!(d && (group === 'loot' ? d.on : d.tossOn)); }

function alStatus(group) {
  var d = alData(); if (!d) return '';
  if (group === 'loot') return d.on ? 'ON (' + d.loot.length + ' lot, ' + d['pass'].length + ' pass)' : 'off';
  return d.tossOn ? 'ON (' + d.toss.length + ' items)' : 'off';
}

// Called with every frame: the two buttons, and the open screen kept current.
function renderAutoLists() {
  [['loot', '#auto-loot-row'], ['toss', '#auto-toss-row']].forEach(function (g) {
    var row = $(g[1]); if (!row) return;
    var text = alStatus(g[0]), sig = g[0] + text;
    if (row.dataset.sig === sig) return;
    row.dataset.sig = sig; row.textContent = '';
    if (!alData()) return;
    var b = el('button', 'small', AL_TITLE[g[0]] + '…');
    b.onclick = function () { openAutoLists(g[0]); };
    var s = el('span', 'muted', text); s.style.fontSize = '12px'; s.style.marginLeft = '8px';
    if (alOn(g[0])) s.style.color = 'var(--good, #7bd88f)';
    row.appendChild(b); row.appendChild(s);
  });
  if (AL.open && !$('#sheet').hidden && $('#sheet .box').dataset.kind === 'autolists') {
    var sig2 = JSON.stringify([alData(), cmdOn()]);
    if (sig2 !== AL.sig) fillAutoLists();
  }
}

function alPost(body) {
  body.char = S.char || undefined;
  return api('/api/autolists', body).then(function (r) { return r.json(); }).then(function (j) {
    if (j.autoLists) S.extra.autoLists = j.autoLists;
    return j;
  }).catch(function () { return { ok: false, error: 'No connection to the PC.' }; });
}

function alMsg(text, ok) {
  var m = $('#al-msg'); if (!m) return;
  m.textContent = text || ''; m.style.color = ok === false ? 'var(--bad, #ff6b6b)' : ok ? 'var(--good, #7bd88f)' : '';
}

function openAutoLists(group) {
  AL.open = group;
  fillAutoLists();
  $('#sheet').hidden = false;
}

function fillAutoLists() {
  var group = AL.open, d = alData(), box = $('#sheet .box');
  if (!group || !d) return;
  AL.sig = JSON.stringify([d, cmdOn()]);
  var keepMsg = $('#al-msg') ? [$('#al-msg').textContent, $('#al-msg').style.color] : null;
  box.textContent = ''; box.dataset.kind = 'autolists';
  var head = el('div', 'row');
  head.appendChild(el('span', 'label', AL_TITLE[group]));
  var close = el('button', 'small', 'Close'); close.style.marginLeft = 'auto';
  close.onclick = function () { AL.open = null; closeSheet(); };
  head.appendChild(close); box.appendChild(head);

  // on / off
  var on = alOn(group), sw = el('div', 'row');
  var st = el('b', null, on ? 'On' : 'Off'); st.style.color = on ? 'var(--good, #7bd88f)' : '';
  sw.appendChild(st);
  var tb = el('button', 'small', !cmdOn() ? 'Game commands are off' : on ? 'Turn off' : 'Turn on…');
  tb.disabled = !cmdOn();
  tb.onclick = function () {
    if (!on && !confirm((d.confirm || {})[group] || ('Turn on ' + AL_TITLE[group].toLowerCase() + '?'))) return;
    sendCmd('autoswitch', [group, on ? 'off' : 'on'], $('#al-msg'));
  };
  sw.appendChild(tb); box.appendChild(sw);

  // saved sets
  var sets = d[group + 'Sets'] || [], sr = el('div', 'row');
  var pick = el('select'); pick.setAttribute('aria-label', 'Saved set');
  var none = el('option', null, sets.length ? '(pick a set)' : '(no saved sets)'); none.value = ''; pick.appendChild(none);
  sets.forEach(function (n) { var o = el('option', null, n); o.value = n; pick.appendChild(o); });
  if (d[group + 'Loaded'] && sets.indexOf(d[group + 'Loaded']) >= 0) pick.value = d[group + 'Loaded'];
  sr.appendChild(pick);
  var load = el('button', 'small', 'Load'), save = el('button', 'small', 'Save as…'),
      del = el('button', 'small', 'Delete'), clr = el('button', 'small', 'Clear lists');
  load.onclick = function () {
    if (!pick.value) { alMsg('Pick a saved set first.', false); return; }
    alPost({ action: 'load', group: group, set: pick.value }).then(function (j) { fillAutoLists(); alMsg(j.msg || j.error, j.ok); });
  };
  save.onclick = function () {
    var name = prompt('Name for this set (e.g. Sortie, Dynamis):', d[group + 'Loaded'] || '');
    if (!name || !name.trim()) return;
    alPost({ action: 'save', group: group, set: name.trim() }).then(function (j) {
      if (!j.ok && j.exists) {
        if (!confirm('There is a set called "' + name.trim() + '" already. Replace it with the lists on screen?')) { alMsg('Not saved.', false); return; }
        return alPost({ action: 'save', group: group, set: name.trim(), overwrite: true });
      }
      return j;
    }).then(function (j) { if (j) { fillAutoLists(); alMsg(j.msg || j.error, j.ok); } });
  };
  del.onclick = function () {
    if (!pick.value) { alMsg('Pick a saved set first.', false); return; }
    if (!confirm('Delete the saved set "' + pick.value + '"? The lists on screen stay as they are.')) return;
    alPost({ action: 'delete', group: group, set: pick.value }).then(function (j) { fillAutoLists(); alMsg(j.msg || j.error, j.ok); });
  };
  clr.onclick = function () {
    if (!confirm('Empty the ' + (group === 'loot' ? 'loot and pass lists' : 'auto toss list') + ' on screen? Saved sets are untouched.')) return;
    alPost({ action: 'clear', group: group }).then(function (j) { fillAutoLists(); alMsg(j.msg || j.error, j.ok); });
  };
  [load, save, del, clr].forEach(function (b) { sr.appendChild(b); });
  box.appendChild(sr);
  if (typeof alShareButtons === 'function') alShareButtons(box, group);     // Export / Import (autoshare.js)

  var msg = el('div', 'muted'); msg.id = 'al-msg'; msg.style.minHeight = '1.2em';
  if (keepMsg) { msg.textContent = keepMsg[0]; msg.style.color = keepMsg[1]; }
  box.appendChild(msg);
  if (typeof CMD === 'object' && CMD.box && CMD.box.id === 'al-msg') CMD.box = msg;    // answers land here

  var captions = {
    loot: ['Lot on these', 'One Lot when it drops into the treasure pool.'],
    pass: ['Pass on these', 'One Pass when it drops into the treasure pool.'],
    toss: ['Toss these', 'Dropped whenever they’re in your Inventory (that bag only), including ones you have now. Favorites are never tossed.']
  };
  (group === 'loot' ? ['loot', 'pass'] : ['toss']).forEach(function (kind) {
    var bar = el('div', 'row'); bar.style.marginTop = '8px';
    bar.appendChild(el('span', 'label', captions[kind][0] + ' (' + d[kind].length + ')'));
    var add = el('button', 'small', 'Add items…'); add.style.marginLeft = 'auto';
    add.onclick = function () { openAutoPicker(kind); };
    bar.appendChild(add); box.appendChild(bar);
    var note = el('div', 'muted', captions[kind][1]); note.style.fontSize = '12px'; box.appendChild(note);
    var list = el('div'); list.style.maxHeight = '30vh'; list.style.overflowY = 'auto';
    if (!d[kind].length) list.appendChild(el('div', 'muted', 'Nothing yet.'));
    d[kind].slice().sort(function (a, b) { return a[1].toLowerCase() < b[1].toLowerCase() ? -1 : 1; }).forEach(function (it) {
      var r = el('div', 'row'); r.style.alignItems = 'center';
      var ic = itemIcon(it[0]); if (ic) r.appendChild(ic);
      var fav = kind === 'toss' && (d.favs || []).indexOf(it[0]) >= 0;
      var n = el('span', fav ? 'muted' : null, it[1] + (fav ? ' (favorite: never tossed)' : '')); n.style.flex = '1';
      r.appendChild(n);
      var x = el('button', 'small', '✕'); x.setAttribute('aria-label', 'Remove ' + it[1]);
      x.onclick = function () {
        alPost({ action: 'remove', kind: kind, id: it[0] }).then(function (j) {
          fillAutoLists(); alMsg(j.ok ? 'Removed ' + it[1] + '. Saved sets are untouched.' : j.error, j.ok);
        });
      };
      r.appendChild(x); list.appendChild(r);
    });
    box.appendChild(list);
  });

  var done = (d.done || []).filter(function (x) { return (x.k === 'toss') === (group === 'toss'); }).slice(0, 4);
  if (done.length) {
    var dd = el('div', 'muted'); dd.style.fontSize = '12px'; dd.style.marginTop = '8px';
    dd.textContent = 'Done by itself lately: ' + done.map(function (x) {
      var verb = { lot: 'lotted on', pass: 'passed on', toss: 'tossed' }[x.k] || x.k;
      var t = verb + ' ' + (x.n || '?') + (x.c > 1 ? ' x' + x.c : '');
      return x.ok ? t : 'didn\'t: ' + t + ' (' + (x.m || '?') + ')';
    }).join('; ');
    box.appendChild(dd);
  }
}

// Pick items to add: Inventory, Counter or Treasure pool.
function openAutoPicker(kind) {
  var box = $('#sheet .box'); box.textContent = ''; box.dataset.kind = 'autopick';
  var title = { loot: 'Add to the loot list', pass: 'Add to the pass list', toss: 'Add to the auto toss list' }[kind];
  var head = el('div', 'row'); head.appendChild(el('span', 'label', title));
  var back = el('button', 'small', 'Done'); back.style.marginLeft = 'auto';
  back.onclick = function () { fillAutoLists(); };
  head.appendChild(back); box.appendChild(head);
  var src = el('select'); ['Inventory', 'Counter', 'Treasure pool'].forEach(function (n) { var o = el('option', null, n); o.value = n; src.appendChild(o); });
  var q = el('input'); q.type = 'search'; q.placeholder = 'Search'; q.autocapitalize = 'off';
  var row = el('div', 'row'); row.appendChild(src); row.appendChild(q); box.appendChild(row);
  var msg = el('div', 'muted'); msg.style.minHeight = '1.2em'; box.appendChild(msg);
  var list = el('div'); list.style.maxHeight = '55vh'; list.style.overflowY = 'auto'; box.appendChild(list);
  var inv = null;

  function uniq(pairs) {
    var seen = {}, out = [];
    pairs.forEach(function (p) { if (typeof p[0] === 'number' && p[0] > 0 && p[1] && !seen[p[0]]) { seen[p[0]] = 1; out.push(p); } });
    return out.sort(function (a, b) { return String(a[1]).toLowerCase() < String(b[1]).toLowerCase() ? -1 : 1; });
  }
  function rows() {
    var p = S.payload || {};
    if (src.value === 'Counter') {
      var c = S.counter || p.counter || {}, out = [];
      ['dropItems', 'personalItems', 'usableItems', 'ammoItems'].forEach(function (k) {
        (c[k] || []).forEach(function (x) { if (x) out.push([x.id, x.displayName || x.name]); });
      });
      return uniq(out);
    }
    if (src.value === 'Treasure pool') {
      return uniq((((p.treasure || {}).pool) || []).map(function (x) { return [x.item, x.name]; }));
    }
    if (!inv) return null;
    var all = [];
    (inv.bags || []).forEach(function (b) { (b.it || []).forEach(function (e) { all.push([e[2], e[0]]); }); });
    return uniq(all);
  }
  function fill() {
    list.textContent = '';
    var r = rows();
    if (r === null) { list.appendChild(el('div', 'muted', 'Loading your bags…')); return; }
    var t = q.value.trim().toLowerCase();
    r = r.filter(function (x) { return !t || String(x[1]).toLowerCase().indexOf(t) >= 0; });
    if (!r.length) list.appendChild(el('div', 'muted', src.value === 'Treasure pool' ? 'Nothing in the treasure pool right now.' : 'No items found.'));
    r.forEach(function (x) {
      var b = el('button', 'row'); b.style.width = '100%'; b.style.textAlign = 'left'; b.style.alignItems = 'center';
      var ic = itemIcon(x[0]); if (ic) b.appendChild(ic);
      b.appendChild(el('span', null, x[1]));
      b.onclick = function () {
        alPost({ action: 'add', kind: kind, id: x[0], name: x[1] }).then(function (j) {
          msg.textContent = j.msg || j.error || ''; msg.style.color = j.ok ? 'var(--good, #7bd88f)' : 'var(--bad, #ff6b6b)';
        });
      };
      list.appendChild(b);
    });
  }
  src.onchange = fill; q.oninput = fill;
  api('/api/inventory?char=' + encodeURIComponent(S.char || '')).then(function (r) { return r.json(); })
    .then(function (j) { inv = j; fill(); }).catch(function () { inv = { bags: [] }; fill(); });
  fill();
}

// ------------------------------------------------------------------ from an item (1.10.0)
// Counter, Treasure pool and Inventory: tap an item, then add it to (or take
// it off) the auto loot, auto pass or auto toss list.
var AL_KINDS = [['loot', 'auto loot'], ['pass', 'auto pass'], ['toss', 'auto toss']];
function alHas(kind, id) {
  var d = alData();
  return !!(d && (d[kind] || []).some(function (x) { return x[0] === id; }));
}
function autoItemSheet(box, id, name) {
  id = Number(id);
  if (!(id > 0 && id < 65535) || !alData()) return false;
  AL_KINDS.forEach(function (k) {
    var on = alHas(k[0], id);
    var b = el('button', null, on ? 'Take off the ' + k[1] + ' list' : 'Add to ' + k[1]);
    b.onclick = function () {
      closeSheet();
      alPost(on ? { action: 'remove', kind: k[0], id: id } : { action: 'add', kind: k[0], id: id, name: name }).then(function (j) {
        cmdShow(j.error || j.msg || (j.ok ? 'Done.' : 'Not changed.'), !!j.ok);
      });
    };
    box.appendChild(b);
  });
  return true;
}
function autoSheet(id, name) {
  var box = $('#sheet .box'); box.textContent = ''; delete box.dataset.kind;
  box.appendChild(el('div', 'title', name || 'Item'));
  if (!autoItemSheet(box, id, name)) box.appendChild(el('div', 'sub', 'This item can’t go on the lists.'));
  var c = el('button', null, 'Close'); c.onclick = closeSheet; box.appendChild(c);
  $('#sheet').hidden = false;
}
// The Treasure pool: tap an item's picture or name.
function autoTreasureTap(top, e) {
  if (!e || !(e.item > 0)) return;
  [top.querySelector('.tr-name'), top.querySelector('img')].forEach(function (n) {
    if (!n) return;
    n.classList.add('tap'); n.style.cursor = 'pointer';
    n.onclick = function (ev) { ev.stopPropagation(); autoSheet(e.item, e.name); };
  });
}
