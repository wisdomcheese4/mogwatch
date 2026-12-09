"""MogWatch viewer: magic burst elements in their own colors.

The skillchain helper on the Target panel says which elements magic burst
the skillchain that just formed ("Burst: Fire, Light"). Each element now
shows in its own color: fire red, ice light blue, wind green, earth yellow,
lightning violet, water blue, light white and dark grey-violet. The phone
uses the same colors (mogwatch_web_burst.js).
"""
import tkinter as tk

COLORS = {'Fire': '#ff6a4d', 'Ice': '#8fe3ff', 'Wind': '#72e07a', 'Earth': '#e0b860', 'Lightning': '#c98cff',
          'Water': '#5a9cff', 'Light': '#fff4c2', 'Dark': '#9a90b8'}
PREFIX = 'Burst: '


def parts(text):
    """[(text, color or None)] for a burst line: the label, then each
    element in its color, with the commas between them."""
    text = text or ''
    if not text.startswith(PREFIX):
        return [(text, None)] if text else []
    out = [(PREFIX, None)]
    for i, name in enumerate(text[len(PREFIX):].split(', ')):
        if i:
            out.append((', ', None))
        out.append((name, COLORS.get(name)))
    return out


class BurstLine(tk.Frame):
    """Stands in for the plain burst label: config(text=...) and
    cget('text') work the same, but each element gets its own color."""

    def __init__(self, master, bg, fg, font):
        super().__init__(master, bg=bg)
        self._text, self._fg, self._font, self._bg = '', fg, font, bg

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
        kw.pop('wraplength', None)        # one short line, nothing to wrap
        if 'text' in kw:
            text = kw.pop('text') or ''
            if text != self._text:
                self._text = text
                for child in self.winfo_children():
                    child.destroy()
                for bit, color in parts(text):
                    tk.Label(self, text=bit, bg=self._bg, fg=color or self._fg, font=self._font, bd=0,
                             padx=0).pack(side='left')
        if kw:
            super().configure(**kw)

    config = configure

    def cget(self, key):
        return self._text if key == 'text' else super().cget(key)


def install(target_view_class):
    """Gives every Target panel the colored burst line."""
    plain = target_view_class.__init__

    def __init__(self, *a, **k):
        plain(self, *a, **k)
        old = getattr(self, 'sc_burst', None)
        if old is None or isinstance(old, BurstLine):
            return
        self.sc_burst = BurstLine(old.master, old.cget('bg'), old.cget('fg'), old.cget('font'))
        old.destroy()

    target_view_class.__init__ = __init__
