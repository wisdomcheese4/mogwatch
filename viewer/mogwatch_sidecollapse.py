"""MogWatch viewer: collapse the left bar (PC).

The left bar (you, your target and your party) folds away to the left so
the tabs get the whole window. A thin strip between the bar and the tabs
has the control: ◀ collapses the bar, ▶ brings it back. The strip stays
in view either way, and MogWatch remembers which way you left it
(setting 'sidebarCollapsed').

The bar keeps updating while it's folded away, so it's current the moment
it comes back. Pop-outs (Player, Target, Party window) aren't affected.

    install(app, load_settings, save_settings, theme) -> SideCollapse
"""
import tkinter as tk
import mogwatch_fontsize as fontsize

SETTING = 'sidebarCollapsed'
STRIP_WIDTH = 16


class SideCollapse:
    def __init__(self, app, load_settings, save_settings, theme):
        self.app, self.load, self.save = app, load_settings, save_settings
        self.sidebar = app.sidebar
        th = theme
        self.strip = tk.Frame(self.sidebar.master, bg=th['BG'], width=fontsize.px(STRIP_WIDTH))
        self.strip.pack(side='left', fill='y', padx=(4, 0), after=self.sidebar)
        self.strip.pack_propagate(False)
        self.button = tk.Label(self.strip, text='◀', bg=th['BUTTON_BG'], fg=th['MUTED'], font=(th['FONT'], 8),
                               cursor='hand2', pady=10)
        self.button.pack(side='top', fill='x', pady=(8, 0))
        self._colors = (th['MUTED'], th['GOLD_LIGHT'])
        for w in (self.button, self.strip):
            w.bind('<Button-1>', lambda e: self.toggle())
        self.button.bind('<Enter>', lambda e: self.button.config(fg=self._colors[1]))
        self.button.bind('<Leave>', lambda e: self.button.config(fg=self._colors[0]))
        self.collapsed = False
        if self.load().get(SETTING) is True:
            self.collapse(save=False)
        else:
            self._show_state()

    def _show_state(self):
        self.button.config(text='▶' if self.collapsed else '◀')

    def collapse(self, save=True):
        if self.collapsed:
            return
        self.sidebar.pack_forget()
        self.collapsed = True
        self._show_state()
        if save:
            self._remember()

    def expand(self, save=True):
        if not self.collapsed:
            return
        self.sidebar.pack(side='left', fill='y', before=self.strip)
        self.collapsed = False
        self._show_state()
        if save:
            self._remember()

    def toggle(self):
        if self.collapsed:
            self.expand()
        else:
            self.collapse()

    def _remember(self):
        s = self.load()
        s[SETTING] = self.collapsed
        self.save(s)


def install(app, load_settings, save_settings, theme):
    return SideCollapse(app, load_settings, save_settings, theme)
