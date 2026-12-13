"""Slow updates (1.9.1): Menu > Slow updates.

The addon runs on the game's own thread, so when building a status update
or handling the app's commands takes over 50 ms, the game waits that long.
Until 1.9.0 the addon said so in the game's chat log, which players found
distracting (reported by Shiva.Paulu on FFXIAH). Now it sends those notes to the app with the
status frame (its 'perf' field, addon: modules/perfnotes.lua) and they are
kept here, out of the way: no popup, nothing on the pages. The menu entry
shows how many there are; the window lists them, newest first.

    notes = SlowNotes()
    notes.feed(char_name, payload.get('perf'))     # from apply_payload
    install_menu(app, menu, notes)                 # Menu > Slow updates...
"""
import collections
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_dialogs as dialogs
import mogwatch_fontsize as fontsize
import mogwatch_gamecmd as gamecmd

KEEP = 200          # notes kept (this session only; nothing is saved)
LABEL = 'Slow updates...'
KINDS = {'status': 'a status update', 'commands': "handling the app's commands"}


def note_text(note):
    """One note as a line, e.g.
    'Kaelynn: a status update took 51 ms (map dots 40 ms, encoding 7 ms). 12 slow in the last 10 s.'"""
    what = KINDS.get(note.get('k'), note.get('k') or 'an update')
    text = '%s took %s ms' % (what, note.get('ms', '?'))
    if note.get('p'):
        text += ' (%s)' % note['p']
    text += '.'
    n, s = note.get('n'), note.get('s')
    if isinstance(n, int) and n > 1 and isinstance(s, (int, float)):
        text += ' %d slow in the last %d s.' % (n, s)
    who = note.get('char')
    return ('%s: %s' % (who, text)) if who else text[0].upper() + text[1:]


class SlowNotes:
    """The notes from every character, newest last, and who to tell when
    one comes in."""

    def __init__(self):
        self.notes = collections.deque(maxlen=KEEP)
        self.listeners = []

    def feed(self, char_name, perf):
        if not isinstance(perf, list):
            return 0
        added = 0
        for note in perf:
            if isinstance(note, dict) and isinstance(note.get('ms'), (int, float)):
                note = dict(note, char=char_name or '')
                note['when'] = note['t'] if isinstance(note.get('t'), (int, float)) else time.time()
                self.notes.append(note)
                added += 1
        if added:
            for fn in list(self.listeners):
                fn()
        return added

    def clear(self):
        self.notes.clear()
        for fn in list(self.listeners):
            fn()


class SlowNotesWindow(tk.Toplevel):
    def __init__(self, master, notes):
        super().__init__(master)
        th = gamecmd.THEME
        self.notes = notes
        self.title('Slow updates')
        self.configure(bg=th['BG'])
        self.geometry(fontsize.geometry(self, 620, 380))
        self.minsize(*fontsize.size(self, 420, 240))
        if dialogs.theme_window:
            try:
                dialogs.theme_window(self)
            except tk.TclError:
                pass
        tk.Label(self, text='When MogWatch held the game up for over 50 ms (the addon runs on the game\'s own '
                            'thread). Kept here instead of the game\'s chat log, for this session only.',
                 bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9), justify='left', anchor='w',
                 wraplength=fontsize.px(580)).pack(fill='x', padx=12, pady=(10, 6))
        foot = tk.Frame(self, bg=th['BG'])
        foot.pack(side='bottom', fill='x', padx=12, pady=10)     # first, so the list can't push it off
        ttk.Button(foot, text='Clear', command=notes.clear).pack(side='left')
        ttk.Button(foot, text='Close', command=self.destroy).pack(side='right')
        body = tk.Frame(self, bg=th['BG'])
        body.pack(fill='both', expand=True, padx=12)
        self.text = tk.Text(body, bg=th['PANEL_BG'], fg=th['TEXT'], font=(th['FONT'], 9), wrap='word',
                            relief='flat', highlightthickness=0, padx=8, pady=6, cursor='arrow')
        bar = ttk.Scrollbar(body, orient='vertical', command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        self.text.pack(side='left', fill='both', expand=True)
        self.text.tag_configure('when', foreground=th['MUTED'])
        self._listener = lambda: self.after_idle(self.fill)
        notes.listeners.append(self._listener)
        self.bind('<Destroy>', self._gone, add='+')
        self.fill()

    def _gone(self, event):
        if event.widget is self and self._listener in self.notes.listeners:
            self.notes.listeners.remove(self._listener)

    def fill(self):
        if not self.winfo_exists():
            return
        t = self.text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        if not self.notes.notes:
            t.insert('end', 'No slow updates so far.', 'when')
        for note in reversed(self.notes.notes):
            t.insert('end', time.strftime('%H:%M:%S', time.localtime(note['when'])) + '   ', 'when')
            t.insert('end', note_text(note) + '\n')
        t.configure(state='disabled')

    def lines(self):
        """What the window shows (for tests)."""
        return [l for l in self.text.get('1.0', 'end').splitlines() if l.strip()]


def install_menu(app, menu, notes):
    """Menu > Slow updates... ('Slow updates (3)...' once there are some)."""
    state = {'win': None}

    def show():
        w = state['win']
        if w is not None and w.winfo_exists():
            w.lift()
            return w
        w = state['win'] = SlowNotesWindow(app.root, notes)
        dialogs.place_over(w, app.root, keep_on_top=False)
        return w

    menu.add_command(label=LABEL, command=show)
    index = menu.index('end')

    def relabel():
        n = len(notes.notes)
        try:
            menu.entryconfigure(index, label=('Slow updates (%d)...' % n) if n else LABEL)
        except tk.TclError:
            pass

    notes.listeners.append(relabel)
    app.show_slow_notes = show
    return show
