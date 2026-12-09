"""MogWatch viewer: Toss from any bag (PC and phone).

Toss works for items outside your inventory too: Satchel, Sack, Case and the
Wardrobes anywhere, and Mog Safe, Safe 2, Storage and Locker in your Mog
House. It still asks first ("It goes to your inventory first, then it's
dropped for good"); once you confirm, the addon takes the item out to your
inventory and drops exactly what arrived, two steps from one tap
(modules/tossany.lua). If your inventory is full, nothing moves. Favorites
are never tossed, from any bag (mogwatch_favorites.py). Temporary items
can't be tossed from MogWatch.
"""
import mogwatch_bagmove as bagmove
import mogwatch_gamecmd as gamecmd
import mogwatch_mhmove as mhmove

ANYWHERE = set(bagmove.MOVE_BAGS)
MOG_HOUSE = set(mhmove.MH_KEYS)


def can_toss_from(bag_key, in_mh=False):
    return bag_key in ANYWHERE or (in_mh and bag_key in MOG_HOUSE)


bagmove.TOSS_FROM.append(can_toss_from)


def check_toss(args):
    a = [gamecmd.clean(x) for x in args]
    if len(a) < 2 or a[0] not in (ANYWHERE | MOG_HOUSE) or not bagmove.SPEC_RE.match(a[1]):
        return 'That item can\'t be tossed from here.'
    return None


gamecmd.EXTRA_CHECKS['toss'] = check_toss
