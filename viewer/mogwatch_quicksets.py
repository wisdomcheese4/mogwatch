"""MogWatch viewer: saved quick use sets and Out of Stock (PC and phone).

Quick use sets: each character can keep named lists (e.g. "Sortie",
"Ambuscade") and switch between them, like saved lockstyles. The list on
the Quick use page is the set picked; adding, removing and reordering items
changes that set. "(no set)" is the plain list from before sets existed.
Temporary items can be in a set like anything else usable.

Out of Stock: items in the list you have none of right now move to the
bottom, under an "Out of Stock" heading, grayed out; they move back up by
themselves once you have some again (the order you set is kept).

Nothing here sends anything to the game: switching sets is a list on the
PC. Using an item is still one tap, one /item (mogwatch_quickuse.py).

Kept in the settings file: {'quickUseSets': {character: {'active': name or
None, 'sets': [[name, [{'id', 'name'}, ...]], ...]}}}.
"""
import tkinter as tk
from tkinter import ttk

import mogwatch_dialogs as dialogs
import mogwatch_gamecmd as gamecmd

SETTING = 'quickUseSets'
MAX_SETS = 20
NAME_LEN = 24
NO_SET = '(no set)'
OUT_OF_STOCK = 'Out of Stock'


def clean_name(name):
    return ' '.join(gamecmd.clean(str(name or '')).split())[:NAME_LEN]


def _char_entry(settings, char):
    all_ = settings.get(SETTING) if isinstance(settings.get(SETTING), dict) else {}
    e = all_.get(char or 'solo')
    if not isinstance(e, dict):
        return {'active': None, 'sets': []}
    sets = [[str(x[0]), list(x[1])] for x in (e.get('sets') or [])
            if isinstance(x, list) and len(x) == 2 and isinstance(x[1], list)]
    active = e.get('active') if any(n == e.get('active') for n, _i in sets) else None
    return {'active': active, 'sets': sets}


def _put(settings, char, entry):
    all_ = dict(settings.get(SETTING) if isinstance(settings.get(SETTING), dict) else {})
    all_[char or 'solo'] = entry
    settings[SETTING] = all_


def names(settings, char):
    return [n for n, _i in _char_entry(settings, char)['sets']]


def active(settings, char):
    return _char_entry(settings, char)['active']


def items_for(settings, char):
    """The picked set's items, or None when no set is picked (the plain list)."""
    e = _char_entry(settings, char)
    for n, items in e['sets']:
        if n == e['active']:
            return items
    return None


def store_items(settings, char, items):
    """Saves the list into the picked set. False when no set is picked."""
    e = _char_entry(settings, char)
    for pair in e['sets']:
        if pair[0] == e['active']:
            pair[1] = list(items)
            _put(settings, char, e)
            return True
    return False


class QuickSets:
    """Save, switch and delete sets for a mogwatch_quickuse.QuickUse."""

    def __init__(self, quick):
        self.quick = quick

    def names(self, char):
        return names(self.quick.load_settings(), char)

    def active(self, char):
        return active(self.quick.load_settings(), char)

    def save_as(self, char, name):
        """Saves the list on screen as a set (replacing one of that name) and picks it."""
        name = clean_name(name)
        if not name or name == NO_SET:
            return False, 'Give the set a name.'
        current = self.quick.items(char)
        s = self.quick.load_settings()
        e = _char_entry(s, char)
        for pair in e['sets']:
            if pair[0].lower() == name.lower():
                pair[0], pair[1] = name, current
                break
        else:
            if len(e['sets']) >= MAX_SETS:
                return False, 'You have %d sets already; delete one first.' % MAX_SETS
            e['sets'].append([name, current])
        e['active'] = name
        _put(s, char, e)
        self.quick.save_settings(s)
        self.quick.rev += 1
        return True, 'Saved the list as "%s".' % name

    def switch(self, char, name):
        """Picks a set (None or "(no set)": the plain list)."""
        s = self.quick.load_settings()
        e = _char_entry(s, char)
        if name in (None, '', NO_SET):
            e['active'] = None
        elif any(n == name for n, _i in e['sets']):
            e['active'] = name
        else:
            return False, 'There\'s no set called "%s".' % name
        _put(s, char, e)
        self.quick.save_settings(s)
        self.quick.rev += 1
        return True, ('Switched to "%s".' % name) if e['active'] else 'Switched to the list without a set.'

    def delete(self, char, name):
        s = self.quick.load_settings()
        e = _char_entry(s, char)
        keep = [p for p in e['sets'] if p[0] != name]
        if len(keep) == len(e['sets']):
            return False, 'There\'s no set called "%s".' % name
        e['sets'] = keep
        if e['active'] == name:
            e['active'] = None
        _put(s, char, e)
        self.quick.save_settings(s)
        self.quick.rev += 1
        return True, 'Deleted the set "%s".' % name

    def phone_action(self, char, action, args):
        """'quickset' [name] / 'quicksave' [name] / 'quickdel' [name] from the phone."""
        name = args[0] if args else ''
        if action == 'quickset':
            return self.switch(char, name)
        if action == 'quicksave':
            return self.save_as(char, name)
        if action == 'quickdel':
            return self.delete(char, name)
        return False, 'Unknown action.'

    def for_phone(self, char):
        return {'sets': self.names(char), 'active': self.active(char)}


def split_stock(rows):
    """(in stock, out of stock): items with a count of 0 go to the second
    list; unknown counts (bags not read yet) stay in the first."""
    have = [r for r in rows if r.get('count') != 0]
    out = [r for r in rows if r.get('count') == 0]
    return have, out


class SetBar(tk.Frame):
    """Set: [picker]  Save as...  Delete, above the quick use list."""

    def __init__(self, master, sets, current_char, show_result, changed):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.sets, self.current_char, self.show_result, self.changed = sets, current_char, show_result, changed
        tk.Label(self, text='Set:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.pick = ttk.Combobox(self, state='readonly', width=22)
        self.pick.pack(side='left', padx=(6, 6))
        self.pick.bind('<<ComboboxSelected>>', lambda e: self._switch())
        ttk.Button(self, text='Save as...', command=self._save).pack(side='left')
        self.delete = ttk.Button(self, text='Delete set', command=self._delete)
        self.delete.pack(side='left', padx=(6, 0))
        self._sig = None
        self.refresh()

    def refresh(self):
        char = self.current_char()
        names_, act = self.sets.names(char), self.sets.active(char)
        sig = (char, tuple(names_), act)
        if sig == self._sig:
            return
        self._sig = sig
        self.pick['values'] = [NO_SET] + names_
        self.pick.set(act or NO_SET)
        self.delete.state(['!disabled'] if act else ['disabled'])

    def _switch(self):
        ok, message = self.sets.switch(self.current_char(), self.pick.get())
        self.show_result(message, None if ok else False)
        self.refresh()
        self.changed()

    def _save(self):
        char = self.current_char()
        name = dialogs.ask_string(self, 'Save quick use set', 'Name for this set (e.g. Sortie, Ambuscade):',
                                  initial=self.sets.active(char) or '')
        if name is None:
            return
        ok, message = self.sets.save_as(char, name)
        self.show_result(message, None if ok else False)
        self.refresh()
        self.changed()

    def _delete(self):
        char = self.current_char()
        name = self.sets.active(char)
        if not name or not dialogs.ask_yes_no(self, 'Delete set', 'Delete the quick use set "%s"?\n\nThe items stay '
                                              'in your bags; only the list is deleted.' % name,
                                              yes='Delete', no='Keep it'):
            return
        ok, message = self.sets.delete(char, name)
        self.show_result(message, None if ok else False)
        self.refresh()
        self.changed()
