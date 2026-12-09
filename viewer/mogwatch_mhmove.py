"""MogWatch viewer: Mog House moves (PC and phone).

In your Mog House, "Move to" on an inventory item also offers Mog Safe, Mog
Safe 2, Storage and Mog Locker, and items in those bags can be moved out.
Outside the Mog House they aren't offered (the game only reaches them
there; the addon's frame says where you are: 'mh'). One tap moves the item;
when neither bag is your inventory it goes through it, two steps
(addon: modules/mhmove.lua and bagmove.lua). If your inventory is full to
start with, nothing moves; if the second step fails, the item goes back
where it started (modules/putback.lua).
"""
import mogwatch_bagmove as bagmove
import mogwatch_gamecmd as gamecmd

MH_BAGS = [('safe', 'Mog Safe'), ('safe2', 'Mog Safe 2'), ('storage', 'Storage'), ('locker', 'Mog Locker')]
MH_KEYS = [k for k, _n in MH_BAGS]
ALL_BAGS = bagmove.MOVE_BAGS + MH_KEYS


def in_mog_house(store):
    return bool((store or {}).get('mh'))


bagmove.EXTRA_BAGS.append(lambda in_mh: list(MH_BAGS) if in_mh else [])


def check_move(args):
    """Like bagmove.check_move, with the Mog House bags (the addon checks
    that you're in your Mog House)."""
    a = [gamecmd.clean(x) for x in args]
    if len(a) < 3 or a[0] not in ALL_BAGS or a[1] not in ALL_BAGS or not bagmove.SPEC_RE.match(a[2]):
        return ('Items can be moved between your inventory, Mog Satchel, Mog Sack, Mog Case and wardrobes '
                '(and, in your Mog House, Mog Safe, Safe 2, Storage and Locker).')
    if a[0] == a[1]:
        return 'That item is already there.'
    if len(a) > 3 and a[3] and (not bagmove.COUNT_RE.match(a[3]) or a[3] == '0' * len(a[3])):
        return 'How many to move has to be a number, 1 or more.'
    return None


gamecmd.EXTRA_CHECKS['move'] = check_move
