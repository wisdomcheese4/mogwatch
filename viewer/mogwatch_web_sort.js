// MogWatch phone page: the Auto sort button on Loot > Inventory (loaded by
// mogwatch_web.html, served as /sort.js).
//
// One tap asks the game to sort one bag, like the game's own Sort: the bag
// picked in the dropdown, or your inventory when "All bags" is picked. The
// game does the sorting, and the request is sent once. It's a game command
// (PIN, local network only). The idea of sending the game's own sort
// request comes from the Treasury addon by Ihina.
//
// Only functions and plain values at load time: the page calls initSort()
// once its own helpers exist.

var SORTABLE = ['inventory', 'satchel', 'sack', 'case', 'wardrobe', 'wardrobe2', 'wardrobe3', 'wardrobe4',
  'wardrobe5', 'wardrobe6', 'wardrobe7', 'wardrobe8'];
function sortBag() { return SORTABLE.indexOf(INV.bag) >= 0 ? INV.bag : 'inventory'; }
function initSort() {
  var b = el('button', 'small cmd-only', 'Auto sort'); b.id = 'inv-sort';
  b.title = 'Sort the picked bag (or your inventory), like the game’s own Sort';
  b.onclick = function () { sendCmd('sort', [sortBag()]); };
  $('#tab-inventory .bagbar').appendChild(b);
}
