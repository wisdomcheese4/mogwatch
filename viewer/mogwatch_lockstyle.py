"""
MogWatch: named lockstyles. Each character keeps its own list, by name.
A name is one of two things:

  * a saved look: the head, body, hands, legs and feet you were wearing
    when you saved it. Set puts each piece on (/equip) and then locks the
    look (/lockstyle on) -- one tap from you, the addon types those
    commands once. If a piece is missing or your job can't wear it,
    nothing is sent (modules/lookset.lua checks).
  * a game equip set (Main menu > Equipment > Equip Set, 1 to 200): Set is
    /lockstyleset <number>.

Setting one goes through game commands (mogwatch_gamecmd.py): off until
turned on with a PIN. "Lock current look" is /lockstyle on: it locks the
look of whatever you have on right now.

Kept in the app's settings file: {'lockstyleSets': {character: [
{'name': 'Dynamis', 'n': 12} or {'name': 'Scholar', 'look': [[slot, id, item name], ...]}, ...]}}.
"""

import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_fade as fade
import mogwatch_fontsize as fontsize

MAX_NAME = 30
MAX_SETS = 200
LOOK_SLOTS = ('head', 'body', 'hands', 'legs', 'feet')
SLOT_LABELS = {'head': 'Head', 'body': 'Body', 'hands': 'Hands', 'legs': 'Legs', 'feet': 'Feet'}


def clean_look(look):
    """A look from the addon ([[slot, id, name], ...]) as five [slot, id, name]
    in slot order, or None if it isn't one."""
    if not isinstance(look, (list, tuple)):
        return None
    by_slot = {}
    for part in look:
        if isinstance(part, (list, tuple)) and len(part) >= 2 and part[0] in LOOK_SLOTS:
            try:
                item_id = int(part[1])
            except (TypeError, ValueError):
                continue
            name = str(part[2]) if len(part) > 2 and part[2] else ''
            by_slot[part[0]] = [part[0], max(item_id, 0), name if item_id > 0 else '']
    if len(by_slot) != len(LOOK_SLOTS):
        return None
    return [by_slot[s] for s in LOOK_SLOTS]


def look_ids(look):
    """The item numbers for head, body, hands, legs, feet ('0' for empty)."""
    return ' '.join(str(part[1]) for part in look)


def look_text(look):
    worn = ['%s: %s' % (SLOT_LABELS[p[0]], p[2] or '#%d' % p[1]) for p in look if p[1]]
    return ', '.join(worn) if worn else 'nothing in those slots'


class LockstyleNames:
    """Each character's named lockstyles, sorted by name.

    get_look(char) gives what that character is wearing now (the addon's
    'look' in its status frame), for "Save what I'm wearing"."""

    def __init__(self, load_settings, save_settings, get_look=None):
        self.load_settings = load_settings
        self.save_settings = save_settings
        self.get_look = get_look or (lambda char: None)
        self.rev = 0

    def sets(self, char):
        lists = self.load_settings().get('lockstyleSets') or {}
        out = []
        for it in lists.get(char or 'solo') or []:
            if not isinstance(it, dict) or not it.get('name'):
                continue
            look = clean_look(it.get('look'))
            if look is not None:
                out.append({'name': str(it['name']), 'look': look})
            elif isinstance(it.get('n'), int) and 1 <= it['n'] <= 200:
                out.append({'name': str(it['name']), 'n': it['n']})
        return sorted(out, key=lambda s: (s['name'].lower(), s.get('n', 0)))

    def _store(self, char, sets):
        s = self.load_settings()
        lists = dict(s.get('lockstyleSets') or {})
        lists[char or 'solo'] = sets
        s['lockstyleSets'] = lists
        self.save_settings(s)
        self.rev += 1

    def _name(self, name):
        return gamecmd.clean(name)[:MAX_NAME].strip()

    def save_look(self, char, name, look=None):
        """Saves what `char` is wearing (or `look`) under `name`; saving
        again under the same name replaces that look. Returns (ok, message)."""
        name = self._name(name)
        if not name:
            return False, 'Type a name for the look.'
        look = clean_look(look if look is not None else self.get_look(char))
        if look is None:
            return False, 'MogWatch can\'t see your gear yet (is the 1.4.0 addon running?).'
        if not any(p[1] for p in look):
            return False, 'You have nothing on your head, body, hands, legs or feet.'
        sets = self.sets(char)
        if any(s['name'].lower() == name.lower() and 'n' in s for s in sets):
            return False, 'A game equip set is already called %s.' % name
        sets = [s for s in sets if s['name'].lower() != name.lower()]
        if len(sets) >= MAX_SETS:
            return False, 'Too many saved lockstyles.'
        sets.append({'name': name, 'look': look})
        self._store(char, sets)
        return True, 'Saved %s: %s.' % (name, look_text(look))

    def save(self, char, number, name):
        """Names game equip set `number` (a new name replaces the old one)."""
        bad = 'Type the number of the equip set in game (1 to 200).'
        try:
            number = int(str(number).strip())
        except ValueError:
            return False, bad
        if not 1 <= number <= 200:
            return False, bad
        name = self._name(name)
        if not name:
            return False, 'Type a name for the set.'
        sets = [s for s in self.sets(char) if s.get('n') != number]
        if any(s['name'].lower() == name.lower() for s in sets):
            return False, 'Another lockstyle is already called %s.' % name
        if len(sets) >= MAX_SETS:
            return False, 'Too many saved lockstyles.'
        sets.append({'name': name, 'n': number})
        self._store(char, sets)
        return True, 'Saved equip set %d as %s.' % (number, name)

    def remove(self, char, name):
        sets = self.sets(char)
        keep = [s for s in sets if s['name'].lower() != str(name).strip().lower()]
        if len(keep) == len(sets):
            return True, ''
        self._store(char, keep)
        return True, 'Removed %s.' % name

    def find(self, char, name):
        return next((s for s in self.sets(char) if s['name'] == name), None)

    def phone_action(self, char, action, args):
        """From the phone (already PIN-checked): 'lslook' [name] saves what
        you're wearing, 'lsname' [number, name] names a game equip set,
        'lsremove' [name]. Returns (ok, message)."""
        if action == 'lslook':
            return self.save_look(char, args[0] if args else '')
        if action == 'lsname':
            return self.save(char, args[0] if args else '', args[1] if len(args) > 1 else '')
        if action == 'lsremove':
            return self.remove(char, args[0] if args else '')
        return False, 'Unknown action.'


def label(s):
    return '%s (equip set %d)' % (s['name'], s['n']) if 'n' in s else s['name']


def request_for(s):
    """(action, value, what) for setting lockstyle `s`."""
    if 'look' in s:
        return 'look', look_ids(s['look']), 'put on and lock %s' % s['name']
    return 'lockstyle', str(s['n']), 'lockstyle %s' % s['name']


class LockstyleBar(tk.Frame):
    """Inventory page: pick a saved lockstyle and Set, Lock current look,
    Lockstyle off, and Edit... to save and name them."""

    def __init__(self, parent, cmds, names, current_char, open_settings):
        super().__init__(parent, bg=gamecmd.THEME['BG'])
        th = gamecmd.THEME
        self.cmds = cmds
        self.names = names
        self.current_char = current_char
        self._sig = None
        self.off = gamecmd.OffNote(self, open_settings, 'equip, use items and set a lockstyle from here')
        self.on = tk.Frame(self, bg=th['BG'])
        tk.Label(self.on, text='Lockstyle:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.pick = ttk.Combobox(self.on, state='readonly', width=24)
        self.pick.pack(side='left', padx=(6, 4))
        self.set_btn = ttk.Button(self.on, text='Set', command=self.set_picked)
        self.set_btn.pack(side='left')
        ttk.Button(self.on, text='Edit...', command=self.edit).pack(side='left', padx=(4, 0))
        ttk.Button(self.on, text='Lock current look',
                   command=lambda: self._send('lockstyle', 'on', 'lock the look of what you are wearing')).pack(
            side='left', padx=(12, 0))
        ttk.Button(self.on, text='Lockstyle off', command=lambda: self._send('lockstyle', 'off')).pack(
            side='left', padx=(4, 0))
        self.hint = tk.Label(self, text='Right-click an item to equip, use, move or toss it.', bg=th['BG'], fg=th['MUTED'],
                             font=(th['FONT'], 8), anchor='w')
        self.result = gamecmd.ResultLabel(self, cmds)
        self.dialog = None
        cmds.listen(self._settings_changed)
        self.bind('<Destroy>', lambda e: cmds.unlisten(self._settings_changed) if e.widget is self else None)
        self.refresh()
        self._tick()

    def _settings_changed(self, text, ok):
        if ok is None:
            self.refresh()

    def refresh(self):
        on = self.cmds.enabled()
        for w in (self.off, self.on, self.hint, self.result):
            w.pack_forget()
        (self.on if on else self.off).pack(fill='x')
        if on:
            self.hint.pack(fill='x', pady=(2, 0))
            self.result.pack(fill='x')

    def _tick(self):
        """Keeps the list current (it can change from the phone too)."""
        try:
            if not self.winfo_exists():
                return
            sets = self.names.sets(self.current_char())
            sig = tuple(label(s) for s in sets)
            if sig != self._sig:
                self._sig = sig
                current = self.pick.get()
                values = list(sig)
                self.pick.config(values=values, height=min(max(len(values), 1), 20))
                if current in values:
                    self.pick.set(current)
                elif values:
                    self.pick.set(values[0])
                else:
                    self.pick.set('')
                self.set_btn.state(['!disabled'] if values else ['disabled'])
            self.after(700, self._tick)
        except tk.TclError:
            pass

    def picked(self):
        text = self.pick.get()
        return next((s for s in self.names.sets(self.current_char()) if label(s) == text), None)

    def set_picked(self):
        s = self.picked()
        if s is None:
            self.result.show('Save a look first: Edit...', False)
            return
        self._send(*request_for(s))

    def _send(self, action, value, what=None):
        ok, message = self.cmds.request(action, value, char=self.current_char(), what=what,
                                        report=self.result.show)
        self.result.show(message, None if ok else False)

    def edit(self):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        self.dialog = LockstyleDialog(self.winfo_toplevel(), self.names, self.current_char)
        import mogwatch_dialogs
        mogwatch_dialogs.place_over(self.dialog, self)
        self._sig = None


class LockstyleDialog(tk.Toplevel):
    """Save what you're wearing under a name (or name a game equip set);
    rename and delete them."""

    def __init__(self, master, names, current_char):
        super().__init__(master)
        th = gamecmd.THEME
        self.names = names
        self.current_char = current_char
        self.title('MogWatch - Lockstyles')
        self.configure(bg=th['BG'])
        self.resizable(False, False)
        self.transient(master)
        lab = dict(bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9))
        muted = dict(bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), justify='left', wraplength=fontsize.px(420))

        tk.Label(self, text='SAVE WHAT YOU\'RE WEARING', bg=th['BG'], fg=th['GOLD_LIGHT'],
                 font=(th['FONT'], 9, 'bold')).pack(anchor='w', padx=12, pady=(12, 2))
        self.wearing = tk.Label(self, text='', anchor='w', **muted)
        self.wearing.pack(fill='x', padx=12)
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=12, pady=(6, 0))
        tk.Label(row, text='Name', **lab).pack(side='left')
        self.look_name = tk.StringVar()
        e = ttk.Entry(row, textvariable=self.look_name, width=24)
        e.pack(side='left', padx=(6, 6))
        e.bind('<Return>', lambda ev: self.save_look())
        ttk.Button(row, text='Save look', command=self.save_look).pack(side='left')
        tk.Label(self, text='Set puts these pieces on (/equip) one by one and then locks the look (/lockstyle on); it takes '
                 'a few seconds. If a lockstyle is already on, press Lockstyle off first and wait a little. '
                 'They need to be in your inventory or a wardrobe, and wearable on your job at the time.',
                 anchor='w', **muted).pack(fill='x', padx=12, pady=(4, 0))

        tk.Label(self, text='OR NAME A GAME EQUIP SET', bg=th['BG'], fg=th['GOLD_LIGHT'],
                 font=(th['FONT'], 9, 'bold')).pack(anchor='w', padx=12, pady=(12, 2))
        row = tk.Frame(self, bg=th['BG'])
        row.pack(fill='x', padx=12)
        tk.Label(row, text='Equip set no.', **lab).pack(side='left')
        self.num_var = tk.StringVar(value='')
        ttk.Spinbox(row, from_=1, to=200, textvariable=self.num_var, width=5).pack(side='left', padx=(6, 10))
        tk.Label(row, text='Name', **lab).pack(side='left')
        self.name_var = tk.StringVar()
        name = ttk.Entry(row, textvariable=self.name_var, width=18)
        name.pack(side='left', padx=(6, 6))
        name.bind('<Return>', lambda ev: self.save())
        ttk.Button(row, text='Save', command=self.save).pack(side='left')
        tk.Label(self, text='The number of a set in Main menu → Equipment → Equip Set. Set is /lockstyleset <number>.',
                 anchor='w', **muted).pack(fill='x', padx=12, pady=(4, 0))

        tk.Label(self, text='YOUR LOCKSTYLES', bg=th['BG'], fg=th['GOLD_LIGHT'],
                 font=(th['FONT'], 9, 'bold')).pack(anchor='w', padx=12, pady=(12, 2))
        self.list = tk.Listbox(self, height=7, width=60, bg=th['PANEL_BG'], fg=th['TEXT'], selectbackground=th['GOLD'],
                               selectforeground=th['BG'], activestyle='none', font=(th['FONT'], 10),
                               highlightthickness=0, bd=0, exportselection=False)
        self.list.pack(fill='x', padx=12)
        self.list.bind('<<ListboxSelect>>', lambda e: self._picked())
        buttons = tk.Frame(self, bg=th['BG'])
        buttons.pack(fill='x', padx=12, pady=(8, 0))
        ttk.Button(buttons, text='Delete', command=self.delete).pack(side='left')
        ttk.Button(buttons, text='Close', command=self.destroy).pack(side='right')
        self.msg = tk.Label(self, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                            justify='left', wraplength=fontsize.px(420))
        self.msg.pack(fill='x', padx=12, pady=(4, 10))
        self._fill()
        self._tick()
        e.focus_set()

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            look = clean_look(self.names.get_look(self.current_char()))
            self.wearing.config(text='Now wearing: ' + look_text(look) if look else
                                'MogWatch can\'t see your gear yet (is the 1.4.0 addon running?).')
            self.after(1000, self._tick)
        except tk.TclError:
            pass

    def _fill(self):
        self.sets = self.names.sets(self.current_char())
        self.list.delete(0, 'end')
        for s in self.sets:
            if 'look' in s:
                self.list.insert('end', '%s  —  %s' % (s['name'], look_text(s['look'])))
            else:
                self.list.insert('end', '%s  —  equip set %d' % (s['name'], s['n']))

    def _picked(self):
        sel = self.list.curselection()
        if sel and sel[0] < len(self.sets):
            s = self.sets[sel[0]]
            if 'n' in s:
                self.num_var.set(str(s['n']))
                self.name_var.set(s['name'])
            else:
                self.look_name.set(s['name'])

    def _show(self, ok, message):
        th = gamecmd.THEME
        fade.show(self.msg, message, th['GOOD'] if ok else th['BAD'])

    def save_look(self):
        ok, message = self.names.save_look(self.current_char(), self.look_name.get())
        self._show(ok, message)
        if ok:
            self.look_name.set('')
            self._fill()

    def save(self):
        ok, message = self.names.save(self.current_char(), self.num_var.get(), self.name_var.get())
        self._show(ok, message)
        if ok:
            self.name_var.set('')
            self.num_var.set('')
            self._fill()

    def delete(self):
        sel = self.list.curselection()
        if not sel or sel[0] >= len(self.sets):
            self._show(False, 'Pick one in the list first.')
            return
        ok, message = self.names.remove(self.current_char(), self.sets[sel[0]]['name'])
        self._show(ok, message)
        self._fill()
