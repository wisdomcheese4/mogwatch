"""MogWatch viewer: Currency page (RoE > Currency).

Sparks of eminence, Unity accolades and the game's other currencies, kept
up to date from the lines the game prints when you gain them ("You receive
1,000 sparks of eminence and now possess a total of 45,000."). The addon
(modules/currency.lua) turns each line into an event; this keeps, for each
of your characters, the latest total (saved, so it's there next time) and
what you've gained since MogWatch started. A search box filters the list.

A total shows once the game has printed one: sparks and accolades lines
always carry it; for the others MogWatch adds what you gain to the last
total it saw.

    configure(load, save)        once at startup (the settings file)
    CurrencyBook(name)           one per character (mogwatch_multi.Character.currency)
        .feed(cur)               the frame's 'cur' part
        .rows()                  [key, name, total or None, gained, when]
    CurrencyView(master, book_for)
"""
import threading
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd

SETTING = 'currency'
CURRENCIES = (('sparks', 'Sparks of eminence'), ('accolades', 'Unity accolades'), ('conquest', 'Conquest points'),
              ('standing', 'Imperial standing'), ('notes', 'Allied notes'), ('bayld', 'Bayld'), ('cruor', 'Cruor'),
              ('beads', 'Escha beads'), ('silt', 'Escha silt'), ('plasm', 'Mweya plasm corpuscles'),
              ('hallmarks', 'Hallmarks'), ('potpourri', 'Potpourri'), ('gallimaufry', 'Gallimaufry'),
              ('kinetic', 'Kinetic units'), ('ichor', 'Ichor'), ('credits', 'Resistance credits'),
              ('segments', 'Mog segments'), ('zeni', 'Zeni'), ('login', 'Login points'),
              ('domain', 'Domain points'), ('voidstones', 'Voidstones'))
NAMES = dict(CURRENCIES)

_store = {'load': None, 'save': None}
_lock = threading.Lock()


def configure(load, save):
    _store['load'], _store['save'] = load, save


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0


def matches(name, query):
    q = (query or '').strip().lower()
    return not q or all(word in name.lower() for word in q.split())


class CurrencyBook:
    """One character's currencies."""

    def __init__(self, name='', clock=time.time):
        self.name = name or ''
        self.clock = clock
        self.totals = {}            # key -> {'t': total, 'at': when}
        self.gained = {}            # key -> gained since MogWatch started
        self.seen = None            # [addon session, last event number applied]
        self.loaded_for = None
        self._load()

    def _load(self):
        load = _store['load']
        if load is None or not self.name or self.loaded_for == self.name:
            return
        self.loaded_for = self.name
        try:
            saved = (load().get(SETTING) or {}).get(self.name) or {}
        except Exception:
            saved = {}
        if isinstance(saved, dict):
            for k, v in (saved.get('totals') or {}).items():
                if k in NAMES and isinstance(v, dict) and _num(v.get('t')):
                    self.totals[k] = {'t': int(v['t']), 'at': v.get('at') if _num(v.get('at')) else None}
            seen = saved.get('seen')
            if isinstance(seen, list) and len(seen) == 2:
                self.seen = seen

    def _save(self):
        load, save = _store['load'], _store['save']
        if load is None or save is None or not self.name:
            return
        with _lock:
            s = load()
            all_ = s.get(SETTING) if isinstance(s.get(SETTING), dict) else {}
            all_[self.name] = {'totals': self.totals, 'seen': self.seen}
            s[SETTING] = all_
            save(s)

    def set_name(self, name):
        if name and name != self.name:
            self.name = name
            self._load()

    def feed(self, cur):
        """The frame's 'cur' part. Returns True when something changed."""
        if not isinstance(cur, dict) or cur.get('s') is None:
            return False
        session = cur['s']
        last = self.seen[1] if self.seen and self.seen[0] == session else 0
        changed = False
        for e in cur.get('e') or []:
            if not isinstance(e, dict) or not _num(e.get('i')) or e['i'] <= last or e.get('k') not in NAMES:
                continue
            last = e['i']
            k = e['k']
            g = int(e['g']) if _num(e.get('g')) else None
            t = int(e['t']) if _num(e.get('t')) else None
            when = e.get('at') if _num(e.get('at')) else self.clock()
            if g:
                self.gained[k] = self.gained.get(k, 0) + g
            if t is not None:
                self.totals[k] = {'t': t, 'at': when}
            elif g and k in self.totals:
                self.totals[k] = {'t': self.totals[k]['t'] + g, 'at': when}
            changed = True
        if changed or not self.seen or self.seen[0] != session:
            self.seen = [session, last]
            self._save()
        return changed

    def rows(self):
        out = []
        for k, name in CURRENCIES:
            t = self.totals.get(k)
            out.append([k, name, t['t'] if t else None, self.gained.get(k, 0), t['at'] if t else None])
        return out


def when_text(at):
    if not at:
        return ''
    if time.strftime('%Y%m%d', time.localtime(at)) == time.strftime('%Y%m%d'):
        return time.strftime('%H:%M', time.localtime(at))
    return time.strftime('%b %d', time.localtime(at))


class CurrencyView(tk.Frame):
    def __init__(self, master, book_for):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.book_for = book_for
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(top, text='CURRENCY', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold')).pack(side='left')
        bar = tk.Frame(self, bg=th['BG'])
        bar.pack(fill='x', padx=10, pady=(0, 6))
        tk.Label(bar, text='Search:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.query, width=28)
        entry.pack(side='left', padx=(6, 0))
        ttk.Button(bar, text='✕', width=3, command=lambda: self.query.set('')).pack(side='left', padx=(4, 0))
        cb = self.query.trace_add('write', lambda *_a: self.refresh(force=True))
        # the trace's callback is kept by Tcl, not the page: drop it with the page, or a closed window stays in memory
        self.bind('<Destroy>', lambda e, v=self.query, cb=cb: v.trace_remove('write', cb) if e.widget is self else None,
                  add='+')
        wrap = tk.Frame(self, bg=th['BG'])
        wrap.pack(fill='both', expand=True, padx=10)
        self.tree = ttk.Treeview(wrap, columns=('total', 'gained', 'at'), show='tree headings', selectmode='browse')
        self.tree.heading('#0', text='Currency', anchor='w')
        self.tree.column('#0', width=200, anchor='w', stretch=True)
        for key, head, width in (('total', 'Total', 110), ('gained', 'This session', 100), ('at', 'Updated', 80)):
            self.tree.heading(key, text=head, anchor='e')
            self.tree.column(key, width=width, anchor='e', stretch=False)
        bar2 = ttk.Scrollbar(wrap, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar2.set)
        bar2.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        tk.Label(self, text='Every currency, read from the game\'s own Currencies lists when the addon loads and when '
                            'this page opens; between those, updated from the lines the game prints when you gain one.',
                 bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w', justify='left',
                 wraplength=520).pack(fill='x', padx=10, pady=(6, 10))
        self._sig = None
        self.refresh(force=True)

    def refresh(self, force=False):
        book = self.book_for()
        rows = book.rows() if book is not None else []
        q = self.query.get()
        shown = [r for r in rows if matches(r[1], q)]
        # currencies you have (or gained) first, the rest after
        shown.sort(key=lambda r: (not r[2] and not r[3]))
        sig = (q, tuple(tuple(r) for r in shown))
        if sig == self._sig and not force:
            return
        self._sig = sig
        self.tree.delete(*self.tree.get_children())
        for k, name, total, gained, at in shown:
            self.tree.insert('', 'end', iid=k, text=name, values=(
                '{:,}'.format(total) if total is not None else '—',
                ('+{:,}'.format(gained)) if gained else '', when_text(at)))
        if not shown:
            self.tree.insert('', 'end', text='No currency matches "%s"' % q.strip(), values=('', '', ''))

    def update_payload(self, payload):
        if payload.get('cur') is not None:
            self.refresh()
