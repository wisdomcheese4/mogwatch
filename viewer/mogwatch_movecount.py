"""MogWatch viewer: how many to move, when an item has more than one.

After picking "Move to <bag>" on a stack (Mandragora Sprout x12), this asks:
Move all, or type how many and press Move. Either way it's one move, sent
once (the addon checks the number again: modules/bagmove.lua). Opens
centred over the window it came from, like every MogWatch confirmation.

    ask(widget, name, have, to_label) -> 'all', a number as text, or None
"""
import tkinter as tk
from tkinter import ttk

import mogwatch_dialogs as dialogs
import mogwatch_gamecmd as gamecmd
import mogwatch_fontsize as fontsize


def parse(text, have):
    """The count typed, as an int from 1 to have, or None."""
    text = str(text or '').strip()
    if not text.isdigit():
        return None
    n = int(text)
    return n if 1 <= n <= have else None


class _Ask(tk.Toplevel):
    def __init__(self, widget, name, have, to_label):
        super().__init__(dialogs.owner_of(widget))
        th = gamecmd.THEME
        self.withdraw()
        self.title('Move')
        self.configure(bg=th['BG'])
        self.resizable(False, False)
        self.result, self.have = None, have
        tk.Label(self, text='Move %s to %s' % (name, to_label), bg=th['BG'], fg=th['GOLD_LIGHT'],
                 font=(th['FONT'], 11, 'bold'), wraplength=fontsize.px(380), justify='left').pack(anchor='w', padx=18, pady=(14, 2))
        tk.Label(self, text='You have %d. Move them all, or type how many.' % have, bg=th['BG'],
                 fg=th['TEXT'], font=(th['FONT'], 10)).pack(anchor='w', padx=18)
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=18, pady=(10, 4))
        self.var = tk.StringVar(value='1')
        self.entry = ttk.Entry(row, textvariable=self.var, width=6, justify='right')
        self.entry.pack(side='left')
        self.move_btn = ttk.Button(row, text='Move', command=self._some)
        self.move_btn.pack(side='left', padx=(6, 0))
        tk.Label(row, text='of %d' % have, bg=th['BG'], fg=th['TEXT'],
                 font=(th['FONT'], 9)).pack(side='left', padx=(6, 0))
        self.note = tk.Label(self, text='', bg=th['BG'], fg=th['BAD'], font=(th['FONT'], 9))
        self.note.pack(anchor='w', padx=18)
        bottom = tk.Frame(self, bg=th['BG'])
        bottom.pack(fill='x', padx=18, pady=(4, 14))
        ttk.Button(bottom, text='Cancel', command=self._cancel).pack(side='right', padx=(8, 0))
        self.all_btn = ttk.Button(bottom, text='Move all (%d)' % have, command=self._all)
        self.all_btn.pack(side='right')
        self.entry.bind('<Return>', lambda e: self._some())
        self.bind('<Escape>', lambda e: self._cancel())
        self.protocol('WM_DELETE_WINDOW', self._cancel)
        if dialogs.theme_window is not None:
            try:
                dialogs.theme_window(self)
            except Exception:
                pass
        dialogs.place_over(self, widget)
        self.deiconify()
        self.entry.select_range(0, 'end')
        self.entry.focus_set()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _some(self):
        n = parse(self.var.get(), self.have)
        if n is None:
            self.note.config(text='Type a number from 1 to %d.' % self.have)
            return
        self._close('all' if n == self.have else str(n))

    def _all(self):
        self._close('all')

    def _cancel(self):
        self._close(None)

    def _close(self, value):
        self.result = value
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


def ask(widget, name, have, to_label):
    """'all', how many as text, or None (cancelled). Doesn't ask for one."""
    if have <= 1:
        return 'all'
    box = _Ask(widget, name, have, to_label)
    box.wait_window()
    return box.result
