// MogWatch phone page: saved quick use sets and Out of Stock (loaded by
// mogwatch_web.html, served as /quicksets.js).
//
// Sets: named quick use lists per character (e.g. Sortie, Ambuscade) to
// switch between, like saved lockstyles. Pick one from the dropdown; the
// list below is that set, and Add to / Remove from quick use change it.
// Save as… keeps the list on screen under a name; Delete removes the set
// picked. Kept on the PC (mogwatch_quicksets.py). Switching sends nothing
// to the game.
//
// Out of Stock: items you have none of move to the bottom under an
// "Out of Stock" heading, grayed out, and back up once you have some.
//
// Only functions at load time: renderQuick() (in /cmds.js) calls
// renderQuickSets() and quickSplit().

var QS_NONE = '(no set)', qsSig = '';
function quickSets() { return (S.extra || {}).quickSets || { sets: [], active: null }; }
// [in stock, out of stock]; an unknown count (bags not read yet) counts as in stock.
function quickSplit(list) {
  return [list.filter(function (q) { return q.count !== 0; }), list.filter(function (q) { return q.count === 0; })];
}
function renderQuickSets() {
  var qs = quickSets(), box = $('#quick-sets');
  if (!box) return;
  var sig = JSON.stringify([cmdOn(), qs]);
  if (sig === qsSig) return;
  qsSig = sig; box.textContent = '';
  if (!cmdOn()) return;
  var pick = el('select'); pick.setAttribute('aria-label', 'Quick use set');
  [QS_NONE].concat(qs.sets || []).forEach(function (n) { var o = el('option', null, n); o.value = n; pick.appendChild(o); });
  pick.value = qs.active || QS_NONE;
  pick.onchange = function () { sendCmd('quickset', [pick.value === QS_NONE ? '' : pick.value]); };
  var save = el('button', 'small', 'Save as…');
  save.onclick = function () {
    var name = prompt('Name for this set (e.g. Sortie, Ambuscade):', qs.active || '');
    if (name && name.trim()) sendCmd('quicksave', [name.trim().slice(0, 24)]);
  };
  var del = el('button', 'small', 'Delete');
  del.disabled = !qs.active;
  del.onclick = function () {
    if (qs.active && confirm('Delete the quick use set "' + qs.active + '"? The items stay in your bags.')) sendCmd('quickdel', [qs.active]);
  };
  box.appendChild(el('span', 'label', 'Set'));
  box.appendChild(pick); box.appendChild(save); box.appendChild(del);
}
