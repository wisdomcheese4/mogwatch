"""MogWatch viewer: Records of Eminence catalog, tidied (PC and phone).

Three changes to the full catalog (mogwatch_roecatalog.py):

- Limited-time challenges first. The game rotates these objectives and
  undertakes them for you (their description starts "[Limited-time
  Challenge]"), so they're listed at the top in their own category, with
  "Auto" in place of Accept (and first in Undertaken too).
- Vanabout objectives are hidden while Vanabout isn't on. They're the ones
  the game marks (VB) or (VBD), with plaudits as the reward. MogWatch treats
  Vanabout as on while you have one of them undertaken (the game only offers
  them then); they show in their own Vanabout category, and in search.
- Everything else Windower's roe_categories.lua leaves out is filed where it
  belongs: the Limbus chips and Proto-Ultima/Proto-Omega under Content >
  Limbus, the Escutcheon records under their craft, Lu Shang's rod under
  Fishing, and the scenario/unlock records under Other. Anything new and
  unknown still goes under "Not in a category".
"""
import mogwatch_roe as roe
import mogwatch_roecatalog as catalog

LIMITED = 'Limited-time challenges'
LIMITED_GROUP = 'Rotating (the game undertakes these)'
VANABOUT = 'Vanabout'
VANABOUT_GROUP = 'Vanabout objectives'
AUTO = 'Auto'

_CRAFTS = {'Woodworking': 'Woodworking', 'Smithing': 'Smithing', 'Goldsmithing': 'Goldsmithing',
           'Clothcraft': 'Weaving', 'Leathercraft': 'Tanning', 'Bonecraft': 'Boneworking', 'Alchemy': 'Alchemy',
           'Cooking': 'Cooking'}


def is_limited(o):
    return bool(o) and (o.get('desc') or '').lstrip().startswith('[Limited-time Challenge]')


def is_vanabout(o):
    name = (o or {}).get('name') or ''
    return name.endswith('(VB)') or name.endswith('(VBD)') or name == 'For VB'


def home(o):
    """(category, group) for an objective the categories file leaves out,
    or None when MogWatch doesn't know where it belongs."""
    name = (o or {}).get('name') or ''
    if name.startswith('Spoils (') and name.endswith(' Chip)'):
        return 'Content', 'Limbus'
    if name in ('Subjugation: Proto-Ultima', 'Subjugation: Proto-Omega'):
        return 'Content', 'Limbus'
    if name.startswith('Escutcheon: ') and name[12:] in _CRAFTS:
        return 'Crafting', 'Crafting: Escutcheon (%s)' % _CRAFTS[name[12:]]
    if name.startswith('Fishing: '):
        return 'Fishing', 'Fishing (General)'
    if (name.startswith('Scenarios ') or name.startswith('Unlock Scenarios') or name.startswith('Unlocking Scenarios')
            or name == 'Mentor License Unlock' or name.startswith('For unlocking ')):
        return 'Other', 'Scenarios and unlocks'
    return None


def refile(tree, book):
    """The catalog with the limited-time challenges first, Vanabout in its
    own category (before "Not in a category"), and the rest filed."""
    tree = [[top, [[g, list(ids)] for g, ids in groups]] for top, groups in tree]
    limited, vanabout = [], []
    for top, groups in tree:
        for g in groups:
            keep = []
            for i in g[1]:
                o = book.get(i)
                if is_limited(o):
                    limited.append(i)
                elif is_vanabout(o):
                    vanabout.append(i)
                elif top == catalog.UNCATEGORIZED and home(o):
                    cat, group = home(o)
                    tops = [t for t in tree if t[0] == cat]
                    if not tops:
                        tops = [[cat, []]]
                        tree.insert(len(tree) - 1, tops[0])
                    groups_of = [x for x in tops[0][1] if x[0] == group]
                    if not groups_of:
                        groups_of = [[group, []]]
                        tops[0][1].append(groups_of[0])
                    groups_of[0][1].append(i)
                else:
                    keep.append(i)
            g[1][:] = keep
    out = [[top, [g for g in groups if g[1]]] for top, groups in tree]
    out = [t for t in out if t[1]]
    if vanabout:
        at = len(out) - 1 if out and out[-1][0] == catalog.UNCATEGORIZED else len(out)
        out.insert(at, [VANABOUT, [[VANABOUT_GROUP, sorted(vanabout)]]])
    if limited:
        out.insert(0, [LIMITED, [[LIMITED_GROUP, sorted(limited)]]])
    return out


def vanabout_on(state, book):
    """Vanabout counts as on while one of its objectives is undertaken."""
    return any(is_vanabout(book.get(i)) for i in state.active_ids())


_ctx = {'hide_vanabout': False}
_plain_tree_for = catalog.tree_for


def tree_for(book):
    plain = _plain_tree_for(book)
    cached = book.__dict__.get('_filed')
    if cached is None or cached[0] is not plain:
        cached = book._filed = (plain, refile(plain, book))
    tree = cached[1]
    if _ctx['hide_vanabout']:
        tree = [t for t in tree if t[0] != VANABOUT]
    return tree


_plain_browse = catalog.browse


def browse(view, ui):
    state = ui['state']
    plain_row = ui['row']

    def row(i, progress=None, action=None, label=None, enabled=True, **k):
        if label == 'Accept' and is_limited(view.book.get(i)):
            return plain_row(i, progress, action, AUTO, enabled=False, **k)
        return plain_row(i, progress, action, label, enabled=enabled, **k)

    _ctx['hide_vanabout'] = not vanabout_on(state, view.book)
    try:
        return _plain_browse(view, dict(ui, row=row))
    finally:
        _ctx['hide_vanabout'] = False


_plain_search = roe.ObjectiveBook.search


def search(self, query, limit=roe.SEARCH_LIMIT, skip=()):
    """Search, leaving Vanabout objectives out while Vanabout isn't on."""
    if self.__dict__.get('_vanabout_on', True):
        return _plain_search(self, query, limit, skip)
    hidden = {i for i, o in self.objectives.items() if is_vanabout(o)}
    return _plain_search(self, query, limit, set(skip) | hidden)


_plain_load = roe.ObjectiveBook.load_folder


def load_folder(self, folder):
    """Reads the objectives, then names the category of the ones the
    categories file leaves out, as filed here (shown under each name)."""
    ok = _plain_load(self, folder)
    for o in self.objectives.values() if ok else ():
        if is_limited(o):
            o['cat'] = LIMITED
        elif is_vanabout(o):
            o['cat'] = VANABOUT
        elif not o.get('cat') and home(o):
            o['cat'] = '%s › %s' % home(o)
    return ok


_plain_parse = roe.parse_frame


def parse_frame(frame):
    """The frame's objectives, with the limited-time challenges first in
    Undertaken too (in the game's order otherwise)."""
    state = _plain_parse(frame)
    book = _ctx.get('book')
    if book is not None and state.active:
        state.active.sort(key=lambda a: not is_limited(book.get(a[0])))     # a stable sort
    return state


_plain_redraw = roe.RoeView.redraw


def redraw(self, force=False):
    _ctx['book'] = self.book
    state = roe.parse_frame((self.payload_for() or {}).get('roe'))
    self.book._vanabout_on = vanabout_on(state, self.book)
    return _plain_redraw(self, force)


catalog.tree_for = tree_for
catalog.browse = browse
roe.BROWSE = browse
roe.ObjectiveBook.search = search
roe.RoeView.redraw = redraw
roe.parse_frame = parse_frame
roe.ObjectiveBook.load_folder = load_folder
