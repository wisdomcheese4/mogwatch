"""MogWatch: Instance timer (1.11.0), PC and phone.

A big countdown of the time left in Dynamis, Sortie, Odyssey and Ambuscade
(and other battlefields with a time limit), in the window's title row and
across the top of the phone page while you're in one.

The time comes from the game's own on-screen timer where it has one, else
from its time messages ("You will be expelled from Dynamis in 10 minutes",
"...extended by 20 minutes"): the addon reads them (modules/instancetimer.lua) and sends the
seconds left with each frame (its 'itm': {l, k, s}). Between frames it counts
down here, smoothly. It goes away when you leave the zone.

    timers = Timers()
    timers.feed(char_key, payload.get('itm'))     # every frame
    timers.left(char_key) -> seconds or None
    install(app_root, header_row, timers, current_char)     # the PC countdown
"""
import time

WARN = 5 * 60       # under this, red


def clock_text(secs):
    secs = max(0, int(secs + 0.999))
    h, rest = divmod(secs, 3600)
    m, s = divmod(rest, 60)
    return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)


class Timers:
    def __init__(self, now=time.monotonic):
        self.now = now
        self.by_char = {}           # char -> {'left', 'kind', 'at'}

    def feed(self, char, itm):
        char = char or 'solo'
        if not isinstance(itm, dict) or not isinstance(itm.get('l'), (int, float)):
            self.by_char.pop(char, None)
            return
        self.by_char[char] = {'left': float(itm['l']), 'kind': str(itm.get('k') or 'Time left'), 'at': self.now()}

    def left(self, char):
        t = self.by_char.get(char or 'solo')
        if not t:
            return None
        return max(0.0, t['left'] - (self.now() - t['at']))

    def kind(self, char):
        t = self.by_char.get(char or 'solo')
        return t['kind'] if t else None

    def extra_for(self, char):
        left = self.left(char)
        return {'instTimer': None if left is None else {'left': round(left, 1), 'kind': self.kind(char)}}


def install(root, header, timers, current_char):
    """The PC countdown: 'Dynamis  42:17 left', big, in the window's title row
    (so the pages below don't lose any height)."""
    import tkinter as tk
    import mogwatch_gamecmd as gamecmd
    th = gamecmd.THEME
    bar = tk.Frame(header, bg=th['PANEL_BG'], highlightthickness=1, highlightbackground=th['GOLD'])
    kind = tk.Label(bar, text='', bg=th['PANEL_BG'], fg=th['MUTED'], font=(th['FONT'], 11, 'bold'))
    kind.pack(side='left', padx=(10, 8))
    big = tk.Label(bar, text='', bg=th['PANEL_BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 22, 'bold'))
    big.pack(side='left')
    tk.Label(bar, text='left', bg=th['PANEL_BG'], fg=th['MUTED'], font=(th['FONT'], 11)).pack(side='left', padx=(8, 10))
    bar.big = big

    def tick():
        try:
            char = current_char()
            left = timers.left(char)
            if left is None:
                if bar.winfo_manager():
                    bar.pack_forget()
            else:
                kind.config(text=timers.kind(char) or '')
                big.config(text=clock_text(left), fg='#ff4d4d' if left < WARN else th['GOLD_LIGHT'])
                if not bar.winfo_manager():
                    bar.pack(side='left', padx=(24, 0))
            root.after(250, tick)
        except tk.TclError:
            pass

    tick()
    return bar
