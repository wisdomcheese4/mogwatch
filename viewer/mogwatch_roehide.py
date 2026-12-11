"""MogWatch viewer: RoE "Hide done" (PC and phone).

A switch on RoE > Records of Eminence, saved for each character. While it's
on, objectives you've finished that can't be repeated (the ones showing
Done) leave the category lists, so what's left is what you can still do.
They're still found by the search box. Repeatable objectives never hide.

Done comes only from what the game sent this session (its completion
flags, packet 0x112, read by the addon's roe.lua); MogWatch never saves
it. So a one-time objective the game hands back (at the monthly reset or
after an update) stops being Done, shows Accept and is back in the lists
as soon as the game says so.

    configure(load, save)           once at startup (the settings file)
    is_on(name) / set_on(name, on)  the switch, per character name
    visible(tree, state, book)      the catalog without the hidden ones
    Phone(name_for)                 POST /api/roe/hidedone {char, on}; 'roeHide' in each frame
"""
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_roe as roe
import mogwatch_roecatalog as catalog

SETTING = 'roeHideDone'
LABEL = 'Hide done'

_store = {'load': None, 'save': None, 'on': None}


def configure(load, save):
    _store['load'], _store['save'], _store['on'] = load, save, None


def _names():
    """The characters with the switch on (read from the settings once; the page redraws every frame)."""
    if _store['on'] is None:
        try:
            saved = _store['load']().get(SETTING) if _store['load'] is not None else None
        except Exception:
            saved = None
        _store['on'] = {n for n, v in saved.items() if v} if isinstance(saved, dict) else set()
    return _store['on']


def is_on(name):
    return bool(name) and name in _names()


def set_on(name, on):
    if _store['load'] is None or _store['save'] is None or not name:
        return False
    settings = _store['load']()
    saved = settings.get(SETTING) if isinstance(settings.get(SETTING), dict) else {}
    if on:
        saved[name] = True
    else:
        saved.pop(name, None)
    settings[SETTING] = saved
    _store['save'](settings)
    _store['on'] = {n for n, v in saved.items() if v}
    return True


def hides(i, state, book):
    """Whether Hide done takes an objective out of the lists: the game says
    it's completed, it can't be repeated, and it isn't undertaken now."""
    o = book.get(i)
    return (state.is_done(i) is True and not (o and o.get('repeatable'))
            and i not in state.active_ids())


def visible(tree, state, book):
    out = []
    for top, groups in tree:
        kept = [[g, [i for i in ids if not hides(i, state, book)]] for g, ids in groups]
        kept = [g for g in kept if g[1]]
        if kept:
            out.append([top, kept])
    return out


def _name(view):
    payload = view.payload_for() or {}
    return payload.get('charName') or (payload.get('player') or {}).get('name') or ''


_plain_browse = roe.BROWSE


def browse(view, ui):
    if _plain_browse is None:
        return False
    if not is_on(_name(view)):
        return _plain_browse(view, ui)
    state = ui['state']
    plain_tree_for = catalog.tree_for

    def tree_for(book):
        return visible(plain_tree_for(book), state, book)

    catalog.tree_for = tree_for
    try:
        shown = _plain_browse(view, ui)
    finally:
        catalog.tree_for = plain_tree_for
    if shown and not visible(plain_tree_for(view.book), state, view.book):
        ui['note']('Every objective you can still do is done. Search above still finds the finished ones.')
    return shown


_plain_init = roe.RoeView.__init__
_plain_redraw = roe.RoeView.redraw


def __init__(self, *a, **kw):
    self._hide_var = None
    self._hide_for = None
    _plain_init(self, *a, **kw)
    th = gamecmd.THEME
    bar = None
    for child in self.winfo_children():
        if any(isinstance(w, ttk.Entry) for w in child.winfo_children()):
            bar = child
            break
    if bar is None:
        return
    self._hide_var = tk.BooleanVar(value=is_on(_name(self)))
    self._hide_for = _name(self)

    def toggle():
        set_on(_name(self), self._hide_var.get())
        self.redraw(force=True)

    tk.Checkbutton(bar, text=LABEL, variable=self._hide_var, command=toggle, bg=th['BG'], fg=th['TEXT'],
                   selectcolor=th['PANEL_BG'], activebackground=th['BG'], activeforeground=th['TEXT'],
                   font=(th['FONT'], 9)).pack(side='left', padx=(14, 0))


def redraw(self, force=False):
    var = getattr(self, '_hide_var', None)
    if var is not None:
        name = _name(self)
        on = is_on(name)
        if name != self._hide_for or on != var.get():      # another character, or the phone changed it
            self._hide_for = name
            var.set(on)
            force = True
    return _plain_redraw(self, force)


roe.BROWSE = browse
roe.RoeView.__init__ = __init__
roe.RoeView.redraw = redraw


class Phone:
    def __init__(self, name_for):
        self.name_for = name_for

    def extra_for(self, name):
        return {'roeHide': is_on(name)}

    def post(self, path, body):
        if path != '/api/roe/hidedone':
            return None
        on = body.get('on')
        if not isinstance(on, bool):
            return 400, {'ok': False, 'error': 'bad switch'}
        name = self.name_for(body.get('char') if isinstance(body.get('char'), str) else None)
        if not name:
            return 409, {'ok': False, 'error': 'No character yet.'}
        set_on(name, on)
        return 200, {'ok': True, 'on': on}
