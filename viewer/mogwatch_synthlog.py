"""MogWatch viewer: Synth log (Craft > Synth log) and materials lost in synths.

Each synthesis result the addon reads (modules/synthlog.lua, the frame's
'syn' part) is kept for each character: what was made (NQ or the HQ tier),
breaks and what they cost, and skill-ups. The page shows this session's
success and HQ rates; the history is saved (the last KEEP results).

Materials lost on a break are also added up for the Counter: a "Lost in
Synths" section with this session's count and the total ever counted.

    configure(load, save)       once at startup (the settings file)
    SynthBook(name)             one per character (mogwatch_multi.Character.synth)
        .feed(syn) -> [new results]
        .stats()                this session: {'n', 'ok', 'hq', 'tiers': {1:, 2:, 3:}, 'broke'}
        .lost_rows()            Counter rows
    SynthLogView(master, book_for)
    install_counter(CounterView)    adds the Lost in Synths section
"""
import threading
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_rows as rows
import mogwatch_recipeicons as recipeicons
import mogwatch_fontsize as fontsize

SETTING = 'synthLog'
KEEP = 500
RESULTS = {0: 'Success', 1: 'Break', 2: 'Interrupted', 3: 'Cancelled', 4: 'Cancelled', 5: 'Break (crystal lost)',
           6: 'Skill too low', 7: 'Cancelled (rare item)'}
BREAKS = (1, 5)

_store = {'load': None, 'save': None}
_lock = threading.Lock()


def configure(load, save):
    _store['load'], _store['save'] = load, save


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def result_text(e):
    r = e.get('r')
    if r == 0:
        q = e.get('q') or 0
        return 'HQ%d' % q if q > 0 else 'NQ'
    return RESULTS.get(r, 'Result %s' % r)


class SynthBook:
    def __init__(self, name='', clock=time.time):
        self.name = name or ''
        self.clock = clock
        self.history = []           # oldest first: {'at','r','q','n','it','name','lost','su','c','cn'}
        self.session = []           # this session's results (since MogWatch started)
        self.lost = {}              # item id -> {'name', 'n' (ever), 's' (this session)}
        self.seen = None            # [addon session, last event number]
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
        if isinstance(saved, dict):
            self.history = [e for e in saved.get('history') or [] if isinstance(e, dict)][-KEEP:]
            for k, v in (saved.get('lost') or {}).items():
                if isinstance(v, dict) and _num(v.get('n')) and str(k).isdigit():
                    self.lost[int(k)] = {'name': str(v.get('name') or ''), 'n': int(v['n']), 's': 0}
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
            all_[self.name] = {'history': self.history[-KEEP:], 'seen': self.seen,
                               'lost': {str(k): {'name': v['name'], 'n': v['n']} for k, v in self.lost.items()}}
            s[SETTING] = all_
            save(s)

    def set_name(self, name):
        if name and name != self.name:
            self.name = name
            self._load()

    def feed(self, syn):
        """The frame's 'syn' part. Returns the results not seen before."""
        if not isinstance(syn, dict) or syn.get('s') is None:
            return []
        session = syn['s']
        last = self.seen[1] if self.seen and self.seen[0] == session else 0
        new = []
        for e in syn.get('e') or []:
            if not isinstance(e, dict) or not _num(e.get('i')) or e['i'] <= last:
                continue
            last = e['i']
            entry = {'at': e['at'] if _num(e.get('at')) else self.clock(), 'r': e.get('r'), 'q': e.get('q') or 0,
                     'n': e.get('n') or 0, 'it': e.get('it'), 'name': e.get('name') or '',
                     'lost': [l for l in e.get('lost') or [] if isinstance(l, dict)],
                     'su': [s for s in e.get('su') or [] if isinstance(s, dict)],
                     'c': e.get('c'), 'cn': e.get('cn') or ''}
            new.append(entry)
            self.history.append(entry)
            self.session.append(entry)
            if entry['r'] in BREAKS:
                for l in entry['lost']:
                    if _num(l.get('id')) and l['id'] > 0:
                        row = self.lost.setdefault(int(l['id']), {'name': l.get('name') or '', 'n': 0, 's': 0})
                        row['name'] = l.get('name') or row['name']
                        row['n'] += 1
                        row['s'] += 1
        del self.history[:-KEEP]
        if new or not self.seen or self.seen[0] != session:
            self.seen = [session, last]
            self.rev += 1
            self._save()
        return new

    def stats(self):
        done = [e for e in self.session if e['r'] == 0 or e['r'] in BREAKS]
        ok = [e for e in done if e['r'] == 0]
        tiers = {1: 0, 2: 0, 3: 0}
        for e in ok:
            if e['q'] in tiers:
                tiers[e['q']] += 1
        return {'n': len(done), 'ok': len(ok), 'hq': sum(tiers.values()), 'tiers': tiers,
                'broke': len(done) - len(ok)}

    def lost_rows(self):
        rows = []
        for iid, v in sorted(self.lost.items(), key=lambda kv: kv[1]['name']):
            rows.append({'name': v['name'] or 'Item #%d' % iid, 'id': iid, 'count': v['n'], 'sessionCount': v['s']})
        return rows

    def clear_lost(self):
        self.lost = {}
        self.rev += 1
        self._save()


def pct(a, b):
    return '%d%%' % round(100.0 * a / b) if b else '—'


def summary_text(st):
    if not st['n']:
        return 'No synths yet this session.'
    t = st['tiers']
    return ('This session: %d synths  ·  success %s  ·  HQ %s (HQ1 %d, HQ2 %d, HQ3 %d)  ·  breaks %d'
            % (st['n'], pct(st['ok'], st['n']), pct(st['hq'], st['ok']), t[1], t[2], t[3], st['broke']))


def lost_text(e):
    names = {}
    for l in e.get('lost') or []:
        names[l.get('name') or '?'] = names.get(l.get('name') or '?', 0) + 1
    return ', '.join('%s x%d' % (n, c) if c > 1 else n for n, c in names.items())


CRAFTS = {48: 'Fishing', 49: 'Woodworking', 50: 'Smithing', 51: 'Goldsmithing', 52: 'Clothcraft',
          53: 'Leathercraft', 54: 'Bonecraft', 55: 'Alchemy', 56: 'Cooking', 57: 'Synergy'}


def skillup_text(e):
    return ', '.join('%s +%.1f' % (CRAFTS.get(s.get('s'), '?'), (s.get('v') or 0) / 10.0) for s in e.get('su') or []
                     if s.get('v'))


class SynthLogView(tk.Frame):
    def __init__(self, master, book_for, icons=None):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.book_for = book_for
        self.icons = icons          # item pictures (mogwatch_icons.TkIcons), or None
        tk.Label(self, text='SYNTH LOG', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold'),
                 anchor='w').pack(fill='x', padx=10, pady=(10, 2))
        self.summary = tk.Label(self, text='', bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 9),
                                anchor='w', justify='left', wraplength=fontsize.px(600))
        self.summary.pack(fill='x', padx=10, pady=(0, 6))
        self.list = rows.RowList(self, 'box')      # boxed in, like the phone (mogwatch_rows.py)
        self.list.pack(fill='both', expand=True, padx=10)
        tk.Label(self, text='Read from the game\'s synthesis results. Rates count this session\'s finished synths; '
                            'the history is kept for each character. Lost materials also show in the Counter.',
                 bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w', justify='left',
                 wraplength=fontsize.px(600)).pack(fill='x', padx=10, pady=(6, 10))
        self._sig = None
        self.refresh()

    def refresh(self, force=False):
        book = self.book_for()
        rev = (id(book), book.rev if book is not None else None)
        if rev == self._sig and not force:
            return
        self._sig = rev
        self.summary.configure(text=summary_text(book.stats()) if book is not None else '')
        out = []
        th = gamecmd.THEME
        for i, e in enumerate(reversed((book.history if book is not None else [])[-200:])):
            ok = e.get('r') == 0
            made = '%s%s' % (e.get('name') or '', ' x%d' % e['n'] if ok and (e.get('n') or 0) > 1 else '')
            lost = lost_text(e)
            out.append({'key': i, 'icon': recipeicons.row_icon(self.icons, e.get('it')), 'name': made or result_text(e), 'right': result_text(e),
                        'right_color': None if ok else th.get('BAD'),
                        'stats': [rows.when_text(e.get('at')), ('Lost: ' + lost) if lost else '', skillup_text(e)]})
        if book is None:
            out.append({'note': 'Waiting for the game...'})
        elif not book.history:
            out.append({'note': 'No synths yet.'})
        self.list.set_rows(out)

    def update_payload(self, payload):
        # every frame (it redraws only when the book changed): the addon sends 'syn' only after a synth
        # since it loaded, so waiting for it left the saved history off the page
        self.refresh()


def install_counter(counter_class, render_section_args=None):
    """Adds a "Lost in Synths" section to the Counter. The page needs
    view.synth_book_for (set where it's built) to show it."""
    if getattr(counter_class, '_synth_lost_installed', False):
        return
    counter_class._synth_lost_installed = True
    plain_init, plain_update, plain_render = (counter_class.__init__, counter_class.update_payload,
                                              counter_class._render_all_sections)

    def __init__(self, *a, **kw):
        plain_init(self, *a, **kw)
        header = self.section_headers['keyItems']
        self.section_headers['synthLost'] = tk.Label(self.body, text='LOST IN SYNTHS', bg=header.cget('bg'),
                                                     fg=header.cget('fg'), font=header.cget('font'))
        self.section_frames['synthLost'] = tk.Frame(self.body, bg=self.section_frames['keyItems'].cget('bg'))
        self._synth_lost_sig = None

    def _rows(self):
        book_for = getattr(self, 'synth_book_for', None)
        book = book_for() if book_for else None
        return book.lost_rows() if book is not None else []

    def update_payload(self, counter_data):
        plain_update(self, counter_data)
        rows = _rows(self)
        sig = tuple((r['id'], r['count'], r['sessionCount']) for r in rows)
        if sig != self._synth_lost_sig and getattr(self, '_last_payload', None) is not None:
            self._render_all_sections()

    def _render_all_sections(self):
        plain_render(self)
        rows = _rows(self)
        self._synth_lost_sig = tuple((r['id'], r['count'], r['sessionCount']) for r in rows)
        self.section_headers['synthLost'].pack_forget()
        self.section_frames['synthLost'].pack_forget()
        self._render_section('synthLost', rows, show_count=True)

    counter_class.__init__ = __init__
    counter_class.update_payload = update_payload
    counter_class._render_all_sections = _render_all_sections
