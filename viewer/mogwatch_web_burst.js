// MogWatch phone page: magic burst elements in their own colors (loaded by
// mogwatch_web.html, served as /burst.js). The skillchain helper's
// "Burst: Fire, Light" line shows each element in its color, the same
// colors as the PC (mogwatch_burstcolors.py).
//
// Only functions and plain values at load time: the page calls
// initBurstColors() once scBox exists.

var BURST_COLORS = { Fire: '#ff6a4d', Ice: '#8fe3ff', Wind: '#72e07a', Earth: '#e0b860', Lightning: '#c98cff',
  Water: '#5a9cff', Light: '#fff4c2', Dark: '#9a90b8' };
function burstLine(elements) {
  var line = el('div', 'scb');
  line.appendChild(document.createTextNode('Burst: '));
  elements.split(', ').forEach(function (name, i) {
    if (i) line.appendChild(document.createTextNode(', '));
    var s = el('span', 'el', name); s.style.color = BURST_COLORS[name] || ''; line.appendChild(s);
  });
  return line;
}
function initBurstColors() {
  if (typeof scBox !== 'function' || scBox.colored) return;
  var plain = scBox;
  scBox = function (sc) {
    var box = plain.apply(this, arguments);
    var old = box && box.querySelector('.scb');
    if (old && sc && BURST[sc.result]) box.replaceChild(burstLine(BURST[sc.result]), old);
    return box;
  };
  scBox.colored = true;
}
