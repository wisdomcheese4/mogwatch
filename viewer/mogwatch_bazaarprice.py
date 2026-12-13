"""MogWatch viewer: put items in your bazaar, change their price, take them out.

Right-click an item on the Inventory page: "Bazaar..." asks for a price
(gil each) and sends one request (the addon: modules/bazaarcmd.lua). An item
in another bag goes to your inventory first and is priced there, as part of
the same tap. An item already in your bazaar offers "Change bazaar price..."
and "Take out of bazaar" instead. The Bazaar page's For sale list has the
same two. Like every game command it needs game commands turned on (and the
PIN on a phone).

    price_of(entry) -> its bazaar price (0: not in your bazaar)
    for_sale(store) -> [{'it','name','n','p','spec'}] what's in your bazaar now
    check_bazaar(args) -> None or what's wrong (gamecmd.EXTRA_CHECKS['bazaar'])
    add_menu_items(parent, menu, cmds, current_char, bag_key, entry, show_result, in_mh=False)
    ask_price(widget, name, have, now=0) -> price as text, or None
    send(cmds, current_char, show_result, bag_key, spec, price, name, count=1)
"""
import re
import tkinter as tk
from tkinter import ttk

import mogwatch_bagmove as bagmove
import mogwatch_dialogs as dialogs
import mogwatch_favorites as favorites
import mogwatch_gamecmd as gamecmd
import mogwatch_fontsize as fontsize

MAX_PRICE = 999999999
PRICE_RE = re.compile(r'^\d{1,9}$')


def gil(n):
    return '{:,}'.format(int(n))


def price_of(entry):
    """The bazaar price the addon sent with an inventory entry (0 if none)."""
    if isinstance(entry, (list, tuple)) and len(entry) > 6 and isinstance(entry[6], (int, float)) \
            and not isinstance(entry[6], bool) and entry[6] > 0:
        return int(entry[6])
    return 0


def for_sale(store):
    """What's in your bazaar now, from the inventory MogWatch has: one row per
    inventory slot with a price."""
    bag = ((store or {}).get('bags') or {}).get('inventory') or {}
    out = []
    for entry in bag.get('it') or []:
        p = price_of(entry)
        where = bagmove.spec(entry)
        if p and where:
            n = int(entry[1]) if isinstance(entry[1], (int, float)) and entry[1] > 0 else 1
            out.append({'it': int(entry[2]), 'name': str(entry[0]), 'n': n, 'p': p, 'spec': where})
    return out


def parse_price(text):
    """The price typed (commas and spaces allowed), as an int, or None."""
    text = re.sub(r'[\s,]', '', str(text or ''))
    if not PRICE_RE.match(text):
        return None
    n = int(text)
    return n if n <= MAX_PRICE else None


def check_bazaar(args):
    args = [gamecmd.clean(a) for a in args]
    bags = set(bagmove.MOVE_BAGS) | set(getattr(bagmove, 'MH_BAGS', ()))
    for fn in bagmove.EXTRA_BAGS:
        bags |= set(fn(True))
    if len(args) < 3 or args[0] not in bags or not bagmove.SPEC_RE.match(args[1]):
        return 'Items go in your bazaar from your inventory or a bag MogWatch can move from.'
    if not PRICE_RE.match(args[2]) or int(args[2]) > MAX_PRICE:
        return 'The price has to be a whole number of gil, 0 up to 999,999,999.'
    if args[2] == '0' * len(args[2]) and args[0] != 'inventory':
        return 'Only items in your inventory can be in your bazaar.'
    if args[2] != '0' * len(args[2]) and favorites.is_favorite(args[1].split(':', 1)[0]):
        return "That item is a favorite, so it can't go in your bazaar. Remove it from favorites first."
    return None


gamecmd.EXTRA_CHECKS['bazaar'] = check_bazaar


def send(cmds, current_char, show_result, bag_key, spec, price, name, count=1):
    n = ' x%d' % count if count > 1 else ''
    if price == 0:
        what = 'take %s%s out of your bazaar' % (name, n)
    else:
        what = 'put %s%s in your bazaar for %s gil each' % (name, n, gil(price))
    ok, message = cmds.request('bazaar', bag_key, spec, str(price), char=current_char(), what=what,
                               report=show_result)
    show_result(message, None if ok else False)
    return ok


def add_menu_items(parent, menu, cmds, current_char, bag_key, entry, show_result, in_mh=False):
    """Adds "Bazaar..." (or "Change bazaar price..." and "Take out of bazaar")
    to an inventory item's menu. Returns the menu (a new one if needed)."""
    where = bagmove.spec(entry)
    if where is None or bag_key == 'temporary':
        return menu
    allowed = bag_key in bagmove.MOVE_BAGS or bag_key in bagmove.extra_bags(in_mh)
    if not allowed:
        return menu
    th = gamecmd.THEME
    if menu is None:
        menu = tk.Menu(parent, tearoff=0, bg=th['PANEL_BG'], fg=th['TEXT'], activebackground=th['GOLD'],
                       activeforeground=th['BG'], font=(th['FONT'], 9))
    else:
        menu.add_separator()
    name = str(entry[0])
    have = bagmove.count_of(entry)
    now = price_of(entry) if bag_key == 'inventory' else 0

    def price():
        p = ask_price(parent, name, have, now, bag_key)
        if p is not None:
            send(cmds, current_char, show_result, bag_key, where, p, name, have)

    fav = favorites.is_favorite(favorites.entry_id(entry))
    if now:
        if not fav:
            menu.add_command(label='Change bazaar price (%s gil)...' % gil(now), command=price)
        menu.add_command(label='Take out of bazaar',
                         command=lambda: send(cmds, current_char, show_result, bag_key, where, 0, name, have))
    elif fav:
        menu.add_command(label="Bazaar... (a favorite can't be sold)", state='disabled')
    else:
        menu.add_command(label='Bazaar...', command=price)
    return menu


class Actions:
    """Change price and Take out for the Bazaar page's For sale rows."""

    def __init__(self, cmds, current_char):
        self.cmds, self.current_char = cmds, current_char

    def _ready(self, show):
        if not self.cmds.enabled():
            show('Turn on game commands (Menu > Game commands) to change your bazaar.', False)
            return False
        return True

    def change(self, row, widget, show):
        if not self._ready(show):
            return
        p = ask_price(widget, row['name'], row['n'], row['p'])
        if p is not None and p != row['p']:
            send(self.cmds, self.current_char, show, 'inventory', row['spec'], p, row['name'], row['n'])

    def take_out(self, row, widget, show):
        if self._ready(show):
            send(self.cmds, self.current_char, show, 'inventory', row['spec'], 0, row['name'], row['n'])


class _Ask(tk.Toplevel):
    def __init__(self, widget, name, have, now, bag_key):
        super().__init__(dialogs.owner_of(widget))
        th = gamecmd.THEME
        self.withdraw()
        self.title('Bazaar')
        self.configure(bg=th['BG'])
        self.resizable(False, False)
        self.result = None
        what = '%s x%d' % (name, have) if have > 1 else name
        tk.Label(self, text=('Change the price of %s' if now else 'Put %s in your bazaar') % what, bg=th['BG'],
                 fg=th['GOLD_LIGHT'], font=(th['FONT'], 11, 'bold'), wraplength=fontsize.px(380),
                 justify='left').pack(anchor='w', padx=18, pady=(14, 2))
        note = 'Price for each one, in gil.'
        if bag_key != 'inventory':
            note += ' It goes to your inventory first (only your inventory can be in a bazaar).'
        tk.Label(self, text=note, bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 10), wraplength=fontsize.px(380),
                 justify='left').pack(anchor='w', padx=18)
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=18, pady=(10, 4))
        self.entry = ttk.Entry(row, width=14, justify='right')
        self.entry.insert(0, gil(now) if now else '')
        self.entry.pack(side='left')
        tk.Label(row, text='gil each', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left', padx=(6, 0))
        self.note = tk.Label(self, text='', bg=th['BG'], fg=th['BAD'], font=(th['FONT'], 9))
        self.note.pack(anchor='w', padx=18)
        bottom = tk.Frame(self, bg=th['BG'])
        bottom.pack(fill='x', padx=18, pady=(4, 14))
        ttk.Button(bottom, text='Cancel', command=lambda: self._close(None)).pack(side='right', padx=(8, 0))
        self.set_btn = ttk.Button(bottom, text='Set price', command=self._set)
        self.set_btn.pack(side='right')
        self.entry.bind('<Return>', lambda e: self._set())
        self.bind('<Escape>', lambda e: self._close(None))
        self.protocol('WM_DELETE_WINDOW', lambda: self._close(None))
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

    def _set(self):
        p = parse_price(self.entry.get())
        if p is None or p == 0:
            self.note.config(text='Type a price from 1 to 999,999,999 gil.')
            return
        self._close(p)

    def _close(self, value):
        self.result = value
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


def ask_price(widget, name, have, now=0, bag_key='inventory'):
    """The price typed (an int, 1 or more), or None (cancelled)."""
    box = _Ask(widget, name, have, now, bag_key)
    box.wait_window()
    return box.result
