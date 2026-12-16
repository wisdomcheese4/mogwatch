"""MogWatch: Trust sets (1.11.0), on the Party tab (PC and phone).

Each character keeps named lineups of trusts (e.g. "Sortie", "Dyna"), up to
five trusts each, in the order to call them. One tap on Call sends the
lineup to the addon (modules/trustset.lua), which calls each trust once, in
order, with /ma "<trust>" <me>: the next one a second after the one before
it has been cast. Trusts already in the party, not learned or still on
recast are left out. It runs only on that tap, once; nothing repeats.

Like lockstyle Set, it goes through game commands (mogwatch_gamecmd.py):
off until turned on with a PIN.

The trusts you know come from the addon (the frame's 'tru', every few
seconds): [[spell id, name], ...].

Kept in the app's settings file: {'trustSets': {character: [
{'name': 'Sortie', 'ids': [spell id, ...], 'names': [name, ...]}, ...]}}.
"""
import tkinter as tk
from tkinter import ttk

import mogwatch_fade as fade
import mogwatch_fontsize as fontsize
import mogwatch_gamecmd as gamecmd

SETTING = 'trustSets'
MAX_TRUSTS = 5
MAX_SETS = 50
MAX_NAME = 24
NONE = '(none)'


def _check(args):
    ids = args[0].split() if args else []
    if 1 <= len(ids) <= MAX_TRUSTS and all(i.isdigit() for i in ids):
        return None
    return 'That trust set is not readable.'


gamecmd.EXTRA_CHECKS['trusts'] = _check


def clean_name(name):
    return ' '.join(gamecmd.clean(str(name or '')).split())[:MAX_NAME]


class TrustSets:
    """Each character's trust sets, and the trusts each one knows."""

    def __init__(self, load_settings, save_settings):
        self.load_settings = load_settings
        self.save_settings = save_settings
        self.known_by = {}          # character -> [(spell id, name), ...]
        self.out_by = {}            # character -> [spell id, ...] of the trusts out now

    # -- the trusts you know -------------------------------------------------

    def feed(self, char, tru):
        if not isinstance(tru, list):
            return
        out = []
        for t in tru:
            if isinstance(t, (list, tuple)) and len(t) >= 2 and isinstance(t[0], (int, float)) and t[1]:
                out.append((int(t[0]), str(t[1])))
        self.known_by[char or 'solo'] = sorted(out, key=lambda t: t[1].lower())

    def feed_out(self, char, tro):
        """The trusts out now, in party order (the addon's 'tro')."""
        ids = [int(i) for i in tro if isinstance(i, (int, float))] if isinstance(tro, list) else []
        self.out_by[char or 'solo'] = ids[:MAX_TRUSTS]

    def out(self, char):
        """[(spell id, name), ...] of the trusts you have out now."""
        names = dict(self.known(char))
        return [(i, names[i]) for i in self.out_by.get(char or 'solo', []) if i in names]

    def known(self, char):
        return list(self.known_by.get(char or 'solo') or [])

    def name_of(self, char, spell_id):
        return next((n for i, n in self.known(char) if i == spell_id), None)

    # -- saved sets ------------------------------------------------------------

    def sets(self, char):
        all_ = self.load_settings().get(SETTING)
        all_ = all_ if isinstance(all_, dict) else {}
        out = []
        for s in all_.get(char or 'solo') or []:
            if not isinstance(s, dict) or not s.get('name') or not isinstance(s.get('ids'), list):
                continue
            ids = [int(i) for i in s['ids'] if isinstance(i, (int, float)) and i > 0][:MAX_TRUSTS]
            names = [str(n) for n in (s.get('names') or [])][:len(ids)]
            names += ['#%d' % i for i in ids[len(names):]]
            if ids:
                out.append({'name': str(s['name']), 'ids': ids, 'names': names})
        return sorted(out, key=lambda s: s['name'].lower())

    def _store(self, char, sets):
        s = self.load_settings()
        all_ = dict(s.get(SETTING) if isinstance(s.get(SETTING), dict) else {})
        all_[char or 'solo'] = sets
        s[SETTING] = all_
        self.save_settings(s)

    def save(self, char, name, ids):
        """Saves trusts `ids` (in calling order) as `name`; the same name
        again replaces that set. Returns (ok, message)."""
        name = clean_name(name)
        if not name:
            return False, 'Type a name for the trust set.'
        picked = []
        for i in ids or []:
            try:
                i = int(i)
            except (TypeError, ValueError):
                continue
            if i > 0 and i not in picked:
                picked.append(i)
        if not picked:
            return False, 'Pick at least one trust.'
        if len(picked) > MAX_TRUSTS:
            return False, 'A trust set has at most %d trusts.' % MAX_TRUSTS
        names = [self.name_of(char, i) or self._old_name(char, i) or '#%d' % i for i in picked]
        sets = [s for s in self.sets(char) if s['name'].lower() != name.lower()]
        if len(sets) >= MAX_SETS:
            return False, 'Too many trust sets.'
        sets.append({'name': name, 'ids': picked, 'names': names})
        self._store(char, sets)
        return True, 'Saved %s: %s.' % (name, ', '.join(names))

    def _old_name(self, char, spell_id):
        for s in self.sets(char):
            for i, n in zip(s['ids'], s['names']):
                if i == spell_id and not n.startswith('#'):
                    return n
        return None

    def remove(self, char, name):
        sets = self.sets(char)
        keep = [s for s in sets if s['name'].lower() != str(name or '').strip().lower()]
        if len(keep) == len(sets):
            return True, ''
        self._store(char, keep)
        return True, 'Removed %s.' % name

    def find(self, char, name):
        return next((s for s in self.sets(char) if s['name'] == name), None)

    # -- calling one ---------------------------------------------------------------

    @staticmethod
    def request_for(s):
        """(action, value, what) for calling set `s`."""
        return 'trusts', ' '.join(str(i) for i in s['ids']), 'call %s (%s)' % (s['name'], ', '.join(s['names']))

    # -- phone -------------------------------------------------------------------

    def phone_action(self, char, action, args):
        """From the phone (already PIN-checked): 'tsave' [name, 'id id id'],
        'tremove' [name]. Returns (ok, message)."""
        if action == 'tsave':
            return self.save(char, args[0] if args else '', (args[1] if len(args) > 1 else '').split())
        if action == 'tremove':
            return self.remove(char, args[0] if args else '')
        return False, 'Unknown action.'

    def extra_for(self, char, cmd_on):
        return {'trustSets': {'sets': self.sets(char) if cmd_on else [],
                              'known': [[i, n] for i, n in self.known(char)] if cmd_on else [],
                              'out': [i for i, _n in self.out(char)] if cmd_on else []}}


# ---------------------------------------------------------------- PC: Party tab

class TrustBar(tk.Frame):
    """Party tab: Trusts: [set ▾] Call  Edit..."""

    def __init__(self, parent, cmds, store, current_char, open_settings, compact=False):
        super().__init__(parent, bg=gamecmd.THEME['BG'])
        th = gamecmd.THEME
        self.cmds, self.store, self.current_char = cmds, store, current_char
        self._sig = None
        self.dialog = None
        self.off = gamecmd.OffNote(self, open_settings, 'call your saved trust sets from here')
        self.on = tk.Frame(self, bg=th['BG'])
        tk.Label(self.on, text='Trusts:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.pick = ttk.Combobox(self.on, state='readonly', width=14 if compact else 22)
        self.pick.pack(side='left', padx=(6, 4))
        self.call_btn = ttk.Button(self.on, text='Call', command=self.call_picked)
        self.call_btn.pack(side='left')
        ttk.Button(self.on, text='Edit...', command=self.edit).pack(side='left', padx=(4, 0))
        self.lineup = tk.Label(self.on, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w')
        self.lineup.pack(side='left', padx=(10, 0), fill='x', expand=True)
        self.pick.bind('<<ComboboxSelected>>', lambda e: self._show_lineup())
        self._result_job = None     # the call's result shows where the lineup is, then the lineup comes back
        cmds.listen(self._settings_changed)
        self.bind('<Destroy>', lambda e: cmds.unlisten(self._settings_changed) if e.widget is self else None)
        self.refresh()
        self._tick()

    def _settings_changed(self, text, ok):
        if ok is None:
            self.refresh()

    def refresh(self):
        on = self.cmds.enabled()
        for w in (self.off, self.on):
            w.pack_forget()
        (self.on if on else self.off).pack(fill='x')

    def show_result(self, text, ok):
        """How the call went, in the lineup's place for a few seconds (one row,
        so the Party tab doesn't get taller)."""
        if text is None:
            return
        th = gamecmd.THEME
        try:
            if self._result_job is not None:
                self.after_cancel(self._result_job)
            self.lineup.config(text=text, fg=th['GOOD'] if ok else th['BAD'] if ok is False else th['MUTED'])
            self._result_job = self.after(8000 if ok is None else 6000, self._show_lineup)
        except tk.TclError:
            pass

    def _tick(self):
        """Keeps the list current (it can change from the phone too)."""
        try:
            if not self.winfo_exists():
                return
            sets = self.store.sets(self.current_char())
            sig = tuple((s['name'], tuple(s['ids'])) for s in sets)
            if sig != self._sig:
                self._sig = sig
                current = self.pick.get()
                values = [s['name'] for s in sets]
                self.pick.config(values=values, height=min(max(len(values), 1), 20))
                self.pick.set(current if current in values else (values[0] if values else ''))
                self.call_btn.state(['!disabled'] if values else ['disabled'])
                if self._result_job is None:
                    self._show_lineup()
            self.after(700, self._tick)
        except tk.TclError:
            pass

    def _show_lineup(self):
        self._result_job = None
        s = self.store.find(self.current_char(), self.pick.get())
        self.lineup.config(fg=gamecmd.THEME['MUTED'], text=' → '.join(s['names']) if s else 'Save a lineup with Edit...')

    def call_picked(self):
        s = self.store.find(self.current_char(), self.pick.get())
        if s is None:
            self.show_result('Save a trust set first: Edit...', False)
            return
        action, value, what = TrustSets.request_for(s)
        ok, message = self.cmds.request(action, value, char=self.current_char(), what=what, report=self.show_result)
        self.show_result(message, None if ok else False)

    def edit(self):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        self.dialog = TrustDialog(self.winfo_toplevel(), self.store, self.current_char, self.pick.get())
        import mogwatch_dialogs
        mogwatch_dialogs.place_over(self.dialog, self)
        self._sig = None


class TrustDialog(tk.Toplevel):
    """Make, change and delete trust sets: a name and up to five trusts."""

    def __init__(self, master, store, current_char, start_name=''):
        super().__init__(master)
        th = gamecmd.THEME
        self.store, self.current_char = store, current_char
        self.title('MogWatch - Trust sets')
        self.configure(bg=th['BG'])
        self.resizable(False, False)
        self.transient(master)
        lab = dict(bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9))
        muted = dict(bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), justify='left', wraplength=fontsize.px(420))

        tk.Label(self, text='TRUST SET', bg=th['BG'], fg=th['GOLD_LIGHT'],
                 font=(th['FONT'], 9, 'bold')).pack(anchor='w', padx=12, pady=(12, 2))
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=12)
        tk.Label(row, text='Name', **lab).pack(side='left')
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(row, textvariable=self.name_var, width=24)
        self.name_entry.pack(side='left', padx=(6, 0))
        self.slots = []
        for n in range(MAX_TRUSTS):
            r = tk.Frame(self, bg=th['BG'])
            r.pack(fill='x', padx=12, pady=(4, 0))
            tk.Label(r, text='%d.' % (n + 1), width=3, anchor='w', **lab).pack(side='left')
            box = ttk.Combobox(r, state='readonly', width=30)
            box.pack(side='left')
            self.slots.append(box)
        self.known_note = tk.Label(self, text='', anchor='w', **muted)
        self.known_note.pack(fill='x', padx=12, pady=(4, 0))
        tk.Label(self, text='Call goes down the list once, one trust a second after the one before has been cast. '
                 'Trusts already in your party, not learned or on recast are left out.',
                 anchor='w', **muted).pack(fill='x', padx=12, pady=(4, 0))
        b = tk.Frame(self, bg=th['BG'])
        b.pack(fill='x', padx=12, pady=(8, 0))
        ttk.Button(b, text='Save', command=self.save).pack(side='left')
        ttk.Button(b, text='New', command=lambda: self.load(None)).pack(side='left', padx=(4, 0))
        ttk.Button(b, text='Save trusts out now', command=self.save_out).pack(side='left', padx=(4, 0))

        tk.Label(self, text='YOUR TRUST SETS', bg=th['BG'], fg=th['GOLD_LIGHT'],
                 font=(th['FONT'], 9, 'bold')).pack(anchor='w', padx=12, pady=(12, 2))
        self.list = tk.Listbox(self, height=6, width=60, bg=th['PANEL_BG'], fg=th['TEXT'], selectbackground=th['GOLD'],
                               selectforeground=th['BG'], activestyle='none', font=(th['FONT'], 10),
                               highlightthickness=0, bd=0, exportselection=False)
        self.list.pack(fill='x', padx=12)
        self.list.bind('<<ListboxSelect>>', lambda e: self._picked())
        b = tk.Frame(self, bg=th['BG'])
        b.pack(fill='x', padx=12, pady=(8, 0))
        ttk.Button(b, text='Delete', command=self.delete).pack(side='left')
        ttk.Button(b, text='Close', command=self.destroy).pack(side='right')
        self.msg = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                            justify='left', wraplength=fontsize.px(420))
        self.msg.pack(fill='x', padx=12, pady=(4, 10))
        self._fill_choices()
        self._fill()
        self.load(store.find(current_char(), start_name))
        self.name_entry.focus_set()
        self._tick()

    def _tick(self):
        """Picks up the trusts you know once the addon sends them."""
        try:
            if not self.winfo_exists():
                return
            if len(self._choices()) != len(self.choices):
                self._fill_choices()
            self.after(2000, self._tick)
        except tk.TclError:
            pass

    def _choices(self):
        known = self.store.known(self.current_char())
        # trusts in saved sets stay pickable even before the addon has sent the list
        seen = {i for i, _n in known}
        for s in self.store.sets(self.current_char()):
            for i, n in zip(s['ids'], s['names']):
                if i not in seen:
                    known.append((i, n))
                    seen.add(i)
        return sorted(known, key=lambda t: t[1].lower())

    def _fill_choices(self):
        self.choices = self._choices()
        values = [NONE] + [n for _i, n in self.choices]
        for box in self.slots:
            box.config(values=values, height=20)
            if not box.get():
                box.set(NONE)
        have = len(self.store.known(self.current_char()))
        self.known_note.config(text=('You know %d trusts.' % have) if have else
                               'MogWatch hasn\'t seen your trusts yet (is the 1.11.0 addon running?).')

    def _fill(self):
        self.sets = self.store.sets(self.current_char())
        self.list.delete(0, 'end')
        for s in self.sets:
            self.list.insert('end', '%s  —  %s' % (s['name'], ' → '.join(s['names'])))

    def load(self, s):
        self.name_var.set(s['name'] if s else '')
        names = s['names'] if s else []
        for n, box in enumerate(self.slots):
            box.set(names[n] if n < len(names) else NONE)

    def save_out(self, ask=None):
        """Saves the trusts you have out now, in party order, as a set: asks
        for its name (the Name box's text to start), then saves it."""
        out = self.store.out(self.current_char())
        if not out:
            self._show(False, 'No trusts are out right now.')
            return
        from tkinter import simpledialog
        ask = ask or (lambda start: simpledialog.askstring(
            'Save trusts out now', 'Name for this set (%s):' % ', '.join(n for _i, n in out),
            initialvalue=start, parent=self))
        name = ask(self.name_var.get().strip())
        if not name or not name.strip():
            return
        ok, message = self.store.save(self.current_char(), name, [i for i, _n in out])
        self._show(ok, message)
        if ok:
            self.load(self.store.find(self.current_char(), clean_name(name)))
            self._fill()

    def _picked(self):
        sel = self.list.curselection()
        if sel and sel[0] < len(self.sets):
            self.load(self.sets[sel[0]])

    def _show(self, ok, message):
        fade.show(self.msg, message, gamecmd.THEME['GOOD'] if ok else gamecmd.THEME['BAD'])

    def save(self):
        by_name = {n: i for i, n in self.choices}
        ids = [by_name[b.get()] for b in self.slots if b.get() in by_name]
        ok, message = self.store.save(self.current_char(), self.name_var.get(), ids)
        self._show(ok, message)
        if ok:
            self._fill()

    def delete(self):
        sel = self.list.curselection()
        if not sel or sel[0] >= len(self.sets):
            self._show(False, 'Pick one in the list first.')
            return
        ok, message = self.store.remove(self.current_char(), self.sets[sel[0]]['name'])
        self._show(ok, message)
        self._fill()


def attach_row(row, cmds, store, current_char, open_settings):
    """Puts the Trust sets bar in the Party tab's row of page buttons, to the
    right of Party list / Healer view (so the page gets no taller)."""
    bar = TrustBar(row, cmds, store, current_char, open_settings, compact=True)
    bar.pack(side='left', fill='x', expand=True, padx=(14, 0))
    return bar


def attach(party_view, cmds, store, current_char, open_settings):
    """Puts the Trust sets bar at the top of the Party tab's party list."""
    bar = TrustBar(party_view, cmds, store, current_char, open_settings)
    bar.pack(fill='x', padx=10, pady=(6, 0), before=party_view.body)
    return bar
