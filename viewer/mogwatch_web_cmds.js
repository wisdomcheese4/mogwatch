// MogWatch phone page: game commands (loaded by mogwatch_web.html, served
// as /cmds.js).
//
// Chat, tells (threads, Reply, tap a name to tell them, unread badge), equip,
// use, the quick use list, party invites, target from the Party page and
// lockstyle. The PC checks the PIN and that this device is on the local
// network, and the addon checks it all again before it types the normal
// slash command, once. Nothing here repeats or runs by itself.
//
// Only functions and plain values at load time: the page calls initCmds()
// once its own helpers ($, el, api, S, setTab...) exist.

var CMD = { pin: sessionStorage.getItem('mwPin') || '', waitN: null, box: null, lastN: null, lateSeen: undefined };
var SLOTS = { main: 'Main', sub: 'Sub', range: 'Ranged', ammo: 'Ammo', head: 'Head', neck: 'Neck', ear1: 'Left ear',
  ear2: 'Right ear', body: 'Body', hands: 'Hands', ring1: 'Left ring', ring2: 'Right ring', back: 'Back', waist: 'Waist',
  legs: 'Legs', feet: 'Feet' };
var EQUIP_BAGS = /^(inventory|wardrobe\d?)$/, USE_BAGS = /^(inventory|temporary)$/;
var PLAYER_NAME = /^[A-Za-z]{3,15}$/;

function cmdOn() { return !!(S.extra || {}).cmdOn; }
function cmdStatus() { return (S.payload && S.payload.gameCmd) || {}; }
// The message line of the page on screen (the Party page's is under the
// party list), so a result shows where you pressed, not on every page.
function paneMsg() {
  var t = document.body.dataset.tab;
  if (t === 'home') return homePaneMsg();       // the front page panel you tapped in (mogwatch_web_home.js)
  return t === 'party' ? $('#party-block > .cmd-msg') : document.querySelector('#tab-' + t + ' .cmd-msg');
}
function cmdShow(text, ok, box) {
  var m = box || paneMsg();
  if (!m) return;
  m.textContent = text; m.className = 'cmd-msg' + (ok === true ? ' good' : ok === false ? ' bad' : '');
  // Fade out after a few seconds ("Sending…" waits longer for the game's answer).
  clearTimeout(m._fadeT); clearTimeout(m._clearT);
  if (text) m._fadeT = setTimeout(function () {
    m.classList.add('fading');
    m._clearT = setTimeout(function () { m.textContent = ''; m.classList.remove('fading'); }, 700);
  }, ok === null || ok === undefined ? 15000 : 5000);
}
function closeSheet() { var box = $('#sheet .box'); $('#sheet').hidden = true; box.textContent = ''; delete box.dataset.kind; }
function askPin(then) {
  var box = $('#sheet .box'); box.textContent = ''; delete box.dataset.kind;
  box.appendChild(el('div', 'title', 'Game commands PIN'));
  box.appendChild(el('div', 'sub', 'The PIN you set in game with //mogwatch commands on <PIN>. Kept until you close this page.'));
  var inp = el('input'); inp.type = 'password'; inp.inputMode = 'numeric'; inp.maxLength = 8; inp.autocomplete = 'off';
  box.appendChild(inp);
  var row = el('div', 'row'), ok = el('button', null, 'OK'), cancel = el('button', null, 'Cancel');
  function go() { var v = inp.value.trim(); if (!/^\d{4,8}$/.test(v)) { inp.focus(); return; }
    CMD.pin = v; sessionStorage.setItem('mwPin', v); closeSheet(); then(); }
  ok.onclick = go; cancel.onclick = closeSheet; inp.onkeydown = function (e) { if (e.key === 'Enter') go(); };
  row.appendChild(ok); row.appendChild(cancel); box.appendChild(row);
  $('#sheet').hidden = false; inp.focus();
}
// One request, one command. Resolves true once the PC has sent it on.
function sendCmd(action, args, box) {
  box = box || paneMsg();
  if (!cmdOn()) { cmdShow('Game commands are off. Turn them on on the PC: Menu > Game commands.', false, box); return Promise.resolve(false); }
  if (!CMD.pin) return new Promise(function (done) { askPin(function () { done(sendCmd(action, args, box)); }); });
  var before = cmdStatus().n;
  CMD.box = box;
  cmdShow('Sending…', null, box);
  return api('/api/gamecmd', { pin: CMD.pin, action: action, args: args, char: S.char || undefined })
    .then(function (r) { return r.json(); }).then(function (j) {
      if (j.ok && j.msg) { cmdShow(j.msg, true, box); return true; }     // done on the PC (quick use list)
      if (j.ok) { CMD.waitN = before === undefined ? -1 : before; cmdShow('Sent…', null, box); return true; }
      if (j.pin) { CMD.pin = ''; sessionStorage.removeItem('mwPin'); }
      cmdShow(j.error || 'Not sent.', false, box); return false;
    }).catch(function () { cmdShow('Not sent: no connection to the PC.', false, box); return false; });
}
// Called with every frame (render()).
function renderCmds() {
  var st = cmdStatus();
  document.body.classList.toggle('cmd-on', cmdOn());
  if (CMD.waitN !== null && st.n !== undefined && st.n !== CMD.waitN) {
    CMD.waitN = null;
    var m = typeof roeNames === 'function' ? roeNames(st.m) : st.m;      // objective names (mogwatch_web_roe.js)
    cmdShow(st.ok ? 'Done: ' + (m || '') : 'Not done: ' + (m || 'the game refused it'), !!st.ok, CMD.box);
    CMD.lastN = st.n;
  }
  // A later step of that request (an item put back because the other bag
  // filled up, say): shown where you pressed, under the first answer.
  var late = st.late;
  if (!late && CMD.lateSeen === undefined && st.n !== undefined) CMD.lateSeen = null;     // none yet: the next one is new
  if (late && late.i !== CMD.lateSeen) {
    var first = CMD.lateSeen === undefined;
    CMD.lateSeen = late.i;
    if (!first && late.k === CMD.lastN && CMD.lastN !== null)
      cmdShow((late.ok ? 'Done: ' : 'Not done: ') + (late.m || ''), !!late.ok, CMD.box);
  }
  var inv = $('#invite');
  inv.hidden = !st.invite;
  if (st.invite) $('#pi-text').textContent = st.invite + ' invited you to a party.';
  if (paneShown('quickuse')) renderQuick();
  renderLockstyles();
}

// ------------------------------------------------------------------ named lockstyles
// Loot > Lockstyle. Kept on the PC per character (mogwatch_lockstyle.py). A
// name is either a saved look (the head, body, hands, legs and feet you wore
// when you saved it: Set puts them on, then locks the look) or a game equip
// set number (Set is /lockstyleset <number>). The inputs are in the page;
// only the "now wearing" line, the picker and the list are redrawn, so
// typing a name isn't interrupted when your gear changes.
var LOOK_SLOTS = { head: 'Head', body: 'Body', hands: 'Hands', legs: 'Legs', feet: 'Feet' };
function lockstyles() { return (S.extra || {}).lockstyles || []; }
function lookIds(look) { return look.map(function (p) { return String(p[1]); }).join(' '); }
function lookText(look) {
  var worn = (look || []).filter(function (p) { return p[1]; }).map(function (p) { return LOOK_SLOTS[p[0]] + ': ' + (p[2] || '#' + p[1]); });
  return worn.length ? worn.join(', ') : 'nothing in those slots';
}
function lsLabel(s) { return s.look ? s.name : s.name + ' (equip set ' + s.n + ')'; }
var lsSig = '', lsWearSig = '';
function renderLockstyles() {
  var look = (S.payload || {}).look || null, wsig = JSON.stringify(look);
  if (wsig !== lsWearSig) {
    lsWearSig = wsig;
    $('#ls-wearing').textContent = look ? 'Now wearing: ' + lookText(look) : 'MogWatch can’t see your gear yet (is the 1.4.0 addon running?).';
  }
  var sets = lockstyles(), sig = JSON.stringify(sets);
  if (sig === lsSig) return;
  lsSig = sig;
  var pick = $('#ls-pick'), keep = pick.value;
  pick.textContent = '';
  if (!sets.length) { var o = el('option', null, 'Nothing saved yet'); o.value = ''; pick.appendChild(o); }
  sets.forEach(function (s) { var o = el('option', null, lsLabel(s)); o.value = s.name; pick.appendChild(o); });
  if (keep && sets.some(function (s) { return s.name === keep; })) pick.value = keep;
  var list = $('#ls-list'); list.textContent = '';
  if (!sets.length) list.appendChild(el('div', 'sub', 'None yet. Save what you’re wearing above.'));
  sets.forEach(function (s) {
    var row = el('div', 'ls-row');
    var txt = el('span', 'ls-nm'); txt.appendChild(el('span', null, s.name));
    txt.appendChild(el('small', 'muted', s.look ? '  ' + lookText(s.look) : '  equip set ' + s.n));
    row.appendChild(txt);
    var x = el('button', 'small', '✕'); x.setAttribute('aria-label', 'Remove ' + s.name);
    x.onclick = function () { sendCmd('lsremove', [s.name]); };
    row.appendChild(x); list.appendChild(row);
  });
}
function initLockstyle() {
  $('#ls-set').onclick = function () {
    var name = $('#ls-pick').value;
    var s = lockstyles().filter(function (x) { return x.name === name; })[0];
    if (!s) { cmdShow('Save a look first (below).', false); $('#lsl-name').focus(); return; }
    if (s.look) sendCmd('look', [lookIds(s.look)]);
    else sendCmd('lockstyle', [String(s.n)]);
  };
  $('#ls-off').onclick = function () { sendCmd('lockstyle', ['off']); };
  $('#ls-on').onclick = function () { sendCmd('lockstyle', ['on']); };
  var lname = $('#lsl-name'), n = $('#lsn-n'), name = $('#lsn-name');
  $('#lsl-save').onclick = function () {
    sendCmd('lslook', [lname.value.trim()]).then(function (done) { if (done) { lname.value = ''; lname.blur(); } });
  };
  lname.onkeydown = function (e) { if (e.key === 'Enter') $('#lsl-save').onclick(); };
  $('#lsn-save').onclick = function () {
    sendCmd('lsname', [n.value.trim(), name.value.trim()]).then(function (done) { if (done) { n.value = ''; name.value = ''; name.blur(); } });
  };
  name.onkeydown = function (e) { if (e.key === 'Enter') $('#lsn-save').onclick(); };
}

// ------------------------------------------------------------------ inventory: equip, use, quick use
function itemActs(entry) {
  if (!entry || entry.length < 4 || typeof entry[2] !== 'number') return null;
  return { id: entry[2], acts: entry[3] || '', slots: String(entry[4] || '').split(' ').filter(function (s) { return SLOTS[s]; }) };
}
function quickList() { return (S.extra || {}).quick || []; }
function onQuickList(id) { return quickList().some(function (q) { return q.id === id; }); }
function itemSheet(name, bag, a, entry) {
  if (!cmdOn()) { cmdShow('Turn on game commands on the PC (Menu > Game commands) to equip, use, move or toss items.', false); return; }
  var box = $('#sheet .box'); box.textContent = ''; delete box.dataset.kind;
  box.appendChild(el('div', 'title', name));
  var any = false;
  function add(label, action, args) {
    var b = el('button', null, label); any = true;
    b.onclick = function () { closeSheet(); sendCmd(action, args); };
    box.appendChild(b);
  }
  if (a.acts.indexOf('e') >= 0 && EQUIP_BAGS.test(bag))
    a.slots.forEach(function (s) { add('Equip: ' + SLOTS[s], 'equip', [bag, String(a.id), s]); });
  if (a.acts.indexOf('u') >= 0 && (USE_BAGS.test(bag) || (a.acts.indexOf('e') >= 0 && EQUIP_BAGS.test(bag))))
    add(a.acts.indexOf('e') >= 0 ? 'Use (equip it first)' : 'Use', 'use', [bag, String(a.id)]);
  if (a.acts.indexOf('u') >= 0) {
    if (onQuickList(a.id)) add('Remove from quick use', 'quickremove', [String(a.id)]);
    else add('Add to quick use', 'quickadd', [String(a.id), name]);
  }
  if (lootItemSheet(box, name, bag, entry, closeSheet)) any = true;     // Move to, Toss (mogwatch_web_loot.js)
  if (favItemSheet(box, entry)) any = true;      // favorites (mogwatch_web_favorites.js)
  if (typeof autoItemSheet === 'function' && autoItemSheet(box, a.id, name)) any = true;   // auto loot / pass / toss (mogwatch_web_autoloot.js)
  if (!any) box.appendChild(el('div', 'sub', 'Nothing to do with this item from this bag.'));
  var c = el('button', null, 'Cancel'); c.onclick = closeSheet; box.appendChild(c);
  $('#sheet').hidden = false;
}
// Loot > Quick use: your list (kept on the PC, one per character) with
// what's left. One tap on Use is one /item.
var quickSig = '';
function renderQuick() {
  if (typeof renderQuickSets === 'function') renderQuickSets();     // saved sets (mogwatch_web_quicksets.js)
  var list = quickList(), box = $('#quick');
  var sig = JSON.stringify([cmdOn(), list]);
  if (sig === quickSig) return;
  quickSig = sig; box.textContent = '';
  if (!list.length) {
    box.appendChild(el('div', 'muted', cmdOn() ? 'Your quick use list is empty. In Loot → Inventory, tap food, medicine or a warp ring and choose "Add to quick use".' : ''));
    return;
  }
  // none left: at the bottom under Out of Stock, grayed (mogwatch_web_quicksets.js)
  var parts = typeof quickSplit === 'function' ? quickSplit(list) : [list, []];
  parts[0].concat(parts[1]).forEach(function (q) {
    if (parts[1].length && q === parts[1][0]) box.appendChild(el('div', 'q-head', 'Out of Stock'));
    var row = el('div', 'q-row' + (q.low ? ' low' : '') + (q.count === 0 ? ' none' : ''));
    var use = el('button', 'small', 'Use');
    use.disabled = !q.bag || !q.count || String(q.acts || '').indexOf('u') < 0;
    use.onclick = function () { sendCmd('use', [q.bag, String(q.id)]); };
    row.appendChild(use);
    var pic = typeof itemIcon === 'function' ? itemIcon(q.id, 'q-ico') : null;   // the item's picture, left of its name
    if (pic) row.appendChild(pic);
    row.appendChild(el('span', 'n', q.name));
    row.appendChild(el('span', 'c', q.count == null ? '' : q.count === 0 ? 'none left' : '×' + q.count + (q.low ? ' · low' : '')));
    var x = el('button', 'small x', '✕'); x.setAttribute('aria-label', 'Remove ' + q.name);
    x.onclick = function () { sendCmd('quickremove', [String(q.id)]); };
    row.appendChild(x);
    box.appendChild(row);
  });
}

// ------------------------------------------------------------------ tells
// Threads per player from the chat relay: a tell to you is "Name>> text",
// your own comes back as ">>Name : text".
var TELLS = { threads: {}, order: [], unread: {}, lastFrom: null, sel: null, primed: false };
var TELL_IN = /^([A-Z][a-z]{2,14}) ?>> ?([\s\S]*)$/, TELL_OUT = /^>> ?([A-Z][a-z]{2,14}) ?: ?([\s\S]*)$/;
function parseTell(l) {
  if (!l || (l.ty !== 'tell' && l.mode !== 4 && l.mode !== 12)) return null;
  var t = String(l.text || '').trim(), m = TELL_OUT.exec(t);
  if (m) return ['out', m[1], m[2].trim()];
  m = TELL_IN.exec(t);
  return m ? ['in', m[1], m[2].trim()] : null;
}
function tellsClear() { TELLS = { threads: {}, order: [], unread: {}, lastFrom: null, sel: null, primed: false }; tellsBadge(); renderTells(); }
// New chat lines from each poll. The first poll after loading (or switching
// character) is the backlog: those tells aren't counted as unread.
function tellsFeed(lines) {
  var backlog = !TELLS.primed;
  TELLS.primed = true;
  var changed = false, looking = document.body.dataset.group === 'chat' && !document.hidden;
  (lines || []).forEach(function (l) {
    var t = parseTell(l);
    if (!t) return;
    var who = t[1], th = TELLS.threads[who] || (TELLS.threads[who] = []);
    th.push({ t: typeof l.t === 'number' ? l.t : Date.now() / 1000, dir: t[0], text: t[2] });
    if (th.length > 200) th.splice(0, th.length - 200);
    TELLS.order = [who].concat(TELLS.order.filter(function (w) { return w !== who; }));
    if (t[0] === 'in') {
      TELLS.lastFrom = who;
      if (!backlog && !looking) TELLS.unread[who] = (TELLS.unread[who] || 0) + 1;
    }
    changed = true;
  });
  if (changed) { tellsBadge(); if (paneShown('tells')) renderTells(); }
}
function tellsUnread() { var n = 0; for (var k in TELLS.unread) n += TELLS.unread[k]; return n; }
function tellsBadge() {
  var n = tellsUnread();
  $$('button[data-group=chat]').forEach(function (b) {
    var s = b.querySelector('.badge');
    if (!n) { if (s) s.remove(); return; }
    if (!s) { s = el('span', 'badge'); b.appendChild(s); }
    s.textContent = n > 99 ? '99+' : String(n);
  });
}
// Opening the Chat group counts as seeing new tells.
function tellsSeen() { if (tellsUnread()) { TELLS.unread = {}; tellsBadge(); } }
function renderTells() {
  var people = $('#tl-people'), box = $('#tl-thread');
  if (!people) return;
  people.textContent = ''; box.textContent = '';
  if (!TELLS.sel && TELLS.order.length) TELLS.sel = TELLS.order[0];
  TELLS.order.forEach(function (who) {
    var b = el('button', who === TELLS.sel ? 'on' : null, who);
    b.onclick = function () { TELLS.sel = who; renderTells(); };
    people.appendChild(b);
  });
  if (!TELLS.order.length) { box.appendChild(el('div', 'muted', 'No tells yet. Tells you send and get show here, one conversation per player.')); return; }
  $('#tl-text').placeholder = 'Tell ' + TELLS.sel;
  (TELLS.threads[TELLS.sel] || []).forEach(function (m) {
    var row = el('div', 'tl-msg ' + m.dir);
    row.appendChild(el('span', 'tm', new Date(m.t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) + ' '));
    row.appendChild(el('span', 'who', m.dir === 'in' ? TELLS.sel + ': ' : 'You: '));
    row.appendChild(document.createTextNode(m.text));
    box.appendChild(row);
  });
  box.scrollTop = box.scrollHeight;
}
// Tell `name`: the chat box switches to Tell with the name filled in.
function startTell(name) {
  if (!PLAYER_NAME.test(name || '')) return;
  if (!cmdOn()) { cmdShow('Turn on game commands on the PC (Menu > Game commands) to send tells from here.', false); return; }
  name = name.charAt(0).toUpperCase() + name.slice(1).toLowerCase();
  if (!paneShown('chat')) setTab('chat');
  var ch = $('#cc-ch'), nm = $('#cc-name');
  ch.value = 'tell'; nm.hidden = false; nm.value = name;
  $('#cc-text').focus();
}

// ------------------------------------------------------------------ wiring
// Page hooks: setTab calls cmdTab(t), applyState calls tellsFeed, clearChat
// calls tellsClear.
function cmdTab(t) {
  if (document.body.dataset.group === 'chat') tellsSeen();
  if (t === 'tells') renderTells();
  if (t === 'quickuse') { quickSig = ''; renderQuick(); }
}
function initCmds() {
  $('#sheet').onclick = function (e) { if (e.target === this) closeSheet(); };
  var ch = $('#cc-ch'), name = $('#cc-name'), text = $('#cc-text');
  ch.onchange = function () { name.hidden = ch.value !== 'tell'; (name.hidden ? text : name).focus(); };
  function send() {
    var args = ch.value === 'tell' ? [ch.value, name.value.trim(), text.value] : [ch.value, text.value];
    if (!text.value.trim()) { text.focus(); return; }
    sendCmd('chat', args).then(function (ok) { if (ok) text.value = ''; });
  }
  $('#cc-send').onclick = send;
  text.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); send(); } };
  $('#cc-reply').onclick = function () {
    if (TELLS.lastFrom) startTell(TELLS.lastFrom); else cmdShow('No one has sent you a tell yet.', false);
  };
  var tl = $('#tl-text');
  function sendTell() {
    if (!TELLS.sel) { cmdShow('No conversation picked.', false); return; }
    if (!tl.value.trim()) { tl.focus(); return; }
    sendCmd('chat', ['tell', TELLS.sel, tl.value]).then(function (ok) { if (ok) tl.value = ''; });
  }
  $('#tl-send').onclick = sendTell;
  tl.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); sendTell(); } };
  $('#pi-yes').onclick = function () { sendCmd('invite', ['accept'], $('#invite .cmd-msg')); };
  $('#pi-no').onclick = function () { sendCmd('invite', ['decline'], $('#invite .cmd-msg')); };
  initLockstyle();
  // Party page: tap a member to target them.
  $('#party').addEventListener('click', function (e) {
    var card = e.target.closest && e.target.closest('.member');
    if (!card || !paneShown('party')) return;
    var n = (card.querySelector('.mname') || {}).textContent || '';
    if (n && n !== '?') sendCmd('target', [n]);
  });
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden && document.body.dataset.group === 'chat') tellsSeen();
  });
}
