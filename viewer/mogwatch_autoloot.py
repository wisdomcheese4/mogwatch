"""MogWatch viewer: Auto loot / auto pass and auto toss (1.10.0, PC and phone).

Suggested in GitHub issue #1 by Row75: lists of items to lot on or pass on
by themselves, with saved sets for the content you're doing.

  Treasure pool > Auto loot / pass...  one screen: the loot list on top,
  the pass list below. Each item on the loot list that drops into the
  treasure pool gets one Lot; each item on the pass list gets one Pass.

  Inventory > Auto toss...  its own list. While it's on, every item on it
  that is in your Inventory bag is dropped, the whole stack, whether you
  just got it or had it already (only the Inventory: never Mog Safe,
  Satchel, Wardrobes or other bags). Favorites are never tossed.

All three lists are per character, show each item's picture, and take items
from your inventory, the Counter or the Treasure pool. Saved sets keep the
lists under a name to load later (or Clear lists to start over). Saving over
a set's name asks first; removing an item from a list only changes the list
on screen, never a saved set.
Export... and Import... (mogwatch_autoshare.py) save the lists and saved sets
to a file and bring a file's sets in.

Turning one on is a game command (it needs game commands on, and the PIN)
and always asks first. The lists go to the addon (modules/autoloot.lua),
which does the lotting, passing and tossing in game, once per item. Both
turn off when the addon reloads. Favorites are never tossed.

Kept in the settings file: {'autoLists': {character: {'loot': [[id, name]],
'pass': [...], 'toss': [...], 'lootSets': [[name, {'loot', 'pass'}]],
'tossSets': [[name, [...]]], 'lootLoaded': name, 'tossLoaded': name}}}.
"""
import re
import threading
import tkinter as tk
from tkinter import ttk

import mogwatch_dialogs as dialogs
import mogwatch_favorites as favorites
import mogwatch_fontsize as fontsize
import mogwatch_gamecmd as gamecmd

SETTING = 'autoLists'
MAX_ITEMS = 200
MAX_SETS = 30
NAME_LEN = 24
RESEND_AFTER = 1.2        # seconds after the last change before the lists go to the game again
GROUPS = {'loot': ('loot', 'pass'), 'toss': ('toss',)}
TITLES = {'loot': 'Auto loot / pass', 'toss': 'Auto toss'}
IDS_RE = re.compile(r'^[\d ]*$')
EXTRA_SET_BUTTONS = []   # fn(window, row): more buttons by the saved sets (mogwatch_autoshare.py: Export / Import)


def clean_set_name(name):
    return ' '.join(gamecmd.clean(str(name or '')).split())[:NAME_LEN]


def _check(args, n):
    a = [gamecmd.clean(x) for x in args]
    if not a or a[0] not in ('on', 'off') or len(a) > n + 1:
        return 'Unknown setting.'
    if not all(IDS_RE.match(x) for x in a[1:]):
        return 'That list is not readable.'
    return None


gamecmd.EXTRA_CHECKS['autoloot'] = lambda args: _check(args, 2)
gamecmd.EXTRA_CHECKS['autotoss'] = lambda args: _check(args, 1)


def _items(raw):
    out, seen = [], set()
    for x in raw if isinstance(raw, list) else []:
        if (isinstance(x, list) and len(x) == 2 and isinstance(x[0], int) and not isinstance(x[0], bool)
                and 0 < x[0] < 65535 and x[0] not in seen):
            seen.add(x[0])
            out.append([x[0], str(x[1])[:60]])
    return out[:MAX_ITEMS]


def _abc(items):
    """A list's items in alphabetical order, by name (1.10.0)."""
    return sorted(items, key=lambda x: (str(x[1]).lower(), x[0]))


class AutoLists:
    """The lists and saved sets, shared by the PC windows and phones."""

    def __init__(self, load_settings, save_settings, game_cmds, name_for=None):
        self.load_settings, self.save_settings, self.cmds = load_settings, save_settings, game_cmds
        self.name_for = name_for or (lambda char: char if char and char != 'solo' else 'this character')
        self._lock = threading.RLock()
        self._status = {}            # char -> the addon's autoLoot status
        self._timers = {}
        self.rev = 0
        self._listeners = []

    # -- storage --------------------------------------------------------------

    def _entry(self, s, char):
        all_ = s.get(SETTING) if isinstance(s.get(SETTING), dict) else {}
        e = all_.get(char or 'solo')
        e = e if isinstance(e, dict) else {}
        loot_sets = []
        for x in e.get('lootSets') or []:
            if isinstance(x, list) and len(x) == 2 and isinstance(x[1], dict):
                loot_sets.append([str(x[0]), {'loot': _items(x[1].get('loot')), 'pass': _items(x[1].get('pass'))}])
        toss_sets = [[str(x[0]), _items(x[1])] for x in e.get('tossSets') or []
                     if isinstance(x, list) and len(x) == 2]
        for _n, x in loot_sets:
            x['loot'], x['pass'] = _abc(x['loot']), _abc(x['pass'])
        for x in toss_sets:
            x[1] = _abc(x[1])
        return {'loot': _abc(_items(e.get('loot'))), 'pass': _abc(_items(e.get('pass'))),
                'toss': _abc(_items(e.get('toss'))),
                'lootSets': loot_sets, 'tossSets': toss_sets,
                'lootLoaded': e.get('lootLoaded') if isinstance(e.get('lootLoaded'), str) else None,
                'tossLoaded': e.get('tossLoaded') if isinstance(e.get('tossLoaded'), str) else None}

    def entry(self, char):
        with self._lock:
            return self._entry(self.load_settings(), char)

    def _change(self, char, fn, resend_group=None):
        with self._lock:
            s = self.load_settings()
            e = self._entry(s, char)
            result = fn(e)
            if result is False or (isinstance(result, tuple) and result[0] is False):
                return result
            all_ = dict(s.get(SETTING) if isinstance(s.get(SETTING), dict) else {})
            all_[char or 'solo'] = e
            s[SETTING] = all_
            self.save_settings(s)
            self.rev += 1
        if resend_group:
            for g in (resend_group if isinstance(resend_group, tuple) else (resend_group,)):
                self._resend_later(char, g)
        self._notify()
        return result

    def listen(self, fn):
        self._listeners.append(fn)

    def unlisten(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _notify(self):
        for fn in list(self._listeners):
            try:
                fn()
            except Exception:
                self.unlisten(fn)

    # -- lists ----------------------------------------------------------------

    def add(self, char, kind, item_id, name):
        if kind not in ('loot', 'pass', 'toss'):
            return False, 'Unknown list.'
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            return False, 'That item has no number.'
        if not 0 < item_id < 65535:
            return False, 'That item has no number.'
        name = str(name or 'Item #%d' % item_id)[:60]
        if kind == 'toss' and favorites.is_favorite(item_id):
            return False, '%s is a favorite, and favorites are never tossed.' % name

        def fn(e):
            if any(i == item_id for i, _n in e[kind]):
                return False, '%s is on that list already.' % name
            if len(e[kind]) >= MAX_ITEMS:
                return False, 'That list is full (%d items).' % MAX_ITEMS
            moved = ''
            other = {'loot': 'pass', 'pass': 'loot'}.get(kind)
            if other and any(i == item_id for i, _n in e[other]):
                e[other] = [x for x in e[other] if x[0] != item_id]
                moved = ' (taken off the %s list)' % other
            e[kind].append([item_id, name])
            return True, 'Added %s%s.' % (name, moved)
        return self._change(char, fn, 'toss' if kind == 'toss' else 'loot')

    def remove(self, char, kind, item_id):
        if kind not in ('loot', 'pass', 'toss'):
            return False, 'Unknown list.'

        def fn(e):
            keep = [x for x in e[kind] if x[0] != item_id]
            if len(keep) == len(e[kind]):
                return False, 'That item is not on the list.'
            e[kind] = keep
            return True, 'Removed.'
        return self._change(char, fn, 'toss' if kind == 'toss' else 'loot')

    def clear(self, char, group):
        def fn(e):
            for k in GROUPS[group]:
                e[k] = []
            e[group + 'Loaded'] = None
            return True, 'Lists cleared. Saved sets are untouched.'
        return self._change(char, fn, group)

    # -- saved sets -----------------------------------------------------------

    def set_names(self, char, group):
        return sorted((n for n, _v in self.entry(char)[group + 'Sets']), key=str.lower)

    def save_set(self, char, group, name, overwrite=False):
        """(ok, message, exists): exists means a set has that name and
        overwrite wasn't given (ask first, then call again)."""
        name = clean_set_name(name)
        if not name:
            return False, 'Give the set a name.', False
        state = {'exists': False}

        def fn(e):
            sets = e[group + 'Sets']
            value = ({'loot': list(e['loot']), 'pass': list(e['pass'])} if group == 'loot' else list(e['toss']))
            for pair in sets:
                if pair[0].lower() == name.lower():
                    if not overwrite:
                        state['exists'] = True
                        return False, 'There is a set called "%s" already.' % pair[0]
                    pair[0], pair[1] = name, value
                    break
            else:
                if len(sets) >= MAX_SETS:
                    return False, 'You have %d sets already; delete one first.' % MAX_SETS
                sets.append([name, value])
            e[group + 'Loaded'] = name
            return True, 'Saved as "%s".' % name
        ok, message = self._change(char, fn)
        return ok, message, state['exists']

    def load_set(self, char, group, name):
        def fn(e):
            for n, value in e[group + 'Sets']:
                if n == name:
                    if group == 'loot':
                        e['loot'], e['pass'] = list(value['loot']), list(value['pass'])
                    else:
                        e['toss'] = list(value)
                    e[group + 'Loaded'] = n
                    return True, 'Loaded "%s".' % n
            return False, 'There\'s no set called "%s".' % name
        return self._change(char, fn, group)

    def delete_set(self, char, group, name):
        def fn(e):
            keep = [p for p in e[group + 'Sets'] if p[0] != name]
            if len(keep) == len(e[group + 'Sets']):
                return False, 'There\'s no set called "%s".' % name
            e[group + 'Sets'] = keep
            if e[group + 'Loaded'] == name:
                e[group + 'Loaded'] = None
            return True, 'Deleted the set "%s". Your lists are untouched.' % name
        return self._change(char, fn)

    # -- the game -------------------------------------------------------------

    def feed(self, char, status):
        """The addon's autoLoot status from a character's frame."""
        if isinstance(status, dict):
            changed = self._status.get(char) != status
            self._status[char] = status
            if changed:
                self._notify()

    def status(self, char):
        return self._status.get(char) or {}

    def is_on(self, char, group):
        st = self.status(char)
        return bool(st.get('on') if group == 'loot' else st.get('toss'))

    def _args(self, char, group, on):
        e = self.entry(char)
        ids = lambda k: ' '.join(str(i) for i, _n in e[k])         # noqa: E731
        if group == 'loot':
            return 'autoloot', ['on' if on else 'off', ids('loot'), ids('pass')]
        toss = [i for i, _n in e['toss'] if not favorites.is_favorite(i)]
        return 'autotoss', ['on' if on else 'off', ' '.join(str(i) for i in toss)]

    def switch(self, char, group, on, report=None):
        """Sends on/off with the lists. (ok, message)."""
        action, args = self._args(char, group, on)
        if on and not any(a.strip() for a in args[1:]):
            return False, 'Add some items to the list first.'
        return self.cmds.request(action, *args, char=char, report=report,
                                 what='%s %s' % (TITLES[group].lower(), 'on' if on else 'off'))

    def _resend_later(self, char, group):
        """The lists changed while it's on: send them again a moment after
        the last change (so a few quick removals go as one)."""
        if not self.is_on(char, group):
            return
        key = (char, group)
        t = self._timers.pop(key, None)
        if t is not None:
            t.cancel()
        t = threading.Timer(RESEND_AFTER, lambda: self.is_on(char, group) and self.switch(char, group, True))
        t.daemon = True
        self._timers[key] = t
        t.start()

    def confirm_text(self, char, group):
        e = self.entry(char)
        who = self.name_for(char)
        if group == 'loot':
            return ('Turn on auto loot / pass for %s?\n\nFrom now on MogWatch lots once on each of the %d item%s on the '
                    'loot list, and passes once on each of the %d on the pass list, when they drop into the treasure '
                    'pool (and on ones already there you haven\'t lotted or passed on). Nothing else is lotted or '
                    'passed.\n\nIt stays on until you turn it off here, or the addon reloads.'
                    % (who, len(e['loot']), '' if len(e['loot']) == 1 else 's', len(e['pass'])))
        n = len([i for i, _n in e['toss'] if not favorites.is_favorite(i)])
        return ('Turn on auto toss for %s?\n\nEvery one of the %d item%s on the toss list that is in your '
                'Inventory is dropped for good, right away and whenever more come in, the whole stack, including ones '
                'you already have, and even items the game would ask "Are you sure?" about. Only the Inventory bag: '
                'never Mog Safe, Satchel, Wardrobes or other bags. Favorites are never tossed.\n\nIt stays on until '
                'you turn it off here, or the addon reloads.' % (who, n, '' if n == 1 else 's'))

    # -- phones ---------------------------------------------------------------

    def extra_for(self, char):
        e = self.entry(char)
        st = self.status(char)
        return {'autoLists': {
            'loot': e['loot'], 'pass': e['pass'], 'toss': e['toss'],
            'lootSets': sorted((n for n, _v in e['lootSets']), key=str.lower), 'tossSets': sorted((n for n, _v in e['tossSets']), key=str.lower),
            'lootLoaded': e['lootLoaded'], 'tossLoaded': e['tossLoaded'],
            'on': bool(st.get('on')), 'tossOn': bool(st.get('toss')), 'done': st.get('done') or [],
            'favs': sorted(i for i, _n in e['toss'] if favorites.is_favorite(i)),
            'confirm': {'loot': self.confirm_text(char, 'loot'), 'toss': self.confirm_text(char, 'toss')}}}

    def phone_switch(self, char, args):
        """Local game-command action 'autoswitch' [group, on|off] (PIN checked already)."""
        group = args[0] if args else ''
        if group not in GROUPS or len(args) < 2 or args[1] not in ('on', 'off'):
            return False, 'Unknown setting.'
        ok, message = self.switch(char, group, args[1] == 'on')
        return ok, ('Sent: %s %s.' % (TITLES[group].lower(), args[1])) if ok else message

    def post(self, path, body):
        """POST /api/autolists: add / remove / clear / save / load / delete."""
        if path != '/api/autolists':
            return None
        char = body.get('char') if isinstance(body.get('char'), str) else None
        action, group = body.get('action'), body.get('group')
        exists = False
        if action == 'add':
            ok, msg = self.add(char, body.get('kind'), body.get('id'), body.get('name'))
        elif action == 'remove':
            item = body.get('id')
            ok, msg = self.remove(char, body.get('kind'), item) if isinstance(item, int) else (False, 'No item.')
        elif group not in GROUPS:
            return 400, {'ok': False, 'error': 'Unknown list.'}
        elif action == 'clear':
            ok, msg = self.clear(char, group)
        elif action == 'save':
            ok, msg, exists = self.save_set(char, group, body.get('set'), overwrite=body.get('overwrite') is True)
        elif action == 'load':
            ok, msg = self.load_set(char, group, str(body.get('set') or ''))
        elif action == 'delete':
            ok, msg = self.delete_set(char, group, str(body.get('set') or ''))
        else:
            return 400, {'ok': False, 'error': 'Unknown action.'}
        reply = {'ok': ok, 'error': '' if ok else msg, 'msg': msg, 'exists': exists}
        reply.update(self.extra_for(char))
        return (200 if ok or exists else 400), reply


# ------------------------------------------------------------------ item sources

def item_sources(payload, inventory_items):
    """{'Inventory': [(id, name)], 'Counter': [...], 'Treasure pool': [...]},
    each sorted by name, no repeats. inventory_items: [[name, count, id, ...]]."""
    def uniq(pairs):
        seen, out = set(), []
        for i, n in pairs:
            if isinstance(i, int) and not isinstance(i, bool) and i > 0 and i not in seen and n:
                seen.add(i)
                out.append((i, str(n)))
        return sorted(out, key=lambda x: x[1].lower())
    payload = payload or {}
    inv = uniq((e[2], e[0]) for e in inventory_items or [] if isinstance(e, (list, tuple)) and len(e) > 2)
    c = payload.get('counter') or {}
    cnt = uniq((x.get('id'), x.get('displayName') or x.get('name'))
               for k in ('dropItems', 'personalItems', 'usableItems', 'ammoItems')
               for x in c.get(k) or [] if isinstance(x, dict))
    tr = (payload.get('treasure') or {}).get('pool') or []
    pool = uniq((x.get('item'), x.get('name')) for x in tr if isinstance(x, dict))
    return {'Inventory': inv, 'Counter': cnt, 'Treasure pool': pool}


# ------------------------------------------------------------------ PC windows

class ItemPicker(tk.Toplevel):
    """Pick items to add: from your inventory, the Counter or the Treasure pool."""

    def __init__(self, master, title, sources, icons, on_add):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.title(title)
        self.sources, self.icons, self.on_add = sources, icons, on_add
        self.transient(master.winfo_toplevel())
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=10, pady=(10, 4))
        self.source = tk.StringVar(value='Inventory')
        for name in ('Inventory', 'Counter', 'Treasure pool'):
            ttk.Radiobutton(top, text=name, value=name, variable=self.source,
                            command=self.fill).pack(side='left', padx=(0, 8))
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=10, pady=(0, 4))
        tk.Label(row, text='Search:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.query = tk.StringVar()
        self.query.trace_add('write', lambda *_a: self.fill())
        e = ttk.Entry(row, textvariable=self.query, width=28)
        e.pack(side='left', padx=(6, 0))
        e.focus_set()
        self.tree = ttk.Treeview(self, show='tree', height=14, selectmode='extended')
        self.tree.pack(fill='both', expand=True, padx=10)
        self.tree.bind('<Double-1>', lambda ev: self.add())
        bottom = tk.Frame(self, bg=th['BG'])
        bottom.pack(fill='x', padx=10, pady=8)
        ttk.Button(bottom, text='Add', command=self.add).pack(side='left')
        ttk.Button(bottom, text='Close', command=self.destroy).pack(side='right')
        self.msg = tk.Label(bottom, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), anchor='w')
        self.msg.pack(side='left', padx=(10, 0), fill='x', expand=True)
        self._images = []
        self.geometry('380x460')
        dialogs.place_over(self, master)
        self.fill()

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        self._images = []
        q = self.query.get().strip().lower()
        rows = (self.sources() or {}).get(self.source.get()) or []
        for item_id, name in rows:
            if q and q not in name.lower():
                continue
            img = self.icons.get(item_id, 20) if self.icons is not None else None
            kw = {'image': img} if img is not None else {}
            if img is not None:
                self._images.append(img)
            self.tree.insert('', 'end', iid=str(item_id), text='  ' + name, **kw)
        if not self.tree.get_children():
            self.msg.config(text={'Treasure pool': 'Nothing in the treasure pool right now.',
                                  'Counter': 'No items on the Counter.'}.get(self.source.get(),
                                                                            'No items found.'), fg=gamecmd.THEME['MUTED'])

    def add(self):
        sel = self.tree.selection()
        if not sel:
            self.msg.config(text='Pick an item first.', fg=gamecmd.THEME['MUTED'])
            return
        last = None
        for iid in sel:
            name = self.tree.item(iid, 'text').strip()
            last = self.on_add(int(iid), name)
        if last:
            ok, message = last
            self.msg.config(text=message, fg=gamecmd.THEME['GOOD'] if ok else gamecmd.THEME['BAD'])


class ListsWindow(tk.Toplevel):
    """Auto loot / pass (group 'loot') or Auto toss (group 'toss')."""

    def __init__(self, master, lists, group, current_char, sources, icons, open_settings):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.lists, self.group, self.current_char = lists, group, current_char
        self.sources, self.icons, self.open_settings = sources, icons, open_settings
        self.title('MogWatch - ' + TITLES[group])
        self._images = []
        self._sig = None

        head = tk.Frame(self, bg=th['BG'])
        head.pack(fill='x', padx=12, pady=(10, 2))
        self.head = tk.Label(head, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold'))
        self.head.pack(side='left')
        sw = tk.Frame(self, bg=th['BG'])
        sw.pack(fill='x', padx=12, pady=(2, 4))
        self.state_label = tk.Label(sw, text='', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 10, 'bold'))
        self.state_label.pack(side='left')
        self.switch_btn = ttk.Button(sw, text='', command=self._switch)
        self.switch_btn.pack(side='left', padx=(10, 0))
        self.result = gamecmd.ResultLabel(sw, lists.cmds)
        self.result.pack(side='left', padx=(10, 0), fill='x', expand=True)

        sets = tk.Frame(self, bg=th['BG'])
        sets.pack(fill='x', padx=12, pady=(2, 0))
        tk.Label(sets, text='Saved sets:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.pick = ttk.Combobox(sets, state='readonly', width=20)
        self.pick.pack(side='left', padx=(6, 4), fill='x', expand=True)
        ttk.Button(sets, text='Load', command=self._load).pack(side='left')
        sets2 = tk.Frame(self, bg=th['BG'])
        sets2.pack(fill='x', padx=12, pady=(4, 6))
        ttk.Button(sets2, text='Save as...', command=self._save).pack(side='left')
        ttk.Button(sets2, text='Delete set', command=self._delete).pack(side='left', padx=(4, 0))
        for extra in EXTRA_SET_BUTTONS:
            extra(self, sets2)
        ttk.Button(sets2, text='Clear lists', command=self._clear).pack(side='right')

        self.body = tk.Frame(self, bg=th['BG'])
        self.body.pack(fill='both', expand=True, padx=12)
        self.sections = {}
        captions = {'loot': ('LOT ON THESE', 'One Lot when it drops into the treasure pool.'),
                    'pass': ('PASS ON THESE', 'One Pass when it drops into the treasure pool.'),
                    'toss': ('TOSS THESE', 'Dropped whenever they\'re in your Inventory (that bag only), '
                             'including ones you have now. Favorites are never tossed.')}
        for kind in GROUPS[group]:
            sec = tk.Frame(self.body, bg=th['BG'])
            sec.pack(fill='both', expand=True, pady=(4, 4))
            bar = tk.Frame(sec, bg=th['BG'])
            bar.pack(fill='x')
            tk.Label(bar, text=captions[kind][0], bg=th['BG'], fg=th['GOLD_LIGHT'],
                     font=(th['FONT'], 9, 'bold')).pack(side='left')
            count = tk.Label(bar, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
            count.pack(side='left', padx=(6, 0))
            ttk.Button(bar, text='Add items...', command=lambda k=kind: self._add(k)).pack(side='right')
            tk.Label(sec, text=captions[kind][1], bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8),
                     anchor='w', justify='left', wraplength=fontsize.px(380)).pack(fill='x')
            box = tk.Frame(sec, bg=th['PANEL_BG'], highlightthickness=1, highlightbackground=th['MUTED'])
            box.pack(fill='both', expand=True, pady=(2, 0))
            canvas = tk.Canvas(box, bg=th['PANEL_BG'], highlightthickness=0, height=fontsize.px(150))
            scroll = ttk.Scrollbar(box, orient='vertical', command=canvas.yview)
            canvas.configure(yscrollcommand=scroll.set)
            scroll.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            inner = tk.Frame(canvas, bg=th['PANEL_BG'])
            win = canvas.create_window(0, 0, window=inner, anchor='nw')
            inner.bind('<Configure>', lambda e, c=canvas: c.configure(scrollregion=c.bbox('all')))
            canvas.bind('<Configure>', lambda e, c=canvas, w=win: c.itemconfig(w, width=e.width))
            canvas.bind('<Enter>', lambda e, c=canvas: c.bind_all(
                '<MouseWheel>', lambda ev: c.yview_scroll(int(-ev.delta / 120), 'units')))
            canvas.bind('<Leave>', lambda e, c=canvas: c.unbind_all('<MouseWheel>'))
            self.sections[kind] = (inner, count)

        self.done = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                             justify='left')
        foot = tk.Frame(self, bg=th['BG'])
        foot.pack(side='bottom', fill='x', padx=12, pady=(4, 10))
        self.done.pack(side='bottom', fill='x', padx=12)
        ttk.Button(foot, text='Close', command=self.destroy).pack(side='right')
        self.msg = tk.Label(foot, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), anchor='w')
        self.msg.pack(side='left', fill='x', expand=True)

        self.geometry('%dx%d' % (fontsize.px(470), fontsize.px(660 if group == 'loot' else 470)))
        dialogs.place_over(self, master)
        lists.listen(self._changed)
        lists.cmds.listen(self._cmds_changed)
        self.bind('<Destroy>', self._gone)
        self._poll()

    def _gone(self, e):
        if e.widget is self:
            self.lists.unlisten(self._changed)
            self.lists.cmds.unlisten(self._cmds_changed)

    def _changed(self):
        try:
            self.after(0, self.refresh)
        except tk.TclError:
            pass

    def _cmds_changed(self, text, ok):
        if ok is None:
            self._changed()

    def _poll(self):
        try:
            self.refresh()
            self.after(1000, self._poll)
        except tk.TclError:
            pass

    def _say(self, message, ok=True):
        th = gamecmd.THEME
        self.msg.config(text=message, fg=th['GOOD'] if ok else th['BAD'])

    def refresh(self):
        th = gamecmd.THEME
        char = self.current_char()
        e = self.lists.entry(char)
        st = self.lists.status(char)
        on = self.lists.is_on(char, self.group)
        done = [d for d in st.get('done') or [] if isinstance(d, dict)
                and ((d.get('k') == 'toss') == (self.group == 'toss'))]
        sig = (char, repr(e), on, self.lists.cmds.enabled(), repr(done))
        if sig == self._sig:
            return
        self._sig = sig
        who = self.lists.name_for(char)
        self.head.config(text='%s  ·  %s' % (TITLES[self.group].upper(), who))
        if not self.lists.cmds.enabled():
            self.state_label.config(text='Off (game commands are off)', fg=th['MUTED'])
            self.switch_btn.config(text='Game commands...', command=self.open_settings)
        else:
            self.state_label.config(text='On' if on else 'Off', fg=th['GOOD'] if on else th['MUTED'])
            self.switch_btn.config(text='Turn off' if on else 'Turn on...', command=self._switch)
        names = sorted((n for n, _v in e[self.group + 'Sets']), key=str.lower)
        self.pick['values'] = names
        loaded = e[self.group + 'Loaded']
        if loaded in names:
            self.pick.set(loaded)
        elif self.pick.get() not in names:
            self.pick.set('')
        self._images = []
        for kind, (inner, count) in self.sections.items():
            for w in inner.winfo_children():
                w.destroy()
            items = e[kind]
            count.config(text='(%d)' % len(items) if items else '')
            if not items:
                tk.Label(inner, text='Nothing yet. Add items from your inventory, the Counter or the Treasure pool.',
                         bg=th['PANEL_BG'], fg=th['MUTED'], font=(th['FONT'], 9), anchor='w', justify='left',
                         wraplength=fontsize.px(360)).pack(fill='x', padx=8, pady=6)
            for item_id, name in sorted(items, key=lambda x: x[1].lower()):
                row = tk.Frame(inner, bg=th['PANEL_BG'])
                row.pack(fill='x', padx=4, pady=1)
                img = self.icons.get(item_id, 22) if self.icons is not None else None
                if img is not None:
                    self._images.append(img)
                    tk.Label(row, image=img, bg=th['PANEL_BG']).pack(side='left', padx=(2, 6))
                fav = kind == 'toss' and favorites.is_favorite(item_id)
                tk.Label(row, text=name + ('  (favorite: never tossed)' if fav else ''), bg=th['PANEL_BG'],
                         fg=th['MUTED'] if fav else th['TEXT'], font=(th['FONT'], 10),
                         anchor='w').pack(side='left', fill='x', expand=True)
                x = tk.Label(row, text='✕', bg=th['PANEL_BG'], fg=th['MUTED'], font=(th['FONT'], 10),
                             cursor='hand2', padx=6)
                x.pack(side='right')
                x.bind('<Button-1>', lambda ev, k=kind, i=item_id, n=name: self._remove(k, i, n))
        lines = []
        for d in done[:4]:
            verb = {'lot': 'Lotted on', 'pass': 'Passed on', 'toss': 'Tossed'}.get(d.get('k'), d.get('k'))
            c = d.get('c') or 1
            text = '%s %s%s' % (verb, d.get('n') or '?', (' x%d' % c) if c > 1 else '')
            if not d.get('ok'):
                text = 'Didn\'t: %s (%s)' % (text.lower(), d.get('m') or '?')
            lines.append(text)
        self.done.config(text=('Done by itself lately:\n  ' + '\n  '.join(lines)) if lines else '')

    def _switch(self):
        char = self.current_char()
        on = self.lists.is_on(char, self.group)
        if not on and not dialogs.ask_yes_no(self, TITLES[self.group], self.lists.confirm_text(char, self.group),
                                             yes='Turn on', no='Cancel'):
            return
        ok, message = self.lists.switch(char, self.group, not on, report=self.result.show)
        self.result.show(message, None if ok else False)

    def _add(self, kind):
        char = self.current_char()
        title = {'loot': 'Add to the loot list', 'pass': 'Add to the pass list',
                 'toss': 'Add to the auto toss list'}[kind]
        ItemPicker(self, title, lambda: self.sources(char), self.icons,
                   lambda item_id, name: self._added(self.lists.add(char, kind, item_id, name)))

    def _added(self, result):
        self.refresh()
        return result

    def _remove(self, kind, item_id, name):
        ok, message = self.lists.remove(self.current_char(), kind, item_id)
        self._say(('Removed %s. Saved sets are untouched.' % name) if ok else message, ok)
        self.refresh()

    def _save(self):
        char = self.current_char()
        e = self.lists.entry(char)
        name = dialogs.ask_string(self, 'Save set', 'Name for this set (e.g. Sortie, Dynamis):',
                                  initial=e[self.group + 'Loaded'] or '')
        if name is None:
            return
        ok, message, exists = self.lists.save_set(char, self.group, name)
        if exists:
            if not dialogs.ask_yes_no(self, 'Save set', 'There is a set called "%s" already.\n\nReplace it with the '
                                      'lists on screen?' % clean_set_name(name), yes='Replace it', no='Cancel'):
                self._say('Not saved.', False)
                return
            ok, message, _e = self.lists.save_set(char, self.group, name, overwrite=True)
        self._say(message, ok)
        self.refresh()

    def _load(self):
        name = self.pick.get()
        if not name:
            self._say('Pick a saved set first.', False)
            return
        ok, message = self.lists.load_set(self.current_char(), self.group, name)
        self._say(message, ok)
        self.refresh()

    def _delete(self):
        name = self.pick.get()
        if not name:
            self._say('Pick a saved set first.', False)
            return
        if not dialogs.ask_yes_no(self, 'Delete set', 'Delete the saved set "%s"?\n\nThe lists on screen stay as they '
                                  'are.' % name, yes='Delete', no='Keep it'):
            return
        ok, message = self.lists.delete_set(self.current_char(), self.group, name)
        self._say(message, ok)
        self.refresh()

    def _clear(self):
        if not dialogs.ask_yes_no(self, 'Clear lists', 'Empty the %s on screen?\n\nSaved sets are untouched.'
                                  % ('loot and pass lists' if self.group == 'loot' else 'auto toss list'),
                                  yes='Clear', no='Cancel'):
            return
        ok, message = self.lists.clear(self.current_char(), self.group)
        self._say(message, ok)
        self.refresh()


MENU_LISTS = (('loot', 'auto loot'), ('pass', 'auto pass'), ('toss', 'auto toss'))


def add_menu_items(menu, parent, lists, char, item_id, name, report=None):
    """Adds "Add to auto loot / auto pass / auto toss" (or "Take off ...")
    to an item's click menu in the Counter, Treasure pool or Inventory.
    report(text, ok) shows what happened; with none, only problems are
    shown (in a box). Returns the menu (a new one if menu is None)."""
    try:
        item_id = int(item_id)
    except (TypeError, ValueError):
        return menu
    if lists is None or char is None or not 0 < item_id < 65535:
        return menu
    th = gamecmd.THEME
    if menu is None:
        menu = tk.Menu(parent, tearoff=0, bg=th['PANEL_BG'], fg=th['TEXT'], activebackground=th['GOLD'],
                       activeforeground=th['BG'], font=(th['FONT'], 9))
    elif menu.index('end') is not None:
        menu.add_separator()
    e = lists.entry(char)

    def done(result):
        ok, text = result[0], result[1]
        if report is not None:
            report(text, ok)
        elif not ok:
            dialogs.show_error(parent, 'MogWatch', text)

    for kind, label in MENU_LISTS:
        if any(i == item_id for i, _n in e[kind]):
            menu.add_command(label='Take off the %s list' % label,
                             command=lambda k=kind: done(lists.remove(char, k, item_id)))
        else:
            menu.add_command(label='Add to %s' % label,
                             command=lambda k=kind: done(lists.add(char, k, item_id, name)))
    return menu


def open_window(master, lists, group, current_char, sources, icons, open_settings, windows={}):
    """One window per list group; a second click brings it to the front."""
    w = windows.get(group)
    try:
        if w is not None and w.winfo_exists():
            w.deiconify()
            w.lift()
            return w
    except tk.TclError:
        pass
    w = ListsWindow(master, lists, group, current_char, sources, icons, open_settings)
    windows[group] = w
    return w


def status_text(lists, char, group):
    st = lists.status(char)
    e = lists.entry(char)
    if group == 'loot':
        if not st.get('on'):
            return 'Auto loot / pass: off'
        return 'Auto loot / pass: ON (%d lot, %d pass)' % (len(e['loot']), len(e['pass']))
    if not st.get('toss'):
        return 'Auto toss: off'
    return 'Auto toss: ON (%d items)' % len(e['toss'])


def add_button(parent, lists, group, opener, current_char, before=None):
    """'Auto loot / pass...' (Treasure pool) or 'Auto toss...' (Inventory),
    with whether it's on next to it."""
    th = gamecmd.THEME
    row = tk.Frame(parent, bg=th['BG'])
    ttk.Button(row, text=TITLES[group] + '...', command=opener).pack(side='left')
    label = tk.Label(row, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
    label.pack(side='left', padx=(8, 0))

    def tick():
        try:
            if not row.winfo_exists():
                return
            on = lists.is_on(current_char(), group)
            label.config(text=status_text(lists, current_char(), group), fg=th['GOOD'] if on else th['MUTED'])
            row.after(1000, tick)
        except tk.TclError:
            pass
    tick()
    return row
