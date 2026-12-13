"""
MogWatch: the quick use list. Each character has its own list of usable
items (food, medicine, warp rings...), each used with one tap, with how many
are left and a flag when only a few are.

Using an item goes through game commands (mogwatch_gamecmd.py): off until
turned on with a PIN, and each tap is one /item command. Nothing is used by
itself, repeated or timed.

The lists are kept in the app's settings file: {'quickUse': {character: [
{'id', 'name'}, ...]}}. Named sets to switch between, and the Out of Stock
section, are in mogwatch_quicksets.py; temporary items count like the
inventory (mogwatch_tempitems.py).
"""

import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_multi as multi
import mogwatch_quicksets as quicksets
import mogwatch_tempitems as tempitems
import mogwatch_fontsize as fontsize

LOW_AT = 3          # this many or fewer left counts as "only a few"
MAX_ITEMS = 40


class QuickUse:
    """The lists, and what's in your bags for each item."""

    def __init__(self, load_settings, save_settings):
        self.load_settings = load_settings
        self.save_settings = save_settings
        self.rev = 0

    def items(self, char):
        s = self.load_settings()
        picked = quicksets.items_for(s, char)       # the set picked, if any
        lists = s.get('quickUse') or {}
        out = []
        for it in (picked if picked is not None else lists.get(char or 'solo') or []):
            if isinstance(it, dict) and isinstance(it.get('id'), int):
                out.append({'id': it['id'], 'name': str(it.get('name') or 'Item #%d' % it['id'])})
        return out

    def has(self, char, item_id):
        return any(i['id'] == item_id for i in self.items(char))

    def _store(self, char, items):
        s = self.load_settings()
        if quicksets.store_items(s, char, items):     # into the set picked
            self.save_settings(s)
            self.rev += 1
            return
        lists = dict(s.get('quickUse') or {})
        lists[char or 'solo'] = items
        s['quickUse'] = lists
        self.save_settings(s)
        self.rev += 1

    def add(self, char, item_id, name):
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            return False, 'Unknown item.'
        items = self.items(char)
        if any(i['id'] == item_id for i in items):
            return True, '%s is already on your quick use list.' % name
        if len(items) >= MAX_ITEMS:
            return False, 'The quick use list is full (%d items).' % MAX_ITEMS
        items.append({'id': item_id, 'name': gamecmd.clean(name)[:40] or 'Item #%d' % item_id})
        self._store(char, items)
        return True, 'Added %s to your quick use list.' % name

    def remove(self, char, item_id):
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            return False, 'Unknown item.'
        items = self.items(char)
        keep = [i for i in items if i['id'] != item_id]
        if len(keep) == len(items):
            return True, ''
        self._store(char, keep)
        return True, 'Removed from your quick use list.'

    def move(self, char, item_id, step):
        items = self.items(char)
        i = next((k for k, it in enumerate(items) if it['id'] == item_id), None)
        if i is None or not 0 <= i + step < len(items):
            return
        items[i], items[i + step] = items[i + step], items[i]
        self._store(char, items)

    def rows(self, char, store):
        """The list with what's left: [{'id', 'name', 'count', 'bag', 'low',
        'acts'}]. count is None until the bags have arrived (or with an addon
        older than 1.4.0); bag is where it would be used from."""
        found = {}      # id -> [count, bag to use from, acts]
        known = False
        bags = multi.inventory_bags(store)
        temp = tempitems.items(store)
        if temp or store.get('temp') is not None:
            bags = bags + [{'b': tempitems.BAG, 'it': temp}]
        for bag in bags:
            if bag['it'] is None:
                continue
            for entry in bag['it']:
                info = gamecmd.item_actions(entry)
                if info is None:
                    continue
                known = True
                item_id, acts, _slots = info
                usable_here = bag['b'] in gamecmd.USE_BAGS or ('e' in acts and bag['b'] in gamecmd.EQUIP_BAGS)
                if not usable_here:
                    continue
                f = found.setdefault(item_id, [0, None, acts])
                f[0] += entry[1] if isinstance(entry[1], (int, float)) else 1
                if f[1] is None or bag['b'] == 'inventory':
                    f[1] = bag['b']
        out = []
        for it in self.items(char):
            f = found.get(it['id'])
            count = (f[0] if f else 0) if known else None
            out.append({'id': it['id'], 'name': it['name'], 'count': count, 'bag': f[1] if f else None,
                        'low': count is not None and count <= LOW_AT, 'acts': f[2] if f else ''})
        return out

    def phone_action(self, char, action, args):
        """'quickadd' [id, name] / 'quickremove' [id] from the phone (already
        PIN-checked). Returns (ok, message)."""
        if action == 'quickadd':
            return self.add(char, args[0] if args else None, args[1] if len(args) > 1 else '')
        if action == 'quickremove':
            return self.remove(char, args[0] if args else None)
        return False, 'Unknown action.'


def add_menu_items(parent, menu, quick, char, entry, show_result):
    """Adds "Add to quick use" (or "Remove from quick use") to an inventory
    item's menu for usable items. Returns the menu (a new one if menu was
    None and there's something to add), or None."""
    info = gamecmd.item_actions(entry)
    if info is None or 'u' not in info[1]:
        return menu
    item_id = info[0]
    if menu is None:
        th = gamecmd.THEME
        menu = tk.Menu(parent, tearoff=0, bg=th['PANEL_BG'], fg=th['TEXT'], activebackground=th['GOLD'],
                       activeforeground=th['BG'], font=(th['FONT'], 9))
    else:
        menu.add_separator()
    name = str(entry[0])
    if quick.has(char, item_id):
        menu.add_command(label='Remove from quick use',
                         command=lambda: show_result(quick.remove(char, item_id)[1], None))
    else:
        def add():
            ok, message = quick.add(char, item_id, name)
            show_result(message, None if ok else False)
        menu.add_command(label='Add to quick use', command=add)
    return menu


def count_text(row):
    if row['count'] is None:
        return ''
    if row['count'] == 0:
        return 'none left'
    return '×%d%s' % (row['count'], '  low' if row['low'] else '')


class QuickUseView(tk.Frame):
    """Loot > Quick use: your list, each item with a Use button and how many
    are left. Pops out like any other page."""

    def __init__(self, master, quick, cmds, current_char, get_store, open_settings, icons=None):
        super().__init__(master, bg=gamecmd.THEME['BG'])
        th = gamecmd.THEME
        self.icons = icons          # item pictures (mogwatch_icons.TkIcons), or None
        self.quick = quick
        self.cmds = cmds
        self.current_char = current_char
        self.get_store = get_store
        self._sig = None
        head = tk.Frame(self, bg=th['BG'])
        head.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(head, text='QUICK USE', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold')).pack(side='left')
        tk.Label(head, text='Add items from Loot → Inventory (right-click an item).', bg=th['BG'], fg=th['MUTED'],
                 font=(th['FONT'], 8)).pack(side='left', padx=(10, 0))
        self.off = gamecmd.OffNote(self, open_settings, 'use items from here')
        self.result = gamecmd.ResultLabel(self, cmds)
        self.sets = quicksets.QuickSets(quick)
        self.set_bar = quicksets.SetBar(self, self.sets, self.current_char, self.result.show, self._list_changed)
        self.set_bar.pack(fill='x', padx=10, pady=(0, 6))
        self.list = tk.Frame(self, bg=th['BG'])
        cmds.listen(self._settings_changed)
        self.bind('<Destroy>', lambda e: cmds.unlisten(self._settings_changed) if e.widget is self else None)
        self._refresh_controls()
        self._tick()

    def _settings_changed(self, text, ok):
        if ok is None:
            self._refresh_controls()
            self._sig = None

    def _refresh_controls(self):
        for w in (self.off, self.list, self.result):
            w.pack_forget()
        if self.cmds.enabled():
            self.result.pack(fill='x', padx=10, side='bottom', pady=(2, 8))
            self.list.pack(fill='both', expand=True, padx=10)
        else:
            self.off.pack(fill='x', padx=10, pady=(6, 8))
            self.list.pack(fill='both', expand=True, padx=10)

    def _list_changed(self):
        self._sig = None

    def update_payload(self, payload):
        pass        # redrawn from the inventory in _tick

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            rows = self.quick.rows(self.current_char(), self.get_store())
            self.set_bar.refresh()
            sig = (tuple((r['id'], r['count']) for r in rows), self.cmds.enabled(), self.quick.rev)
            if sig != self._sig:
                self._sig = sig
                self._fill(rows)
            self.after(500, self._tick)
        except tk.TclError:
            pass

    def _fill(self, rows):
        th = gamecmd.THEME
        for w in self.list.winfo_children():
            w.destroy()
        if not rows:
            tk.Label(self.list, text='Your quick use list is empty. In Loot → Inventory, right-click food, medicine '
                     'or a warp ring and choose "Add to quick use".', bg=th['BG'], fg=th['MUTED'],
                     font=(th['FONT'], 9), wraplength=fontsize.px(420), justify='left').pack(anchor='w', pady=6)
            return
        on = self.cmds.enabled()
        have, out = quicksets.split_stock(rows)      # none left: at the bottom, grayed (Out of Stock)
        for i, r in enumerate(have + out):
            if r is (out[0] if out else None):
                tk.Label(self.list, text=quicksets.OUT_OF_STOCK.upper(), bg=th['BG'], fg=th['MUTED'],
                         font=(th['FONT'], 8)).pack(anchor='w', pady=(12, 4))
            gray = r['count'] == 0
            line = tk.Frame(self.list, bg=th['BG'])          # one under another with a thin line, like the phone
            line.pack(fill='x')
            tk.Frame(self.list, bg=th.get('INSET_BORDER') or '#3b4d80', height=1).pack(fill='x')
            use = ttk.Button(line, text='Use', width=6, command=lambda r=r: self.use(r))
            use.pack(side='left', padx=(2, 10), pady=6)
            if not on or not r['bag'] or not r['count'] or 'u' not in r['acts']:
                use.state(['disabled'])
            pic = self.icons.get(r['id'], 22) if self.icons is not None and r.get('id') else None
            if pic is not None:         # the item's picture, left of its name
                tk.Label(line, image=pic, bg=th['BG']).pack(side='left', padx=(0, 8))
            tk.Label(line, text=r['name'], bg=th['BG'], fg=th['MUTED'] if gray else th['TEXT'],
                     font=(th['FONT'], 11)).pack(side='left')
            color = th['MUTED'] if gray else th['BAD'] if r['low'] else th['GOLD_LIGHT']
            tk.Label(line, text=count_text(r), bg=th['BG'], fg=color, font=(th['FONT'], 11)).pack(
                side='left', padx=(10, 0))
            ttk.Button(line, text='✕', width=3, command=lambda r=r: self.remove(r)).pack(side='right', padx=(0, 6))
            ttk.Button(line, text='▼', width=3, command=lambda r=r: self.move(r, 1)).pack(side='right')
            ttk.Button(line, text='▲', width=3, command=lambda r=r: self.move(r, -1)).pack(side='right')
            if r['acts'] and 'e' in r['acts']:
                tk.Label(line, text='(equip it first)', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9)).pack(
                    side='left', padx=(8, 0))

    def use(self, row):
        ok, message = self.cmds.request('use', row['bag'], row['id'], char=self.current_char(),
                                        what='use %s' % row['name'], report=self.result.show)
        self.result.show(message, None if ok else False)

    def remove(self, row):
        self.quick.remove(self.current_char(), row['id'])
        self._sig = None

    def move(self, row, step):
        self.quick.move(self.current_char(), row['id'], step)
        self._sig = None
