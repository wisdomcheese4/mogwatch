"""
MogWatch: tells, grouped by player like text threads, with an unread count
for the Chat tab, a Reply to whoever last sent you one, and clicking a name
in the chat log to start a tell to them.

Sending goes through game commands (mogwatch_gamecmd.py): off until turned
on with a PIN, one tap per message.

Tells come from the chat relay: the game writes a tell to you as
"Name>> text" and the echo of one you sent as ">>Name : text".
"""

import re
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd

_NAME = r'[A-Z][a-z]{2,14}'
_IN = re.compile(r'^(' + _NAME + r')\s?>>\s?(.*)$', re.S)
_OUT = re.compile(r'^>>\s?(' + _NAME + r')\s?:\s?(.*)$', re.S)
KEEP = 200          # messages kept per player


def parse_tell(line):
    """('in' or 'out', the other player, the message) for a tell line from
    the chat relay, or None for anything else."""
    if not isinstance(line, dict):
        return None
    if line.get('ty') != 'tell' and line.get('mode') not in (4, 12):
        return None
    text = str(line.get('text') or '').strip()
    m = _OUT.match(text)
    if m:
        return 'out', m.group(1), m.group(2).strip()
    m = _IN.match(text)
    if m:
        return 'in', m.group(1), m.group(2).strip()
    return None


class TellBook:
    """One character's tells: a thread per player, newest thread first."""

    def __init__(self):
        self.threads = {}        # player -> [{'t', 'dir', 'text'}]
        self.order = []          # players, most recent first
        self.unread_by = {}      # player -> unread incoming tells
        self.last_from = None    # who last sent you a tell
        self.rev = 0

    @property
    def unread(self):
        return sum(self.unread_by.values())

    def feed(self, lines, count_unread=True):
        """Files new chat lines; returns how many new tells came in."""
        came = 0
        for line in lines or ():
            tell = parse_tell(line)
            if tell is None:
                continue
            direction, who, text = tell
            t = line.get('t') if isinstance(line.get('t'), (int, float)) else time.time()
            msgs = self.threads.setdefault(who, [])
            msgs.append({'t': t, 'dir': direction, 'text': text})
            del msgs[:-KEEP]
            if who in self.order:
                self.order.remove(who)
            self.order.insert(0, who)
            if direction == 'in':
                self.last_from = who
                came += 1
                if count_unread:
                    self.unread_by[who] = self.unread_by.get(who, 0) + 1
            self.rev += 1
        return came

    def mark_read(self, who=None):
        if who is None:
            changed = bool(self.unread_by)
            self.unread_by.clear()
        else:
            changed = bool(self.unread_by.pop(who, 0))
        if changed:
            self.rev += 1


def _clock(t):
    try:
        return time.strftime('%H:%M', time.localtime(t))
    except (ValueError, OSError, OverflowError):
        return ''


class TellsView(tk.Frame):
    """Chat > Tells: players on the left, the conversation on the right,
    and a box to answer at the bottom."""

    def __init__(self, master, get_book, cmds, current_char, open_settings, on_read=None):
        super().__init__(master, bg=gamecmd.THEME['BG'])
        th = gamecmd.THEME
        self.get_book = get_book
        self.cmds = cmds
        self.current_char = current_char
        self.on_read = on_read or (lambda: None)
        self.selected = None
        self._rev = None
        tk.Label(self, text='TELLS', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold')).pack(
            anchor='w', padx=10, pady=(10, 4))
        body = tk.Frame(self, bg=th['BG'])
        body.pack(fill='both', expand=True, padx=10)
        self.people = tk.Listbox(body, width=20, bg=th['PANEL_BG'], fg=th['TEXT'], selectbackground=th['GOLD'],
                                 selectforeground=th['BG'], activestyle='none', font=(th['FONT'], 10),
                                 highlightthickness=0, bd=0, exportselection=False)
        self.people.pack(side='left', fill='y')
        self.people.bind('<<ListboxSelect>>', lambda e: self._picked())
        right = tk.Frame(body, bg=th['BG'])
        right.pack(side='left', fill='both', expand=True, padx=(10, 0))
        self.title = tk.Label(right, text='', bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 11), anchor='w')
        self.title.pack(fill='x')
        bar = ttk.Scrollbar(right, orient='vertical')
        self.text = tk.Text(right, bg='#0a1430', fg=th['TEXT'], wrap='word', state='disabled', relief='flat',
                            padx=8, pady=6, font=(th['FONT'], 10), yscrollcommand=bar.set, height=10)
        bar.config(command=self.text.yview)
        bar.pack(side='right', fill='y')
        self.text.pack(fill='both', expand=True)
        self.text.tag_configure('in', foreground='#e7a4d8')
        self.text.tag_configure('out', foreground=th['MUTED'])
        self.text.tag_configure('time', foreground=th['MUTED'])
        self.empty = tk.Label(self, text='No tells yet. Tells you send and get show here, one conversation per player.',
                              bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
        # Answer box (game commands)
        self.off = gamecmd.OffNote(self, open_settings, 'answer tells from here')
        self.on = tk.Frame(self, bg=th['BG'])
        self.msg_var = tk.StringVar()
        self.entry = ttk.Entry(self.on, textvariable=self.msg_var)
        self.entry.pack(side='left', fill='x', expand=True)
        self.entry.bind('<Return>', lambda e: self.send())
        ttk.Button(self.on, text='Send tell', command=self.send).pack(side='left', padx=(6, 0))
        self.result = gamecmd.ResultLabel(self, cmds)
        cmds.listen(self._settings_changed)
        self.bind('<Destroy>', lambda e: cmds.unlisten(self._settings_changed) if e.widget is self else None)
        self._refresh_controls()
        self._tick()

    def _settings_changed(self, text, ok):
        if ok is None:
            self._refresh_controls()

    def _refresh_controls(self):
        for w in (self.off, self.on, self.result):
            w.pack_forget()
        if self.cmds.enabled():
            self.on.pack(fill='x', padx=10, pady=(6, 0))
            self.result.pack(fill='x', padx=10, pady=(2, 8))
        else:
            self.off.pack(fill='x', padx=10, pady=(6, 8))

    def update_payload(self, payload):
        pass        # the app files tells into the book; _tick redraws when it changes

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            book = self.get_book()
            if book.rev != self._rev:
                self._rev = book.rev
                self._fill(book)
            self.after(300, self._tick)
        except tk.TclError:
            pass

    def _fill(self, book):
        if self.selected is None and book.order:
            self.selected = book.order[0]
        self.people.delete(0, 'end')
        for who in book.order:
            n = book.unread_by.get(who, 0)
            self.people.insert('end', '%s (%d)' % (who, n) if n else who)
        if self.selected in book.order:
            i = book.order.index(self.selected)
            self.people.selection_clear(0, 'end')
            self.people.selection_set(i)
            if self.winfo_ismapped():
                book.mark_read(self.selected)
                self._rev = book.rev
                self.on_read()
        if book.order:
            self.empty.pack_forget()
        elif not self.empty.winfo_manager():
            self.empty.pack(anchor='w', padx=10, pady=4, before=self.off if self.off.winfo_manager() else self.on)
        self._show_thread(book)

    def _picked(self):
        sel = self.people.curselection()
        book = self.get_book()
        if not sel or sel[0] >= len(book.order):
            return
        self.selected = book.order[sel[0]]
        book.mark_read(self.selected)
        self.on_read()
        self._rev = None
        self.entry.focus_set()

    def select(self, who):
        """Opens the conversation with `who` (an empty one if there's none yet)."""
        self.selected = who
        book = self.get_book()
        if who not in book.threads:
            book.threads[who] = []
            book.order.insert(0, who)
            book.rev += 1
        self._rev = None

    def _show_thread(self, book):
        who = self.selected
        self.title.config(text=('Tells with %s' % who) if who else '')
        t = self.text
        t.config(state='normal')
        t.delete('1.0', 'end')
        for m in book.threads.get(who, []):
            t.insert('end', _clock(m['t']) + '  ', ('time',))
            t.insert('end', ('%s: ' % who if m['dir'] == 'in' else 'You: '), (m['dir'],))
            t.insert('end', m['text'] + '\n')
        t.config(state='disabled')
        t.see('end')

    def send(self):
        if not self.selected:
            self.result.show('Pick a player first.', False)
            return 'break'
        text = self.msg_var.get()
        ok, message = self.cmds.request('chat', 'tell', self.selected, text, char=self.current_char(),
                                        what='tell %s' % self.selected, report=self.result.show)
        self.result.show(message, None if ok else False)
        if ok:
            self.msg_var.set('')
        return 'break'


def add_reply(bar, get_book):
    """Adds Reply to the chat send bar (mogwatch_gamecmd.ChatSendBar):
    starts a tell to whoever last sent you one."""
    def reply():
        who = get_book().last_from
        if not who:
            bar.result.show('No one has sent you a tell yet.', False)
            return
        bar.start_tell(who)
    btn = ttk.Button(bar.on, text='Reply', command=reply)
    btn.pack(side='left', padx=(6, 0))
    return btn


def tell_on_name_click(log_view, bar):
    """Clicking a name in the chat log starts a tell to that player (instead
    of searching for them). Only player names: no spaces, 3-15 letters."""
    def clicked(name):
        name = name.strip()
        if not gamecmd.NAME_RE.match(name):
            return
        bar.start_tell(name.capitalize())     # with game commands off, the bar says how to turn them on
    log_view.on_name_click = clicked
