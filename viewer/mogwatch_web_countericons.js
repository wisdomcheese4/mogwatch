// MogWatch phone page: item icons on the Counter tab (loaded by
// mogwatch_web.html, served as /countericons.js).
//
// Each tracked item (Item drops, Personal drops, Equipped ammo) gets its icon
// before its name: the same icons as the Treasure pool and Inventory
// (itemIcon in /loot.js, from the PC's /icon/<item number>.png). The addon
// sends each item's number with the Counter list. Key items aren't items and
// have no icon; an item without one gets a blank the same size so the names
// still line up.
function counterIcon(section, it) {
  if (section === 'keyItems' || !it) return null;
  var img = itemIcon(typeof it.id === 'number' ? it.id : 0, 'cnt-ico');
  if (img) return img;
  var blank = document.createElement('span');
  blank.className = 'cnt-ico blank';
  return blank;
}
// Puts the icon first in a Counter row's head line.
function addCounterIcon(head, section, it) {
  var icon = counterIcon(section, it);
  if (!icon) return;
  head.insertBefore(icon, head.firstChild);
  head.classList.add('has-ico');
}
