"""MogWatch viewer: Checklist (1.12.0), on the PC (RoE > Checklist) and the phone.

What you've done and what's left, filled in from the game where it can be:

    Quests      done / in progress / not started, from the game's quest log
    Missions    the same, from the mission log (each storyline)
    Key items   owned / missing, by the game's key item categories (Mounts too)
    Spells      learned / missing, every job's magic by kind (White Magic,
                Black Magic, Songs, Ninjutsu, Summoning, Blue Magic, Geomancy)
    Trusts      learned / missing
    To-dos      your own daily and weekly list, ticked by hand, or by
                itself when you have a key item you pick. Daily ones
                reset at midnight Japan time, weekly ones on the day you
                pick (Monday at midnight Japan time to start with).

Where the game data comes from:
    The addon (checklist.lua) sends the game's own records as they are: the
    quest and mission log the game sends when you zone in (packet 0x056,
    32 bytes per log: bit flags by quest number, or mission numbers), the
    key items you have and the spells you've learned (bit flags by number).
    They're decoded here. The last ones seen are kept for each character
    (mogwatch_checklist.json next to the app), so the lists are there
    before you zone after a restart.

Where the names come from (public game data, nothing copied from another tool):
    Quest and mission names and numbers: LandSandBoat's public server data
    (built into mogwatch_checklist_data.json by tools/build_checklist.py).
    Key items, spells and trusts: Windower's res files (key_items.lua,
    spells.lua) in the Windower folder.

Teleports (home points, survival guides) aren't listed: the game only tells
the client which ones you have inside the teleport menu itself, and that
couldn't be confirmed as readable, so they're left out rather than guessed.

    Checklist(load_settings, save_settings, folder)   once at startup
    checklist.feed(name, chk)                          every frame ('chk')
    checklist.areas(name, section)                     the lists, for both views
    ChecklistView(parent, checklist, name_for)         the PC page
    Phone(checklist, name_for)                         GET /api/checklist, POST /api/checklist/*
"""
import json
import os
import re
import sys
import threading
import time

import tkinter as tk
from tkinter import ttk

import mogwatch_fontsize as fontsize
import mogwatch_gamecmd as gamecmd
import mogwatch_checklist_tidy as tidy
import mogwatch_rows as rows

DATA_FILE = 'mogwatch_checklist_data.json'
SAVE_FILE = 'mogwatch_checklist.json'
SETTING = 'checklist'

SECTIONS = (('quests', 'Quests'), ('missions', 'Missions'), ('keyitems', 'Key items'),
            ('spells', 'Spells'), ('trusts', 'Trusts'), ('todos', 'Daily & weekly'))
# status codes: 'done' (done / owned / learned), 'prog' (in progress), 'todo' (not started / missing),
# 'unk' (the game hasn't sent it yet)
STATUS_WORDS = {
    'quests': {'done': 'Done', 'prog': 'In progress', 'todo': 'Not started'},
    'missions': {'done': 'Done', 'prog': 'Current', 'todo': 'Not started'},
    'keyitems': {'done': 'Owned', 'todo': 'Missing'},
    'spells': {'done': 'Learned', 'todo': 'Missing'},
    'trusts': {'done': 'Learned', 'todo': 'Missing'},
    'todos': {'done': 'Done', 'todo': 'To do'},
}
UNKNOWN = 'Zone to read'
WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
JST = 9 * 3600

# The game's quest log: (current log, completed log) for each area, in LandSandBoat's area order.
QUEST_LOGS = {'sandoria': (0x50, 0x90), 'bastok': (0x58, 0x98), 'windurst': (0x60, 0xA0), 'jeuno': (0x68, 0xA8),
              'otherAreas': (0x70, 0xB0), 'outlands': (0x78, 0xB8), 'ahtUrhgan': (0x80, 0xC0),
              'crystalWar': (0x88, 0xC8), 'abyssea': (0xE0, 0xE8), 'adoulin': (0xF0, 0xF8),
              'coalition': (0x100, 0x108)}
HALF_LOGS = (0x80, 0xC0)        # these two carry 16 bytes of quest flags (the rest is mission data)
# Missions with completed flags: (log, first byte, bytes)
MISSION_DONE = {'sandoria': (0xD0, 0, 8), 'bastok': (0xD0, 8, 8), 'windurst': (0xD0, 16, 8), 'zilart': (0xD0, 24, 8),
                'toau': (0xD8, 0, 8), 'wotg': (0xD8, 8, 8), 'assault': (0xC0, 16, 16)}
NATIONS = ('sandoria', 'bastok', 'windurst')

KI_ORDER = ('Permanent Key Items', 'Mounts', 'Magical Maps', 'Claim Slips', 'Voidwatch', 'Abyssea',
            'Geas Fete', 'Mog Garden', 'Active Effects', 'Temporary Key Items')
SPELL_KINDS = (('WhiteMagic', 'White Magic'), ('BlackMagic', 'Black Magic'), ('BardSong', 'Songs'),
               ('Ninjutsu', 'Ninjutsu'), ('SummonerPact', 'Summoning'), ('BlueMagic', 'Blue Magic'),
               ('Geomancy', 'Geomancy'))
JOBS = ('', 'WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG',
        'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN')


# ------------------------------------------------------------------ names (public data)

def _here_paths(name):
    here = os.path.dirname(os.path.abspath(__file__))
    out = [os.path.join(getattr(sys, '_MEIPASS', here), name), os.path.join(here, name)]
    if getattr(sys, 'frozen', False):
        out.append(os.path.join(os.path.dirname(sys.executable), name))
    return out


def load_data(path=None):
    for p in ([path] if path else _here_paths(DATA_FILE)):
        try:
            with open(p, encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return {'quests': [], 'missions': []}


def windower_root():
    try:
        import mogwatch_itemnames as itemnames
        return itemnames._state.get('root') or itemnames._guess_root()
    except Exception:
        return None


_RES_LINE = re.compile(r'^\s*\[(\d+)\]\s*=\s*\{(.*)\},?\s*$')
_EN = re.compile(r'(?:^|,)en="((?:[^"\\]|\\.)*)"')


def _field(body, name):
    m = re.search(r'(?:^|,)%s=("(?:[^"\\]|\\.)*"|[^,{}]+)' % name, body)
    if not m:
        return None
    v = m.group(1)
    return v[1:-1].replace('\\"', '"') if v.startswith('"') else v


def read_key_items(root):
    out = []
    try:
        with open(os.path.join(root, 'res', 'key_items.lua'), encoding='utf-8', errors='replace') as f:
            for line in f:
                m = _RES_LINE.match(line)
                if m:
                    en, cat = _field(m.group(2), 'en'), _field(m.group(2), 'category')
                    if en and cat:
                        out.append((int(m.group(1)), en, cat))
    except (OSError, TypeError):
        pass
    return out


def read_spells(root):
    """[(id, name, type, {job: level})] of spells a player can learn (and every trust)."""
    out = []
    try:
        with open(os.path.join(root, 'res', 'spells.lua'), encoding='utf-8', errors='replace') as f:
            for line in f:
                m = _RES_LINE.match(line)
                if not m:
                    continue
                body = m.group(2)
                kind, en = _field(body, 'type'), _field(body, 'en')
                if not kind or not en or _field(body, 'unlearnable') == 'true':
                    continue
                lv = re.search(r'levels=\{([^}]*)\}', body)
                levels = {int(j): int(v) for j, v in re.findall(r'\[(\d+)\]=(\d+)', lv.group(1))} if lv else {}
                if not levels:
                    continue
                out.append((int(m.group(1)), en, kind, levels))
    except (OSError, TypeError):
        pass
    return out


def jobs_text(levels):
    parts = []
    for job, lv in sorted(levels.items(), key=lambda jl: (jl[1], jl[0])):
        if 0 < job < len(JOBS):
            parts.append('%s %s' % (JOBS[job], lv if lv <= 99 else '%d JP' % lv))
    return ' · '.join(parts)


# ------------------------------------------------------------------ decoding the game's records

def _bytes(h):
    try:
        return bytes.fromhex(h or '')
    except (TypeError, ValueError):
        return b''


def bit(data, n):
    b = n // 8
    return b < len(data) and bool(data[b] >> (n % 8) & 1)


def u32(data, at):
    return int.from_bytes(data[at:at + 4], 'little') if len(data) >= at + 4 else None


def quest_status(logs, area, number):
    cur_log, done_log = QUEST_LOGS[area]
    cur, done = logs.get(cur_log), logs.get(done_log)
    if cur is None and done is None:
        return 'unk'
    if done_log in HALF_LOGS and done is not None:
        done = done[:16]
    if cur_log in HALF_LOGS and cur is not None:
        cur = cur[:16]
    if done is not None and bit(done, number):
        return 'done'           # a finished quest can stay in the current list too
    if cur is not None and bit(cur, number):
        return 'prog'
    return 'todo' if done is not None else 'unk'


def current_missions(logs):
    """{storyline: the mission number you're on} from the logs the game sent."""
    out = {}
    main, toau, tvr = logs.get(0xFFFF), logs.get(0x80), logs.get(0xFFFE)
    if main is not None and len(main) >= 32:
        nation = u32(main, 0)
        if nation is not None and nation < 3:
            out[NATIONS[nation]] = u32(main, 4)
        out['zilart'] = u32(main, 8)
        out['cop'] = u32(main, 12)
        out['acp'] = main[20] & 0x0F
        out['amk'] = main[20] >> 4
        out['asa'] = main[21] & 0x0F
        soa, rov = u32(main, 24), u32(main, 28)
        out['soa'] = (soa - 0x6E) // 2 if soa and soa >= 0x6E else -1      # 0: not started
        out['rov'] = rov - 0x6C if rov and rov >= 0x6C else -1
    if toau is not None and len(toau) >= 32:
        out['assault'] = u32(toau, 16)
        out['toau'] = u32(toau, 20)
        out['wotg'] = u32(toau, 24)
    if tvr is not None and len(tvr) >= 4:
        out['tvr'] = u32(tvr, 0)
    return {k: (None if v in (None, 0xFFFF, 0xFFFFFFFF) else v) for k, v in out.items()}


def mission_status(logs, current, line, number):
    flags = MISSION_DONE.get(line)
    cur = current.get(line)
    if flags:
        log = logs.get(flags[0])
        if log is None:
            return 'unk'
        if bit(log[flags[1]:flags[1] + flags[2]], number):
            return 'done'
        return 'prog' if cur == number else 'todo'
    if line not in current:
        return 'unk'
    if cur is None or cur < 0:
        return 'todo'
    return 'done' if number < cur else ('prog' if number == cur else 'todo')


# ------------------------------------------------------------------ resets (Japan time)

def daily_reset(now):
    """When today's daily reset was (midnight Japan time), as a time."""
    return (int(now + JST) // 86400) * 86400 - JST


def weekly_reset(now, weekday):
    days = int(now + JST) // 86400
    today = (days + 3) % 7          # 1970-01-01 was a Thursday; Monday is 0
    return (days - (today - weekday) % 7) * 86400 - JST


def until_text(seconds):
    seconds = max(0, int(seconds))
    d, h, m = seconds // 86400, seconds // 3600 % 24, seconds // 60 % 60
    if d:
        return '%dd %dh' % (d, h)
    return '%dh %02dm' % (h, m) if h else '%dm' % max(1, m)


# ------------------------------------------------------------------ the store

class Checklist:
    def __init__(self, load_settings=None, save_settings=None, folder=None, data=None, root=None):
        self.load_settings, self.save_settings = load_settings, save_settings
        self.path = os.path.join(folder, SAVE_FILE) if folder else None
        self.lock = threading.RLock()
        self.rev = 0
        self._data = data
        self._root = root
        self._kis = self._spells = None
        self.chars = {}             # name -> {'q': {log: hex}, 'k': hex, 's': hex}
        self._load()
        self._saved_at, self._dirty = 0, False
        self._cache = {}

    # names, read once when first needed
    def data(self):
        if self._data is None:
            self._data = load_data()
        return self._data

    def key_items(self):
        if self._kis is None:
            root = self._root or windower_root()
            self._kis = read_key_items(root) if root else []
        return self._kis

    def spells(self):
        if self._spells is None:
            root = self._root or windower_root()
            self._spells = read_spells(root) if root else []
        return self._spells

    # saved records
    def _load(self):
        if not self.path:
            return
        try:
            with open(self.path, encoding='utf-8') as f:
                saved = json.load(f)
            if isinstance(saved.get('chars'), dict):
                self.chars = {n: c for n, c in saved['chars'].items() if isinstance(c, dict)}
        except (OSError, ValueError, AttributeError):
            pass

    def _save(self, force=False):
        if not self.path or not self._dirty:
            return
        now = time.time()
        if not force and now - self._saved_at < 20:
            return
        self._saved_at, self._dirty = now, False
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'chars': self.chars}, f, separators=(',', ':'))
            os.replace(tmp, self.path)
        except OSError:
            pass

    def feed(self, name, chk):
        if not name or not isinstance(chk, dict):
            return
        with self.lock:
            char = self.chars.setdefault(name, {'q': {}})
            changed = False
            for k, v in (chk.get('q') or {}).items():
                if isinstance(v, str) and char['q'].get(str(k)) != v:
                    char['q'][str(k)] = v
                    changed = True
            for f in ('k', 's'):
                if isinstance(chk.get(f), str) and char.get(f) != chk[f]:
                    char[f] = chk[f]
                    changed = True
            if changed:
                self.rev += 1
                self._dirty = True
                self._cache.clear()
        self._save()

    def known(self, name):
        return name in self.chars

    # the user's to-dos
    def settings(self):
        s = (self.load_settings() if self.load_settings else {}).get(SETTING)
        s = s if isinstance(s, dict) else {}
        s.setdefault('todos', [])
        s.setdefault('ticks', {})
        s.setdefault('weekday', 0)
        return s

    def _put(self, s):
        if self.save_settings and self.load_settings:
            with self.lock:
                every = self.load_settings()        # the whole settings file: save writes all of it
                every[SETTING] = s
                self.save_settings(every)
        with self.lock:
            self.rev += 1
            self._cache.clear()

    def add_todo(self, name, every='daily', ki=None):
        name = (name or '').strip()[:80]
        if not name or every not in ('daily', 'weekly'):
            return None
        s = self.settings()
        tid = max([t.get('id', 0) for t in s['todos']] + [0]) + 1
        item = {'id': tid, 'name': name, 'every': every}
        if isinstance(ki, int) and ki > 0:
            item['ki'] = ki
        s['todos'].append(item)
        self._put(s)
        return tid

    def find_key_item(self, text):
        """(id, name) of the key item named `text` (or the only one whose name has it in it), or (None, why)."""
        t = (text or '').strip().lstrip('♪').lower()
        if not t:
            return None, ''
        kis = self.key_items()
        exact = [(k, en) for k, en, _c in kis if en.lstrip('♪').lower() == t]
        if exact:
            return exact[0]
        some = [(k, en) for k, en, _c in kis if t in en.lower()]
        if len(some) == 1:
            return some[0]
        if not some:
            return None, 'No key item is called "%s".' % text.strip()
        return None, '%d key items have "%s" in their name: type more of it.' % (len(some), text.strip())

    def remove_todo(self, tid):
        s = self.settings()
        s['todos'] = [t for t in s['todos'] if t.get('id') != tid]
        for ticks in s['ticks'].values():
            ticks.pop(str(tid), None)
        self._put(s)

    def tick(self, name, tid, on, now=None):
        s = self.settings()
        ticks = s['ticks'].setdefault(name, {})
        if on:
            ticks[str(tid)] = int(now or time.time())
        else:
            ticks.pop(str(tid), None)
        self._put(s)

    def set_weekday(self, day):
        if day in range(7):
            s = self.settings()
            s['weekday'] = day
            self._put(s)

    # the lists
    def areas(self, name, section, now=None):
        """[{'key', 'name', 'items': [{'id', 'name', 'status', 'detail'}]}] for one section."""
        if section == 'todos':
            return self._todos(name, now or time.time())
        with self.lock:
            key = (name, section, self.rev)
            if key in self._cache:
                return self._cache[key]
            char = self.chars.get(name) or {}
            if section == 'quests':
                out = self._quests(char)
            elif section == 'missions':
                out = self._missions(char)
            elif section == 'keyitems':
                out = self._key_items(char)
            elif section in ('spells', 'trusts'):
                out = self._spell_list(char, section)
            else:
                out = []
            if section == 'keyitems':
                out = tidy.once(out)     # the game's key item list repeats some names (quests that share a name are different quests)
            self._cache = {k: v for k, v in self._cache.items() if k[0] == name}
            self._cache[key] = out
            return out

    def _logs(self, char):
        out = {}
        for k, v in (char.get('q') or {}).items():
            try:
                out[int(k)] = _bytes(v)
            except ValueError:
                pass
        return out

    def _quests(self, char):
        logs = self._logs(char)
        out = []
        for area, label, quests in self.data().get('quests', []):
            if area not in QUEST_LOGS:
                continue
            out.append({'key': area, 'name': label,
                        'items': [{'id': n, 'name': q, 'status': quest_status(logs, area, n), 'detail': ''}
                                  for n, q in quests]})
        return out

    def _missions(self, char):
        logs = self._logs(char)
        current = current_missions(logs)
        out = []
        for line, label, missions in self.data().get('missions', []):
            out.append({'key': line, 'name': label,
                        'items': [{'id': n, 'name': m, 'status': mission_status(logs, current, line, n), 'detail': ''}
                                  for n, m in missions]})
        return out

    def _key_items(self, char):
        have = _bytes(char.get('k')) if char.get('k') else None
        cats = {}
        for kid, en, cat in self.key_items():
            status = 'unk' if have is None else ('done' if bit(have, kid) else 'todo')
            cats.setdefault(cat, []).append({'id': kid, 'name': en, 'status': status, 'detail': ''})
        tidy.strata([i for c in cats.values() for i in c])
        order = list(KI_ORDER) + sorted(c for c in cats if c not in KI_ORDER)
        return [{'key': c, 'name': c, 'items': sorted(cats[c], key=lambda i: i['name'].lstrip('♪').lower())}
                for c in order if c in cats]

    def _spell_list(self, char, section):
        learned = _bytes(char.get('s')) if char.get('s') else None
        kinds = {}
        for sid, en, kind, levels in self.spells():
            if (kind == 'Trust') != (section == 'trusts') or (kind == 'Trust' and not tidy.obtainable(en)):
                continue
            status = 'unk' if learned is None else ('done' if bit(learned, sid) else 'todo')
            detail = '' if kind == 'Trust' else jobs_text(levels)
            kinds.setdefault(kind, []).append({'id': sid, 'name': en, 'status': status, 'detail': detail})
        if section == 'trusts':
            items = sorted(kinds.get('Trust', []), key=lambda i: i['name'].lower())
            return [{'key': 'trusts', 'name': 'Trusts', 'items': items}] if items else []
        return [{'key': k, 'name': label, 'items': kinds[k]} for k, label in SPELL_KINDS if k in kinds]

    def _todos(self, name, now):
        s = self.settings()
        ticks = s['ticks'].get(name, {})
        char = self.chars.get(name) or {}
        have = _bytes(char.get('k')) if char.get('k') else b''
        kis = {kid: en for kid, en, _c in self.key_items()} if any(t.get('ki') for t in s['todos']) else {}
        day = daily_reset(now)
        week = weekly_reset(now, s['weekday'])
        out = []
        for every, label, since, nxt in (('daily', 'Daily', day, day + 86400),
                                         ('weekly', 'Weekly (%s)' % WEEKDAYS[s['weekday']], week, week + 7 * 86400)):
            items = []
            for t in s['todos']:
                if t.get('every') != every:
                    continue
                ki = t.get('ki')
                auto = bool(ki) and bit(have, ki)
                done = auto or ticks.get(str(t.get('id')), 0) >= since
                detail = ('Ticks itself when you have %s' % kis.get(ki, 'key item %d' % ki)) if ki else ''
                items.append({'id': t.get('id'), 'name': t.get('name', ''), 'status': 'done' if done else 'todo',
                              'detail': detail, 'auto': auto, 'ki': ki})
            out.append({'key': every, 'name': label, 'items': items,
                        'resets': 'Resets in ' + until_text(nxt - now)})
        return out

    def flush(self):
        self._save(force=True)


def counts(items):
    c = {'done': 0, 'prog': 0, 'todo': 0, 'unk': 0}
    for i in items:
        c[i['status']] = c.get(i['status'], 0) + 1
    return c


def words(q):
    return [w for w in (q or '').lower().split() if w]


def matches(item, area_name, ws):
    text = (item['name'] + ' ' + item.get('detail', '') + ' ' + area_name).lower()
    return all(w in text for w in ws)


def filtered(areas, status='all', query=''):
    """The areas with the items that pass the filter and search (empty areas left out when searching)."""
    ws = words(query)
    out = []
    for a in areas:
        items = [i for i in a['items'] if (status == 'all' or i['status'] == status) and matches(i, a['name'], ws)]
        if items or (not ws and status == 'all'):
            out.append(dict(a, shown=items))
    return out


# ------------------------------------------------------------------ the PC page

STATUS_COLORS = {'done': 'GOOD', 'prog': 'GOLD_LIGHT', 'todo': 'MUTED', 'unk': 'MUTED'}


class ChecklistView(tk.Frame):
    def __init__(self, master, checklist, name_for):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.checklist, self.name_for = checklist, name_for
        self.open = set()           # areas shown open
        self.shut = set()           # areas closed by hand while searching (searching opens the rest)
        self._last_q = ''
        top = tk.Frame(self, bg=th['BG'])
        top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(top, text='CHECKLIST', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold')).pack(side='left')
        self.summary = tk.Label(top, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
        self.summary.pack(side='right')
        bar = tk.Frame(self, bg=th['BG'])
        bar.pack(fill='x', padx=10, pady=(0, 6))
        self.section = tk.StringVar(value=SECTIONS[0][1])
        sec = ttk.Combobox(bar, textvariable=self.section, values=[l for _k, l in SECTIONS], state='readonly', width=14)
        sec.pack(side='left')
        sec.bind('<<ComboboxSelected>>', lambda e: self._section_changed())
        self.status = tk.StringVar(value='All')
        self.status_box = ttk.Combobox(bar, textvariable=self.status, state='readonly', width=12)
        self.status_box.pack(side='left', padx=(6, 0))
        self.status_box.bind('<<ComboboxSelected>>', lambda e: self.refresh(force=True))
        tk.Label(bar, text='Search:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left', padx=(10, 0))
        self.query = tk.StringVar()
        ttk.Entry(bar, textvariable=self.query, width=24).pack(side='left', padx=(6, 0))
        ttk.Button(bar, text='✕', width=3, command=lambda: self.query.set('')).pack(side='left', padx=(4, 0))
        cb = self.query.trace_add('write', lambda *_a: self.refresh(force=True))
        self.bind('<Destroy>', lambda e, v=self.query, cb=cb: v.trace_remove('write', cb) if e.widget is self else None,
                  add='+')
        # the to-do bar (Daily & weekly only)
        self.todo_bar = tk.Frame(self, bg=th['BG'])
        self.new_name = tk.StringVar()
        ttk.Entry(self.todo_bar, textvariable=self.new_name, width=26).pack(side='left')
        self.new_every = tk.StringVar(value='Daily')
        ttk.Combobox(self.todo_bar, textvariable=self.new_every, values=('Daily', 'Weekly'), state='readonly',
                     width=8).pack(side='left', padx=(6, 0))
        tk.Label(self.todo_bar, text='Key item:', bg=th['BG'], fg=th['TEXT'],
                 font=(th['FONT'], 9)).pack(side='left', padx=(8, 0))
        self.new_ki = tk.StringVar()     # optional: ticks itself while you have this key item
        ttk.Entry(self.todo_bar, textvariable=self.new_ki, width=16).pack(side='left', padx=(6, 0))
        ttk.Button(self.todo_bar, text='Add', command=self._add).pack(side='left', padx=(6, 0))
        self.todo_msg = tk.Label(self.todo_bar, text='', bg=th['BG'], fg=th['BAD'], font=(th['FONT'], 8))
        self.week_bar = tk.Frame(self, bg=th['BG'])
        tk.Label(self.week_bar, text='Weekly reset:', bg=th['BG'], fg=th['TEXT'],
                 font=(th['FONT'], 9)).pack(side='left')
        self.weekday = tk.StringVar()
        wd = ttk.Combobox(self.week_bar, textvariable=self.weekday, values=WEEKDAYS, state='readonly', width=10)
        wd.pack(side='left', padx=(6, 0))
        wd.bind('<<ComboboxSelected>>', lambda e: self._weekday())
        self.list = rows.RowList(self, 'line', on_click=self._click, on_menu=self._menu)
        self.list.pack(fill='both', expand=True, padx=10)
        self.note = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                             justify='left', wraplength=fontsize.px(560))
        self.note.pack(fill='x', padx=10, pady=(6, 10))
        self._sig = None
        self._section_changed()

    def _key(self):
        return dict((l, k) for k, l in SECTIONS).get(self.section.get(), 'quests')

    def _status_key(self):
        back = {v: k for k, v in STATUS_WORDS[self._key()].items()}
        return back.get(self.status.get(), 'all')

    def _section_changed(self):
        key = self._key()
        self.status_box.configure(values=['All'] + list(STATUS_WORDS[key].values()))
        self.status.set('All')
        self.open.clear()
        self.shut.clear()
        if key == 'todos':
            self.todo_bar.pack(fill='x', padx=10, pady=(0, 6), before=self.list)
            self.week_bar.pack(fill='x', padx=10, pady=(0, 6), before=self.list)
            self.weekday.set(WEEKDAYS[self.checklist.settings()['weekday']])
        else:
            self.todo_bar.pack_forget()
            self.week_bar.pack_forget()
        self.note.configure(text=NOTES[key])
        self.refresh(force=True)

    def _add(self):
        every = 'weekly' if self.new_every.get() == 'Weekly' else 'daily'
        ki, why = self.checklist.find_key_item(self.new_ki.get())
        self.todo_msg.pack_forget()
        if ki is None and why:
            self.todo_msg.configure(text=why)
            self.todo_msg.pack(side='left', padx=(8, 0))
            return
        if self.checklist.add_todo(self.new_name.get(), every, ki):
            self.new_name.set('')
            self.new_ki.set('')
            self.open.add(every)
            self.refresh(force=True)

    def _weekday(self):
        if self.weekday.get() in WEEKDAYS:
            self.checklist.set_weekday(WEEKDAYS.index(self.weekday.get()))
            self.refresh(force=True)

    def _click(self, key):
        if not isinstance(key, tuple):
            return
        if key[0] == 'a':
            (self.shut if words(self.query.get()) else self.open).symmetric_difference_update({key[1]})
            self.refresh(force=True)

    def _tick(self, key):
        item = self._items.get(key)
        if item is not None and not item.get('auto'):
            self.checklist.tick(self.name_for(), item['id'], item['status'] != 'done')
            self.refresh(force=True)

    def _menu(self, key):
        if self._key() != 'todos' or not isinstance(key, tuple) or key[0] != 'i':
            return
        item = self._items.get(key)
        if item is None:
            return
        menu = tk.Menu(self, tearoff=0)
        if not item.get('auto'):
            menu.add_command(label='Untick' if item['status'] == 'done' else 'Tick', command=lambda: self._tick(key))
        menu.add_command(label='Remove from the list', command=lambda: (self.checklist.remove_todo(item['id']),
                                                                         self.refresh(force=True)))
        e = self.list.last_event
        try:
            menu.tk_popup(e.x_root, e.y_root) if e is not None else None
        finally:
            menu.grab_release()

    def refresh(self, force=False):
        name = self.name_for()
        section = self._key()
        now = time.time()
        q, status = self.query.get(), self._status_key()
        tick = int(now // 60) if section == 'todos' else 0
        if q != self._last_q:
            self._last_q = q
            self.shut.clear()
        sig = (name, section, q, status, tuple(sorted(self.open)), tuple(sorted(self.shut)), self.checklist.rev, tick)
        if sig == self._sig and not force:
            return
        self._sig = sig
        th = gamecmd.THEME
        out, self._items = [], {}
        if not name:
            self.list.set_rows([{'note': 'Waiting for the game…'}])
            self.summary.configure(text='')
            return
        areas = self.checklist.areas(name, section, now)
        everything = [i for a in areas for i in a['items']]
        c = counts(everything)
        wrds = STATUS_WORDS[section]
        if everything and c['unk'] == len(everything):
            self.summary.configure(text=self._unknown_text(section))
        else:
            parts = ['%d %s' % (c[k], w.lower()) for k, w in wrds.items() if k != 'done' and c.get(k)]
            self.summary.configure(text=' · '.join(['%d of %d %s' % (c['done'], len(everything), wrds['done'].lower())] + parts))
        searching = bool(words(q)) or status != 'all'
        for a in filtered(areas, status, q):
            total = len(a['items'])
            ac = counts(a['items'])
            # the status filter leaves each area open or closed as it was; typing a search opens the ones
            # with matches (click one to close it again)
            if section == 'todos':
                is_open = True
            elif words(q):
                is_open = a['key'] not in self.shut
            else:
                is_open = a['key'] in self.open
            if total and ac['unk'] == total and section != 'todos':
                right, stats = UNKNOWN, []
            else:
                right = '%d / %d' % (ac['done'], total)
                stats = ['%d %s' % (ac['prog'], wrds.get('prog', '').lower())] if ac.get('prog') else []
            if section == 'todos':
                stats = [a.get('resets', '')]
            if searching:
                stats = stats + ['%d shown' % len(a['shown'])]
            out.append({'key': ('a', a['key']), 'name': ('▾ ' if is_open else '▸ ') + a['name'], 'right': right,
                        'bar': (ac['done'] / total) if total else 0, 'stats': stats})
            if not is_open:
                continue
            for i in a['shown']:
                key = ('i', a['key'], i['id'])
                self._items[key] = i
                row = {'key': key, 'name': '    ' + i['name'], 'right': (UNKNOWN if i['status'] == 'unk'
                                                                        else wrds.get(i['status'], '')),
                       'right_color': th.get(STATUS_COLORS[i['status']]), 'dim': i['status'] == 'todo' and section != 'todos'}
                if i.get('detail'):
                    row['stats'] = ['    ' + i['detail']]
                if section == 'todos' and not i.get('auto'):
                    row['button'] = ('Untick' if i['status'] == 'done' else 'Tick', self._tick)
                out.append(row)
            if section == 'todos' and not a['shown']:
                out.append({'note': 'Nothing here yet: type a name above and press Add.'})
        if not out:
            out.append({'note': 'Nothing matches "%s".' % q.strip() if q.strip() else 'Nothing to show.'})
        self.list.set_rows(out)

    def _unknown_text(self, section):
        if section in ('quests', 'missions'):
            return 'Zone once with the addon loaded to read your log'
        return 'Waiting for the game…'

    def update_payload(self, payload):
        self.refresh()


NOTES = {
    'quests': 'Done and in progress come from the game\'s quest log, which it sends when you zone in. Quest names: '
              'LandSandBoat\'s public game data. Click an area to open it.',
    'missions': 'Read from the game\'s mission log when you zone in. Storylines the game keeps only as "the mission '
                'you\'re on" (Chains of Promathia, the add-ons, Adoulin, Rhapsodies, Voracious Resurgence) count '
                'every mission before it as done. Names: LandSandBoat\'s public game data.',
    'keyitems': 'The key items you have, from the game, by its own key item categories (Mounts is one). '
                'Voidwatch strata below the highest one you have count as done (the game takes them away). '
                'Each name is listed once. Names: Windower\'s res files.',
    'spells': 'Every job\'s spells, learned or not, from the game\'s spell list. Under each one: the jobs that learn '
              'it and at what level (JP: job points). Names: Windower\'s res files.',
    'trusts': 'The trusts you\'ve learned, from the game\'s spell list. Only trusts you can still get are listed: '
              'not the Unity Concord (UC) ones or the special ones given to everyone for a limited time '
              '(Cornelia, Matsui-P). Names: Windower\'s res files.',
    'todos': 'Your own list. Tick each one when it\'s done; daily ones untick at midnight Japan time, weekly ones on '
             'the day you pick. Give one a key item and it ticks itself while you have that key item. '
             'Right-click one to remove it.',
}


# ------------------------------------------------------------------ the phone

class Phone:
    """GET /api/checklist?char=&sec=   POST /api/checklist/tick {char, id, on},
    /api/checklist/todo {op: 'add'|'remove', name, every, id}, /api/checklist/weekday {day}"""

    def __init__(self, checklist, name_for):
        self.checklist, self.name_for = checklist, name_for

    def get(self, path, q):
        if path != '/api/checklist':
            return None
        name = self.name_for(q.get('char', [None])[0])
        sec = q.get('sec', ['quests'])[0]
        if sec not in dict(SECTIONS):
            sec = 'quests'
        if not name:
            return 200, {'sec': sec, 'areas': [], 'waiting': True}
        areas = self.checklist.areas(name, sec)
        return 200, {
            'sec': sec, 'rev': self.checklist.rev, 'weekday': self.checklist.settings()['weekday'],
            'words': STATUS_WORDS[sec], 'note': NOTES[sec].replace('Click an area', 'Tap an area')
                                                           .replace(' Right-click one to remove it.',
                                                                    ' Press and hold one to remove it.'),
            'areas': [{'k': a['key'], 'n': a['name'], 'r': a.get('resets', ''),
                       'i': [[i['id'], i['name'], i['status'], i.get('detail', ''), 1 if i.get('auto') else 0]
                             for i in a['items']]} for a in areas]}

    def post(self, path, body):
        if not path.startswith('/api/checklist/'):
            return None
        name = self.name_for(body.get('char') if isinstance(body.get('char'), str) else None)
        if path == '/api/checklist/tick':
            if not name or not isinstance(body.get('id'), int) or not isinstance(body.get('on'), bool):
                return 400, {'ok': False, 'error': 'bad tick'}
            self.checklist.tick(name, body['id'], body['on'])
            return 200, {'ok': True}
        if path == '/api/checklist/todo':
            if body.get('op') == 'add':
                ki, why = self.checklist.find_key_item(body.get('ki') if isinstance(body.get('ki'), str) else '')
                if ki is None and why:
                    return 400, {'ok': False, 'error': why}
                tid = self.checklist.add_todo(body.get('name') if isinstance(body.get('name'), str) else '',
                                              body.get('every'), ki)
                return (200, {'ok': True, 'id': tid}) if tid else (400, {'ok': False, 'error': 'Give it a name.'})
            if body.get('op') == 'remove' and isinstance(body.get('id'), int):
                self.checklist.remove_todo(body['id'])
                return 200, {'ok': True}
            return 400, {'ok': False, 'error': 'bad to-do'}
        if path == '/api/checklist/weekday':
            if body.get('day') not in range(7):
                return 400, {'ok': False, 'error': 'bad day'}
            self.checklist.set_weekday(body['day'])
            return 200, {'ok': True}
        return None
