"""MogWatch viewer: the map's colour key can be minimized (1.12.1, PC).

The key in the map's bottom-right corner has grown (dots, widescan, party
markers, aggro rings and letters, map pins), and covers a fair part of the
map. A "Key ▾" line on top now folds it down to just that line ("Key ▸");
click it again to open it. Whether it's open is remembered (one setting for
every map window).

    install(view, load_settings, save_settings)    after everything else has added its key lines

(The phone's map key is in its Settings panel, not on the map, so it needs nothing.)
"""
import tkinter as tk

SETTING = 'mapKeyOpen'
_views = []         # every map's key, so folding one folds them all


def is_open(load_settings):
    return load_settings().get(SETTING, True) is not False


def install(view, load_settings, save_settings):
    key = getattr(view, 'key_box', None)
    if key is None:
        return None
    rows = [(w, w.pack_info()) for w in key.pack_slaves()]
    bg = key.cget('bg')
    head = tk.Label(key, text='', bg=bg, fg='#f3dfa8', anchor='w', cursor='hand2', font=('Segoe UI', 8, 'bold'))
    first = rows[0][0] if rows else None
    head.pack(fill='x', padx=8, pady=(2, 0), **({'before': first} if first is not None else {}))
    state = {'open': is_open(load_settings)}

    def show():
        head.configure(text='Key ▾' if state['open'] else 'Key ▸')
        for w, info in rows:
            try:
                if state['open']:
                    info = {k: v for k, v in info.items() if k != 'in'}
                    w.pack(**info)
                else:
                    w.pack_forget()
            except tk.TclError:
                pass
        # lines other files add later still go below; fold them too
        if not state['open']:
            for w in key.pack_slaves():
                if w is not head:
                    w.pack_forget()

    def toggle(_event=None):
        state['open'] = not state['open']
        s = load_settings()
        s[SETTING] = state['open']
        save_settings(s)
        for other in list(_views):
            try:
                other['state']['open'] = state['open']
                other['show']()
            except tk.TclError:
                _views.remove(other)
    head.bind('<Button-1>', toggle)
    entry = {'state': state, 'show': show}
    _views.append(entry)
    head.bind('<Destroy>', lambda e: _views.remove(entry) if entry in _views else None, add='+')
    # repack in the original order when opening (pack_forget loses the place in the list)
    show()
    return head
