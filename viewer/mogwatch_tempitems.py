"""MogWatch viewer: temporary items in Loot > Inventory (PC and phone).

Temporary items (handed out in a battlefield or event, gone when you leave)
sit in a bag of their own that doesn't use your inventory's slots. The
addon (modules/tempitems.lua) sends them as the frame's 'tmp' part; they're
kept with the character's bags, but apart from them: they're never counted
in a bag's used/free slots or in "All bags". The Inventory page shows them
in their own section at the top, in orange (the gold of items you can equip
or use stays for your own bags), each with a one-tap Use where the item can
be used (one /item, a game command).

    merge(store, tmp)        the frame's 'tmp' part into Character.inventory
    items(store)             [entry, ...] ([name, count, id, actions, '', slot])
    rows(store, query)       rows like mogwatch_multi.inventory_rows, b='temporary'
    can_use(entry)           True when the item can be used
"""
BAG = 'temporary'
LABEL = 'Temporary'
COLOR = '#f0a04b'          # orange: apart from the gold of usable/equippable items


def _entry_ok(e):
    return isinstance(e, list) and len(e) >= 2 and isinstance(e[1], (int, float))


def merge(store, tmp):
    """Keeps the temporary items from a frame. Returns True when they changed
    (store['rev'] goes up, like a bag arriving)."""
    if not isinstance(tmp, dict) or not isinstance(tmp.get('it'), list):
        return False
    items = [e for e in tmp['it'] if _entry_ok(e)]
    if store.get('temp') == items:
        return False
    store['temp'] = items
    store['rev'] = store.get('rev', 0) + 1
    return True


def items(store):
    return list((store or {}).get('temp') or [])


def can_use(entry):
    return len(entry) > 3 and 'u' in str(entry[3] or '') and isinstance(entry[2], (int, float))


def rows(store, query=''):
    q = (query or '').strip().lower()
    out = []
    for e in items(store):
        if not q or q in str(e[0]).lower():
            out.append({'name': str(e[0]), 'count': e[1], 'bag': LABEL, 'b': BAG, 'entry': e, 'temp': True})
    return out


def shown_with(bag_key, query):
    """Whether the Inventory page shows the temporary section: with All bags,
    your inventory, or a search."""
    return bool((query or '').strip()) or bag_key in (None, 'inventory')
