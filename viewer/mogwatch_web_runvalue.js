// MogWatch phone page: Run value in the Counter (1.11.0; loaded by
// mogwatch_web.html, served as /runvalue.js). The PC works it out
// (mogwatch_runvalue.py) when you tap Run value: what this run's drops are
// worth at AH prices from FFXIAH. Each price is the average of the last 10
// sales, leaving out any over 3x or under 1/3 of their median. Full stacks
// at the stack price, the rest at the single price. Hidden while it's turned
// off on the PC (Menu > Run value in Counter (AH prices)).

var rvSig = '', rvOpen = false;

function rvGil(n) { return n == null ? '—' : Math.round(n).toLocaleString('en-US'); }

function rvBox() {
  var box = document.getElementById('rv');
  if (box) return box;
  var msg = document.getElementById('c-msg');
  if (!msg || !msg.parentNode) return null;
  box = el('div');
  box.id = 'rv';
  box.innerHTML = '<div class="row"><span class="muted">Run value</span><b id="rv-total" style="flex:1;color:var(--gold-l, #f0d27a)"></b>' +
    '<button class="small" id="rv-go">Run value</button><button class="small" id="rv-more">Details</button></div>' +
    '<div class="sub" id="rv-note"></div><div id="rv-rows" hidden></div>';
  msg.parentNode.insertBefore(box, msg);
  box.querySelector('#rv-go').onclick = function () {
    $('#rv-note').textContent = 'Asking the PC…';
    api('/api/counter/runvalue', { char: S.char || undefined }).then(function (r) { return r.json(); })
      .then(function (j) {
        if (!j.ok) { $('#rv-note').textContent = j.error || 'Couldn’t work it out.'; return; }
        rvSig = ''; renderRunValue();   // prices kept from earlier: same answer, so put it back in place of 'Asking the PC'
      })
      .catch(function () { $('#rv-note').textContent = 'No connection to the PC.'; });
  };
  box.querySelector('#rv-more').onclick = function () { rvOpen = !rvOpen; $('#rv-rows').hidden = !rvOpen; };
  return box;
}

function renderRunValue() {
  var box = rvBox();
  if (!box) return;
  var v = (S.extra || {}).runValue || null, sig = JSON.stringify(v);
  if (sig === rvSig) return;
  rvSig = sig;
  box.hidden = !!(v && v.off);      // turned off on the PC: Menu > Run value in Counter
  if (v && v.off) return;
  if (!v) { $('#rv-total').textContent = ''; $('#rv-note').textContent = 'AH prices from FFXIAH, when you tap.'; return; }
  $('#rv-total').textContent = (v.busy ? '' : '≈ ') + rvGil(v.total || 0) + ' gil' + (v.busy ? ' so far' : '');
  $('#rv-note').textContent = v.busy ? 'Reading prices… ' + v.done + ' of ' + v.of + ' items' :
    (v.error || (v.rows.length + ' item' + (v.rows.length === 1 ? '' : 's') + ' · Prices and sales from FFXIAH.com'));
  var rows = $('#rv-rows'); rows.textContent = '';
  v.rows.forEach(function (r) {
    var line = el('div', 'ls-row');
    var t = el('span', 'ls-nm'); t.appendChild(el('span', null, r.name)); t.appendChild(el('small', 'muted', '  ' + r.text));
    line.appendChild(t); line.appendChild(el('b', null, rvGil(r.value)));
    rows.appendChild(line);
  });
}
