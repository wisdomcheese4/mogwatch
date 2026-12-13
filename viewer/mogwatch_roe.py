"""MogWatch viewer: Records of Eminence page (RoE > Records of Eminence).

The objectives you've undertaken with their progress ("Subjugation:
Rancibus  3/5"), a search box, and Accept / Cancel: Accept next to an
objective you haven't undertaken, Cancel next to one you have (it asks
first). One click sends one request, once, like Lot and Pass (addon:
modules/roecmd.lua). It's a game command: off until you turn game commands
on, and it needs the PIN.

The addon (modules/roe.lua) sends only objective numbers and progress; the
names, goals and rewards come from Windower's own res folder
(res/roe_objectives.lua and res/roe_categories.lua), read here on the PC.

The roe addon by Cair showed the way for undertaking and canceling
objectives from outside the game's menu; nothing of its code is used.

    ObjectiveBook()          the objective list (shared by every character)
        .load_for(payload)   finds Windower's res folder from the addon's path
        .get(id) -> dict or None
        .search(query, limit)
    parse_frame(roe)         the frame's 'roe' part -> RoeState
    RoeView(master, cmds, current_char, open_settings, payload_for, book)
"""
import os
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk
import mogwatch_fontsize as fontsize

import mogwatch_dialogs as dialogs
import mogwatch_gamecmd as gamecmd
import mogwatch_roedat as roedat

MAX_ACTIVE = 30
# Draws the full catalog when the search box is empty (mogwatch_roecatalog.py sets it).
BROWSE = None
SEARCH_LIMIT = 60


def check(args):
    a = [gamecmd.clean(x) for x in args]
    if len(a) >= 2 and a[0] in ('accept', 'cancel') and a[1].isdigit() and 1 <= int(a[1]) <= 4095:
        return None
    return 'Pick a Records of Eminence objective.'


gamecmd.EXTRA_CHECKS['roe'] = check


# ---------------------------------------------------------------- the objective list

_ENTRY = re.compile(r'^\s*\[(\d+)\]\s*=\s*\{(.*)\},?\s*$')
_STR = r'"((?:[^"\\]|\\.)*)"'


def _unescape(s):
    return re.sub(r'\\(.)', lambda m: {'n': ' ', 't': ' '}.get(m.group(1), m.group(1)), s)


def _field_str(body, name):
    m = re.search(r'(?:^|,)' + name + '=' + _STR, body)
    return _unescape(m.group(1)) if m else ''


def _field_num(body, name):
    m = re.search(r'(?:^|,)' + name + r'=(-?\d+)', body)
    return int(m.group(1)) if m else 0


def _field_list(body, name):
    m = re.search(r'(?:^|,)' + name + r'=\{([^}]*)\}', body)
    return [int(x) for x in re.findall(r'\d+', m.group(1))] if m else []


def parse_objectives(text):
    """res/roe_objectives.lua -> {id: {'id', 'name', 'count', 'repeatable', 'sparks', 'exp', 'cp',
    'accolades', 'desc'}}"""
    out = {}
    for line in text.splitlines():
        m = _ENTRY.match(line)
        if not m:
            continue
        body = m.group(2)
        name = _field_str(body, 'en')
        if not name:
            continue
        i = int(m.group(1))
        out[i] = {'id': i, 'name': name, 'count': max(1, _field_num(body, 'count')),
                  'repeatable': bool(re.search(r'(?:^|,)repeatable=true', body)),
                  'sparks': _field_num(body, 'sparks'), 'exp': _field_num(body, 'exp'), 'cp': _field_num(body, 'cp'),
                  'accolades': _field_num(body, 'accolades'), 'desc': _field_str(body, 'endesc')}
    return out


def categories_from_text(text):
    """res/roe_categories.lua -> ({category: {'name', 'subs', 'objs'}}, file order)."""
    cats, order = {}, []
    for line in text.splitlines():
        m = _ENTRY.match(line)
        if m:
            body = m.group(2)
            cid = int(m.group(1))
            cats[cid] = {'name': _field_str(body, 'en'), 'subs': _field_list(body, 'categories'),
                         'objs': _field_list(body, 'objectives')}
            order.append(cid)
    return cats, order


def category_paths(cats):
    """{objective id: 'Top › Sub' category name} from the categories."""
    parent = {}
    for cid, c in cats.items():
        for s in c['subs']:
            parent.setdefault(s, cid)
    out = {}
    for cid, c in cats.items():
        path, at, guard = [c['name']], parent.get(cid), 0
        while at is not None and at in cats and guard < 8:
            path.insert(0, cats[at]['name'])
            at, guard = parent.get(at), guard + 1
        for o in c['objs']:
            out.setdefault(o, ' › '.join(p for p in path if p))
    return out


def parse_categories(text):
    """res/roe_categories.lua -> {objective id: 'Top › Sub' category name}."""
    return category_paths(categories_from_text(text)[0])


def res_folders(payload=None):
    """Folders that may be Windower's res folder: next to the addon the
    game reports, and above this program (in Windower\\addons\\mogwatch\\dist)."""
    out = []
    addon = (payload or {}).get('addonPath')
    if isinstance(addon, str) and addon:
        out.append(os.path.normpath(os.path.join(addon, '..', '..', 'res')))
    here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
    for up in (('..', '..', '..', 'res'), ('..', '..', 'res'), ('..', 'res')):
        out.append(os.path.normpath(os.path.join(here, *up)))
    out.append(r'C:\Program Files (x86)\Windower\res')
    seen, unique = set(), []
    for p in out:
        if p.lower() not in seen:
            seen.add(p.lower())
            unique.append(p)
    return unique


class ObjectiveBook:
    CHECK_EVERY = 30          # seconds between looks at the files' dates

    def __init__(self):
        self.objectives = {}
        self.folder = None
        self.game = None          # the game's folder, for its own list (mogwatch_roedat.py); '' = none found
        self.game_categories = ({}, [])     # the game's own categories, when it has them
        self.from_game = 0        # how many names the game's files gave that Windower's file didn't have right
        self.rev = 0              # goes up each time the list is (re)read
        self._stamp = None        # the files' dates and sizes when they were read
        self._checked = 0.0
        self._tried = set()
        self._lock = threading.Lock()

    @staticmethod
    def stamp(folder):
        """The dates and sizes of the two files, to see when Windower
        replaces them (it does when you start it after a game update)."""
        out = []
        for name in ('roe_objectives.lua', 'roe_categories.lua'):
            try:
                st = os.stat(os.path.join(folder, name))
                out.append((st.st_mtime, st.st_size))
            except OSError:
                out.append(None)
        return tuple(out)

    def fresh(self, now=None):
        """Reads the list again if Windower has replaced the files since.
        Looks at most every CHECK_EVERY seconds. True if it was re-read."""
        if not self.loaded or not self.folder:
            return False
        now = time.monotonic() if now is None else now
        if now - self._checked < self.CHECK_EVERY:
            return False
        self._checked = now
        stamp = self._stamps(self.folder)
        if stamp == self._stamp or stamp[0][0] is None:
            return False
        return self.load_folder(self.folder)

    def _stamps(self, folder):
        """Windower's files' dates, and the game's own (it updates them itself)."""
        return self.stamp(folder), (roedat.stamp(self.game) if self.game else ())

    def _game_categories(self):
        if not self.game:
            return {}, []
        try:
            return roedat.read_categories(self.game)
        except Exception:
            return {}, []

    def _from_game(self, objectives, cats):
        """Puts the game's own names, goals and rewards over Windower's,
        adds the objectives Windower doesn't have yet, and drops the ones the
        game has retired. Returns how many names it added or changed."""
        if not self.game:
            return 0
        try:
            game, retired = roedat.read(self.game)
        except Exception:
            return 0
        changed = 0
        for i, g in game.items():
            o = objectives.get(i)
            if o is None or o['name'] != g['name']:
                changed += 1
                objectives[i] = dict(g, cat=cats.get(i, ''))
            else:
                for key in ('count', 'repeatable', 'sparks', 'exp', 'cp', 'accolades'):
                    o[key] = g[key]
                if g['desc'] and not o.get('desc'):
                    o['desc'] = g['desc']
        for i in retired:
            if objectives.pop(i, None) is not None:
                changed += 1
        return changed

    @property
    def loaded(self):
        return bool(self.objectives)

    def load_folder(self, folder):
        stamp = self._stamps(folder)
        path = os.path.join(folder, 'roe_objectives.lua')
        try:
            with open(path, encoding='utf-8', errors='replace') as f:
                objectives = parse_objectives(f.read())
        except OSError:
            return False
        if not objectives:
            return False
        game_cats = self._game_categories()
        if game_cats[0]:
            cats = category_paths(game_cats[0])          # the game's own, up to date
        else:
            try:
                with open(os.path.join(folder, 'roe_categories.lua'), encoding='utf-8', errors='replace') as f:
                    cats = parse_categories(f.read())
            except OSError:
                cats = {}
        for i, o in objectives.items():
            o['cat'] = cats.get(i, '')
        from_game = self._from_game(objectives, cats)
        with self._lock:
            self.objectives, self.folder, self.from_game = objectives, folder, from_game
            self.game_categories = game_cats              # for the catalog (mogwatch_roecatalog.py)
            self._stamp, self._checked = stamp, time.monotonic()
            self.rev += 1
            self.__dict__.pop('_catalog', None)       # the categories (mogwatch_roecatalog.py) are read again too
        return True

    def load_for(self, payload=None):
        """Reads the list from the first res folder that has it, and again
        whenever Windower replaces those files (after a game update)."""
        if self.game is None or (not self.game and isinstance(payload, dict) and payload.get('ffxiPath')):
            self.game = roedat.game_dir(payload) or ''
        if self.loaded:
            self.fresh()
            return True
        for folder in res_folders(payload):
            if folder in self._tried:
                continue
            self._tried.add(folder)
            if self.load_folder(folder):
                return True
        return False

    def get(self, i):
        return self.objectives.get(i)

    def name(self, i):
        o = self.objectives.get(i)
        return o['name'] if o else 'Objective #%d' % i

    def search(self, query, limit=SEARCH_LIMIT, skip=()):
        words = (query or '').lower().split()
        if not words:
            return []
        out = []
        for i in sorted(self.objectives):
            if i in skip:
                continue
            o = self.objectives[i]
            hay = (o['name'] + ' ' + o.get('cat', '') + ' ' + o['desc']).lower()
            if all(w in hay for w in words):
                out.append(o)
                if len(out) >= limit:
                    break
        return out

    def for_phone(self):
        """The list for the phone page: [id, name, count, repeatable, category, rewards, description]."""
        return [[o['id'], o['name'], o['count'], 1 if o['repeatable'] else 0, o.get('cat', ''), rewards_text(o),
                 o['desc'][:240]] for _i, o in sorted(self.objectives.items())]


def rewards_text(o):
    parts = []
    for key, label in (('sparks', 'sparks'), ('exp', 'EXP'), ('cp', 'CP'), ('accolades', 'accolades')):
        if o.get(key):
            parts.append('{:,} {}'.format(o[key], label))
    return ', '.join(parts)


# ---------------------------------------------------------------- the frame

class RoeState:
    def __init__(self, known=False, active=(), limited=None, done=None, at=None, goals=None):
        self.known, self.active, self.limited, self.done, self.at = known, list(active), limited, done, at
        self.goals = goals or {}      # objective -> goal the game's own progress line gave

    def goal(self, i, book):
        if i in self.goals:
            return self.goals[i]
        o = book.get(i)
        return o['count'] if o else None

    def is_done(self, i):
        if not self.done:
            return None
        part = self.done[i // 1024] if i // 1024 < len(self.done) else ''
        if not part:
            return None
        byte = (i % 1024) // 8
        if byte * 2 + 2 > len(part):
            return None
        return bool(int(part[byte * 2:byte * 2 + 2], 16) >> (i % 8) & 1)

    def active_ids(self):
        ids = {i for i, _p in self.active}
        if self.limited:
            ids.add(self.limited[0])
        return ids


def _pair(s):
    try:
        a, b = s.split(':')
        return int(a), int(b)
    except (ValueError, AttributeError):
        return None


def parse_frame(roe):
    if not isinstance(roe, dict):
        return RoeState()
    active = [p for p in (_pair(x) for x in str(roe.get('a') or '').split()) if p]
    done = roe.get('done') if isinstance(roe.get('done'), list) else None
    at = roe.get('at') if isinstance(roe.get('at'), (int, float)) else None
    goals = dict(p for p in (_pair(x) for x in str(roe.get('g') or '').split()) if p)
    return RoeState(bool(roe.get('known')), active, _pair(roe.get('lt')) if roe.get('lt') else None, done, at, goals)


def name_result(text, book):
    """'Done: undertake objective #77' -> 'Done: undertake Vanquish One Enemy'."""
    if not text:
        return text
    return re.sub(r'objective #(\d+)', lambda m: '"%s"' % book.name(int(m.group(1))), text)


# ---------------------------------------------------------------- the page

ROW_H = 44
BTN_W = 70


class RoeView(tk.Frame):
    def __init__(self, master, cmds, current_char, open_settings, payload_for, book):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.th, self.cmds, self.current_char, self.payload_for, self.book = th, cmds, current_char, payload_for, book
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(top, text='RECORDS OF EMINENCE', bg=th['BG'], fg=th['MUTED'],
                 font=(th['FONT'], 9, 'bold')).pack(side='left')
        self.count = tk.Label(top, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8))
        self.count.pack(side='left', padx=(10, 0))
        bar = tk.Frame(self, bg=th['BG'])
        bar.pack(fill='x', padx=10, pady=(0, 4))
        tk.Label(bar, text='Search:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.query = tk.StringVar()
        ttk.Entry(bar, textvariable=self.query, width=32).pack(side='left', padx=(6, 0))
        ttk.Button(bar, text='✕', width=3, command=lambda: self.query.set('')).pack(side='left', padx=(4, 0))
        cb = self.query.trace_add('write', lambda *_a: self.after_idle(lambda: self.redraw(force=True)))
        # the trace's callback is kept by Tcl, not the page: drop it with the page, or a closed window stays in memory
        self.bind('<Destroy>', lambda e, v=self.query, cb=cb: v.trace_remove('write', cb) if e.widget is self else None,
                  add='+')
        cmd_bar = tk.Frame(self, bg=th['BG'])
        cmd_bar.pack(fill='x', padx=10, pady=(0, 4))
        self.off = gamecmd.OffNote(cmd_bar, open_settings, 'undertake and cancel objectives from here')
        self.result = gamecmd.ResultLabel(cmd_bar, cmds)
        wrap = tk.Frame(self, bg=th['BG'])
        wrap.pack(fill='both', expand=True, padx=10, pady=(0, 10))
        self.canvas = tk.Canvas(wrap, bg=th['PANEL_BG'], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self.redraw(force=True))
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(int(-e.delta / 120), 'units'))
        self.canvas.configure(yscrollincrement=20)
        self._sig = None
        self._on = None
        self._bound = []
        self._listener = lambda text, ok: self.after_idle(lambda: self.redraw(force=True)) if ok is None else None
        cmds.listen(self._listener)
        self.redraw(force=True)

    def destroy(self):
        self.cmds.unlisten(self._listener)
        super().destroy()

    # -- requests -----------------------------------------------------------

    def _report(self, text, ok):
        self.result.show(name_result(text, self.book), ok)

    def _send(self, what, i):
        name = self.book.name(i)
        if what == 'cancel' and not dialogs.ask_yes_no(
                self, 'Cancel objective', 'Cancel "%s"?\n\nIts progress is lost.' % name, yes='Cancel it', no='Keep it'):
            return
        ok, message = self.cmds.request('roe', what, str(i), char=self.current_char(),
                                        what=('undertake "%s"' if what == 'accept' else 'cancel "%s"') % name,
                                        report=self._report)
        self.result.show(message, None if ok else False)

    # -- drawing ------------------------------------------------------------

    def _button(self, c, x, y, label, fn, enabled=True):
        th = self.th
        tag = 'b%d_%d' % (x, y)
        c.create_rectangle(x - BTN_W, y, x, y + 24, fill=th['BG'],
                           outline=th['GOLD'] if enabled else th['MUTED'], tags=(tag,))
        c.create_text(x - BTN_W / 2, y + 12, text=label, fill=th['GOLD_LIGHT'] if enabled else th['MUTED'],
                      font=(th['FONT'], 9, 'bold'), tags=(tag,))
        if enabled:
            self._bound.append((tag, [c.tag_bind(tag, '<Button-1>', lambda e: fn()),
                                      c.tag_bind(tag, '<Enter>', lambda e: c.configure(cursor='hand2')),
                                      c.tag_bind(tag, '<Leave>', lambda e: c.configure(cursor=''))]))

    def redraw(self, force=False):
        th, c = self.th, self.canvas
        payload = self.payload_for() or {}
        self.book.load_for(payload)
        state = parse_frame(payload.get('roe'))
        on = self.cmds.enabled()
        if on != self._on:
            self._on = on
            (self.result if not on else self.off).pack_forget()
            if on:
                self.result.pack(fill='x')
            else:
                self.off.pack(fill='x')
        q = self.query.get().strip()
        width = max(300, int(c.winfo_width() / fontsize.factor()))   # normal-size units; grown at the end
        sig = (q, width, on, tuple(state.active), state.limited, state.known, tuple(state.done or ()),
               tuple(sorted(state.goals.items())), self.book.loaded, self.book.rev)
        if sig == self._sig and not force:
            return
        self._sig = sig
        c.delete('all')
        # a tag's bindings outlive its items: drop them, or a disabled button
        # drawn where an enabled one was would still send the old request.
        # Their callbacks are freed too, or every redraw would leak them.
        for tag, funcids in self._bound:
            for seq in ('<Button-1>', '<Enter>', '<Leave>'):
                c.tag_unbind(tag, seq)
            for f in funcids:
                try:
                    c.deletecommand(f)
                except tk.TclError:
                    pass
        self._bound = []
        c.configure(cursor='')
        self.count.config(text=('%d/%d objectives' % (len(state.active), MAX_ACTIVE)) if state.known else '')
        y = 8
        right = width - 10

        def heading(text):
            nonlocal y
            c.create_text(10, y + 8, text=text, anchor='w', fill=th['MUTED'], font=(th['FONT'], 9, 'bold'))
            y += 24

        def note(text):
            nonlocal y
            c.create_text(10, y + 8, text=text, anchor='nw', fill=th['MUTED'], font=(th['FONT'], 9),
                          width=width - 20)
            y += 40

        def row(i, progress=None, action=None, label=None, enabled=True, limited=False):
            nonlocal y
            o = self.book.get(i)
            name = o['name'] if o else 'Objective #%d' % i
            sub = o.get('cat', '') if o else ''
            if o and o.get('repeatable'):
                sub = (sub + ' · ' if sub else '') + 'repeatable'
            if limited:
                sub = 'Limited-time (Unity)'
            text_w = width - 30 - (BTN_W + 10 if action else 0) - 90
            c.create_text(10, y + 12, text=name, anchor='w', fill=th['TEXT'], font=(th['FONT'], 10), width=text_w)
            c.create_text(10, y + 31, text=sub, anchor='w', fill=th['MUTED'], font=(th['FONT'], 8), width=text_w)
            x = right
            if action:
                self._button(c, x, y + 8, label, (lambda a=action, n=i: self._send(a, n)), enabled)
                x -= BTN_W + 12
            if progress is not None:
                goal = state.goal(i, self.book)
                ptxt = '{:,}/{:,}'.format(progress, goal) if goal else '{:,}'.format(progress)
                c.create_text(x, y + 12, text=ptxt, anchor='e', fill=th['GOLD_LIGHT'], font=(th['FONT'], 10, 'bold'))
                if goal:
                    bw = 70
                    c.create_rectangle(x - bw, y + 26, x, y + 31, fill=th['BG'], outline='')
                    c.create_rectangle(x - bw, y + 26, x - bw + bw * min(1.0, progress / float(goal)), y + 31,
                                       fill=th['GOLD'], outline='')
            c.create_line(10, y + ROW_H - 2, right, y + ROW_H - 2, fill=th['BG'])
            y += ROW_H

        def fold(text, opened, count, level, fn):
            # a category (level 0) or group (level 1) you click to open or close
            nonlocal y
            x, h = 10 + 18 * level, 26
            tag = 'f%d' % y
            c.create_rectangle(4 + 18 * level, y + 1, right, y + h - 1, fill=th['BG'], outline='', tags=(tag,))
            c.create_text(x, y + h / 2, text=('▾  ' if opened else '▸  ') + text, anchor='w',
                          fill=th['GOLD_LIGHT'] if level == 0 else th['TEXT'],
                          font=(th['FONT'], 10, 'bold' if level == 0 else 'normal'), tags=(tag,))
            c.create_text(right - 6, y + h / 2, text='{:,}'.format(count), anchor='e', fill=th['MUTED'],
                          font=(th['FONT'], 9), tags=(tag,))
            self._bound.append((tag, [c.tag_bind(tag, '<Button-1>', lambda e: fn()),
                                      c.tag_bind(tag, '<Enter>', lambda e: c.configure(cursor='hand2')),
                                      c.tag_bind(tag, '<Leave>', lambda e: c.configure(cursor=''))]))
            y += h

        def matches(i):
            if not q:
                return True
            o = self.book.get(i)
            hay = ((o['name'] + ' ' + o.get('cat', '') + ' ' + o['desc']) if o else 'objective #%d' % i).lower()
            return all(w in hay for w in q.lower().split())

        if not self.book.loaded:
            note('Objective names come from Windower\'s res folder (roe_objectives.lua), which MogWatch '
                 'couldn\'t find yet. They show once the addon has sent where Windower is.')
        heading('UNDERTAKEN' + (' (%d/%d)' % (len(state.active), MAX_ACTIVE) if state.known else ''))
        if not state.known:
            note('Waiting for the game to send your objectives: they come when you log in or zone, and '
                 'whenever one makes progress. (Needs the MogWatch 1.6.0 addon.)')
        else:
            shown = [(i, p) for i, p in state.active if matches(i)]
            if state.limited and matches(state.limited[0]):
                row(state.limited[0], state.limited[1], limited=True)
            for i, p in shown:
                row(i, p, 'cancel' if on else None, 'Cancel')
            if not shown and not (state.limited and matches(state.limited[0])):
                note('None match "%s".' % q if q else 'You haven\'t undertaken any objectives.')
        heading('UNDERTAKE AN OBJECTIVE')
        if not q:
            if not (BROWSE is not None and self.book.loaded and
                    BROWSE(self, {'heading': heading, 'note': note, 'row': row, 'fold': fold, 'state': state, 'on': on})):
                note('Type in the search box to find objectives (by name or category, e.g. "subjugation", '
                     '"vanquish", "ronfaure").')
        elif self.book.loaded:
            found = self.book.search(q, skip=state.active_ids())
            if not found:
                note('No objectives match "%s".' % q)
            full = state.known and len(state.active) >= MAX_ACTIVE
            for o in found:
                done = state.is_done(o['id'])
                if done and not o['repeatable']:
                    row(o['id'], None, 'accept' if on else None, 'Done', enabled=False)
                else:
                    row(o['id'], None, 'accept' if on else None, 'Accept', enabled=not full)
            if len(found) >= SEARCH_LIMIT:
                note('Showing the first %d; type more to narrow it down.' % SEARCH_LIMIT)
        fontsize.grow_canvas(c)
        c.configure(scrollregion=(0, 0, width * fontsize.factor(), (y + 8) * fontsize.factor()))

    def update_payload(self, payload):
        if payload.get('roe') is not None:
            self.redraw()
