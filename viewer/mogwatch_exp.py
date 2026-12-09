"""MogWatch viewer: EXP tracker (Battle > EXP, next to the damage meter).

Experience, limit, merit, capacity and job points you've gained, and how
many per hour, since MogWatch started or since you last pressed Reset.
The addon (modules/exptrack.lua) reads the game's own "gains ... points"
messages and sends running totals; this keeps the start point and the
Reset, adds up across an addon reload, and works out the rates. Each of
your characters has its own (multi-boxing).

    ExpTracker()            one per character (mogwatch_multi.Character.exp)
        .feed(xp)           the frame's 'xp' part
        .reset()
        .summary()          rows and times, for the PC page and the phone
    ExpView(master, tracker_for, on_reset)
"""
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd

KEYS = (('exp', 'Experience points'), ('lp', 'Limit points'), ('merits', 'Merit points earned'),
        ('cp', 'Capacity points'), ('jp', 'Job points earned'))
MIN_HOURS = 1 / 60.0        # rates are per hour, counted over at least a minute


def _int(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else 0


class ExpTracker:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.session = None             # the addon load the totals belong to
        self.last = {k: 0 for k, _l in KEYS}
        self.carried = {k: 0 for k, _l in KEYS}   # totals from earlier addon loads
        self.base = {k: 0 for k, _l in KEYS}      # where Reset (or the start) was
        self.started = None
        self.merit_total = self.jp_total = self.chain = self.last_gain = None

    @property
    def active(self):
        return self.session is not None

    def _absolute(self, k):
        return self.carried[k] + self.last[k]

    def feed(self, xp):
        """The frame's 'xp' part. Returns True when something changed."""
        if not isinstance(xp, dict) or xp.get('s') is None:
            return False
        totals = {k: _int(xp.get(k)) for k, _l in KEYS}
        changed = False
        if self.session is None:
            # first frame: count from now, not from when the addon loaded
            self.session = xp['s']
            self.last = totals
            self.base = {k: self._absolute(k) for k, _l in KEYS}
            self.started = self.clock()
            changed = True
        else:
            if xp['s'] != self.session:      # the addon was reloaded: its totals start again from 0
                for k, _l in KEYS:
                    self.carried[k] += self.last[k]
                self.session = xp['s']
                self.last = {k: 0 for k, _l in KEYS}
            if totals != self.last:
                self.last = totals
                changed = True
        for attr, key in (('merit_total', 'meritTotal'), ('jp_total', 'jpTotal'), ('chain', 'chain'),
                          ('last_gain', 'last')):
            v = xp.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and getattr(self, attr) != v:
                setattr(self, attr, v)
                changed = True
        return changed

    def reset(self):
        self.base = {k: self._absolute(k) for k, _l in KEYS}
        self.started = self.clock()

    def gained(self, k):
        return max(0, self._absolute(k) - self.base[k])

    def hours(self):
        if self.started is None:
            return 0.0
        return max(MIN_HOURS, (self.clock() - self.started) / 3600.0)

    def per_hour(self, k):
        return int(round(self.gained(k) / self.hours())) if self.started is not None else 0

    def summary(self):
        return {'active': self.active,
                'rows': [[k, label, self.gained(k), self.per_hour(k)] for k, label in KEYS],
                'since': self.started, 'elapsed': (self.clock() - self.started) if self.started else 0,
                'meritTotal': self.merit_total, 'jpTotal': self.jp_total, 'chain': self.chain,
                'last': self.last_gain}


def elapsed_text(seconds):
    m = int(seconds // 60)
    if m < 60:
        return '%d min' % m
    return '%d h %02d min' % (m // 60, m % 60)


def number(v):
    return '{:,}'.format(int(v))


class ExpView(tk.Frame):
    """The EXP page: gained and per hour for each kind of points, Reset."""

    REFRESH_MS = 5000

    def __init__(self, master, tracker_for, on_reset):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.tracker_for, self.on_reset = tracker_for, on_reset
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(top, text='EXP TRACKER', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold')).pack(side='left')
        self.since = tk.Label(top, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8))
        self.since.pack(side='left', padx=(10, 0))
        ttk.Button(top, text='Reset', command=self._reset).pack(side='right')
        wrap = tk.Frame(self, bg=th['BG'])
        wrap.pack(fill='x', padx=10)
        self.tree = ttk.Treeview(wrap, columns=('gained', 'hour'), show='tree headings', selectmode='none',
                                 height=len(KEYS))
        self.tree.heading('#0', text='', anchor='w')
        self.tree.column('#0', width=190, anchor='w', stretch=True)
        self.tree.heading('gained', text='Gained', anchor='e')
        self.tree.column('gained', width=110, anchor='e', stretch=False)
        self.tree.heading('hour', text='Per hour', anchor='e')
        self.tree.column('hour', width=110, anchor='e', stretch=False)
        self.tree.pack(fill='x')
        for k, label in KEYS:
            self.tree.insert('', 'end', iid=k, text=label, values=('0', '0'))
        self.totals = tk.Label(self, text='', bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 10),
                               anchor='w', justify='left')
        self.totals.pack(fill='x', padx=10, pady=(8, 0))
        self.note = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                             justify='left', wraplength=520)
        self.note.pack(fill='x', padx=10, pady=(4, 10))
        self._sig = None
        self.refresh(force=True)
        self._tick()

    def _tick(self):
        if not self.winfo_exists():
            return
        self.refresh()
        self.after(self.REFRESH_MS, self._tick)

    def _reset(self):
        self.on_reset()
        self.refresh(force=True)

    def refresh(self, force=False):
        t = self.tracker_for()
        if t is None:
            return
        s = t.summary()
        sig = (s['active'], tuple((r[0], r[2], r[3]) for r in s['rows']), s['meritTotal'], s['jpTotal'],
               s['chain'], int(s['elapsed'] // 60))
        if sig == self._sig and not force:
            return
        self._sig = sig
        if s['since']:
            self.since.config(text='since %s (%s)' % (time.strftime('%H:%M', time.localtime(s['since'])),
                                                      elapsed_text(s['elapsed'])))
        else:
            self.since.config(text='')
        for k, _label, gained, hour in s['rows']:
            self.tree.item(k, values=(number(gained), number(hour)))
        parts = []
        if s['meritTotal'] is not None:
            parts.append('Merit points: %s' % number(s['meritTotal']))
        if s['jpTotal'] is not None:
            parts.append('Job points: %s' % number(s['jpTotal']))
        if s['chain']:
            parts.append('Chain #%d' % s['chain'])
        self.totals.config(text='   ·   '.join(parts))
        if not s['active']:
            self.note.config(text='Waiting for the game. (The EXP tracker needs the MogWatch 1.6.0 addon; '
                                  'reload it with //lua reload mogwatch after updating.)')
        else:
            self.note.config(text='Counted from the game\'s "gains ... points" messages while MogWatch is running. '
                                  'Merit and job point totals show after the next one you earn.')

    def update_payload(self, payload):
        if payload.get('xp') is not None:
            self.refresh()
