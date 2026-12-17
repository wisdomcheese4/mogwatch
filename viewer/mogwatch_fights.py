"""MogWatch viewer: saved fights for the damage meter (PC and phone).

From 1.8.0 every fight is saved by mob, for each character. A fight is
keyed on the game's ID for the enemy plus the zone, never its name, so two
"Apex Bat"s fought at once are two fights. The damage meter lines carry
the enemy's ID and name (addon battle.lua); the addon's fights.lua adds
the level (when you've /checked it) and when it was defeated. A fight ends
only when the enemy is defeated, despawns (fights.lua sees it gone while
it was near you) or you leave the zone; never after a quiet spell, so a
slept enemy or one a pet is holding stays one fight. The game marks an
enemy dead a moment before the last hits reach the battle log (the killing
blow, the rest of a multi-hit, a skillchain), so hits on an enemy within
LATE_HITS seconds of its defeat go to the fight that just ended, not a new
one (1.11.1; fights saved before that are joined up when they're loaded). Helix and Kaustra
ticks the game doesn't print are estimated (mogwatch_dotest.py) and saved
with each fight, marked as estimated.

The Damage meter page gets a "Show" list:

    Current meter (since Reset)      the meter as it always was; Reset
                                     clears only this
    All saved fights
    <mob name>: all N fights         every fight against that name
      <mob name> Lv.N: N fights      the same, for one level (when known)
      <mob name> Lv.N . zone . time  one fight (same-name mobs separately)

and an Export button: a CSV file (opens in Excel or Google Sheets) of the
fights shown, one row per person per fight, with the mob, its ID, zone,
level, damage, accuracy, crits and weapon skill numbers. The PC asks where
to save it; phones and tablets download it.

Fights are saved per character in mogwatch_fights.json next to the
settings (the last KEEP of them). The idea of saving fights by mob and
exporting them comes from Flippant's parse addon and the old kparser; the
code here is MogWatch's own.

    configure(folder, book_for_meter)     once at startup
    FightBook(name)                       one per character (mogwatch_multi.Character.fights)
        .feed(lines, zone_id, zone_name, fgt, now)
        .options() -> [(key, label)]
        .meter_for(key) -> combat.DamageMeter-like (rows(), actors, started)
        .fights_for(key) -> [fight]
    csv_text(fights) -> str
    install_pc(MeterView)                 the Show list and Export on the PC page
    Phone(char_for)                       /api/fights and /api/fights/csv
"""
import csv
import io
import json
import os
import threading
import time

import mogwatch_combat as combat

LATE_HITS = 5       # hits this soon after a defeat belong to that fight (they arrive after it)
LATE_DEFEAT = 60     # a defeat this soon after a fight ended as despawned means it was defeated
REOPEN = 1800       # after a restart, a hit on an enemy whose fight never ended carries it on (within 30 minutes)
KEEP = 300          # saved fights per character
SAVE_EVERY = 30     # seconds between saves while fighting (a defeat saves at once)
FILE_NAME = 'mogwatch_fights.json'
NOW, ALL = 'now', 'all'
ENDINGS = ('defeated', 'despawned', 'left zone')

_store = {'folder': None, 'book_for_meter': None, 'data': None}
_lock = threading.Lock()

_FIELDS = [f for f in combat.ActorStats.__slots__ if f not in ('name', 'by_ws')]


def configure(folder, book_for_meter=None):
    _store['folder'] = folder
    _store['book_for_meter'] = book_for_meter
    _store['data'] = None


def _path():
    return os.path.join(_store['folder'], FILE_NAME) if _store['folder'] else None


def _all():
    """Everyone's saved fights: {character name: [fight dicts]} (read once)."""
    if _store['data'] is None:
        data = {}
        path = _path()
        if path:
            try:
                with open(path, encoding='utf-8') as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
        _store['data'] = data if isinstance(data, dict) else {}
    return _store['data']


def _write():
    path = _path()
    if not path:
        return
    try:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(_all(), f, separators=(',', ':'))
        os.replace(tmp, path)
    except OSError:
        pass


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# -- one person's numbers in a fight, saved and read back ----------------------

def stats_to_saved(a):
    d = {f: getattr(a, f) for f in _FIELDS if getattr(a, f)}
    if a.by_ws:
        d['by_ws'] = {k: list(v) for k, v in a.by_ws.items()}
    return d


def stats_from_saved(name, d):
    a = combat.ActorStats(name)
    for f in _FIELDS:
        if _num(d.get(f)):
            setattr(a, f, d[f])
    for k, v in (d.get('by_ws') or {}).items():
        if isinstance(v, list) and len(v) == 2 and _num(v[0]) and _num(v[1]):
            a.by_ws[str(k)] = [v[0], v[1]]
    return a


def merge_stats(into, a):
    for f in _FIELDS:
        if f == 'ws_best':
            into.ws_best = max(into.ws_best, a.ws_best)
        else:
            setattr(into, f, getattr(into, f) + getattr(a, f))
    for k, (n, total) in a.by_ws.items():
        rec = into.by_ws.setdefault(k, [0, 0])
        rec[0] += n
        rec[1] += total


class Fight:
    __slots__ = ('mob', 'name', 'zone', 'zone_name', 'level', 'start', 'end', 'why', 'actors', 'ended_at')

    def __init__(self, mob, name, zone, zone_name, level, start):
        self.mob, self.name, self.zone, self.zone_name = mob, name or '?', zone, zone_name or ''
        self.level, self.start, self.end, self.why = level, start, start, None
        self.actors = {}
        self.ended_at = None        # when MogWatch saw it end (not saved)

    @property
    def key(self):
        return 'f:%d:%s:%d' % (self.mob, self.zone if self.zone is not None else '', int(self.start))

    @property
    def dead(self):
        return self.why == 'defeated'

    def meter(self):
        m = combat.DamageMeter()
        m.actors = self.actors
        return m

    def to_saved(self):
        return {'id': self.mob, 'n': self.name, 'z': self.zone, 'zn': self.zone_name, 'lv': self.level,
                't0': self.start, 't1': self.end, 'dead': 1 if self.dead else 0, 'why': self.why,
                'a': {n: stats_to_saved(a) for n, a in self.actors.items()}}

    @classmethod
    def from_saved(cls, d):
        if not isinstance(d, dict) or not _num(d.get('id')) or not _num(d.get('t0')):
            return None
        f = cls(int(d['id']), str(d.get('n') or '?'), d.get('z') if _num(d.get('z')) else None,
                str(d.get('zn') or ''), int(d['lv']) if _num(d.get('lv')) else None, d['t0'])
        f.end = d['t1'] if _num(d.get('t1')) else f.start
        f.why = d.get('why') if d.get('why') in ENDINGS else ('defeated' if d.get('dead') else None)
        for n, a in (d.get('a') or {}).items():
            if isinstance(a, dict):
                f.actors[str(n)] = stats_from_saved(str(n), a)
        return f


def join_late_hits(fights):
    """Sorted by start, with each tiny fight made of a defeated enemy's last
    hits (saved before 1.11.1 as a fight of its own, starting within
    LATE_HITS seconds of the defeat) added back into the fight it ended."""
    out, last = [], {}
    for f in sorted(fights, key=lambda f: f.start):
        prev = last.get((f.mob, f.zone))
        if prev is not None and prev.why == 'defeated' and -1 <= f.start - prev.end <= LATE_HITS:
            for n, a in f.actors.items():
                st = prev.actors.get(n)
                if st is None:
                    st = prev.actors[n] = combat.ActorStats(n)
                merge_stats(st, a)
            prev.end = max(prev.end, f.end)
            continue
        out.append(f)
        last[(f.mob, f.zone)] = f
    return out


def short_id(mob):
    """The enemy's index (its ID's low 12 bits) the way target tools show it: '3A2'."""
    return '%03X' % (mob & 0xFFF)


def when(t):
    return time.strftime('%m-%d %H:%M', time.localtime(t))


def fight_label(f):
    lv = ' Lv.%d' % f.level if f.level else ''
    zone = (' · ' + f.zone_name) if f.zone_name else ''
    return '%s%s%s · %s · ID %s' % (f.name, lv, zone, when(f.start), short_id(f.mob))


class FightBook:
    def __init__(self, name='', clock=time.time):
        self.name = name or ''
        self.clock = clock
        self.fights = []            # oldest first
        self.open = {}              # (mob, zone) -> Fight still going
        self.levels = {}            # (mob, zone) -> level, from /check (until it's defeated)
        self.seen = None            # [addon session, last event number]
        self.rev = 0
        self.loaded_for = None
        self._dirty = False
        self._saved_at = 0.0
        self._cache = {}
        self._load()

    # -- saving ----------------------------------------------------------------

    def _load(self):
        if not self.name or self.loaded_for == self.name or not _store['folder']:
            return
        self.loaded_for = self.name
        with _lock:
            saved = _all().get(self.name) or {}
        fights = [Fight.from_saved(d) for d in (saved.get('fights') or [])] if isinstance(saved, dict) else []
        both = [f for f in fights if f is not None][-KEEP:] + self.fights
        self.fights = join_late_hits(both)
        if len(self.fights) < len(both):
            self._dirty = True          # saved again, joined up, at the next save
        del self.fights[:-KEEP]
        self.rev += 1
        self._cache = {}

    def set_name(self, name):
        if name and name != self.name:
            self.name = name
            self._load()

    def save(self, force=False):
        now = self.clock()
        if not self._dirty or not self.name or not _store['folder']:
            return False
        if not force and now - self._saved_at < SAVE_EVERY:
            return False
        self._dirty, self._saved_at = False, now
        with _lock:
            _all()[self.name] = {'fights': [f.to_saved() for f in self.fights]}
            _write()
        return True

    # -- reading frames --------------------------------------------------------

    def feed(self, lines, zone_id=None, zone_name='', fgt=None, now=None):
        now = self.clock() if now is None else now
        changed = defeated = False
        if zone_id is not None:                     # left the zone: its fights are over
            for k in [k for k in self.open if k[1] != zone_id]:
                self.open.pop(k).why = 'left zone'
                changed = defeated = True
        for line in lines or ():
            if not isinstance(line, dict) or not line.get('a') or not _num(line.get('ti')):
                continue
            mob = int(line['ti'])
            t = line.get('t') if _num(line.get('t')) else line.get('rt') if _num(line.get('rt')) else now
            f = self.open.get((mob, zone_id))
            if f is None:       # MogWatch restarted mid-fight: carry on its fight
                last = [x for x in reversed(self.fights[-50:]) if x.mob == mob and x.zone == zone_id][:1]
                if last and last[0].why is None and t - last[0].end <= REOPEN:
                    f = self.open[(mob, zone_id)] = last[0]
            if f is None:       # the last hits of a fight, arriving just after its defeat
                last = self._last_fight(mob, zone_id)
                if last is not None and last.why == 'defeated' and last.start <= t \
                        and t - max(last.end, last.ended_at or 0) <= LATE_HITS:
                    f = last
            if f is None:
                f = Fight(mob, line.get('tn') or '?', zone_id, zone_name, self.levels.get((mob, zone_id)), t)
                self.open[(mob, zone_id)] = f
                self.fights.append(f)
                if len(self.fights) > KEEP:
                    for old in self.fights[:-KEEP]:
                        if self.open.get((old.mob, old.zone)) is old:
                            self.open.pop((old.mob, old.zone), None)
                    del self.fights[:-KEEP]
            if line.get('tn') and f.name == '?':
                f.name = line['tn']
            f.end = max(f.end, t)
            m = f.meter()
            m.add(line)
            changed = True
        # after the hits: the killing blow often comes in the same frame as the defeat
        for e in self._new_events(fgt):
            mob = e.get('id')
            if not _num(mob):
                continue
            mob = int(mob)
            if e.get('k') == 'l' and _num(e.get('lv')):
                self.levels[(mob, zone_id)] = int(e['lv'])
                f = self.open.get((mob, zone_id))
                if f is not None and f.level != int(e['lv']):
                    f.level = int(e['lv'])
                    changed = True
            elif e.get('k') in ('d', 'x'):         # defeated, or despawned near you
                for k in [k for k in self.levels if k[0] == mob]:
                    del self.levels[k]
                ended = [self.open.pop(k) for k in [k for k in self.open if k[0] == mob]]
                if not ended and e['k'] == 'd':     # the defeat came just after it was seen gone
                    ended = [f for f in reversed(self.fights[-50:]) if f.mob == mob and f.zone == zone_id][:1]
                    ended = [f for f in ended if f.why == 'despawned' and now - f.end <= LATE_DEFEAT]
                for f in ended:
                    f.why = 'defeated' if e['k'] == 'd' else 'despawned'
                    f.ended_at = now
                    changed = defeated = True
        if changed:
            self.rev += 1
            self._cache = {}
            self._dirty = True
        self.save(force=defeated)
        return changed

    def _last_fight(self, mob, zone_id):
        for f in reversed(self.fights[-50:]):
            if f.mob == mob and f.zone == zone_id:
                return f
        return None

    def _new_events(self, fgt):
        if not isinstance(fgt, dict) or not isinstance(fgt.get('e'), list):
            return []
        session = fgt.get('s')
        last = self.seen[1] if self.seen and self.seen[0] == session else 0
        out = [e for e in fgt['e'] if isinstance(e, dict) and _num(e.get('n')) and e['n'] > last]
        if out or not self.seen or self.seen[0] != session:
            self.seen = [session, max([last] + [e['n'] for e in out])]
        return sorted(out, key=lambda e: e['n'])

    # -- what the page shows ---------------------------------------------------

    def options(self):
        """[(key, label)] for the Show list: the current meter, all, then each
        mob name (most recent first) with its levels and its fights."""
        out = [(NOW, 'Current meter (since Reset)')]
        if not self.fights:
            return out
        out.append((ALL, 'All saved fights (%d)' % len(self.fights)))
        names = {}
        for f in reversed(self.fights):
            names.setdefault(f.name, []).append(f)
        for name, fights in names.items():
            out.append(('m:' + name, '%s: all %d fight%s' % (name, len(fights), '' if len(fights) == 1 else 's')))
            levels = sorted({f.level for f in fights if f.level})
            if len(fights) > 1 and levels:
                for lv in levels:
                    n = sum(1 for f in fights if f.level == lv)
                    out.append(('l:%s\x1f%d' % (name, lv), '   %s Lv.%d: %d fight%s' % (name, lv, n, '' if n == 1 else 's')))
            for f in fights:
                out.append((f.key, '   ' + fight_label(f)))
        return out

    def fights_for(self, key):
        """The saved fights a Show choice stands for, oldest first."""
        if key == ALL:
            return list(self.fights)
        if key.startswith('m:'):
            return [f for f in self.fights if f.name == key[2:]]
        if key.startswith('l:'):
            name, _sep, lv = key[2:].rpartition('\x1f')
            return [f for f in self.fights if f.name == name and str(f.level) == lv]
        if key.startswith('f:'):
            return [f for f in self.fights if f.key == key]
        return []

    def since(self, started):
        """The saved fights since the current meter's Reset (what Export saves for "Current")."""
        return [f for f in self.fights if f.end >= started]

    def meter_for(self, key):
        """Everyone's numbers added up over the fights of a Show choice."""
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        fights = self.fights_for(key)
        m = combat.DamageMeter()
        m.started = fights[0].start if fights else self.clock()
        for f in fights:
            for name, a in f.actors.items():
                st = m.actors.get(name)
                if st is None:
                    st = m.actors[name] = combat.ActorStats(name)
                merge_stats(st, a)
        m.fights = fights
        self._cache[key] = m
        return m

    def describe(self, key):
        """The line beside the title for a Show choice."""
        fights = self.fights_for(key)
        if not fights:
            return 'no saved fights'
        if len(fights) == 1:
            f = fights[0]
            secs = int(round(f.end - f.start))
            return '%s–%s (%d:%02d)%s' % (time.strftime('%H:%M', time.localtime(f.start)),
                                          time.strftime('%H:%M', time.localtime(f.end)), secs // 60, secs % 60,
                                          ' · ' + (f.why or 'still going'))
        return '%d fights, %s to %s' % (len(fights), when(fights[0].start), when(fights[-1].start))


# -- CSV -----------------------------------------------------------------------

CSV_HEADER = ['Date', 'Start', 'End', 'Seconds', 'Mob', 'Mob ID', 'Mob ID (hex)', 'Zone', 'Level', 'Ended',
              'Person', 'Damage', 'Estimated Helix/Kaustra damage', 'Damage the game printed', 'Share of fight', 'Melee hits', 'Melee misses', 'Ranged hits', 'Ranged misses',
              'Accuracy', 'Crits', 'Crit rate', 'Weapon skills', 'WS damage', 'WS average', 'WS best', 'WS misses',
              'WS accuracy', 'Skillchain damage', 'Magic damage', 'Other damage', 'Each weapon skill']


def _date(t):
    lt = time.localtime(t)
    return '%s %d' % (('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')[lt.tm_mon - 1], lt.tm_mday)


def _pct(v):
    return '' if v is None else '%.1f%%' % (v * 100)


def csv_rows(fights):
    out = [CSV_HEADER]
    for i, f in enumerate(fights):
        if i:
            out.append([])     # a blank row between fights, so each new fight stands out
        total = sum(a.total for a in f.actors.values()) or 0
        for a in sorted(f.actors.values(), key=lambda a: (-a.total, a.name)):
            ws = '; '.join('%s x%d avg %d' % (w, n, int(t / n) if n else 0)
                           for w, (n, t) in sorted(a.by_ws.items(), key=lambda kv: -kv[1][1]))
            # A date and time together is too wide for Excel's columns (it shows ########),
            # so: the date as "Dec 11" (Excel shows 11-Dec), then the start and end times.
            out.append([_date(f.start), time.strftime('%H:%M:%S', time.localtime(f.start)),
                        time.strftime('%H:%M:%S', time.localtime(f.end)), int(round(f.end - f.start)),
                        f.name, f.mob, '%X' % f.mob, f.zone_name, f.level or '', f.why or 'still going',
                        a.name, int(a.total), int(a.est_total), int(a.total - a.est_total), _pct(a.total / total if total else 0),
                        a.melee_hits, a.melee_misses, a.ranged_hits, a.ranged_misses, _pct(a.accuracy), a.crits,
                        _pct(a.crit_rate), a.ws_count, int(a.ws_total),
                        int(a.ws_average) if a.ws_average is not None else '', int(a.ws_best), a.ws_misses,
                        _pct(a.ws_accuracy), int(a.sc_total), int(a.magic_total), int(a.other_total), ws])
    return out


def csv_text(fights):
    """The fights as CSV text (with a byte order mark so Excel reads it as UTF-8)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\r\n')
    for r in csv_rows(fights):
        w.writerow(r)
    return '﻿' + buf.getvalue()


def export_fights(book, key, meter_started):
    return book.since(meter_started) if key == NOW else book.fights_for(key)


def file_name(char_name, key, book):
    what = 'all fights'
    if key.startswith('m:'):
        what = key[2:]
    elif key.startswith('l:'):
        what = key[2:].replace('\x1f', ' Lv.')
    elif key.startswith('f:'):
        f = book.fights_for(key)
        what = f[0].name if f else 'fight'
    elif key == NOW:
        what = 'current meter'
    safe = ''.join(ch for ch in '%s %s %s' % (char_name or 'MogWatch', what, time.strftime('%Y-%m-%d %H%M'))
                   if ch.isalnum() or ch in ' -_.\'')
    return 'MogWatch fights - %s.csv' % safe.strip()


# -- the PC page ---------------------------------------------------------------

def install_pc(meter_view_class, ttk=None, filedialog=None):
    """Adds the Show list and Export to the Damage meter page."""
    if getattr(meter_view_class, '_fights_installed', False):
        return
    import tkinter as tk
    if ttk is None:
        from tkinter import ttk
    if filedialog is None:
        from tkinter import filedialog
    plain_init, plain_refresh = meter_view_class.__init__, meter_view_class.refresh

    def book_of(view):
        get = _store['book_for_meter']
        return get(view._live_meter) if get is not None else None

    def __init__(self, master, meter, on_reset, *a, **kw):
        self._live_meter, self._fight_key, self._fight_opts, self._fight_rev = meter, NOW, [], None
        self._fight_box = None
        plain_init(self, master, meter, on_reset, *a, **kw)
        top = self.since.master
        bar = ttk.Frame(top)
        bar.pack(side='right', padx=(0, 8))
        ttk.Button(bar, text='Export', command=lambda: _export(self)).pack(side='right', padx=(6, 0))
        self._fight_var = tk.StringVar(value='')
        box = ttk.Combobox(bar, textvariable=self._fight_var, state='readonly', width=44)
        box.pack(side='right')
        box.bind('<<ComboboxSelected>>', lambda e: _picked(self))
        self._fight_box = box
        tk.Label(bar, text='Show:', bg=self.since['bg'], fg=self.since['fg'],
                 font=self.since['font']).pack(side='right', padx=(0, 4))
        _fill(self)
        self.refresh(force=True)

    def _fill(view):
        book = book_of(view)
        opts = book.options() if book is not None else [(NOW, 'Current meter (since Reset)')]
        view._fight_opts = opts
        if view._fight_box is not None:
            view._fight_box.configure(values=[label for _k, label in opts])
            keys = [k for k, _l in opts]
            if view._fight_key not in keys:
                view._fight_key = NOW
            view._fight_var.set(opts[keys.index(view._fight_key)][1])
        view._fight_rev = book.rev if book is not None else None

    def _picked(view):
        label = view._fight_var.get()
        for k, l in view._fight_opts:
            if l == label:
                view._fight_key = k
                break
        view.refresh(force=True)

    def _export(view):
        book = book_of(view)
        if book is None:
            return
        fights = export_fights(book, view._fight_key, view._live_meter.started)
        from mogwatch_dialogs import show_info as _info, show_error as _error
        if not fights:
            _info(view, 'Export', 'There are no saved fights to export here yet.')
            return
        path = filedialog.asksaveasfilename(
            parent=view, title='Export fights', defaultextension='.csv',
            initialfile=file_name(book.name, view._fight_key, book),
            filetypes=[('CSV (Excel, Google Sheets)', '*.csv'), ('All files', '*.*')])
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(csv_text(fights))
        except OSError as e:
            _error(view, 'Export', 'Couldn\'t save the file:\n%s' % e)

    def refresh(self, force=False):
        if not hasattr(self, '_live_meter'):
            return plain_refresh(self, force)
        book = book_of(self)
        if book is not None and book.rev != self._fight_rev:
            _fill(self)
            force = True
        if self._fight_key == NOW or book is None:
            self.meter = self._live_meter
            return plain_refresh(self, force)
        self.meter = book.meter_for(self._fight_key)
        plain_refresh(self, force)
        self.since.config(text=book.describe(self._fight_key))

    meter_view_class.__init__ = __init__
    meter_view_class.refresh = refresh
    meter_view_class._fights_installed = True


# -- phones and tablets ----------------------------------------------------------

class Phone:
    """GET /api/fights?char=&key=   the Show list, and the meter for a choice
       GET /api/fights/csv?char=&key=   {name, csv}: the page saves it as a file"""

    def __init__(self, char_for, summary):
        self.char_for, self.summary = char_for, summary

    def extra_for(self, char):
        book = getattr(char, 'fights', None)
        return {'fightsRev': book.rev if book is not None else 0}

    def get(self, path, q):
        if path not in ('/api/fights', '/api/fights/csv'):
            return None
        char = self.char_for(q.get('char', [None])[0])
        book = getattr(char, 'fights', None)
        key = q.get('key', [NOW])[0] or NOW
        if book is None:
            return 404, {'error': 'no fights'}
        if path == '/api/fights/csv':
            fights = export_fights(book, key, char.meter.started)
            return 200, {'name': file_name(book.name, key, book), 'csv': csv_text(fights), 'n': len(fights)}
        opts = book.options()
        if key not in [k for k, _l in opts]:
            key = NOW
        out = {'opts': opts, 'key': key, 'rev': book.rev}
        if key != NOW:
            out['meter'] = dict(self.summary(book.meter_for(key)), desc=book.describe(key))
        return 200, out
