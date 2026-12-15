"""MogWatch viewer: export and import the Counter's saved sets (1.10.0).

The Counter tab (PC) and the phone's Counter page get Export... and
Import... next to the saved sets:

  Export...  every saved Counter set (Item Drops, Personal Drops and Usable
             Items of each) to a .json file: a backup, another PC or
             character, or a friend.
  Import...  adds a file's sets to this character's saved sets. A set with a
             name you have already gets " (2)" added, unless it holds the
             same items. Nothing on the Counter changes: load a set to use it.

The sets live in the addon (modules/counter.lua), so this goes through
modules/countershare.lua: for an export the addon writes
data/counter-sets-out.txt and the app turns it into your file; for an import
the app writes data/counter-sets-in.txt and the addon adds the sets and says
how it went in the Counter's status ('share'). Both need the game running
with the addon.

The file (plain JSON):
  {"format": "mogwatch-counter-sets", "version": 1,
   "sets": [[name, {"drop": [...], "personal": [...], "usable": [...]}]]}

Our own code.
"""
import json
import os
import random
import re
import threading
import time

FORMAT = 'mogwatch-counter-sets'
VERSION = 1
HEAD = 'MOGWATCH-COUNTER-SETS 1'
KINDS = ('drop', 'personal', 'usable')
OUT, IN = ('data', 'counter-sets-out.txt'), ('data', 'counter-sets-in.txt')
MAX_BYTES = 1024 * 1024
MAX_SETS, MAX_ITEMS, NAME_LEN, ITEM_LEN = 100, 500, 60, 80
WAIT = 6.0
PRINTABLE = re.compile(r'[^\x20-\x7e]')
FILE_RE = re.compile(r'[^A-Za-z0-9 _-]+')


def _clean(s, n):
    return PRINTABLE.sub('', str(s or '')).strip()[:n]


# ------------------------------------------------------------------ the files

def from_addon_text(text):
    """The addon's export text -> (nonce, [[name, {drop, personal, usable}]])."""
    lines = text.replace('\r', '').split('\n')
    if not lines or not lines[0].startswith(HEAD):
        return None, None
    nonce = lines[0][len(HEAD):].strip()
    sets, cur = [], None
    for line in lines[1:]:
        kind, _tab, value = line.partition('\t')
        if kind == 'set':
            cur = {k: [] for k in KINDS}
            sets.append([value, cur])
        elif cur is not None and kind in KINDS and value:
            cur[kind].append(value)
    return nonce, sets


def file_data(sets):
    return {'format': FORMAT, 'version': VERSION, 'sets': sets}


def read(data):
    """A file (text or parsed) -> ([[name, {drop, personal, usable}]], error)."""
    if isinstance(data, (str, bytes)):
        if len(data) > MAX_BYTES:
            return None, 'That file is too big to be a MogWatch Counter sets file.'
        try:
            data = json.loads(data)
        except ValueError:
            return None, 'That file is not a MogWatch Counter sets file (it isn\'t readable).'
    if isinstance(data, dict) and data.get('format') == 'mogwatch-autolists':
        return None, 'That file has auto loot / toss lists. Import it from Auto loot / pass or Auto toss.'
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        return None, 'That file is not a MogWatch Counter sets file.'
    ver = data.get('version')
    if not isinstance(ver, int) or isinstance(ver, bool) or ver > VERSION:
        return None, 'That file is from a newer MogWatch. Update MogWatch, then import it again.'
    out = []
    for pair in data.get('sets') if isinstance(data.get('sets'), list) else []:
        if not (isinstance(pair, list) and len(pair) == 2 and isinstance(pair[1], dict)):
            continue
        name = _clean(pair[0], NAME_LEN)
        value, n = {}, 0
        for k in KINDS:
            seen, items = set(), []
            for it in pair[1].get(k) if isinstance(pair[1].get(k), list) else []:
                it = _clean(it, ITEM_LEN) if isinstance(it, str) else ''
                if it and it.lower() not in seen and n < MAX_ITEMS:
                    seen.add(it.lower())
                    items.append(it)
                    n += 1
            value[k] = items
        if name and n:
            out.append([name, value])
    if not out:
        return None, 'There are no sets in that file.'
    return out[:MAX_SETS], None


def to_addon_text(sets):
    lines = [HEAD]
    for name, value in sets:
        lines.append('set\t' + name)
        for k in KINDS:
            lines.extend('%s\t%s' % (k, it) for it in value[k])
    return '\n'.join(lines) + '\n'


def file_name(who):
    who = FILE_RE.sub('', str(who or '')).strip() or 'character'
    return 'MogWatch Counter sets - %s.json' % who


# ------------------------------------------------------------------ talking to the addon

class Share:
    """addon_dir(char) -> the addon folder; send(command, char) -> bool;
    status(char) -> the Counter status's 'share' dict (or None)."""

    def __init__(self, addon_dir, send, status, who=None, default_char=None):
        self.addon_dir, self.send, self.status = addon_dir, send, status
        self.who = who or (lambda char: char)
        self.default_char = default_char or (lambda: None)
        self._lock = threading.Lock()

    def _path(self, char, parts):
        folder = self.addon_dir(char)
        return os.path.join(folder, *parts) if folder else None

    def export(self, char, wait=WAIT):
        """(data, error): asks the addon for its sets and waits for them."""
        char = char or self.default_char()
        path = self._path(char, OUT)
        if not path:
            return None, 'MogWatch doesn\'t know where the addon is yet. Log in with the addon running, then try again.'
        nonce = str(random.randint(10 ** 8, 10 ** 9 - 1))
        with self._lock:
            if not self.send('//counter exportsets %s' % nonce, char):
                return None, 'The game isn\'t connected to MogWatch right now (reload the addon?).'
            end = time.time() + wait
            while time.time() < end:
                try:
                    with open(path, 'r', encoding='utf-8', errors='replace') as f:
                        got, sets = from_addon_text(f.read(MAX_BYTES))
                except OSError:
                    got, sets = None, None
                if got == nonce:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                    return file_data(sets), None
                time.sleep(0.15)
        return None, 'The addon didn\'t answer. Is it MogWatch 1.10.0? Try again in a moment.'

    def import_(self, char, data, wait=WAIT):
        """(ok, message): hands a file's sets to the addon and waits for its answer."""
        sets, error = read(data)
        if error:
            return False, error
        char = char or self.default_char()
        path = self._path(char, IN)
        if not path:
            return False, 'MogWatch doesn\'t know where the addon is yet. Log in with the addon running, then try again.'
        with self._lock:
            before = (self.status(char) or {}).get('seq')
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(to_addon_text(sets))
            except OSError as e:
                return False, 'Couldn\'t hand the sets to the addon: %s' % e
            if not self.send('//counter importsets', char):
                try:
                    os.remove(path)
                except OSError:
                    pass
                return False, 'The game isn\'t connected to MogWatch right now (reload the addon?).'
            end = time.time() + wait
            while time.time() < end:
                st = self.status(char) or {}
                if st.get('seq') not in (None, before):
                    return bool(st.get('ok')), str(st.get('msg') or '')
                time.sleep(0.15)
        return True, 'Sent to the game; the sets show in the list in a moment.'

    # -- phones --

    def post(self, path, body):
        """POST /api/counter/share: {action: 'export' | 'import', char, data}."""
        if path != '/api/counter/share':
            return None
        char = body.get('char') if isinstance(body.get('char'), str) else None
        char = char or self.default_char()
        if body.get('action') == 'export':
            data, error = self.export(char)
            if error:
                return 400, {'ok': False, 'error': error}
            return 200, {'ok': True, 'file': data, 'name': file_name(self.who(char))}
        if body.get('action') == 'import':
            ok, msg = self.import_(char, body.get('data'))
            return (200 if ok else 400), {'ok': ok, 'msg': msg, 'error': '' if ok else msg}
        return 400, {'ok': False, 'error': 'Unknown action.'}


# ------------------------------------------------------------------ PC (the Counter tab)

def add_buttons(view, parent, share, char, who, before=None):
    """Export... / Import... in a row of the Counter tab. view needs
    after(); report shows in a small label in the row."""
    import tkinter as tk
    from tkinter import ttk
    import mogwatch_gamecmd as gamecmd
    th = gamecmd.THEME
    row = tk.Frame(parent, bg=th['BG'])
    row.pack(fill='x', padx=10, pady=(0, 4), **({'before': before} if before is not None else {}))
    tk.Label(row, text='Sets file:', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8)).pack(side='left')
    msg = tk.Label(row, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w', justify='left',
                   wraplength=260)
    ttk.Button(row, text='Export...', command=lambda: export_pc(view, share, char(), who(), msg)).pack(
        side='left', padx=(4, 0))
    ttk.Button(row, text='Import...', command=lambda: import_pc(view, share, char(), msg)).pack(
        side='left', padx=(4, 0))
    msg.pack(side='left', padx=(8, 0), fill='x', expand=True)
    row.msg = msg
    return row


def _say(label, text, ok):
    import mogwatch_gamecmd as gamecmd
    th = gamecmd.THEME
    try:
        label.config(text=text, fg=th['GOOD'] if ok else th['BAD'] if ok is False else th['MUTED'])
    except Exception:
        pass


def _in_thread(view, label, work):
    """Runs work() -> (text, ok) off the screen's thread (it waits on the
    game), and shows the answer from the screen's own thread."""
    box = []
    t = threading.Thread(target=lambda: box.append(work()), daemon=True)
    t.start()

    def poll():
        if box:
            _say(label, *box[0])
            return
        try:
            view.after(100, poll)
        except Exception:
            pass
    poll()
    return t


def export_pc(view, share, char, who, label, filedialog=None):
    if filedialog is None:
        from tkinter import filedialog
    path = filedialog.asksaveasfilename(
        parent=view, title='Export Counter sets', defaultextension='.json', initialfile=file_name(who),
        filetypes=[('MogWatch Counter sets', '*.json'), ('All files', '*.*')])
    if not path:
        return None
    _say(label, 'Asking the addon for your sets...', None)

    def work():
        data, error = share.export(char)
        if error:
            return error, False
        try:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps(data, indent=1, ensure_ascii=False) + '\n')
        except OSError as e:
            return 'Couldn\'t save the file: %s' % e, False
        n = len(data['sets'])
        return 'Exported %d saved set%s.' % (n, '' if n == 1 else 's'), True
    return _in_thread(view, label, work)


def import_pc(view, share, char, label, filedialog=None):
    if filedialog is None:
        from tkinter import filedialog
    path = filedialog.askopenfilename(
        parent=view, title='Import Counter sets',
        filetypes=[('MogWatch Counter sets', '*.json'), ('All files', '*.*')])
    if not path:
        return None
    try:
        with open(path, 'rb') as f:
            text = f.read(MAX_BYTES + 1).decode('utf-8-sig')
    except (OSError, UnicodeDecodeError):
        _say(label, 'Couldn\'t read that file.', False)
        return None
    _say(label, 'Adding the sets...', None)

    def work():
        ok, message = share.import_(char, text)
        return message, ok
    return _in_thread(view, label, work)
