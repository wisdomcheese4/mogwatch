"""MogWatch viewer: confirmations, warnings and result messages.

Every one opens centred over the window the command came from (a pop-out or
the main window) and on top of it, even when that window is set to "Stay on
top". (Before 1.5.0 they used Windows' own message boxes, which opened over
the main window, or behind a pop-out that stays on top.)

    ask_yes_no(widget, title, text) -> True / False
    show_info(widget, title, text), show_error(widget, title, text)
    ask_string(widget, title, prompt, initial='') -> text or None
    place_over(window, widget)   -- centre any new window over widget's window
"""
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd

# Set by the viewer: fn(window) that gives a window the app's title bar look.
theme_window = None


def owner_of(widget):
    """The top-level window a widget is in (the main window if none)."""
    try:
        return widget.winfo_toplevel() if widget is not None else tk._default_root
    except tk.TclError:
        return tk._default_root


def place_over(window, widget):
    """Centres `window` over the window `widget` is in, kept on screen, and
    on top of it (also when that window stays on top)."""
    owner = owner_of(widget)
    try:
        window.update_idletasks()
        w = window.winfo_reqwidth() if window.winfo_width() <= 1 else window.winfo_width()
        h = window.winfo_reqheight() if window.winfo_height() <= 1 else window.winfo_height()
        geo = window.geometry().split('+')[0]
        if 'x' in geo:
            gw, gh = (int(v) for v in geo.split('x'))
            if gw > 1 and gh > 1:
                w, h = max(w, gw), max(h, gh)
        if owner is not None and owner.winfo_viewable():
            x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
            y = owner.winfo_rooty() + (owner.winfo_height() - h) // 2
        else:
            x = (window.winfo_screenwidth() - w) // 2
            y = (window.winfo_screenheight() - h) // 2
        x = max(window.winfo_vrootx(), min(x, window.winfo_vrootx() + window.winfo_vrootwidth() - w))
        y = max(window.winfo_vrooty(), min(y, window.winfo_vrooty() + window.winfo_vrootheight() - h - 40))
        window.geometry('+%d+%d' % (x, y))
        if owner is not None and window is not owner:
            window.transient(owner)
            if owner.attributes('-topmost'):
                window.attributes('-topmost', True)
        window.lift()
    except tk.TclError:
        pass


class _Box(tk.Toplevel):
    def __init__(self, widget, title, text, buttons, kind='info', entry=None):
        owner = owner_of(widget)
        super().__init__(owner)
        th = gamecmd.THEME
        self.withdraw()
        self.title(title)
        self.configure(bg=th['BG'])
        self.resizable(False, False)
        self.result = None
        color = th['BAD'] if kind == 'error' else th['GOLD_LIGHT'] if kind == 'ask' else th['TEXT']
        body = tk.Frame(self, bg=th['BG'])
        body.pack(fill='both', expand=True, padx=18, pady=(16, 8))
        tk.Label(body, text={'error': '!', 'ask': '?'}.get(kind, 'i'), bg=th['BG'], fg=color,
                 font=(th['FONT'], 20, 'bold'), width=2).pack(side='left', anchor='n')
        tk.Label(body, text=text, bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 10), justify='left',
                 wraplength=380).pack(side='left', anchor='w', padx=(8, 0))
        self.var = None
        if entry is not None:
            self.var = tk.StringVar(value=entry)
            e = ttk.Entry(self, textvariable=self.var, width=36)
            e.pack(padx=18, pady=(0, 6), anchor='w')
            e.select_range(0, 'end')
            e.focus_set()
            e.bind('<Return>', lambda ev: self._done(True))
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=18, pady=(4, 14))
        first = None
        for label, value in reversed(buttons):
            b = ttk.Button(row, text=label, command=lambda v=value: self._done(v))
            b.pack(side='right', padx=(8, 0))
            first = b
        self.bind('<Escape>', lambda ev: self._done(buttons[-1][1] if len(buttons) > 1 else buttons[0][1]))
        self.protocol('WM_DELETE_WINDOW', lambda: self._done(buttons[-1][1] if len(buttons) > 1 else None))
        if theme_window is not None:
            try:
                theme_window(self)
            except Exception:
                pass
        place_over(self, widget)
        self.deiconify()
        if entry is None and first is not None:
            first.focus_set()
            self.bind('<Return>', lambda ev: self._done(buttons[0][1]))
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _done(self, value):
        self.result = value
        if self.var is not None and value is True:
            self.result = self.var.get()
        elif self.var is not None:
            self.result = None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def run(self):
        self.wait_window()
        return self.result


def ask_yes_no(widget, title, text, yes='Yes', no='No'):
    return bool(_Box(widget, title, text, [(yes, True), (no, False)], 'ask').run())


def show_info(widget, title, text):
    _Box(widget, title, text, [('OK', None)], 'info').run()


def show_error(widget, title, text):
    _Box(widget, title, text, [('OK', None)], 'error').run()


def ask_string(widget, title, prompt, initial=''):
    return _Box(widget, title, prompt, [('OK', True), ('Cancel', False)], 'ask', entry=initial or '').run()
