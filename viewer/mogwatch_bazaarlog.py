"""MogWatch viewer: Bazaar (Market > Bazaar sales).

At the top, what's in your bazaar now (For sale: from your inventory, with
Change price and Take out: mogwatch_bazaarprice.py). Below it, what sold
(Sold): one row per item and price with how many sold and the gil it made,
and the total for the list. Clear sold empties the list. The addon (modules/bazaarlog.lua, the frame's 'baz' part)
reads the game's "sold to" notice; the price is the one you set, as the
addon last saw it (when you priced the item, or from your inventory).
Saved for each character (the last KEEP sales).

    configure(load, save)
    BazaarBook(name)            one per character (mogwatch_multi.Character.bazaar)
        .feed(baz) -> [new sales]
        .session_total() / .total()
        .sold_groups() -> [{'it','name','n','p','g','at','by'}] newest first
        .clear_sold()
    BazaarView(master, book_for, icons=None, store_for=None, actions=None)
"""
import threading
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_rows as rows
import mogwatch_fontsize as fontsize

SETTING = 'bazaarLog'
KEEP = 500

_store = {'load': None, 'save': None}
_lock = threading.Lock()


def configure(load, save):
    _store['load'], _store['save'] = load, save


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class BazaarBook:
    def __init__(self, name='', clock=time.time):
        self.name = name or ''
        self.clock = clock
        self.history = []           # {'at', 'it', 'name', 'n', 'by', 'p' (each, or None)}
        self.session = []
        self.seen = None
        self.rev = 0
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
        self.history = [e for e in saved.get('history') or [] if isinstance(e, dict)][-KEEP:]
        seen = saved.get('seen')
        if isinstance(seen, list) and len(seen) == 2:
            self.seen = seen
        self.rev += 1

    def _save(self):
        load, save = _store['load'], _store['save']
        if load is None or save is None or not self.name:
            return
        with _lock:
            s = load()
            all_ = s.get(SETTING) if isinstance(s.get(SETTING), dict) else {}
            all_[self.name] = {'history': self.history[-KEEP:], 'seen': self.seen}
            s[SETTING] = all_
            save(s)

    def set_name(self, name):
        if name and name != self.name:
            self.name = name
            self._load()

    def feed(self, baz):
        if not isinstance(baz, dict) or baz.get('s') is None:
            return []
        session = baz['s']
        last = self.seen[1] if self.seen and self.seen[0] == session else 0
        new = []
        for e in baz.get('e') or []:
            if not isinstance(e, dict) or not _num(e.get('i')) or e['i'] <= last:
                continue
            last = e['i']
            sale = {'at': e['at'] if _num(e.get('at')) else self.clock(), 'it': e.get('it'),
                    'name': e.get('name') or '', 'n': int(e['n']) if _num(e.get('n')) else 1,
                    'by': str(e.get('by') or ''), 'p': int(e['p']) if _num(e.get('p')) and e['p'] > 0 else None}
            new.append(sale)
            self.history.append(sale)
            self.session.append(sale)
        del self.history[:-KEEP]
        if new or not self.seen or self.seen[0] != session:
            self.seen = [session, last]
            self.rev += 1
            self._save()
        return new

    @staticmethod
    def _sum(sales):
        return sum(s['p'] * s['n'] for s in sales if s.get('p'))

    def session_total(self):
        return self._sum(self.session)

    def sold_groups(self):
        """The sold list: one row per item and price (newest sale first)."""
        groups = {}
        for s in self.history:
            key = (s.get('it'), s.get('name'), s.get('p'))
            g = groups.get(key)
            if g is None:
                g = groups[key] = {'it': s.get('it'), 'name': s.get('name') or '', 'n': 0, 'p': s.get('p'),
                                   'g': 0 if s.get('p') else None, 'at': 0, 'by': ''}
            g['n'] += s['n']
            if s.get('p') and g['g'] is not None:
                g['g'] += s['p'] * s['n']
            if (s.get('at') or 0) >= g['at']:
                g['at'], g['by'] = s.get('at') or 0, s.get('by') or ''
        return sorted(groups.values(), key=lambda g: -g['at'])

    def clear_sold(self):
        """Empties the sold list (and this session's total). Returns how many sales went."""
        n = len(self.history)
        self.history, self.session = [], []
        self.rev += 1
        self._save()
        return n

    def total(self):
        return self._sum(self.history)


def gil(n):
    return '{:,}'.format(n)



def _icon(icons, item_id, size=22):
    """The item's icon for a table row (mogwatch_icons.TkIcons), or None."""
    if icons is None or not isinstance(item_id, int) or item_id <= 0 or item_id == 0xFFFF:
        return None
    try:
        return icons.get(item_id, size)
    except Exception:
        return None


class BazaarView(tk.Frame):
    """For sale (what's in your bazaar now) and Sold (what sold, with totals).

    store_for() gives the character's inventory store (mogwatch_multi), for
    For sale; actions has change(row) and take_out(row) for its rows (None:
    no game commands from this page)."""

    def __init__(self, master, book_for, icons=None, store_for=None, actions=None):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.book_for, self.store_for, self.actions = book_for, store_for, actions
        self.icons = icons          # item icons (mogwatch_icons.TkIcons), or None
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=10, pady=(10, 2))
        tk.Label(top, text='BAZAAR', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold')).pack(side='left')
        ttk.Button(top, text='Clear sold', command=self.clear).pack(side='right')
        self.status = tk.Label(top, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
        self.status.pack(side='right', padx=8)
        self.summary = tk.Label(self, text='', bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 9), anchor='w')
        self.summary.pack(fill='x', padx=10, pady=(0, 6))
        self.list = rows.RowList(self, 'box', on_double=self._change_key, on_menu=self._menu)
        self.list.pack(fill='both', expand=True, padx=10)
        tk.Label(self, text="For sale: what's in your bazaar now (Change, or right-click to take it out; "
                            "put items in from Inventory: right-click > Bazaar...). Sold: from the game's notice "
                            'when something sells; the price is the one you set.',
                 bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                 justify='left', wraplength=fontsize.px(600)).pack(fill='x', padx=10, pady=(6, 10))
        self._rows = {}             # tree row -> For sale row
        self._sig = None
        self.refresh()

    def _store(self):
        try:
            return self.store_for() if self.store_for is not None else None
        except Exception:
            return None

    def refresh(self, force=False):
        book, store = self.book_for(), self._store()
        sig = (id(book), book.rev if book is not None else None, (store or {}).get('rev'))
        if sig == self._sig and not force:
            return
        self._sig = sig
        self._rows = {}
        out = []
        selling = bazaarprice_for_sale(store)
        worth = sum(r['p'] * r['n'] for r in selling)
        out.append({'head': 'For sale (%d)' % len(selling) + (' · %s gil' % gil(worth) if selling else '')})
        for r in selling:
            key = ('sale', r['spec'])
            self._rows[key] = r
            row = {'key': key, 'icon': _icon(self.icons, r['it'], 28) or ('blank' if self.icons else None),
                   'name': r['name'] + (' x%d' % r['n'] if r['n'] > 1 else ''), 'right': gil(r['p']) + ' gil',
                   'stats': ['each', ('%s for all' % gil(r['p'] * r['n'])) if r['n'] > 1 else '']}
            if self.actions is not None:
                row['button'] = ('Change', self._change_key)
            out.append(row)
        if not selling:
            out.append({'note': 'Nothing in your bazaar. Put items in from Inventory: right-click an item, then Bazaar...'
                        if store is not None else 'Waiting for your inventory...'})
        groups = book.sold_groups() if book is not None else []
        total = sum(g['g'] or 0 for g in groups)
        out.append({'head': 'Sold (%d)' % sum(g['n'] for g in groups) + (' · %s gil total' % gil(total) if groups else '')})
        for i, g in enumerate(groups):
            out.append({'key': ('sold', i), 'icon': _icon(self.icons, g['it'], 28) or ('blank' if self.icons else None),
                        'name': '%s ×%d' % (g['name'] or 'Item #%s' % g['it'], g['n']),
                        'right': (gil(g['g']) + ' gil') if g['g'] is not None else '?',
                        'stats': [('%s each' % gil(g['p'])) if g['p'] else 'price unknown',
                                  ('last ' + rows.when_text(g['at'])) if g['at'] else '', ('to ' + g['by']) if g['by'] else '']})
        if not groups:
            out.append({'note': 'Nothing sold yet.'})
        self.list.set_rows(out)
        if book is None:
            self.summary.configure(text='')
        else:
            self.summary.configure(text='This session: %s gil  ·  Sold list: %s gil'
                                   % (gil(book.session_total()), gil(total)))

    def _picked(self):
        return self._rows.get(self.list.selected())

    def _change_key(self, key):
        r = self._rows.get(key)
        if r is not None and self.actions is not None:
            self.actions.change(r, self, self.show)

    def _change(self):
        self._change_key(self.list.selected())

    def _menu(self, key, e):
        if key not in self._rows or self.actions is None:
            return
        r = self._rows[key]
        th = gamecmd.THEME
        menu = tk.Menu(self, tearoff=0, bg=th['PANEL_BG'], fg=th['TEXT'], activebackground=th['GOLD'],
                       activeforeground=th['BG'], font=(th['FONT'], 9))
        menu.add_command(label='Change price (%s gil)...' % gil(r['p']),
                         command=lambda: self.actions.change(r, self, self.show))
        menu.add_command(label='Take out of bazaar', command=lambda: self.actions.take_out(r, self, self.show))
        menu.tk_popup(e.x_root, e.y_root)

    def show(self, text, ok=None):
        """A game command's result, next to Clear sold."""
        th = gamecmd.THEME
        if self.winfo_exists():
            self.status.configure(text=text or '', fg=th['GOOD'] if ok else th['BAD'] if ok is False else th['MUTED'])

    def clear(self):
        book = self.book_for()
        if book is None or not book.history:
            self.show('Nothing sold to clear.')
            return
        import mogwatch_dialogs as dialogs
        if not dialogs.ask_yes_no(self, 'Clear sold', 'Clear the sold list? Its total starts again from 0.',
                                  yes='Clear', no='Keep it'):
            return
        n = book.clear_sold()
        self.show('Cleared %d sale%s.' % (n, '' if n == 1 else 's'))
        self.refresh(force=True)

    def update_payload(self, payload):
        if payload.get('baz') is not None or payload.get('inv') is not None:
            self.refresh()


def bazaarprice_for_sale(store):
    if store is None:
        return []
    import mogwatch_bazaarprice as bazaarprice
    return bazaarprice.for_sale(store)
