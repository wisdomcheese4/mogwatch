"""MogWatch viewer: "AH price" for an item (Inventory, Counter, Treasure pool).

Tap an item's "AH price" (its menu in the Inventory and Counter, the AH
Price button next to Lot and Pass in the Treasure pool) to see its last 10
Auction House sales on your server from FFXIAH: price, when, seller and
buyer, single and stack for items that stack, and how many are up for sale
now (FFXIAH's Stock count, 1.9.0). Nothing is looked up until
you tap; answers are kept for 15 minutes (mogwatch_ffxiah.py). With no
server picked, a popup says where to pick one (Menu > AH price server).

    install_menu(app, menu)            the Menu's "AH price server" choices
    show(parent, item_id, name)        the popup
    add_menu_item(menu, parent, item_id, name)   for item menus
    attach_treasure(view, cmds)        the AH Price button on each pool item
"""
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

import mogwatch_dialogs as dialogs
import mogwatch_ffxiah as ffxiah
import mogwatch_gamecmd as gamecmd
import mogwatch_rows as rows
import mogwatch_itemnames as itemnames
import mogwatch_fontsize as fontsize

SHOW = 10
NO_SERVER = ('Pick your server first, so the prices are from your server.\n\n'
             'Menu (top right) > AH price server.')
_open = {}          # item id -> its popup


def need_server(parent):
    if ffxiah.server() is not None:
        return False
    dialogs.show_info(parent, 'AH price', NO_SERVER)
    return True


def install_menu(app, menu):
    var = tk.IntVar(value=ffxiah.server() or 0)
    sub = tk.Menu(menu, tearoff=0, bg=menu.cget('bg'), fg=menu.cget('fg'), activebackground=menu.cget('activebackground'),
                  activeforeground=menu.cget('activeforeground'), font=menu.cget('font'),
                  selectcolor=menu.cget('selectcolor'))
    for sid, name in ffxiah.servers():
        sub.add_radiobutton(label=name, value=sid, variable=var, command=lambda s=sid: ffxiah.set_server(s))
    sub.add_separator()
    sub.add_command(label='(prices from FFXIAH.com)', state='disabled')
    menu.add_cascade(label='AH price server', menu=sub)
    app._ah_server_var = var
    return sub


def add_menu_item(menu, parent, item_id, name):
    if not isinstance(item_id, int) or item_id <= 0 or item_id == 0xFFFF:
        return menu
    th = gamecmd.THEME
    if menu is None:
        menu = tk.Menu(parent, tearoff=0, bg=th['PANEL_BG'], fg=th['TEXT'], activebackground=th['GOLD'],
                       activeforeground=th['BG'], font=(th['FONT'], 9))
    else:
        menu.add_separator()
    menu.add_command(label='AH price', command=lambda: show(parent, item_id, name))
    return menu


class PricePopup(tk.Toplevel):
    def __init__(self, parent, item_id, name):
        th = gamecmd.THEME
        super().__init__(parent)
        self.withdraw()             # shown once it's placed (show())
        self.item_id, self.name = item_id, name or itemnames.name(item_id) or ('Item #%d' % item_id)
        self.configure(bg=th['BG'])
        self.title('MogWatch - AH price - %s' % self.name)
        self.geometry(fontsize.geometry(self, 560, 400))
        self.minsize(*fontsize.size(self, 420, 300))
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=12, pady=(12, 4))
        tk.Label(top, text=self.name, bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 11, 'bold')).pack(side='left')
        self.server_label = tk.Label(top, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
        self.server_label.pack(side='left', padx=(10, 0))
        ttk.Button(top, text='Refresh', command=lambda: self.load(force=True)).pack(side='right')
        tabs = tk.Frame(self, bg=th['BG'])
        tabs.pack(fill='x', padx=12, pady=(2, 4))
        self.stack = tk.BooleanVar(value=False)
        # let go of it on Tk's thread when the window closes (see mogwatch_recipes.RecipeView)
        self.bind('<Destroy>', lambda e: setattr(self, 'stack', None) if e.widget is self else None, add='+')
        self.tab_buttons = []
        size = itemnames.stack(item_id)
        for label, value in (('Single', False), ('Stack' + (' (%d)' % size if size and size > 1 else ''), True)):
            b = ttk.Radiobutton(tabs, text=label, value=value, variable=self.stack, command=self.load)
            b.pack(side='left', padx=(0, 10))
            self.tab_buttons.append(b)
        if size is not None and size <= 1:
            self.tab_buttons[1].pack_forget()       # doesn't stack
        self.median = tk.Label(tabs, text='', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9))
        self.median.pack(side='right')
        # how many are up for sale now, from FFXIAH's Stock row (1.9.0)
        self.stock_label = tk.Label(self, text='', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9), anchor='w')
        self.stock_label.pack(fill='x', padx=12, pady=(0, 4))
        wrap = tk.Frame(self, bg=th['BG'])
        wrap.pack(fill='both', expand=True, padx=12)
        cols = (('price', 'Price', 90), ('when', 'When', 110), ('seller', 'Seller', 120), ('buyer', 'Buyer', 120))
        # like the phone's sales table: lines between rows, prices in gold (mogwatch_rows.py)
        self.tree = rows.Table(wrap, [(head, width) for _key, head, width in cols], row_h=23)
        self.tree.pack(fill='both', expand=True)
        self.status = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), anchor='w')
        self.status.pack(fill='x', padx=12, pady=(4, 0))
        foot = tk.Frame(self, bg=th['BG'])
        foot.pack(fill='x', padx=12, pady=(2, 10))
        tk.Label(foot, text=ffxiah.CREDIT, bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8)).pack(side='left')
        link = tk.Label(foot, text='Open on FFXIAH', bg=th['BG'], fg=th['GOLD'], font=(th['FONT'], 8, 'underline'),
                        cursor='hand2')
        link.pack(side='right')
        link.bind('<Button-1>', lambda e: webbrowser.open('%s/item/%d%s' % (
            ffxiah.BASE, self.item_id, '?stack=1' if self.stack.get() else '')))
        self.load()

    def load(self, force=False):
        stack = bool(self.stack.get())
        sid = ffxiah.server()
        self.server_label.configure(text='on %s' % ffxiah.server_name(sid) if sid else 'no server picked')
        if sid is None:
            self.status.configure(text=NO_SERVER.replace('\n\n', ' '))
            return
        if force:
            ffxiah._cache.pop((sid, self.item_id, stack), None)
        hit = ffxiah.cached(self.item_id, stack)
        if hit is not None:
            self.fill(hit, None)
            return
        self.tree.set_rows([])
        self.median.configure(text='')
        self.stock_label.configure(text='')
        self.status.configure(text='Asking FFXIAH...')
        ffxiah.fetch_async(self, self.item_id, stack, lambda r, err, s=stack: self.fill(r, err) if s == self.stack.get()
                           else None)

    def fill(self, result, error):
        self.tree.set_rows([])
        if error:
            self.stock_label.configure(text='')
            self.status.configure(text='No prices: %s.' % error)
            return
        self.stock_label.configure(text=ffxiah.stock_text(result, self.stack.get()))
        sales = [s for s in result['sales'] if s.get('price')][:SHOW]
        self.tree.set_rows([(ffxiah.gil(s['price']), ffxiah.when_text(s['at']), s['seller'], s['buyer']) for s in sales])
        self.median.configure(text=('Median of these: %s gil' % ffxiah.gil(
            sorted(x['price'] for x in sales)[len(sales) // 2])) if sales else '')
        if not sales:
            self.status.configure(text='No %s sales on FFXIAH for this server.' % ('stack' if self.stack.get() else 'single'))
        else:
            self.status.configure(text='Last %d sales, as of %s.' % (len(sales), time.strftime('%H:%M', time.localtime(result['at']))))


def show(parent, item_id, name=None):
    if need_server(parent):
        return None
    itemnames.ensure()
    win = _open.get(item_id)
    if win is not None and win.winfo_exists():
        win.deiconify()
        win.lift()
        return win
    win = PricePopup(parent.winfo_toplevel(), item_id, name)
    # next to where you clicked (AH price button, menu or name), on that screen
    dialogs.place_over(win, parent, keep_on_top=False)
    win.deiconify()
    _open[item_id] = win
    # let a closed popup go (otherwise every item ever looked up keeps its window's objects)
    win.bind('<Destroy>', lambda e, i=item_id, w=win: _open.pop(i, None) if e.widget is w and _open.get(i) is w else None,
             add='+')
    return win


# -- Treasure pool: an AH Price button next to Lot and Pass ------------------

BUTTON_W = 70
GAP = 6


def attach_treasure(view, cmds, lot_w=56, lot_gap=6):
    th = gamecmd.THEME
    plain_hook = view.row_hook
    bound = {}

    def hook(c, entry, y, width):
        if plain_hook:
            plain_hook(c, entry, y, width)
        slot, item = entry.get('slot'), entry.get('item')
        if not isinstance(slot, int):
            return
        tag = 'ahp_%d' % slot
        for f in bound.pop(tag, []):
            try:
                c.deletecommand(f)
            except tk.TclError:
                pass
        for seq in ('<Button-1>', '<Enter>', '<Leave>'):
            c.tag_unbind(tag, seq)
        if not isinstance(item, int) or item <= 0:
            return
        bw, bh = fontsize.px(BUTTON_W), fontsize.px(22)         # grow with the font size, like Lot and Pass
        x = width - 10 - (fontsize.px(2 * (lot_w + lot_gap)) if cmds is not None and cmds.enabled() else 0)
        c.create_rectangle(x - bw, y, x, y + bh, fill=th['PANEL_BG'], outline=th['GOLD'], tags=(tag,))
        c.create_text(x - bw / 2, y + bh / 2, text='AH Price', fill=th['GOLD_LIGHT'], font=(th['FONT'], 9, 'bold'),
                      tags=(tag,))
        name = entry.get('name')
        bound[tag] = [c.tag_bind(tag, '<Button-1>', lambda e, i=item, n=name: show(view, i, n)),
                      c.tag_bind(tag, '<Enter>', lambda e: c.configure(cursor='hand2')),
                      c.tag_bind(tag, '<Leave>', lambda e: c.configure(cursor=''))]

    view.row_hook = hook
    view.right_reserve = (view.right_reserve or 0) + fontsize.px(BUTTON_W + GAP) + (0 if view.right_reserve else 8)
