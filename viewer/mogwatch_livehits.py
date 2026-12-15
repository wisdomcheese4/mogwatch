"""Live hits (1.10.0): Menu > Live hits..., and the Damage meter tab on phones.

Your own hits, one bar each, as they happen: melee and ranged swings, weapon
skills, spells, abilities, enspells and skillchains (your pet's too), on the
enemy you're fighting, with the biggest hit and your hit rate on it. The
addon sends them with the status frame (its 'lh' field, addon:
modules/livehits.lua).

When one of your actions HEALS the enemy (the game says it "recovers" HP:
it absorbs that element or kind of damage, like Cloud of Darkness in
The Orb's Radiance), the bar is drawn
red below the line and a red alert says what healed it and by how much:

    Cloud of Darkness healed 812 HP from your Fire IV!

On the PC the window opens by itself for that alert (unless you turn it
off); on a phone the alert shows over any tab until you tap it.

The idea of a live chart of your swings with heals in their own color
comes from the AAEV addon ("Auto Attacks Easily Visualized", by
darkwaffle); asked for by macy85 on FFXIAH. The code is MogWatch's own.

    hits = LiveHits()
    hits.feed(char_name, payload.get('lh'))     # from apply_payload
    hits.view(char_name) -> dict                # what the window and phone show
    install_menu(app, menu, hits, current_name, load_settings, save_settings)
"""
import collections
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_dialogs as dialogs
import mogwatch_fontsize as fontsize
import mogwatch_gamecmd as gamecmd

KEEP = 300          # events kept per character (this session only; nothing is saved)
BARS = 30           # bars in the chart
ALERT_SECS = 15     # how long a heal alert stays up
LABEL = 'Live hits...'
SETTINGS_KEY = 'liveHits'

KIND_NAMES = {'m': 'melee', 'r': 'ranged', 'w': 'weapon skill', 's': 'spell', 'a': 'ability',
              'e': 'additional effect', 'c': 'skillchain'}
COLORS = {'m': '#6ea8fe', 'r': '#5fd3c6', 'w': '#f0d27a', 's': '#b48cff', 'a': '#7bd88f',
          'e': '#9fd8ff', 'c': '#ff9f43', 'crit': '#c9a227', 'pet': '#9aa7c7', 'heal': '#ff4d4d',
          'miss': '#5b6584'}
LEGEND = [('melee', 'm'), ('crit', 'crit'), ('ranged', 'r'), ('weapon skill', 'w'), ('spell', 's'),
          ('ability', 'a'), ('enspell', 'e'), ('skillchain', 'c'), ('pet', 'pet'), ('HEALED enemy', 'heal')]


def color_of(e):
    if e.get('h'):
        return COLORS['heal']
    if e.get('x'):
        return COLORS['miss']
    if e.get('p'):
        return COLORS['pet']
    if e.get('cr'):
        return COLORS['crit']
    return COLORS.get(e.get('k'), COLORS['m'])


def what_of(e):
    """'Fire IV', 'Savage Blade', 'melee hit', 'Light skillchain', ..."""
    k = e.get('k')
    if k == 'c':
        return '%s skillchain' % e['w'] if e.get('w') else 'skillchain'
    if e.get('w'):
        return e['w'] + (' (enspell)' if k == 'e' else '')
    return {'m': 'melee hit', 'r': 'ranged attack', 'e': 'enspell'}.get(k, KIND_NAMES.get(k, 'attack'))


def alert_text(e, who=None):
    """'Cloud of Darkness healed 812 HP from your Fire IV!' (from Ifrit's ... for a pet)."""
    yours = ('your pet\'s ' if e.get('p') else 'your ') if not who else \
        ('%s\'s pet\'s ' % who if e.get('p') else '%s\'s ' % who)
    return '%s healed %s HP from %s%s!' % (e.get('tn') or 'The enemy', '{:,}'.format(int(e.get('v') or 0)),
                                           yours, what_of(e))


class LiveHits:
    """Every character's events, newest last, and who to tell when some come in."""

    def __init__(self):
        self.chars = {}             # name -> {'s': session, 'n': last number, 'ev': deque}
        self.listeners = []         # fn(): new events
        self.heal_listeners = []    # fn(char_name, event): your action healed an enemy

    def feed(self, char_name, lh, now=None):
        if not isinstance(lh, dict) or not isinstance(lh.get('e'), list):
            return 0
        name = char_name or ''
        c = self.chars.setdefault(name, {'s': None, 'n': 0, 'ev': collections.deque(maxlen=KEEP)})
        if lh.get('s') != c['s']:           # the addon was reloaded: its numbers start again
            c['s'], c['n'] = lh.get('s'), 0
        now = time.time() if now is None else now
        added, heals = 0, []
        for e in lh['e']:
            if not isinstance(e, dict) or not isinstance(e.get('n'), int) or e['n'] <= c['n']:
                continue
            c['n'] = e['n']
            e = dict(e, at=now)
            c['ev'].append(e)
            added += 1
            if e.get('h'):
                heals.append(e)
        if added:
            for fn in list(self.listeners):
                fn()
            for e in heals:
                for fn in list(self.heal_listeners):
                    fn(name, e)
        return added

    def clear(self, char_name=None):
        for name, c in self.chars.items():
            if char_name is None or name == char_name:
                c['ev'].clear()
        for fn in list(self.listeners):
            fn()

    def view(self, char_name, now=None):
        """What to show for one character: the enemy, its bars (oldest first),
        a stats line and the heal alert (or None)."""
        now = time.time() if now is None else now
        c = self.chars.get(char_name or '')
        ev = list(c['ev']) if c else []
        out = {'tn': None, 'bars': [], 'stats': '', 'alert': None}
        if not ev:
            return out
        ti = ev[-1].get('ti')
        mine = [e for e in ev if e.get('ti') == ti]
        out['tn'] = ev[-1].get('tn')
        out['bars'] = [{k: e[k] for k in ('k', 'v', 'h', 'x', 'cr', 'p', 'w') if k in e} for e in mine[-BARS:]]
        swings = [e for e in mine if e.get('k') in ('m', 'r') and not e.get('p') and not e.get('h')]
        hits = [e for e in swings if not e.get('x')]
        parts = []
        if hits:
            parts.append('Biggest hit %s' % '{:,}'.format(max(e.get('v') or 0 for e in hits)))
            parts.append('average %s' % '{:,}'.format(round(sum(e.get('v') or 0 for e in hits) / len(hits))))
        if swings:
            parts.append('hit rate %d%% (%d/%d)' % (round(100 * len(hits) / len(swings)), len(hits), len(swings)))
        ws = [e for e in mine if e.get('k') == 'w' and not e.get('h') and not e.get('p')]
        if ws:
            parts.append('best WS %s' % '{:,}'.format(max(e.get('v') or 0 for e in ws)))
        healed = [e for e in mine if e.get('h')]
        if healed:
            parts.append('HEALED it %s (%s HP)' % ('once' if len(healed) == 1 else '%d times' % len(healed),
                                                  '{:,}'.format(sum(e.get('v') or 0 for e in healed))))
        out['stats'] = ', '.join(parts)
        last_heal = next((e for e in reversed(ev) if e.get('h')), None)
        if last_heal is not None and now - last_heal['at'] <= ALERT_SECS:
            out['alert'] = {'text': alert_text(last_heal), 'id': '%s:%s' % (c['s'], last_heal['n'])}
        return out


class LiveHitsWindow(tk.Toplevel):
    def __init__(self, master, hits, current_name, settings):
        super().__init__(master)
        th = gamecmd.THEME
        self.th, self.hits, self.current_name, self.settings = th, hits, current_name, settings
        self.title('Live hits')
        self.configure(bg=th['BG'])
        self.geometry(fontsize.geometry(self, 600, 340))
        self.minsize(*fontsize.size(self, 380, 220))
        if dialogs.theme_window:
            try:
                dialogs.theme_window(self)
            except tk.TclError:
                pass
        self.alert = tk.Label(self, text='', bg='#c62828', fg='#ffffff', font=(th['FONT'], 11, 'bold'),
                              anchor='w', justify='left', padx=10, pady=6)
        self.alert.bind('<Button-1>', lambda _e: self._hide_alert())
        self.head = tk.Label(self, text='', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 10, 'bold'), anchor='w')
        self.head.pack(fill='x', padx=12, pady=(10, 0))
        self.stats = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), anchor='w',
                              justify='left')
        self.stats.pack(fill='x', padx=12)
        foot = tk.Frame(self, bg=th['BG'])
        foot.pack(side='bottom', fill='x', padx=12, pady=(4, 10))     # first, so the chart can't push it off
        self.on_top = tk.BooleanVar(value=bool(settings.get('onTop')))
        self.open_on_heal = tk.BooleanVar(value=settings.get('openOnHeal', True) is not False)
        ttk.Checkbutton(foot, text='Keep on top', variable=self.on_top, command=self._save).pack(side='left')
        ttk.Checkbutton(foot, text='Open when my attack heals an enemy', variable=self.open_on_heal,
                        command=self._save).pack(side='left', padx=(10, 0))
        ttk.Button(foot, text='Close', command=self.destroy).pack(side='right')
        ttk.Button(foot, text='Clear', command=lambda: hits.clear(self.current_name())).pack(side='right', padx=6)
        rows = [tk.Frame(self, bg=th['BG']) for _ in range(2)]
        for row in reversed(rows):
            row.pack(side='bottom', fill='x', padx=12)
        for i, (text, key) in enumerate(LEGEND):
            row = rows[0 if i < 5 else 1]
            tk.Label(row, text='■', bg=th['BG'], fg=COLORS[key], font=(th['FONT'], 9)).pack(side='left')
            tk.Label(row, text=text + '  ', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8)).pack(side='left')
        self.canvas = tk.Canvas(self, bg=th['PANEL_BG'], highlightthickness=0, height=fontsize.px(150))
        self.canvas.pack(fill='both', expand=True, padx=12, pady=6)
        self.canvas.bind('<Configure>', lambda _e: self.fill())
        self.attributes('-topmost', self.on_top.get())
        self._alert_id = None
        self._dismissed = None
        self._listener = lambda: self.after_idle(self.fill)
        hits.listeners.append(self._listener)
        self.bind('<Destroy>', self._gone, add='+')
        self._tick()

    def _save(self):
        self.settings['onTop'] = bool(self.on_top.get())
        self.settings['openOnHeal'] = bool(self.open_on_heal.get())
        self.attributes('-topmost', self.settings['onTop'])
        if self.settings.get('_save'):
            self.settings['_save']()

    def _gone(self, event):
        if event.widget is self and self._listener in self.hits.listeners:
            self.hits.listeners.remove(self._listener)

    def _tick(self):
        """Redraws once a second, so the alert goes away on time."""
        if not self.winfo_exists():
            return
        self.fill()
        self.after(1000, self._tick)

    def _hide_alert(self):
        self._dismissed = self._alert_id
        self.alert.pack_forget()

    def fill(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        th = self.th
        v = self.hits.view(self.current_name())
        self.head.configure(text=('On %s' % v['tn']) if v['tn'] else 'No hits yet. Attack something and they show here.')
        self.stats.configure(text=v['stats'])
        a = v['alert']
        if a and a['id'] != self._dismissed:
            self._alert_id = a['id']
            self.alert.configure(text='⚠  ' + a['text'] + '   (click to hide)')
            if not self.alert.winfo_ismapped():
                self.alert.pack(fill='x', before=self.head)
        elif self.alert.winfo_ismapped():
            self.alert.pack_forget()
        c = self.canvas
        c.delete('all')
        w, h = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        bars = v['bars']
        if not bars:
            return
        top_pad, label_h = fontsize.px(16), fontsize.px(14)
        heals = any(b.get('h') for b in bars)
        base = (h - label_h) * (0.62 if heals else 1.0)       # room below the line for heals
        biggest = max([b.get('v') or 0 for b in bars if not b.get('h')] + [1])
        biggest_heal = max([b.get('v') or 0 for b in bars if b.get('h')] + [1])
        slot = w / BARS
        bw = max(3, slot * 0.7)
        small = (th['FONT'], max(7, fontsize.px(7)))
        for i, b in enumerate(bars):
            x0 = i * slot + (slot - bw) / 2
            col = color_of(b)
            val = b.get('v') or 0
            if b.get('x'):
                c.create_rectangle(x0, base - 3, x0 + bw, base, fill=col, outline='')
                c.create_text(x0 + bw / 2, base - 6, text='miss', fill=th['MUTED'], font=small, anchor='s')
                continue
            if b.get('h'):
                size = max(2, (h - label_h - base - label_h) * val / biggest_heal)
                c.create_rectangle(x0, base, x0 + bw, base + size, fill=col, outline='')
                c.create_text(x0 + bw / 2, base + size + 1, text='+' + str(val), fill=col,
                              font=small, anchor='n')
            else:
                size = max(2, (base - top_pad) * val / biggest)
                c.create_rectangle(x0, base - size, x0 + bw, base, fill=col, outline='')
                if slot >= fontsize.px(14) or b.get('k') in ('w', 's', 'c') or val == biggest:
                    c.create_text(x0 + bw / 2, base - size - 1, text=str(val), fill=th['TEXT'], font=small,
                                  anchor='s')
        c.create_line(0, base, w, base, fill=th['MUTED'])

    def text(self):
        """What the window shows, for tests."""
        return {'head': self.head.cget('text'), 'stats': self.stats.cget('text'),
                'alert': self.alert.cget('text') if self.alert.winfo_ismapped() else '',
                'bars': len([i for i in self.canvas.find_all() if self.canvas.type(i) == 'rectangle'])}


def install_menu(app, menu, hits, current_name, load_settings=None, save_settings=None):
    """Menu > Live hits..., and the window opening by itself (when the box is
    ticked) for a heal alert on the character shown."""
    state = {'win': None}

    def settings():
        all_ = load_settings() if load_settings else {}
        mine = dict(all_.get(SETTINGS_KEY) or {}) if isinstance(all_, dict) else {}

        def save():
            if not (load_settings and save_settings):
                return
            fresh = load_settings()
            if isinstance(fresh, dict):
                fresh[SETTINGS_KEY] = {k: v for k, v in mine.items() if not k.startswith('_')}
                save_settings(fresh)
        mine['_save'] = save
        return mine

    def show():
        w = state['win']
        if w is not None and w.winfo_exists():
            w.deiconify()
            w.lift()
            return w
        w = state['win'] = LiveHitsWindow(app.root, hits, current_name, settings())
        dialogs.place_over(w, app.root, keep_on_top=False)
        return w

    def on_heal(char_name, _event):
        if char_name != current_name():
            return
        w = state['win']
        if w is not None and w.winfo_exists():
            app.root.after_idle(w.lift)
            return
        if settings().get('openOnHeal', True) is not False:
            app.root.after_idle(show)

    menu.add_command(label=LABEL, command=show)
    hits.heal_listeners.append(on_heal)
    app.show_live_hits = show
    return show


class Phone:
    """The phone's Damage meter tab gets {'liveHits': view} with each update."""

    def __init__(self, hits, name_for):
        self.hits, self.name_for = hits, name_for

    def extra_for(self, key):
        v = self.hits.view(self.name_for(key))
        return {'liveHits': v if v['bars'] else None}
