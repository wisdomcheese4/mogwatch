// MogWatch phone page: Trust sets (1.11.0; loaded by mogwatch_web.html,
// served as /trustsets.js). On the Party tab, above the party list. The PC
// keeps each character's sets (mogwatch_trustsets.py); the addon calls them
// (modules/trustset.lua).
//
// Pick a set and tap Call: each trust in it is called once, in order, a
// second after the one before has been cast. Trusts already in the party,
// not learned or on recast are left out. It runs only on that tap. "Edit"
// opens a small form: a name and up to five trusts, in the order to call
// them. Like lockstyle Set, it needs game commands on (and the PIN).

var TS_MAX = 5, tsSig = '', tsKnownSig = '';

function tsData() { return (S.extra || {}).trustSets || { sets: [], known: [] }; }

function tsBox() {
  var box = document.getElementById('ts');
  if (box) return box;
  var block = document.getElementById('party-block'), invite = document.getElementById('invite');
  if (!block || !invite) return null;
  box = el('div', 'panel');
  box.id = 'ts';
  box.style.padding = '6px 8px';
  box.style.marginBottom = '6px';
  box.innerHTML =
    '<div class="cmd-off" style="margin:0">Turn on game commands on the PC (Menu &gt; Game commands) to call your trust sets from here.</div>' +
    '<div class="cmd-only">' +
    '<div class="cmdbar"><span class="muted" style="font-size:13px">Trusts</span><select id="ts-pick" aria-label="Trust set" style="flex:1;min-width:0"></select>' +
    '<button class="small" id="ts-call">Call</button><button class="small" id="ts-edit">Edit</button></div>' +
    '<div class="sub" id="ts-line"></div>' +
    '<div class="cmd-msg" id="ts-msg"></div>' +
    '<div id="ts-form" hidden>' +
    '<div class="ls-new"><input id="ts-name" placeholder="Name, e.g. Sortie" maxlength="24" autocomplete="off" enterkeyhint="done"><button class="small" id="ts-save">Save</button></div>' +
    '<div id="ts-slots"></div>' +
    '<button class="small" id="ts-out" style="margin-top:6px">Save trusts out now</button>' +
    '<div class="sub">Called in this order, once, a second after each one has been cast.</div>' +
    '<div id="ts-list"></div></div>' +
    '</div>';
  block.insertBefore(box, invite);
  var slots = box.querySelector('#ts-slots');
  for (var i = 0; i < TS_MAX; i++) {
    var sel = el('select'); sel.className = 'ts-slot'; sel.setAttribute('aria-label', 'Trust ' + (i + 1));
    sel.style.width = '100%'; sel.style.marginTop = '4px';
    slots.appendChild(sel);
  }
  box.querySelector('#ts-pick').onchange = tsLine;
  box.querySelector('#ts-call').onclick = function () {
    var s = tsFind($('#ts-pick').value);
    if (!s) { cmdShow('Save a trust set first: Edit.', false, $('#ts-msg')); return; }
    sendCmd('trusts', [s.ids.join(' ')], $('#ts-msg'));
  };
  box.querySelector('#ts-edit').onclick = function () {
    var f = $('#ts-form'); f.hidden = !f.hidden;
    if (!f.hidden) tsLoad(tsFind($('#ts-pick').value));
  };
  box.querySelector('#ts-out').onclick = function () {
    var out = tsData().out || [];
    if (!out.length) { cmdShow('No trusts are out right now.', false, $('#ts-msg')); return; }
    var names = {}; (tsData().known || []).forEach(function (t) { names[t[0]] = t[1]; });
    var name = window.prompt('Name for this set (' + out.map(function (i) { return names[i] || i; }).join(', ') + '):', $('#ts-name').value.trim());
    if (!name || !name.trim()) return;
    tsLoad({ name: name.trim(), ids: out });
    sendCmd('tsave', [name.trim(), out.join(' ')], $('#ts-msg'));
  };
  box.querySelector('#ts-save').onclick = function () {
    var ids = [];
    document.querySelectorAll('.ts-slot').forEach(function (x) { if (x.value && ids.indexOf(x.value) < 0) ids.push(x.value); });
    sendCmd('tsave', [$('#ts-name').value.trim(), ids.join(' ')], $('#ts-msg'));
  };
  return box;
}

function tsFind(name) { return tsData().sets.filter(function (s) { return s.name === name; })[0]; }

function tsLine() {
  var s = tsFind($('#ts-pick').value);
  $('#ts-line').textContent = s ? s.names.join(' → ') : 'No trust sets yet: tap Edit to make one.';
}

function tsLoad(s) {
  $('#ts-name').value = s ? s.name : '';
  var slots = document.querySelectorAll('.ts-slot');
  slots.forEach(function (x, i) { x.value = s && s.ids[i] ? String(s.ids[i]) : ''; });
}

function renderTrustSets() {
  var box = tsBox();
  if (!box) return;
  var d = tsData();
  // the trusts you know (and the ones in saved sets) for the five pickers
  var known = (d.known || []).slice(), have = {};
  known.forEach(function (t) { have[t[0]] = true; });
  d.sets.forEach(function (s) { s.ids.forEach(function (id, i) { if (!have[id]) { have[id] = true; known.push([id, s.names[i]]); } }); });
  known.sort(function (a, b) { return a[1].toLowerCase() < b[1].toLowerCase() ? -1 : 1; });
  var ksig = JSON.stringify(known);
  if (ksig !== tsKnownSig) {
    tsKnownSig = ksig;
    document.querySelectorAll('.ts-slot').forEach(function (x) {
      var keep = x.value; x.textContent = '';
      var o = el('option', null, '(none)'); o.value = ''; x.appendChild(o);
      known.forEach(function (t) { var k = el('option', null, t[1]); k.value = String(t[0]); x.appendChild(k); });
      x.value = keep;
    });
  }
  var sig = JSON.stringify(d.sets);
  if (sig === tsSig) return;
  tsSig = sig;
  var pick = $('#ts-pick'), keep = pick.value;
  pick.textContent = '';
  if (!d.sets.length) { var o = el('option', null, 'None saved yet'); o.value = ''; pick.appendChild(o); }
  d.sets.forEach(function (s) { var o = el('option', null, s.name); o.value = s.name; pick.appendChild(o); });
  if (keep && tsFind(keep)) pick.value = keep;
  tsLine();
  var list = $('#ts-list'); list.textContent = '';
  d.sets.forEach(function (s) {
    var row = el('div', 'ls-row');
    var txt = el('span', 'ls-nm'); txt.appendChild(el('span', null, s.name));
    txt.appendChild(el('small', 'muted', '  ' + s.names.join(' → ')));
    txt.onclick = function () { tsLoad(s); };
    row.appendChild(txt);
    var x = el('button', 'small', '✕'); x.setAttribute('aria-label', 'Remove ' + s.name);
    x.onclick = function () { sendCmd('tremove', [s.name], $('#ts-msg')); };
    row.appendChild(x); list.appendChild(row);
  });
}
