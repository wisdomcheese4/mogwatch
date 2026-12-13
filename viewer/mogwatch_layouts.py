"""MogWatch viewer: saved pop-out layouts.

MogWatch remembers which pages you've popped out into their own windows,
and each window's size and place, and opens them that way again next time
it starts. You can also save the current set under a name (Menu > Pop-out
layouts...), e.g. "Farming" or "Healing", and switch to it later: pages in
that layout pop out where they were, everything else goes back in the main
window.

The idea of saved window layouts comes from Asura.Hinox on FFXIAH.
"""
import re
import tkinter as tk
from tkinter import ttk

import mogwatch_dialogs as dialogs
import mogwatch_fade as fade
import mogwatch_gamecmd as gamecmd
import mogwatch_fontsize as fontsize

GEOMETRY_RE = re.compile(r'^(\d{2,5})x(\d{2,5})([+-]-?\d{1,6})([+-]-?\d{1,6})$')


def clean_layout(layout, known):
    """{page key: geometry} with only known pages and readable geometry."""
    out = {}
    if isinstance(layout, dict):
        for key, geo in layout.items():
            if key in known and isinstance(geo, str) and GEOMETRY_RE.match(geo):
                out[key] = geo
    return out


def on_screen(geo, screen_w, screen_h, left=0, top=0):
    """A geometry moved back on screen if its window would be (mostly) off
    it, e.g. after a second monitor was unplugged."""
    m = GEOMETRY_RE.match(geo)
    if not m:
        return geo
    w, h, x, y = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
    w, h = min(w, screen_w), min(h, screen_h)
    if x + w - 80 < left or x > left + screen_w - 80:
        x = left + max(0, (screen_w - w) // 2)
    if y < top or y > top + screen_h - 60:
        y = top + max(0, (screen_h - h) // 3)
    return '%dx%d+%d+%d' % (w, h, x, y)


class PopoutLayouts:
    """app: the ViewerApp (its popouts, _pop_out, _dock, VIEW_TITLES).
    load()/save(dict): the app's settings file."""

    def __init__(self, app, load, save):
        self.app = app
        self.load = load
        self.save = save
        self.ready = False          # nothing is remembered while MogWatch is starting
        self._pending = None

    def known(self):
        return set(self.app.VIEW_TITLES)

    def current(self):
        """{page key: 'WxH+X+Y'} for every page popped out now."""
        out = {}
        for key, popout in list(self.app.popouts.items()):
            try:
                if popout is not None and popout.winfo_exists() and popout.winfo_viewable():
                    geo = popout.geometry()
                    if GEOMETRY_RE.match(geo):
                        out[key] = geo
            except tk.TclError:
                pass
        return out

    # -- the last layout, kept up to date --------------------------------

    def changed(self, *_args):
        """A pop-out opened, closed, moved or was resized: remember it soon."""
        if not self.ready:
            return
        if self._pending is not None:
            try:
                self.app.root.after_cancel(self._pending)
            except tk.TclError:
                pass
        self._pending = self.app.root.after(700, self._remember)

    def _remember(self):
        self._pending = None
        s = self.load()
        layout = self.current()
        if s.get('popoutLayout') != layout:
            s['popoutLayout'] = layout
            self.save(s)

    def watch(self, popout):
        """Called when a page pops out."""
        popout.bind('<Configure>', lambda e: self.changed() if e.widget is popout else None, add='+')
        self.changed()

    def restore_last(self):
        """At start: reopen the pop-outs as they were (unless turned off)."""
        s = self.load()
        if s.get('popoutRestore', True):
            self.apply(clean_layout(s.get('popoutLayout'), self.known()), dock_others=False)
        self.ready = True

    # -- applying a layout ------------------------------------------------

    def apply(self, layout, dock_others=True):
        app = self.app
        root = app.root
        sw, sh = root.winfo_vrootwidth(), root.winfo_vrootheight()
        left, top = root.winfo_vrootx(), root.winfo_vrooty()
        if dock_others:
            for key in list(app.popouts):
                if key not in layout:
                    app._dock(key)
        for key, geo in layout.items():
            popout = app.popouts.get(key)
            if popout is None or not popout.winfo_exists():
                app._pop_out(key)
                popout = app.popouts.get(key)
            if popout is not None:
                try:
                    popout.geometry(on_screen(geo, sw, sh, left, top))
                except tk.TclError:
                    pass

    # -- named layouts ----------------------------------------------------

    def names(self):
        saved = self.load().get('popoutLayouts')
        return sorted(saved, key=str.lower) if isinstance(saved, dict) else []

    def save_as(self, name):
        name = (name or '').strip()[:40]
        if not name:
            return False, 'Type a name for this layout.'
        s = self.load()
        saved = dict(s.get('popoutLayouts') or {})
        saved[name] = self.current()
        s['popoutLayouts'] = saved
        self.save(s)
        n = len(saved[name])
        return True, 'Saved "%s" (%d pop-out%s).' % (name, n, '' if n == 1 else 's')

    def open(self, name):
        saved = self.load().get('popoutLayouts') or {}
        if name not in saved:
            return False, 'There is no layout called "%s".' % name
        self.apply(clean_layout(saved[name], self.known()))
        return True, 'Opened "%s".' % name

    def remove(self, name):
        s = self.load()
        saved = dict(s.get('popoutLayouts') or {})
        if saved.pop(name, None) is None:
            return False, 'There is no layout called "%s".' % name
        s['popoutLayouts'] = saved
        self.save(s)
        return True, 'Deleted "%s".' % name

    def set_restore(self, on):
        s = self.load()
        s['popoutRestore'] = bool(on)
        self.save(s)


class LayoutsDialog(tk.Toplevel):
    """Menu > Pop-out layouts..."""

    def __init__(self, master, layouts):
        super().__init__(master)
        th = gamecmd.THEME
        self.layouts = layouts
        self.title('MogWatch - Pop-out layouts')
        self.configure(bg=th['BG'])
        self.resizable(False, False)
        lab = dict(bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9))
        tk.Label(self, text='POP-OUT LAYOUTS', bg=th['BG'], fg=th['GOLD_LIGHT'],
                 font=(th['FONT'], 9, 'bold')).pack(anchor='w', padx=12, pady=(12, 2))
        tk.Label(self, text='Which pages are popped out into their own windows, and where each window is. '
                 'Save the ones you have open now under a name, and open it again later.',
                 bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), justify='left', wraplength=fontsize.px(380)).pack(
            anchor='w', padx=12)
        self.restore = tk.BooleanVar(value=bool(layouts.load().get('popoutRestore', True)))
        tk.Checkbutton(self, text='Reopen my pop-outs as they were when MogWatch starts', variable=self.restore,
                       command=lambda: layouts.set_restore(self.restore.get()), bg=th['BG'], fg=th['TEXT'],
                       selectcolor=th['PANEL_BG'], activebackground=th['BG'], activeforeground=th['TEXT'],
                       font=(th['FONT'], 9)).pack(anchor='w', padx=8, pady=(8, 4))
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=12, pady=(4, 4))
        tk.Label(row, text='Name', **lab).pack(side='left')
        self.name = tk.StringVar()
        e = ttk.Entry(row, textvariable=self.name, width=22)
        e.pack(side='left', padx=6)
        e.bind('<Return>', lambda ev: self._save())
        ttk.Button(row, text='Save current', command=self._save).pack(side='left')
        self.list = tk.Listbox(self, height=6, bg=th['PANEL_BG'], fg=th['TEXT'], selectbackground=th['GOLD'],
                               selectforeground=th['BG'], highlightthickness=0, font=(th['FONT'], 10),
                               activestyle='none')
        self.list.pack(fill='x', padx=12, pady=(6, 4))
        self.list.bind('<Double-Button-1>', lambda e: self._open())
        btns = tk.Frame(self, bg=th['BG'])
        btns.pack(fill='x', padx=12, pady=(2, 4))
        ttk.Button(btns, text='Open', command=self._open).pack(side='left')
        ttk.Button(btns, text='Delete', command=self._delete).pack(side='left', padx=6)
        ttk.Button(btns, text='Close', command=self.destroy).pack(side='right')
        self.msg = tk.Label(self, text='', anchor='w', **lab)
        self.msg.pack(fill='x', padx=12, pady=(0, 10))
        self._fill()

    def _fill(self):
        self.list.delete(0, 'end')
        for n in self.layouts.names():
            self.list.insert('end', n)

    def _show(self, ok, text):
        th = gamecmd.THEME
        fade.show(self.msg, text, th['GOOD'] if ok else th['BAD'])

    def _picked(self):
        sel = self.list.curselection()
        return self.list.get(sel[0]) if sel else None

    def _save(self):
        ok, text = self.layouts.save_as(self.name.get())
        self._show(ok, text)
        if ok:
            self.name.set('')
            self._fill()

    def _open(self):
        name = self._picked()
        if not name:
            return self._show(False, 'Pick a layout first.')
        self._show(*self.layouts.open(name))

    def _delete(self):
        name = self._picked()
        if not name:
            return self._show(False, 'Pick a layout first.')
        if dialogs.ask_yes_no(self, 'Delete layout', 'Delete the layout "%s"?' % name):
            self._show(*self.layouts.remove(name))
            self._fill()
