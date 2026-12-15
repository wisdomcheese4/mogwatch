// MogWatch phone page: export and import the Counter's saved sets (1.10.0;
// loaded by mogwatch_web.html, served as /countershare.js). The PC side is
// mogwatch_countershare.py, the addon side modules/countershare.lua.
//
// Counter > under Sets: "Export" saves every saved Counter set to a .json
// file on the phone; "Import…" adds a file's sets to this character's saved
// sets. Nothing on the Counter changes: load a set to use it. Both need the
// game running with the addon.

var CS_MAX = 60 * 1024;      // the PC reads at most 64 KB from the phone

function csMsg(text, ok) {
  var m = $('#c-msg'); if (!m) return;
  m.textContent = text || ''; m.style.color = ok === false ? 'var(--bad, #ff6b6b)' : ok ? 'var(--good, #7bd88f)' : '';
}

function csPost(body) {
  body.char = S.char || undefined;
  return api('/api/counter/share', body).then(function (r) { return r.json(); })
    .catch(function () { return { ok: false, error: 'No connection to the PC.' }; });
}

function csExport() {
  csMsg('Asking the addon for your sets…');
  return csPost({ action: 'export' }).then(function (j) {
    if (!j.ok || !j.file) { csMsg(j.error || 'Couldn’t export.', false); return; }
    var blob = new Blob([JSON.stringify(j.file, null, 1) + '\n'], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = j.name || 'MogWatch Counter sets.json';
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
    var n = (j.file.sets || []).length;
    csMsg('Exported ' + n + ' saved set' + (n === 1 ? '' : 's') + '.', true);
  });
}

function csImport(file) {
  if (!file) return;
  var reader = new FileReader();
  reader.onload = function () {
    var data;
    try { data = JSON.parse(String(reader.result || '').replace(/^﻿/, '')); }
    catch (e) { csMsg('That file is not a MogWatch Counter sets file (it isn’t readable).', false); return; }
    if (JSON.stringify(data).length > CS_MAX) { csMsg('That file is too big to import from a phone. Import it on the PC.', false); return; }
    csMsg('Adding the sets…');
    csPost({ action: 'import', data: data }).then(function (j) { csMsg(j.msg || j.error, !!j.ok); });
  };
  reader.onerror = function () { csMsg('Couldn’t read that file.', false); };
  reader.readAsText(file);
}

// the page's helpers ($, el) come after this file, so wait for the page
function csButtons() {
  var del = $('#c-del'); if (!del || $('#c-export')) return;
  var row = el('div', 'row');
  row.appendChild(el('span', 'muted', 'Sets file'));
  var ex = el('button', 'small', 'Export'), im = el('button', 'small', 'Import…');
  ex.id = 'c-export'; im.id = 'c-import';
  var pick = el('input'); pick.type = 'file'; pick.accept = '.json,application/json'; pick.hidden = true; pick.id = 'c-import-file';
  ex.onclick = csExport;
  im.onclick = function () { pick.value = ''; pick.click(); };
  pick.onchange = function () { csImport(pick.files && pick.files[0]); };
  row.appendChild(ex); row.appendChild(im); row.appendChild(pick);
  var setsRow = del.parentNode;
  setsRow.parentNode.insertBefore(row, setsRow.nextSibling);
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', csButtons); else csButtons();
