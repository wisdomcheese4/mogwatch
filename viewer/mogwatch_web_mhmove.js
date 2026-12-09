// MogWatch phone page: Mog House moves and Toss from any bag (loaded by
// mogwatch_web.html, served as /mhmove.js).
//
// In your Mog House, "Move to" also offers Mog Safe, Mog Safe 2, Storage
// and Mog Locker (and items in them can be moved out); outside it they're
// hidden. A move between two bags that aren't your inventory goes through
// it from one tap; if your inventory is full, nothing moves; if the second
// step fails, the item goes back where it started and the page says why.
//
// Toss works from any bag you can move from: the page asks first, then the
// item goes to your inventory and is dropped. Favorites are never tossed.
// The PC and the addon (modules/mhmove.lua, putback.lua, tossany.lua)
// check it all again.
//
// Only functions and plain values at load time.

var MH_BAGS = ['safe', 'safe2', 'storage', 'locker'];
var MH_NAMES = { safe: 'Mog Safe', safe2: 'Mog Safe 2', storage: 'Storage', locker: 'Mog Locker' };
function inMogHouse() { return !!(INV.data || {}).mh; }
// The bags Move to can offer right now (moveTargets in /loot.js).
function moveBags() { return inMogHouse() ? MOVE_BAGS.concat(MH_BAGS) : MOVE_BAGS; }
function bagName(k) { return BAG_NAMES[k] || MH_NAMES[k] || k; }
function canTossFrom(bag) {
  return MOVE_BAGS.indexOf(bag) >= 0 || (inMogHouse() && MH_BAGS.indexOf(bag) >= 0);
}
