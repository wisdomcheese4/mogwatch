"""MogWatch viewer: the custom front page.

A "Home" tab (on unless you turn it off in Menu > Front page), first in the row and open when
MogWatch starts, with four panels side by side; pick the page each one
shows (Map, Party list, Treasure pool, Chat...) from the box above it. Your
picks are kept. The other tabs stay as they were. (Phones keep the normal
layout; tablets have their own front page, set up on the tablet.)

The idea of a front page you lay out yourself comes from Asura.Hinox on
FFXIAH.
"""
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd

DEFAULT = ['map', 'party', 'treasure', 'chat']
EXTRA_PAGES = [('player', 'Player'), ('target', 'Target')]
KEY_MIN_HEIGHT = 380      # a map panel shorter than this hides the map's colour key


def pages(app):
    """[(key, label)] a panel can show."""
    return [(k, app.PAGE_LABELS[k]) for k in app.TAB_KEYS] + EXTRA_PAGES


def clean_picks(picks, keys):
    out = list(picks) if isinstance(picks, list) else []
    out = [p if p in keys else None for p in out[:4]]
    while len(out) < 4:
        out.append(None)
    return [p or DEFAULT[i] for i, p in enumerate(out)]


class FrontPage:
    """app: the ViewerApp. load()/save(dict): the app's settings file."""

    def __init__(self, app, load, save):
        self.app = app
        self.load = load
        self.save = save
        self.frame = None
        self.panels = []          # [{'key', 'body', 'view', 'var'}]
        self.on_var = tk.BooleanVar(value=bool((load().get('frontPage') or {}).get('on', True)))   # on unless turned off

    def keys(self):
        return [k for k, _l in pages(self.app)]

    def picks(self):
        return clean_picks((self.load().get('frontPage') or {}).get('panels'), self.keys())

    def _store(self, **changes):
        s = self.load()
        fp = dict(s.get('frontPage') or {})
        fp.update(changes)
        s['frontPage'] = fp
        self.save(s)

    # -- on and off ---------------------------------------------------------

    def start(self):
        """At start: show the Home tab (and open it) when it's turned on."""
        if self.on_var.get():
            self._build()
            self.app.notebook.select(self.frame)
        self.app.notebook.bind('<<NotebookTabChanged>>', lambda e: self._tab_changed(), add='+')

    def toggle(self):
        on = self.on_var.get()
        self._store(on=on)
        if on and self.frame is None:
            self._build()
            self.app.notebook.select(self.frame)
        elif not on and self.frame is not None:
            self.app.notebook.forget(self.frame)
            self.frame.destroy()
            self.frame = None
            self.panels = []
            self._tab_changed()

    def showing(self):
        return self.frame is not None and str(self.app.notebook.select()) == str(self.frame)

    def _tab_changed(self):
        btn = getattr(self.app, 'popout_btn', None)
        if btn is None:
            return
        if self.showing():
            btn.place_forget()
        else:
            btn.place(in_=self.app.notebook, relx=1.0, y=0, anchor='ne')

    # -- the four panels ----------------------------------------------------

    def _build(self):
        th = gamecmd.THEME
        nb = self.app.notebook
        self.frame = tk.Frame(nb, bg=th['BG'])
        nb.insert(0, self.frame, text='  Home  ')
        grid = tk.Frame(self.frame, bg=th['BG'])
        grid.pack(fill='both', expand=True, pady=(6, 0))
        for c in (0, 1):
            grid.columnconfigure(c, weight=1, uniform='fp')
            grid.rowconfigure(c, weight=1, uniform='fp')
        labels = dict(pages(self.app))
        names = [labels[k] for k in self.keys()]
        self.panels = []
        for i, key in enumerate(self.picks()):
            box = tk.Frame(grid, bg=th['BG'], highlightthickness=1, highlightbackground=th['PANEL_BG'])
            box.grid(row=i // 2, column=i % 2, sticky='nsew', padx=3, pady=3)
            head = tk.Frame(box, bg=th['BG'])
            head.pack(fill='x', padx=4, pady=(3, 0))
            var = tk.StringVar(value=labels[key])
            combo = ttk.Combobox(head, textvariable=var, values=names, state='readonly', width=16)
            combo.pack(side='left')
            body = tk.Frame(box, bg=th['BG'])
            body.pack(fill='both', expand=True)
            body.pack_propagate(False)
            panel = {'key': key, 'body': body, 'view': None, 'var': var}
            combo.bind('<<ComboboxSelected>>', lambda e, n=i: self._picked(n))
            self.panels.append(panel)
            self._fill(panel)

    def _fill(self, panel):
        for child in panel['body'].winfo_children():
            child.destroy()
        try:
            view = self.app._build_view(panel['key'], panel['body'], docked=False)
        except Exception:     # a page that can't be built here: leave the panel empty
            panel['view'] = None
            return
        view.pack(fill='both', expand=True)
        panel['view'] = view
        if panel['key'] == 'map':
            self._small_map(view)
        payload = getattr(self.app, '_last_payload', None)
        if payload is not None:
            self._feed_one(panel, dict(payload, chat=[], battle=[]), self.app.roster.map_payload())

    @staticmethod
    def _small_map(view):
        """A map in a panel is small: its colour key would cover most of it,
        so the key shows only when there's room."""
        key_box = getattr(view, 'key_box', None)
        if key_box is None:
            return

        def fit(event):
            try:
                if event.height < KEY_MIN_HEIGHT:
                    key_box.place_forget()
                elif not key_box.winfo_manager():
                    key_box.place(in_=view.canvas, relx=1.0, rely=1.0, x=-8, y=-8, anchor='se')
            except tk.TclError:
                pass
        view.canvas.bind('<Configure>', fit, add='+')
        # The map's buttons (Options, Widescan, List, Watch list...) don't fit
        # beside the map picker in a panel: give them their own row.
        top = getattr(getattr(view, 'options_btn', None), 'master', None)
        if top is None:
            return
        try:
            right = [w for w in top.pack_slaves() if w.pack_info().get('side') == 'right']
            if not right:
                return
            row = tk.Frame(top, bg=top.cget('bg'))
            row.pack(side='bottom', fill='x', pady=(4, 0), before=top.pack_slaves()[0])
            for w in right:          # first packed stays rightmost
                info = w.pack_info()
                w.pack_forget()
                w.pack(in_=row, side='right', padx=(0, 2))
                w.lift(row)          # made before the row: keep it in front of it
        except tk.TclError:
            pass

    def _picked(self, n):
        labels = {l: k for k, l in pages(self.app)}
        panel = self.panels[n]
        key = labels.get(panel['var'].get())
        if not key or key == panel['key']:
            return
        panel['key'] = key
        self._store(panels=[p['key'] for p in self.panels])
        self._fill(panel)

    # -- status frames --------------------------------------------------------

    def _feed_one(self, panel, payload, map_payload):
        view = panel['view']
        if view is None:
            return
        try:
            key = panel['key']
            if key == 'counter':
                if 'counter' in payload:
                    view.update_payload(payload.get('counter') or {})
            elif key == 'map':
                view.update_payload(dict(map_payload, chat=[], battle=[]) if map_payload is not None else payload)
            else:
                view.update_payload(payload)
        except tk.TclError:
            pass

    def feed(self, payload, map_payload):
        """Every status frame of the character on screen."""
        for panel in self.panels:
            self._feed_one(panel, payload, map_payload)

    def rebuild(self):
        """After switching character: build the panels again (their pages
        show the character on screen)."""
        for panel in self.panels:
            self._fill(panel)
