"""MogWatch viewer: Craft skills (Craft > Craft skills).

Each craft's level and rank come from the addon (modules/craftskills.lua,
the frame's 'csk' part, read from the game's skill list). Skill-ups come
from the synthesis results (mogwatch_synthlog.py): the game gives them in
tenths, so progress to the next level is the skill-ups MogWatch has seen
since that craft last went up a level (it starts at 0.0 the first time).
Levels and progress are saved for each character.

    configure(load, save)
    CraftBook(name)             one per character (mogwatch_multi.Character.crafts)
        .feed(csk)              the frame's 'csk' part
        .add_results(results)   new synth results from SynthBook.feed
        .rows()                 [(skill id, name, level, rank name, capped, progress tenths, session tenths)]
    CraftSkillsView(master, book_for)
"""
import threading
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_rows as rows
import mogwatch_fontsize as fontsize

SETTING = 'craftSkills'
CRAFTS = ((49, 'Woodworking'), (50, 'Smithing'), (51, 'Goldsmithing'), (52, 'Clothcraft'), (53, 'Leathercraft'),
          (54, 'Bonecraft'), (55, 'Alchemy'), (56, 'Cooking'), (48, 'Fishing'), (57, 'Synergy'))
NAMES = dict(CRAFTS)
RANKS = ('Amateur', 'Recruit', 'Initiate', 'Novice', 'Apprentice', 'Journeyman', 'Craftsman', 'Artisan', 'Adept',
         'Veteran', 'Expert', 'Authority')

_store = {'load': None, 'save': None}
_lock = threading.Lock()


def configure(load, save):
    _store['load'], _store['save'] = load, save


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class CraftBook:
    def __init__(self, name=''):
        self.name = name or ''
        self.levels = {}            # skill id -> {'lv', 'rk', 'cap'}
        self.progress = {}          # skill id -> tenths since the level last went up
        self.session = {}           # skill id -> tenths this session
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
        for k, v in (saved.get('levels') or {}).items():
            if str(k).isdigit() and int(k) in NAMES and isinstance(v, dict) and _num(v.get('lv')):
                self.levels[int(k)] = {'lv': int(v['lv']), 'rk': int(v.get('rk') or 0), 'cap': bool(v.get('cap'))}
        for k, v in (saved.get('progress') or {}).items():
            if str(k).isdigit() and _num(v):
                self.progress[int(k)] = int(v)
        self.rev += 1

    def _save(self):
        load, save = _store['load'], _store['save']
        if load is None or save is None or not self.name:
            return
        with _lock:
            s = load()
            all_ = s.get(SETTING) if isinstance(s.get(SETTING), dict) else {}
            all_[self.name] = {'levels': {str(k): v for k, v in self.levels.items()},
                               'progress': {str(k): v for k, v in self.progress.items()}}
            s[SETTING] = all_
            save(s)

    def set_name(self, name):
        if name and name != self.name:
            self.name = name
            self._load()

    def feed(self, csk):
        if not isinstance(csk, dict) or not isinstance(csk.get('k'), list):
            return False
        changed = False
        for k in csk['k']:
            if not isinstance(k, dict) or k.get('id') not in NAMES or not _num(k.get('lv')):
                continue
            sid = k['id']
            new = {'lv': int(k['lv']), 'rk': int(k.get('rk') or 0), 'cap': bool(k.get('cap'))}
            old = self.levels.get(sid)
            if old != new:
                if old is not None and new['lv'] > old['lv']:
                    self.progress[sid] = 0          # went up a level: count again from .0
                self.levels[sid] = new
                changed = True
        if changed:
            self.rev += 1
            self._save()
        return changed

    def add_results(self, results):
        changed = False
        for e in results or []:
            for s in e.get('su') or []:
                sid, v = s.get('s'), s.get('v')
                if sid in NAMES and _num(v) and v > 0:
                    self.session[sid] = self.session.get(sid, 0) + int(v)
                    self.progress[sid] = self.progress.get(sid, 0) + int(v)
                    if self.progress[sid] >= 10:
                        # a whole level: the game's list will say so too; until then show it here
                        lv = self.levels.get(sid)
                        if lv is not None:
                            lv['lv'] += self.progress[sid] // 10
                        self.progress[sid] %= 10
                    changed = True
        if changed:
            self.rev += 1
            self._save()
        return changed

    def rows(self):
        out = []
        for sid, name in CRAFTS:
            lv = self.levels.get(sid)
            out.append((sid, name, lv['lv'] if lv else None, RANKS[lv['rk']] if lv and lv['rk'] < len(RANKS) else '',
                        bool(lv and lv['cap']), self.progress.get(sid, 0), self.session.get(sid, 0)))
        return out


class CraftSkillsView(tk.Frame):
    def __init__(self, master, book_for):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.book_for = book_for
        tk.Label(self, text='CRAFT SKILLS', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold'),
                 anchor='w').pack(fill='x', padx=10, pady=(10, 6))
        self.list = rows.RowList(self, 'box')      # boxed in, like the phone (mogwatch_rows.py)
        self.list.pack(fill='both', expand=True, padx=10)
        tk.Label(self, text='Levels from the game\'s skill list. Progress counts the skill-ups MogWatch has seen '
                            'since that craft last went up a level (the game gives them in tenths); it starts at '
                            '0.0 the first time. Fishing skill-ups aren\'t counted yet.',
                 bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w', justify='left',
                 wraplength=fontsize.px(500)).pack(fill='x', padx=10, pady=(6, 10))
        self._sig = None
        self.refresh()

    def refresh(self, force=False):
        book = self.book_for()
        sig = (id(book), book.rev if book is not None else None)
        if sig == self._sig and not force:
            return
        self._sig = sig
        out = []
        for sid, name, lv, rank, cap, prog, sess in (book.rows() if book is not None else []):
            row = {'key': sid, 'name': name, 'right': '—' if lv is None else (str(lv) if cap else '%d.%d' % (lv, prog)),
                   'stats': [rank, 'capped (rank)' if cap else '', ('This session +%.1f' % (sess / 10.0)) if sess else '']}
            if lv is not None and not cap:
                row['bar'] = prog / 10.0
            out.append(row)
        if book is None:
            out.append({'note': 'Waiting for the game...'})
        self.list.set_rows(out)

    def update_payload(self, payload):
        if payload.get('csk') is not None or payload.get('syn') is not None:
            self.refresh()
