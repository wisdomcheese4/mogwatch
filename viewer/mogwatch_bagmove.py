"""MogWatch viewer: move items between bags, and toss them, from Inventory.

Right-click an item (tap it on a phone):
  * Move to ...: any item between your inventory, Mog Satchel, Mog Sack and
    Mog Case; gear between any of those and any Mog Wardrobe (and between
    wardrobes), either way. A move that doesn't touch your inventory goes
    through it, from one tap (addon: modules/bagmove.lua). If your inventory
    is full, the addon says so and nothing moves. When there's more than
    one, it asks: Move all, or how many (mogwatch_movecount.py).
  * Toss...: always asks first. From other bags the item goes through your
    inventory (mogwatch_tossany.py).
In your Mog House, Mog Safe, Safe 2, Storage and Locker join in
(mogwatch_mhmove.py). Each is a game command: off until game commands are
on, and needs the PIN.
"""
import re
import tkinter as tk

import mogwatch_dialogs as dialogs
import mogwatch_gamecmd as gamecmd
import mogwatch_movecount as movecount
import mogwatch_favorites as favorites

GENERAL = ['inventory', 'satchel', 'sack', 'case']
WARDROBES = ['wardrobe'] + ['wardrobe%d' % i for i in range(2, 9)]
MOVE_BAGS = GENERAL + WARDROBES
NAMES = {'inventory': 'Inventory', 'satchel': 'Mog Satchel', 'sack': 'Mog Sack', 'case': 'Mog Case',
         'wardrobe': 'Mog Wardrobe'}
NAMES.update({'wardrobe%d' % i: 'Mog Wardrobe %d' % i for i in range(2, 9)})
SPEC_RE = re.compile(r'^\d{1,5}:\d{1,2}$')
COUNT_RE = re.compile(r'^(all|\d{1,4})$')
# Hooks for other files: more bags (fn(in_mh) -> [(key, name)]: the Mog
# House bags, mogwatch_mhmove.py) and which bags can be tossed from
# (fn(bag_key, in_mh) -> bool: mogwatch_tossany.py).
EXTRA_BAGS = []
TOSS_FROM = [lambda bag_key, in_mh: bag_key == 'inventory']


def extra_bags(in_mh):
    out = []
    for fn in EXTRA_BAGS:
        out.extend(fn(in_mh))
    return out


def can_toss_from(bag_key, in_mh=False):
    return any(fn(bag_key, in_mh) for fn in TOSS_FROM)


def check_move(args):
    args = [gamecmd.clean(a) for a in args]
    if len(args) < 3 or args[0] not in MOVE_BAGS or args[1] not in MOVE_BAGS or not SPEC_RE.match(args[2]):
        return 'Items can be moved between your inventory, Mog Satchel, Mog Sack, Mog Case and wardrobes.'
    if args[0] == args[1]:
        return 'That item is already there.'
    if len(args) > 3 and args[3] and (not COUNT_RE.match(args[3]) or args[3] == '0' * len(args[3])):
        return 'How many to move has to be a number, 1 or more.'
    return None


def check_toss(args):
    args = [gamecmd.clean(a) for a in args]
    if len(args) < 2 or args[0] != 'inventory' or not SPEC_RE.match(args[1]):
        return 'Items can only be tossed from your inventory.'
    return None


gamecmd.EXTRA_CHECKS['move'] = check_move
gamecmd.EXTRA_CHECKS['toss'] = check_toss


def spec(entry):
    """'id:slot' for an inventory entry, or None (an addon older than 1.5.0)."""
    if (isinstance(entry, (list, tuple)) and len(entry) > 5 and isinstance(entry[2], (int, float))
            and isinstance(entry[5], (int, float))):
        return '%d:%d' % (int(entry[2]), int(entry[5]))
    return None


def is_gear(entry):
    info = gamecmd.item_actions(entry)
    return bool(info and 'e' in info[1])


def targets(from_bag, entry, available=None, in_mh=False):
    """The bags an item can be moved to from from_bag: [(key, name)].
    available: the bag keys this character has (None: all). in_mh: in your
    Mog House (its bags join in)."""
    extra = extra_bags(in_mh)
    names = dict(NAMES, **dict(extra))
    bags = MOVE_BAGS + [k for k, _n in extra]
    if from_bag not in bags or spec(entry) is None:
        return []
    gear = is_gear(entry)
    out = []
    for key in bags:
        if key == from_bag or (available is not None and key not in available):
            continue
        if (key in WARDROBES or from_bag in WARDROBES) and not gear:
            continue
        out.append((key, names[key]))
    return out


def count_of(entry):
    return int(entry[1]) if len(entry) > 1 and isinstance(entry[1], (int, float)) and entry[1] > 1 else 1


def count_text(entry):
    n = count_of(entry)
    return ' x%d' % n if n > 1 else ''


def add_menu_items(parent, menu, cmds, current_char, bag_key, entry, show_result, available=None, in_mh=False):
    """Adds "Move to" and "Toss..." to an inventory item's menu. Returns the
    menu (a new one if menu was None and there's something to add), or None."""
    where = spec(entry)
    if where is None:
        return menu
    moves = targets(bag_key, entry, available, in_mh)
    toss = can_toss_from(bag_key, in_mh) and not favorites.is_favorite(favorites.entry_id(entry))   # favorites can't be tossed
    if not moves and not toss:
        return menu
    th = gamecmd.THEME
    style = dict(tearoff=0, bg=th['PANEL_BG'], fg=th['TEXT'], activebackground=th['GOLD'],
                 activeforeground=th['BG'], font=(th['FONT'], 9))
    if menu is None:
        menu = tk.Menu(parent, **style)
    else:
        menu.add_separator()
    name = str(entry[0])

    def send(action, *args, what):
        ok, message = cmds.request(action, *args, char=current_char(), what=what, report=show_result)
        show_result(message, None if ok else False)

    if moves:
        sub = tk.Menu(menu, **style)
        have = count_of(entry)

        def move(key, label):
            how_many = movecount.ask(parent, name, have, label)
            if how_many is None:
                return
            shown = name if how_many == 'all' and have == 1 else '%s x%s' % (name, have if how_many == 'all' else how_many)
            send('move', bag_key, key, where, how_many, what='move %s to %s' % (shown, label))

        for key, label in moves:
            sub.add_command(label=label, command=lambda k=key, l=label: move(k, l))
        menu.add_cascade(label='Move to', menu=sub)
    if toss:
        def ask():
            how = ('It\'s' if bag_key == 'inventory' else
                   'It goes to your inventory first, then it\'s')
            if dialogs.ask_yes_no(parent, 'Toss', 'Toss %s%s?\n\n%s dropped for good and can\'t be got back.'
                                  % (name, count_text(entry), how), yes='Toss', no='Keep it'):
                send('toss', bag_key, where, what='toss %s' % name)
        menu.add_command(label='Toss...', command=ask)
    return menu
