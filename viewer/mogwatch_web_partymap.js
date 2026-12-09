// MogWatch phone page: the Party button on the map (loaded by
// mogwatch_web.html, served as /partymap.js).
//
// One tap asks the game, once, where your faraway party and alliance
// members are, the same request it sends when you open its own map
// (addon: modules/partymapcmd.lua). They show on the map as before. It's a
// game command (PIN, local network only), like Widescan, and how it went
// shows on the same line under the buttons.
//
// Only functions and plain values at load time: the page calls
// initPartyMap() after initScan().

function initPartyMap() {
  var scan = $('#m-scan');
  if (!scan) return;
  var btn = el('button', 'small cmd-only', 'Party'); btn.id = 'm-party';
  scan.parentNode.insertBefore(btn, scan);
  btn.onclick = function () { sendCmd('partymap', [], $('#m-cmdmsg')); };
}
