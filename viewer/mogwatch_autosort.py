"""MogWatch viewer: the Auto sort button on the Inventory page.

One tap asks the game to sort one bag, exactly like the game's own Sort:
the bag picked on the left, or your inventory when "All bags" is picked.
The game does the sorting, and the request is sent once. It's a game
command: off until you turn it on, PIN, local network only (the addon,
modules/autosort.lua, checks it all again).

The idea of sending the game's own sort request comes from the Treasury
addon by Ihina; this is MogWatch's own code.
"""
from tkinter import ttk

import mogwatch_gamecmd as gamecmd

SORTABLE = ('inventory', 'satchel', 'sack', 'case', 'wardrobe', 'wardrobe2', 'wardrobe3', 'wardrobe4',
            'wardrobe5', 'wardrobe6', 'wardrobe7', 'wardrobe8')
LABELS = {'inventory': 'Inventory', 'satchel': 'Mog Satchel', 'sack': 'Mog Sack', 'case': 'Mog Case',
          'wardrobe': 'Mog Wardrobe'}
LABELS.update({'wardrobe%d' % i: 'Mog Wardrobe %d' % i for i in range(2, 9)})


def check(args):
    if len(args) != 1 or args[0] not in SORTABLE:
        return 'MogWatch can\'t sort that bag.'
    return None


gamecmd.EXTRA_CHECKS['sort'] = check


def bag_to_sort(picked):
    """The bag a tap sorts: the one picked, or the inventory (All bags, or a
    bag the game can't sort from here like the Mog Safe)."""
    return picked if picked in SORTABLE else 'inventory'


def attach(view, bar, cmds, current_char, open_settings, picked_bag, show_result):
    """Adds Auto sort to the Inventory page's heading row (bar), left of the
    gil. picked_bag() gives the bag picked on the left (or None);
    show_result(text, ok) the result line."""

    def sort():
        if not cmds.enabled():
            open_settings()
            return
        bag = bag_to_sort(picked_bag())
        ok, message = cmds.request('sort', bag, char=current_char(), what='sort your %s' % LABELS[bag],
                                   report=show_result)
        show_result(message, None if ok else False)

    btn = ttk.Button(bar, text='Auto sort', command=sort)
    btn.pack(side='right', padx=(0, 12))
    view.autosort_button = btn
    return btn
