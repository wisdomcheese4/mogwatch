// MogWatch phone page: map pins (1.10.0; loaded by mogwatch_web.html,
// served as /pins.js).
//
// Press and hold the map to drop a pin with a note there; press and hold
// near a pin to change its note or remove it. Pins are kept on the PC per
// zone (mogwatch_mappins.py), so the PC map and every phone show the same
// ones. Nothing goes to the game.

var PIN_COLOR = '#ff4fa3';

function pinList() { var p = (S.extra || {}).pins; return p && p.list ? p.list : []; }
function pinZone() { var p = (S.extra || {}).pins; return p ? p.zone : null; }
function manyFloors() { return S.maps && S.maps.maps && new Set(S.maps.maps.map(function (m) { return m.num; })).size > 1; }

// Called by the map after the dots, with P(x, y) -> [canvas x, canvas y].
function mapAfterHook(P, filter, curIdx) {
  pinList().forEach(function (pin) {
    if (pin.map != null && manyFloors() && mapNow && pin.map !== mapNow.num) return;
    var q = P(pin.x, pin.y), x = q[0], y = q[1];
    ctx.lineCap = 'round';
    ctx.strokeStyle = '#1a1a1a'; ctx.lineWidth = 3.5; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, y - 11); ctx.stroke();
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, y - 11); ctx.stroke();
    circle(x, y - 13, 5.5, PIN_COLOR, '#ffffff', 1.5);
    var note = pin.note || '', short = note.length > 22 ? note.slice(0, 21) + '…' : note;
    ctx.font = 'bold ' + Math.round(11 * (typeof FS === 'number' ? FS : 1)) + 'px system-ui, sans-serif';
    ctx.textBaseline = 'middle'; ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(11,21,48,.85)'; ctx.fillStyle = '#fff';
    ctx.strokeText(short, x + 9, y - 13); ctx.fillText(short, x + 9, y - 13);
    drawn.push([x, y - 13, '📍 ' + note]);
  });
}

function pinNear(x, y) {
  if (!mapNow) return null;
  var best = null;
  pinList().forEach(function (pin) {
    var px = view.ox + (mapNow.ax * pin.x + mapNow.bx) * view.s, py = view.oy + (mapNow.ay * pin.y + mapNow.by) * view.s - 13;
    var d = Math.hypot(px - x, py - y);
    if (d <= 26 && (!best || d < best[0])) best = [d, pin];
  });
  return best ? best[1] : null;
}

function pinPost(body) {
  body.zone = pinZone();
  return api('/api/pins', body).then(function (r) { return r.json(); }).then(function (j) {
    if (!j.ok) alert(j.error || 'Not saved.');
    dirty = true; return j.ok;
  }).catch(function () { alert('No connection to the PC.'); });
}

// Called by the map on a press and hold that didn't move.
function mapLongPress(x, y) {
  if (!mapNow || pinZone() == null || !mapNow.ax || !mapNow.ay) return;
  var pin = pinNear(x, y);
  if (pin) {
    var box = $('#sheet .box'); box.textContent = '';
    box.appendChild(el('div', 'label', 'Map pin'));
    box.appendChild(el('div', null, pin.note));
    var row = el('div', 'row');
    var ed = el('button', 'small', 'Change note'), rm = el('button', 'small', 'Remove pin'), no = el('button', 'small', 'Close');
    ed.onclick = function () {
      var note = prompt('Note for this pin:', pin.note);
      closeSheet();
      if (note && note.trim()) pinPost({ action: 'edit', id: pin.id, note: note.trim() });
    };
    rm.onclick = function () {
      closeSheet();
      if (confirm('Remove the pin "' + pin.note + '"?')) pinPost({ action: 'remove', id: pin.id });
    };
    no.onclick = closeSheet;
    row.appendChild(ed); row.appendChild(rm); row.appendChild(no); box.appendChild(row);
    $('#sheet').hidden = false;
    return;
  }
  var wx = ((x - view.ox) / view.s - mapNow.bx) / mapNow.ax, wy = ((y - view.oy) / view.s - mapNow.by) / mapNow.ay;
  var note = prompt('Drop a pin here. Note (e.g. "camp", "??? here"):', '');
  if (note && note.trim()) pinPost({ action: 'add', x: Math.round(wx * 100) / 100, y: Math.round(wy * 100) / 100, map: mapNow.num, note: note.trim() });
}
