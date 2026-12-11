"""MogWatch viewer: the full Records of Eminence catalog (PC and phone).

With the search box empty, RoE > Records of Eminence lists every objective
under the same categories the game's own menu uses (Tutorial, Combat (Wide
Area), Combat (Region), Fishing, Crafting, ... Other), each with its
sub-groups in the game's order. Click a category to open it, then a group;
each objective has Accept (one click, one request, like Lot and Pass),
Done for one you've finished that can't be repeated, or its progress if
you've already undertaken it. The search box still finds objectives across
every category.

The categories and their order come from Windower's res folder
(res/roe_categories.lua, next to roe_objectives.lua), read on the PC.
Objectives the file doesn't put in any category (retired or event ones)
are listed under "Not in a category" at the end.

    parse_tree(categories_text, known_ids) -> [[category, [[group, [ids]], ...]], ...]
    for_phone(book)                        the same, for /api/roe/list
"""
import os

import mogwatch_roe as roe

UNCATEGORIZED = 'Not in a category'


def parse_tree(text, known_ids):
    """Top categories in the file's order, each with its groups (sub-
    categories, in the order the file lists them) and their objectives.
    Empty groups and categories are left out."""
    return tree_from(*roe.categories_from_text(text), known_ids=known_ids)


def tree_from(cats, order, known_ids):
    """The same, from categories already read (Windower's file or the game's own)."""
    cats = {cid: dict(c, name=c['name'] or 'Category %d' % cid) for cid, c in cats.items()}
    subs = {s for c in cats.values() for s in c['subs']}
    known = set(known_ids)
    tree, placed = [], set()
    for cid in order:
        if cid in subs:
            continue
        top = cats[cid]
        groups = []
        own = [i for i in top['objs'] if i in known]
        if own:
            groups.append([top['name'], own])
        for sid in top['subs']:
            sub = cats.get(sid)
            if not sub:
                continue
            ids = [i for i in sub['objs'] if i in known]
            if ids:
                groups.append([sub['name'], ids])
        for _g, ids in groups:
            placed.update(ids)
        if groups:
            tree.append([top['name'], groups])
    rest = sorted(known - placed)
    if rest:
        tree.append([UNCATEGORIZED, [[UNCATEGORIZED, rest]]])
    return tree


def tree_for(book):
    """The book's catalog, read once from the same res folder as its objectives."""
    if not book.loaded or not book.folder:
        return []
    cached = getattr(book, '_catalog', None)
    if cached is not None and cached[0] == book.folder:
        return cached[1]
    game = getattr(book, 'game_categories', None)
    try:
        if game and game[0]:
            tree = tree_from(game[0], game[1], book.objectives.keys())     # the game's own, up to date
        else:
            with open(os.path.join(book.folder, 'roe_categories.lua'), encoding='utf-8', errors='replace') as f:
                tree = parse_tree(f.read(), book.objectives.keys())
    except OSError:
        tree = [[UNCATEGORIZED, [[UNCATEGORIZED, sorted(book.objectives)]]]]
    book._catalog = (book.folder, tree)
    return tree


def for_phone(book):
    return tree_for(book)


def count(groups):
    return sum(len(ids) for _g, ids in groups)


def browse(view, ui):
    """Draws the catalog in the RoE page (called by RoeView.redraw with the
    search box empty). ui: heading, note, row, fold (drawing helpers), state, on."""
    tree = tree_for(view.book)
    if not tree:
        return False
    opened = view.__dict__.setdefault('_roe_open', set())
    state, on = ui['state'], ui['on']
    active = dict(state.active)
    if state.limited:
        active.setdefault(state.limited[0], state.limited[1])
    full = state.known and len(state.active) >= roe.MAX_ACTIVE

    def toggle(key):
        opened.symmetric_difference_update({key})
        view.redraw(force=True)

    ui['note']('Every objective, by the game\'s categories. Click one to open it, or search above.')
    for top, groups in tree:
        tkey = 'c\x1f' + top
        ui['fold'](top, tkey in opened, count(groups), 0, lambda k=tkey: toggle(k))
        if tkey not in opened:
            continue
        for name, ids in groups:
            gkey = 'g\x1f' + top + '\x1f' + name
            ui['fold'](name, gkey in opened, len(ids), 1, lambda k=gkey: toggle(k))
            if gkey not in opened:
                continue
            for i in ids:
                o = view.book.get(i)
                if i in active:
                    ui['row'](i, active[i])                 # undertaken: its progress
                elif state.is_done(i) and not (o and o.get('repeatable')):
                    ui['row'](i, None, 'accept' if on else None, 'Done', enabled=False)
                else:
                    ui['row'](i, None, 'accept' if on else None, 'Accept', enabled=not full)
    return True


roe.BROWSE = browse
