"""Hex IDs (1.9.0): a "Hex ID" tick box in the map's Show row.

While it's ticked, each mob's hex ID (its zone index in hex, like 0C7, the
way players write it) shows after its name in the widescan list and in the
text you see when the mouse is over a mob's dot on the map. Nowhere else.
It starts unticked, and the choice is remembered (viewer settings).
The phone has its own tick box, in Settings > Map: show.
Suggested on the forums by Quetzalcoatl.Mrsnafu.
"""
import tkinter as tk

KEY = 'showHexIds'
_state = {'on': False, 'loaded': False, 'listeners': []}


def hex_id(index):
    """A zone index as players write it, like 0C7 ('' when unknown)."""
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        return ''
    return '%03X' % index


def enabled():
    return _state['on']


def label(index):
    """The hex ID while Hex ID is ticked, else ''."""
    return hex_id(index) if _state['on'] else ''


def load(load_settings):
    if not _state['loaded']:
        _state['loaded'] = True
        try:
            _state['on'] = bool(load_settings().get(KEY, False))
        except Exception:
            _state['on'] = False
    return _state['on']


def set_on(on, load_settings, save_settings):
    on = bool(on)
    _state['on'] = on
    try:
        settings = load_settings()
        settings[KEY] = on
        save_settings(settings)
    except Exception:
        pass
    for fn in list(_state['listeners']):
        try:
            fn()
        except tk.TclError:
            pass


def on_change(widget, fn):
    """Call fn whenever Hex ID is ticked or unticked, until widget is closed."""
    _state['listeners'].append(fn)

    def gone(e):
        if e.widget is widget and fn in _state['listeners']:
            _state['listeners'].remove(fn)
    widget.bind('<Destroy>', gone, add='+')


def add_checkbox(row, redraw, load_settings, save_settings, **style):
    """The tick box, at the end of the map's Show row."""
    load(load_settings)
    var = tk.BooleanVar(master=row, value=_state['on'])
    box = tk.Checkbutton(row, text='Hex ID', variable=var,
                         command=lambda: set_on(var.get(), load_settings, save_settings), **style)
    box.pack(side='left', padx=(4, 0))

    def changed():
        if var.get() != _state['on']:
            var.set(_state['on'])       # another map window changed it
        redraw()
    on_change(box, changed)
    return box
