"""
MogWatch: a column that scrolls, for the PC window's left sidebar (Player
and Target) and for the Player and Target pop-out windows.

It scrolls when what's in it is taller than the window (a long Stats list,
a target with many debuffs, a small screen).
The scroll bar only shows while there's something to scroll to, and the
mouse wheel scrolls the sidebar while the pointer is over it, leaving the
wheel alone everywhere else (the map's zoom, the logs).
"""

import tkinter as tk
from tkinter import ttk


class ScrollingSidebar(tk.Frame):
    """Put the panels in .inner, as you would in a plain Frame. With a width
    the column stays that wide (the sidebar); with width=None it takes
    whatever width it's given (a pop-out window)."""

    def __init__(self, master, width=330, bg='black'):
        if width is None:
            super().__init__(master, bg=bg)
        else:
            super().__init__(master, bg=bg, width=width)
        self.pack_propagate(False)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self._bar_shown = False
        self.inner.bind('<Configure>', lambda e: self._refresh())
        self.canvas.bind('<Configure>', self._on_canvas_resize)
        # On the window, not app-wide: other panels that bind the wheel
        # app-wide while the pointer is over them don't clear this one.
        self.winfo_toplevel().bind('<MouseWheel>', self._on_wheel, add='+')
        # Tk stops telling us the content's size while it's scrolled
        # completely out of view (scrolled to the bottom of Stats, then
        # Stats turned off), so also check its size a few times a second.
        self._last_req = None
        self.after(250, self._watch_size)

    def _watch_size(self):
        try:
            req = self.inner.winfo_reqheight()
            if req != self._last_req:
                self._refresh()
            self.after(250, self._watch_size)
        except tk.TclError:
            pass        # closed

    def _on_canvas_resize(self, event):
        self.canvas.itemconfig(self._window, width=event.width)
        self._refresh()

    def needs_scroll(self):
        return self.inner.winfo_reqheight() > self.canvas.winfo_height() + 1

    def _refresh(self):
        self._last_req = self.inner.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, 0, self._last_req))
        show = self.needs_scroll()
        if show and not self._bar_shown:
            self.bar.pack(side='right', fill='y', before=self.canvas)
        elif not show and self._bar_shown:
            self.bar.pack_forget()
            self.canvas.yview_moveto(0)
        self._bar_shown = show

    def contains(self, widget):
        """Is this widget part of the sidebar?"""
        mine = str(self)
        while widget is not None:
            if str(widget) == mine:
                return True
            widget = getattr(widget, 'master', None)
        return False

    def _on_wheel(self, event):
        # Tk sends the wheel to the widget under the pointer.
        under = event.widget
        if isinstance(under, str):          # a widget Tk made itself (no Python object)
            try:
                under = self.nametowidget(under)
            except (KeyError, tk.TclError):
                return None
        if not self.contains(under) or not self.needs_scroll():
            return None
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
        return 'break'
