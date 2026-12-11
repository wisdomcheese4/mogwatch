// MogWatch phone page: favorite items (loaded by mogwatch_web.html, served
// as /favorites.js).
//
// Tap an item in Loot > Inventory and pick "Add to favorites": a gold star
// shows to the left of its picture and Toss isn't offered for it. "Remove
// from favorites" takes the star off. Favorites are kept on the PC (the
// same list as the PC window), and the PC refuses to toss a favorite
// whatever asks it to (mogwatch_favorites.py).
function favIds() { return ((INV.data || {}).fav || []); }
function isFav(id) { return typeof id === 'number' && favIds().indexOf(id) >= 0; }
function favEntryId(entry) { return entry && typeof entry[2] === 'number' ? entry[2] : null; }
// The star (or a blank the same width, so the pictures line up) for a row.
function favMark(entry) {
  var on = isFav(favEntryId(entry));
  var s = el('span', 'fav-star' + (on ? '' : ' off'), on ? '★' : '');
  if (on) s.title = 'Favorite: can’t be tossed';
  return s;
}
// "Add to favorites" / "Remove from favorites" on an item's sheet.
function favItemSheet(box, entry) {
  var id = favEntryId(entry);
  if (id === null) return false;
  var on = isFav(id);
  var b = el('button', 'fav-btn', on ? 'Remove from favorites' : '★ Add to favorites (can’t be tossed or sold)');
  b.onclick = function () {
    closeSheet();
    api('/api/favorite', { id: id, on: !on }).then(function (r) { return r.json(); }).then(function (j) {
      if (j && j.fav && INV.data) { INV.data.fav = j.fav; renderInventory(); }
      cmdShow(on ? 'Removed from favorites.' : 'Added to favorites: it can’t be tossed.', true);
    }).catch(function () { cmdShow('Couldn’t reach the PC.', false); });
  };
  box.appendChild(b);
  return true;
}
