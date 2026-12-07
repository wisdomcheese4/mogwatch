// MogWatch phone page: how many to move, when an item has more than one.
// After tapping a bag under "Move to" on a stack, this asks: Move all, or
// type how many and tap Move. Either way it's one move, sent once (the PC
// and the addon check the number again).
function askMoveCount(name, have, toLabel, send) {
  if (!(have > 1)) { send('all'); return; }
  var box = $('#sheet .box'); box.textContent = ''; box.dataset.kind = 'confirm';
  box.appendChild(el('div', 'title', 'Move ' + name + ' to ' + toLabel));
  box.appendChild(el('div', 'sub', 'You have ' + have + '. Move them all, or type how many.'));
  var row = el('div', 'row mv-count');
  var input = el('input'); input.type = 'number'; input.min = '1'; input.max = String(have);
  input.inputMode = 'numeric'; input.value = '1'; input.id = 'mv-n';
  var some = el('button', null, 'Move'); some.id = 'mv-some';
  row.appendChild(input); row.appendChild(el('span', 'sub', 'of ' + have)); row.appendChild(some);
  box.appendChild(row);
  var note = el('div', 'sub mv-note', ''); box.appendChild(note);
  var row2 = el('div', 'row'), all = el('button', null, 'Move all (' + have + ')'), no = el('button', null, 'Cancel');
  all.id = 'mv-all';
  row2.appendChild(all); row2.appendChild(no); box.appendChild(row2);
  some.onclick = function () {
    var t = String(input.value).trim(), n = /^\d+$/.test(t) ? parseInt(t, 10) : 0;
    if (n < 1 || n > have) { note.textContent = 'Type a number from 1 to ' + have + '.'; return; }
    closeSheet(); send(n === have ? 'all' : String(n));
  };
  input.onkeydown = function (e) { if (e.key === 'Enter') some.onclick(); };
  all.onclick = function () { closeSheet(); send('all'); };
  no.onclick = closeSheet;
  $('#sheet').hidden = false; input.focus(); input.select();
}
