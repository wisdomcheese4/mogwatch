"""MogWatch viewer: AH listings (Market > AH listings).

The items you've put up on the Auction House, and whether they sold. The
addon (modules/ahlist.lua, the frame's 'ahl' part) reads your listings
when you put something up and when you open "Sales status" at an Auction
House counter, and what arrives in your delivery box. A listing is marked
sold when:
  - the game says so (Sales status shows it sold),
  - gil arrives in your delivery box for exactly its price, or
  - FFXIAH shows a sale of it with your name as the seller, at its price,
    after you listed it (checked only when this page opens or you tap
    Refresh; needs a server picked in Menu > AH price server).
An item coming back to your delivery box marks it returned. Kept for each
character (the last KEEP listings) until you tap Clear finished, which drops
the ones that are over (sold, didn't sell, returned, collected).

The game doesn't always give a listing the same time while it's being put up
and later in Sales status, so an update that doesn't match a listing exactly
goes to the one still up in the same AH slot with the same item, quantity and
price (rows split that way by 1.7.0 test builds are merged when loaded).

    configure(load, save)
    AhBook(name)                one per character (mogwatch_multi.Character.ah)
        .feed(ahl)
        .open()                 listings still up (to check on FFXIAH)
        .ffxiah_sold(listing, sales, seller)
        .clear_finished()       drops the listings that are over
    AhListingsView(master, book_for, name_for)
"""
import threading
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_ffxiah as ffxiah
import mogwatch_gamecmd as gamecmd
import mogwatch_rows as rows
import mogwatch_fontsize as fontsize

SETTING = 'ahListings'
LAST = 'ahListingsLast'         # whose listings to show before the game says who you are
KEEP = 200
GIL = 0xFFFF
# 'on': up on the AH and not sold yet; 'unsold': the game says its time ran out
STATUS = {'placing': 'Being listed', 'on': 'Not sold yet', 'checking': 'Not sold yet', 'sold': 'Sold',
          'unsold': "Didn't sell", 'returned': "Didn't sell (returned)", 'ended': 'Collected',
          'gone': 'No longer listed'}
FINISHED = ('sold', 'unsold', 'returned', 'ended', 'gone')
COLOR = {'sold': 'GOOD', 'on': 'WARN', 'unsold': 'ORANGE', 'returned': 'BAD'}     # theme keys for the status
SHADES = {'WARN': '#e8c95a', 'ORANGE': '#e8995a'}      # used when the theme has none

_store = {'load': None, 'save': None}
_lock = threading.Lock()


def configure(load, save):
    _store['load'], _store['save'] = load, save


def _last_name():
    load = _store['load']
    try:
        name = (load() or {}).get(LAST) if load is not None else None
    except Exception:
        name = None
    return name if isinstance(name, str) else ''


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def key_of(l):
    return '%s:%s:%s:%s' % (l.get('it'), l.get('t'), l.get('n'), l.get('p'))


def keys_of(l):
    """A listing's own key, then the keys Sales status showed it under ('ks'):
    for a sold slot the game sends another time (not when it was listed)."""
    return [l['k']] + [k for k in l.get('ks') or [] if k != l['k']]


def _locked(fn):
    # The FFXIAH check marks sales from a worker thread (PC page or phone) while
    # game frames update the same listings on the Tk thread: one at a time.
    def run(self, *a, **k):
        with self._mx:
            return fn(self, *a, **k)
    run.__name__, run.__doc__ = fn.__name__, fn.__doc__
    return run


class AhBook:
    def __init__(self, name='', clock=time.time):
        self.name = name or _last_name()
        self.clock = clock
        self._mx = threading.RLock()
        self.listings = []          # oldest first: {'k','it','name','n','p','t','slot','st','how','at'}
        self.box_seen = set()
        self.cleared = set()        # keys of listings you cleared (Sales status may show them again)
        self.rev = 0
        self.loaded_for = None
        self._last_marked = False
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
        self.listings = [l for l in saved.get('listings') or [] if isinstance(l, dict) and l.get('k')][-KEEP:]
        self.box_seen = set(str(b) for b in saved.get('box') or [])
        self.cleared = set(str(k) for k in saved.get('cleared') or [])
        self._merge_split()
        self._merge_sold_doubles()
        self.rev += 1

    def _merge_split(self):
        # one listing saved as two rows (one while being put up, one from Sales
        # status with another time): keep the later row
        drop = []
        for i, a in enumerate(self.listings):
            if a['st'] not in ('placing', 'on', 'ended') or a.get('how'):
                continue
            for b in self.listings[i + 1:]:
                if (b is not a and b.get('slot') == a.get('slot') and b['it'] == a['it'] and b['n'] == a['n']
                        and b['p'] == a['p'] and (not a.get('t') or (b.get('t') or 0) >= a['t'])):
                    drop.append(a)
                    break
        if drop:
            self.listings = [l for l in self.listings if not any(l is d for d in drop)]

    def _merge_sold_doubles(self):
        # 1.9.0 test builds: a sold slot in Sales status (sent with another time)
        # was added as a second row, "Sold from game", next to the listing it
        # was. Fold each such row back into that listing: same slot, item,
        # quantity and price, listed no later. The listing keeps its own time.
        drop = []
        for b in self.listings:
            if b['st'] != 'sold' or b.get('how') != 'game':
                continue
            for a in reversed(self.listings):
                if (a is b or any(a is d for d in drop) or a['st'] in ('returned', 'gone')
                        or not self._same(a, b.get('slot'), b['it'], b['n'], b['p'])
                        or (a.get('t') or 0) > (b.get('t') or 0) or self._game_key(a)):
                    continue
                a['ks'] = [k for k in keys_of(a)[1:] + keys_of(b) if k != a['k']]
                if a['st'] != 'sold':
                    a['st'], a['how'], a['at'] = 'sold', 'game', a.get('at') or b.get('at')
                drop.append(b)
                break
        if drop:
            self.listings = [l for l in self.listings if not any(l is d for d in drop)]

    @staticmethod
    def _same(l, slot, it, n, p):
        return l.get('slot') == slot and l['it'] == it and l['n'] == (n or 1) and l['p'] == (p or 0)

    @staticmethod
    def _game_key(l):
        # already joined to a sold row from Sales status
        return bool(l.get('ks'))

    def _save(self):
        load, save = _store['load'], _store['save']
        if load is None or save is None or not self.name:
            return
        with _lock:
            s = load()
            all_ = s.get(SETTING) if isinstance(s.get(SETTING), dict) else {}
            all_[self.name] = {'listings': self.listings[-KEEP:], 'box': sorted(self.box_seen)[-60:],
                               'cleared': sorted(self.cleared)[-60:]}
            s[SETTING] = all_
            s[LAST] = self.name
            save(s)

    @_locked
    def set_name(self, name):
        if name and name != self.name:
            self.name = name
            self.loaded_for = None
            self.listings, self.box_seen, self.cleared = [], set(), set()
            self._load()
            self.rev += 1
        if name and self.loaded_for == name and not self._last_marked:
            self._last_marked = True
            self._mark_last()

    def _mark_last(self):
        load, save = _store['load'], _store['save']
        if load is None or save is None or not self.name:
            return
        with _lock:
            s = load()
            if s.get(LAST) != self.name:
                s[LAST] = self.name
                save(s)

    def _find(self, k):
        for l in self.listings:
            if k in keys_of(l):
                return l
        return None

    def _same_slot(self, e):
        # the listing still up in this slot with this item, quantity and price
        for l in reversed(self.listings):
            if (l['st'] in ('placing', 'on') and l.get('slot') == e['s'] and l['it'] == e['it']
                    and l['n'] == (e.get('n') or 1) and l['p'] == (e.get('p') or 0)):
                return l
        return None

    def _sold_slot(self, e):
        # Sales status shows a slot as sold, with a time that isn't when it was
        # listed (it seems to be when it sold): it's the listing already on the
        # list in that slot with that item, quantity and price, even one
        # FFXIAH already marked sold. The latest one listed no later wins.
        for l in reversed(self.listings):
            if (l['st'] not in ('returned', 'gone') and self._same(l, e['s'], e['it'], e.get('n'), e.get('p'))
                    and (l.get('t') or 0) <= (e.get('t') or 0) + 120 and not self._game_key(l)):
                return l
        return None

    def _sold(self, l, how):
        if l['st'] != 'sold' or not l.get('how'):
            l['st'], l['how'], l['at'] = 'sold', how, l.get('at') or self.clock()
            return True
        return False

    @_locked
    def feed(self, ahl):
        if not isinstance(ahl, dict):
            return False
        changed = False
        slots_now = {}
        for e in ahl.get('l') or []:
            if not isinstance(e, dict) or not _num(e.get('it')) or not _num(e.get('s')):
                continue
            k = key_of(e)
            slots_now[e['s']] = k
            if k in self.cleared:
                continue
            l = self._find(k)
            if l is None and e.get('st') == 'sold':
                l = self._sold_slot(e)
                if l is not None:
                    if any(c in self.cleared for c in keys_of(l)):
                        continue        # you cleared it: it doesn't come back
                    l.setdefault('ks', []).append(k)      # keeps its own key and listing time
                    changed = True
            if l is None:
                l = self._same_slot(e)
                if l is not None:
                    l['k'] = k
                    if e.get('t'):
                        l['t'] = e['t']
                    changed = True
            if l is None:
                l = {'k': k, 'it': e['it'], 'name': e.get('name') or '', 'n': e.get('n') or 1, 'p': e.get('p') or 0,
                     't': e.get('t') or 0, 'slot': e['s'], 'st': e.get('st') or 'on', 'how': '', 'at': None}
                self.listings.append(l)
                changed = True
            st = e.get('st')
            if st == 'sold':
                changed = self._sold(l, 'game') or changed
            # the addon keeps sending a slot's last state, so an item already back in
            # the delivery box (or sold) doesn't go back to "Not sold yet"
            elif st in ('on', 'placing', 'checking', 'unsold') and l['st'] not in ('sold', 'returned') and l['st'] != st:
                l['st'] = 'on' if st == 'checking' else st
                changed = True
        # a slot the game now shows empty: what was up there was taken down
        # (or sold and collected before MogWatch saw it)
        for s in ahl.get('x') or []:
            for l in self.listings:
                if l['st'] in ('on', 'placing') and l.get('slot') == s:
                    l['st'] = 'gone'
                    changed = True
        # a slot that now holds another listing: the old one was collected
        for l in self.listings:
            if l['st'] in ('on', 'placing') and l.get('slot') in slots_now and slots_now[l['slot']] not in keys_of(l):
                l['st'] = 'ended'
                changed = True
        for b in ahl.get('d') or []:
            if not isinstance(b, dict):
                continue
            bk = '%s:%s:%s:%s' % (b.get('it'), b.get('t'), b.get('n'), b.get('v'))
            if bk in self.box_seen:
                continue
            self.box_seen.add(bk)
            changed = True
            if b.get('it') == GIL:
                amount = {b.get('v'), b.get('n')}       # which field holds the gil isn't confirmed yet
                for l in self.listings:
                    if not l.get('paid') and l['p'] and l['p'] in amount and l['st'] in ('on', 'placing', 'ended', 'sold'):
                        l['paid'] = True
                        self._sold(l, 'delivery box')
                        break
            else:
                for l in self.listings:
                    if l['it'] == b.get('it') and l['st'] in ('on', 'unsold', 'ended') and l['n'] == b.get('n'):
                        l['st'], l['how'] = 'returned', 'delivery box'
                        break
        del self.listings[:-KEEP]
        if changed:
            self.rev += 1
            self._save()
        return changed

    @_locked
    def clear_finished(self):
        """Drops the listings that are over. Returns how many."""
        gone = [l for l in self.listings if l['st'] in FINISHED]
        if not gone:
            return 0
        for l in gone:
            self.cleared.update(keys_of(l))
        self.listings = [l for l in self.listings if l['st'] not in FINISHED]
        self.rev += 1
        self._save()
        return len(gone)

    @_locked
    def remove(self, k):
        """Drops one listing from the list (it doesn't come back if the game
        shows it again). True if it was there."""
        l = self._find(k)
        if l is None:
            return False
        self.cleared.update(keys_of(l))
        self.listings = [x for x in self.listings if x is not l]
        self.rev += 1
        self._save()
        return True

    @_locked
    def open(self):
        return [l for l in self.listings if l['st'] in ('on', 'placing')]

    @_locked
    def ffxiah_sold(self, l, sales, seller):
        """Marks the listing sold if FFXIAH has a sale of yours that fits it:
        at its price or more (a buyer's bid can be above the asking price, and
        the seller gets the bid), at or after the time it was listed. The
        earliest such sale counts, and a sale already matched to another
        listing of the same item isn't used again."""
        me = (seller or '').lower()
        taken = {(o.get('at'), o.get('buyer')) for o in self.listings
                 if o is not l and o.get('it') == l.get('it') and o.get('how') == 'FFXIAH'}
        fits = [s for s in sales or []
                if (s.get('seller') or '').lower() == me and _num(s.get('price')) and _num(l.get('p'))
                and s['price'] >= l['p'] and (s.get('at') or 0) >= (l.get('t') or 0) - 120
                and (s.get('at'), s.get('buyer')) not in taken]
        if not fits:
            return False
        s = min(fits, key=lambda x: x.get('at') or 0)
        if self._sold(l, 'FFXIAH'):
            l['at'] = s.get('at')
            l['buyer'] = s.get('buyer')
            self.rev += 1
            self._save()
        return True


def check_ffxiah(book, todo, seller):
    """Looks on FFXIAH for these listings (still up). Returns (sold found, error or None).
    Blocks: call it off the Tk thread."""
    found = 0
    for l in sorted(todo, key=lambda x: x.get('t') or 0):      # oldest listing first: it gets the earliest sale
        try:
            r = ffxiah.fetch(l['it'], stack=(l.get('n') or 1) > 1)
        except ffxiah.FfxiahError as e:
            return found, str(e)
        if book.ffxiah_sold(l, r['sales'], seller):
            found += 1
    return found, None


def _icon(icons, item_id, size=22):
    """The item's icon for a table row (mogwatch_icons.TkIcons), or None."""
    if icons is None or not isinstance(item_id, int) or item_id <= 0 or item_id == GIL:
        return None
    try:
        return icons.get(item_id, size)
    except Exception:
        return None


class AhListingsView(tk.Frame):
    def __init__(self, master, book_for, name_for, icons=None):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.book_for, self.name_for = book_for, name_for
        self.icons = icons          # item icons (mogwatch_icons.TkIcons), or None
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(top, text='AH LISTINGS', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold')).pack(side='left')
        self.whose = tk.Label(top, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
        self.whose.pack(side='left', padx=8)
        ttk.Button(top, text='Refresh', command=lambda: self.check(user=True)).pack(side='right')
        ttk.Button(top, text='Clear finished', command=self.clear).pack(side='right', padx=(0, 6))
        self.price_btn = ttk.Button(top, text='AH price', command=self.price, state='disabled')
        self.price_btn.pack(side='right', padx=(0, 6))
        self.status = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), anchor='w')
        self.status.pack(fill='x', padx=10, pady=(0, 4))     # its own line, like the phone's
        self._items = {}            # row key -> (item id, name)
        self.list = rows.RowList(self, 'box', on_click=lambda k: self.price_btn.configure(state='normal'),
                                 on_double=lambda k: self.price(), on_menu=self._menu)
        self.list.pack(fill='both', expand=True, padx=10)
        tk.Label(self, text='From the game when you list an item or open Sales status at an Auction House counter, '
                            'and from your delivery box. Refresh (or opening this page) also looks for your sales on '
                            'FFXIAH. ' + ffxiah.CREDIT + '.', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8),
                 anchor='w', justify='left', wraplength=fontsize.px(620)).pack(fill='x', padx=10, pady=(6, 10))
        self._sig = None
        self._checking = False
        self.refresh()
        self.bind('<Map>', lambda e: self.check() if e.widget is self else None, add='+')

    def refresh(self, force=False):
        book = self.book_for()
        sig = (id(book), book.rev if book is not None else None)
        if sig == self._sig and not force:
            return
        self._sig = sig
        self._items = {}
        self._keys = {}             # row key -> the listing's key in the book
        self.price_btn.configure(state='disabled')
        self.whose.configure(text=book.name if book is not None and book.name else '')
        th = gamecmd.THEME
        out = []
        for i, l in enumerate(reversed(book.listings if book is not None else [])):
            state = STATUS.get(l['st'], l['st'])
            if l['st'] == 'sold' and l.get('buyer'):
                state += ' to %s' % l['buyer']
            key = COLOR.get(l['st'])
            color = (th.get(key) or SHADES.get(key)) if key else None
            out.append({'key': i, 'icon': _icon(self.icons, l.get('it'), 28) or ('blank' if self.icons else None),
                        'name': (l['name'] or 'Item #%s' % l['it']) + (' x%d' % l['n'] if l['n'] > 1 else ''),
                        'right': ffxiah.gil(l['p']) + ' gil', 'right_color': color,
                        'stats': [(state, color) if color else state, ('from ' + l['how']) if l.get('how') else '',
                                  ('Listed ' + rows.when_text(l['t'])) if l.get('t') else '']})
            self._items[i] = (l['it'], l['name'])
            self._keys[i] = l['k']
        if book is None or not book.listings:
            out.append({'note': 'No listings yet: put something up, or open Sales status at an Auction House counter.'})
        self.list.set_rows(out)

    def _picked(self):
        return self._items.get(self.list.selected())

    def price(self):
        """AH price (FFXIAH) for the selected listing's item."""
        got = self._picked()
        if got:
            import mogwatch_ahprice as ahprice
            ahprice.show(self, got[0], got[1] or None)

    def _menu(self, key, e):
        if key not in self._items:
            return
        self.price_btn.configure(state='normal')
        import mogwatch_ahprice as ahprice
        it, name = self._items[key]
        menu = ahprice.add_menu_item(None, self, it, name or None)
        if menu is None:
            menu = tk.Menu(self, tearoff=0)
        else:
            menu.add_separator()
        # for one the game no longer has (taken down while MogWatch wasn't looking)
        menu.add_command(label='Remove from this list', command=lambda k=key: self.remove(k))
        menu.tk_popup(e.x_root, e.y_root)

    def remove(self, row_key):
        """Takes one listing off MogWatch's list (not off the Auction House)."""
        book, k = self.book_for(), getattr(self, '_keys', {}).get(row_key)
        if book is None or k is None:
            return False
        name = (self._items.get(row_key) or (None, ''))[1] or 'the listing'
        if book.remove(k):
            self.status.configure(text='Removed %s from this list.' % name)
            self.refresh()
            return True
        return False

    def clear(self):
        book = self.book_for()
        n = book.clear_finished() if book is not None else 0
        self.status.configure(text=('Cleared %d finished listing%s.' % (n, '' if n == 1 else 's')) if n else
                              'Nothing finished to clear.')
        self.refresh()

    def check(self, user=False):
        """Looks on FFXIAH for the listings still up (only on open or Refresh)."""
        book = self.book_for()
        if book is None or self._checking:
            return
        todo = book.open()
        if not todo:
            if user:
                self.status.configure(text='Nothing on auction to check.')
            return
        if ffxiah.server() is None:
            if user:
                import mogwatch_ahprice as ahprice
                ahprice.need_server(self)
            else:
                self.status.configure(text='Pick a server (Menu > AH price server) to check FFXIAH.')
            return
        seller = self.name_for() or ''
        self._checking = True
        self.status.configure(text='Checking FFXIAH...')

        box = []

        def work():
            box.append(check_ffxiah(book, todo, seller))

        def poll():
            if not self.winfo_exists():
                return
            if not box:
                self.after(100, poll)
                return
            found, failed = box[0]
            self._checking = False
            self.status.configure(text=('FFXIAH: %s' % failed) if failed else
                                  ('FFXIAH: %d sold' % found if found else 'FFXIAH: no new sales'))
            self.refresh()
        threading.Thread(target=work, daemon=True).start()
        self.after(100, poll)

    def update_payload(self, payload):
        if payload.get('ahl') is not None:
            self.refresh()
