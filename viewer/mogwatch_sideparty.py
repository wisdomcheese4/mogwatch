"""MogWatch viewer: the party on the left side of the main window, and a
separate party window.

Left side: under your own panel and your target, a PARTY section shows the
rest of your party (name, job, HP/MP/TP and buffs), the way earlier
versions did. Click "PARTY" (or the arrow) to collapse it to its title line
and again to show it; MogWatch remembers which.

Party window: "Party window" (next to the title) opens the party in a window
of its own, laid out like the Party tab's Party list (you included, click a
member to target them when game commands are on). It's separate from the
Party tab, which stays as it is. MogWatch remembers whether it was open and
where, and opens it again next time.

    SideParty(app, sidebar, load, save)
        .feed(payload)        every status frame for the character on screen
        .start()              after the main window is built
        .shown                True when the left-side party is showing
        .window               the party window, or None
"""
import tkinter as tk
from tkinter import ttk

SETTING = 'sideParty'          # {'shown': bool, 'window': bool, 'geometry': str}
WINDOW_GEOMETRY = '560x480'


class SideParty:
    def __init__(self, app, sidebar, load, save, PartyView, PopoutWindow, theme):
        self.app, self.load, self.save = app, load, save
        self.PartyView, self.PopoutWindow, self.th = PartyView, PopoutWindow, theme
        stored = self._stored()
        self.shown = stored.get('shown', True) is not False
        self.window = None
        self._last = None

        self.frame = tk.Frame(sidebar, bg=theme['BG'])
        self.frame.pack(fill='x', pady=(8, 0))
        head = tk.Frame(self.frame, bg=theme['BG'])
        head.pack(fill='x', pady=(0, 2))
        self.title = tk.Label(head, bg=theme['BG'], fg=theme['MUTED'], font=(theme['FONT'], 9, 'bold'),
                              cursor='hand2')
        self.title.pack(side='left')
        self.title.bind('<Button-1>', lambda e: self.toggle())
        self.window_btn = ttk.Button(head, text='⇱ Party window', command=self.toggle_window)
        self.window_btn.pack(side='right')
        self.body = tk.Frame(self.frame, bg=theme['BG'])
        self.view = self.PartyView(self.body, compact=True, title=None)
        self.view.pack(fill='x')
        self._show_state()

    # -- settings ----------------------------------------------------------

    def _stored(self):
        value = self.load().get(SETTING)
        return value if isinstance(value, dict) else {}

    def _store(self, **changes):
        settings = self.load()
        value = dict(self._stored())
        value.update(changes)
        settings[SETTING] = value
        self.save(settings)

    # -- left side: show / collapse ------------------------------------------

    def _show_state(self):
        self.title.config(text=('▾ PARTY' if self.shown else '▸ PARTY'))
        if self.shown:
            self.body.pack(fill='x')
            if self._last is not None:
                self.view.update_payload(self._last)
        else:
            self.body.pack_forget()

    def toggle(self):
        self.shown = not self.shown
        self._store(shown=self.shown)
        self._show_state()

    # -- the party window ----------------------------------------------------

    def start(self):
        if self._stored().get('window'):
            self.open_window()

    def open_window(self):
        if self.window is not None and self.window.winfo_exists():
            self.window.lift()
            return self.window
        geometry = self._stored().get('geometry') or WINDOW_GEOMETRY
        self.window = self.PopoutWindow(self.app.root, 'MogWatch - Party window', geometry,
                                        lambda parent: self.app._build_view('party', parent, docked=True),   # the Party tab's layout
                                        on_close=self.close_window)
        self.window.bind('<Configure>', self._moved, add='+')
        self._store(window=True)
        self.window_btn.config(text='Close party window')
        if self._last is not None:
            self.window.update_payload(self._last)
        return self.window

    def _moved(self, event):
        if self.window is not None and event.widget is self.window:
            # remembered on close; nothing to do on every move
            self._geometry = self.window.geometry()

    def close_window(self):
        if self.window is not None and self.window.winfo_exists():
            self._store(window=False, geometry=getattr(self, '_geometry', None) or self.window.geometry())
            self.window.destroy()
        self.window = None
        self.window_btn.config(text='⇱ Party window')

    def toggle_window(self):
        if self.window is not None and self.window.winfo_exists():
            self.close_window()
        else:
            self.open_window()

    def app_closing(self):
        """Keeps the party window's place without marking it closed, so it
        opens again next time."""
        if self.window is not None and self.window.winfo_exists():
            self._store(window=True, geometry=getattr(self, '_geometry', None) or self.window.geometry())

    # -- data ------------------------------------------------------------------

    def feed(self, payload):
        self._last = payload
        if self.shown:
            self.view.update_payload(payload)
        if self.window is not None and self.window.winfo_exists():
            self.window.update_payload(payload)
