// MogWatch phone page: export and import the auto loot / pass / toss lists
// (1.10.0; loaded by mogwatch_web.html, served as /autoshare.js). The PC side
// is mogwatch_autoshare.py.
//
// In Auto loot / pass… and Auto toss…: "Export" saves the lists and every
// saved set of that screen to a .json file on the phone; "Import…" reads such
// a file and adds its sets to this character's saved sets (the lists on
// screen come in as the set "Imported"). Importing never changes the lists on
// screen and sends nothing to the game: load a set to use it.

var AS_MAX = 60 * 1024;      // the PC reads at most 64 KB from the phone

function asPost(body) {
  body.char = S.char || undefined;
  return api('/api/autolists/share', body).then(function (r) { return r.json(); }).then(function (j) {
    if (j.autoLists) S.extra.autoLists = j.autoLists;
    return j;
  }).catch(function () { return { ok: false, error: 'No connection to the PC.' }; });
}

function asExport(group) {
  asPost({ action: 'export', group: group }).then(function (j) {
    if (!j.ok || !j.file) { alMsg(j.error || 'Couldn’t export.', false); return; }
    var blob = new Blob([JSON.stringify(j.file, null, 1) + '\n'], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = j.name || 'MogWatch lists.json';
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
    var n = (j.file.sets || []).length;
    alMsg('Exported the lists and ' + n + ' saved set' + (n === 1 ? '' : 's') + '.', true);
  });
}

function asImport(group, file) {
  if (!file) return;
  var reader = new FileReader();
  reader.onload = function () {
    var data;
    try { data = JSON.parse(String(reader.result || '').replace(/^﻿/, '')); }
    catch (e) { alMsg('That file is not a MogWatch list file (it isn’t readable).', false); return; }
    var body = JSON.stringify(data);
    if (body.length > AS_MAX) { alMsg('That file is too big to import from a phone. Import it on the PC.', false); return; }
    asPost({ action: 'import', group: group, data: data }).then(function (j) {
      if (typeof fillAutoLists === 'function') fillAutoLists();
      alMsg(j.msg || j.error, !!j.ok);
    });
  };
  reader.onerror = function () { alMsg('Couldn’t read that file.', false); };
  reader.readAsText(file);
}

// Called by fillAutoLists (mogwatch_web_autoloot.js) under the saved sets.
function alShareButtons(box, group) {
  var row = el('div', 'row');
  var ex = el('button', 'small', 'Export'), im = el('button', 'small', 'Import…');
  ex.onclick = function () { asExport(group); };
  im.onclick = function () {
    // one file input kept on the page: the screen redraws while the picker is open
    var pick = $('#as-file');
    if (!pick) {
      pick = el('input'); pick.id = 'as-file'; pick.type = 'file'; pick.accept = '.json,application/json';
      pick.hidden = true; document.body.appendChild(pick);
    }
    pick.value = '';
    pick.onchange = function () { asImport(group, pick.files && pick.files[0]); };
    pick.click();
  };
  row.appendChild(ex); row.appendChild(im);
  box.appendChild(row);
}
