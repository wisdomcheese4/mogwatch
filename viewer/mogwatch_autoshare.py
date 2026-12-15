"""MogWatch viewer: export and import the auto loot / pass / toss lists (1.10.0).

Auto loot / pass... and Auto toss... (mogwatch_autoloot.py) get two more
buttons next to the saved sets, on the PC and on phones:

  Export...  saves the lists on screen and every saved set of that window
             (loot and pass together, or toss) to a .json file, to keep as
             a backup, move to another PC or character, or give to a friend.
  Import...  reads such a file and adds its saved sets to this character's.
             The lists on screen come in as a set called "Imported". Nothing
             on screen changes and nothing is sent to the game: load a set
             as usual when you want to use it. A set with a name you have
             already gets " (2)" added, unless it holds the same items (then
             it's left out as already there).

The file (plain JSON, items as [id, name]):
  {"format": "mogwatch-autolists", "version": 1, "group": "loot" | "toss",
   "lists": {"loot": [...], "pass": [...]} or {"toss": [...]},
   "sets": [[name, {"loot": [...], "pass": [...]}]] or [[name, [...]]]}

Our own code.
"""
import json
import re

import mogwatch_autoloot as autoloot

FORMAT = 'mogwatch-autolists'
VERSION = 1
MAX_BYTES = 1024 * 1024
IMPORTED = 'Imported'
FILE_RE = re.compile(r'[^A-Za-z0-9 _-]+')
WHAT = {'loot': 'auto loot / pass', 'toss': 'auto toss'}


# ------------------------------------------------------------------ the file

def export_data(lists, char, group):
    """The window's lists and saved sets as a dict, ready for json.dump."""
    e = lists.entry(char)
    if group == 'loot':
        on_screen = {'loot': e['loot'], 'pass': e['pass']}
    else:
        on_screen = {'toss': e['toss']}
    sets = sorted(([n, v] for n, v in e[group + 'Sets']), key=lambda p: p[0].lower())
    return {'format': FORMAT, 'version': VERSION, 'group': group, 'lists': on_screen, 'sets': sets}


def export_text(lists, char, group):
    return json.dumps(export_data(lists, char, group), indent=1, ensure_ascii=False) + '\n'


def file_name(lists, char, group):
    who = FILE_RE.sub('', str(lists.name_for(char) or '')).strip() or 'character'
    return 'MogWatch %s - %s.json' % ('auto loot' if group == 'loot' else 'auto toss', who)


def _value(group, raw):
    """A set's items from a file, checked; None if unreadable or empty."""
    if group == 'loot':
        if not isinstance(raw, dict):
            return None
        v = {'loot': autoloot._abc(autoloot._items(raw.get('loot'))),
             'pass': autoloot._abc(autoloot._items(raw.get('pass')))}
        # an item on both lists stays on the loot list only
        lot = {i for i, _n in v['loot']}
        v['pass'] = [x for x in v['pass'] if x[0] not in lot]
        return v if v['loot'] or v['pass'] else None
    v = autoloot._abc(autoloot._items(raw))
    return v or None


def _same(group, a, b):
    ids = lambda xs: sorted(i for i, _n in xs)          # noqa: E731
    if group == 'loot':
        return ids(a['loot']) == ids(b['loot']) and ids(a['pass']) == ids(b['pass'])
    return ids(a) == ids(b)


def read(data, group):
    """(sets, error): the [name, value] pairs a file holds for this window."""
    if isinstance(data, (str, bytes)):
        if len(data) > MAX_BYTES:
            return None, 'That file is too big to be a MogWatch list file.'
        try:
            data = json.loads(data)
        except ValueError:
            return None, 'That file is not a MogWatch list file (it isn\'t readable).'
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        return None, 'That file is not a MogWatch auto loot / toss list file.'
    ver = data.get('version')
    if not isinstance(ver, int) or isinstance(ver, bool) or ver > VERSION:
        return None, 'That file is from a newer MogWatch. Update MogWatch, then import it again.'
    if data.get('group') != group:
        other = WHAT.get(data.get('group'))
        if other:
            return None, ('That file has %s lists. Import it from the %s window.'
                          % (other, 'Auto loot / pass' if data.get('group') == 'loot' else 'Auto toss'))
        return None, 'That file is not a MogWatch auto loot / toss list file.'
    out = []
    lists = data.get('lists')
    if isinstance(lists, dict):
        v = _value(group, lists if group == 'loot' else lists.get('toss'))
        if v is not None:
            out.append([IMPORTED, v])
    for pair in data.get('sets') if isinstance(data.get('sets'), list) else []:
        if not (isinstance(pair, list) and len(pair) == 2):
            continue
        name = autoloot.clean_set_name(pair[0])
        v = _value(group, pair[1])
        if name and v is not None:
            out.append([name, v])
    if not out:
        return None, 'There are no lists in that file.'
    return out, None


def _free_name(name, taken):
    if name.lower() not in taken:
        return name
    n = 2
    while True:
        tail = ' (%d)' % n
        candidate = name[:autoloot.NAME_LEN - len(tail)].rstrip() + tail
        if candidate.lower() not in taken:
            return candidate
        n += 1


def import_data(lists, char, group, data):
    """Adds a file's sets to this character's saved sets. (ok, message).
    The lists on screen and the game are never touched."""
    if group not in autoloot.GROUPS:
        return False, 'Unknown list.'
    incoming, error = read(data, group)
    if error:
        return False, error
    report = {'added': [], 'renamed': [], 'same': 0, 'full': 0}

    def fn(e):
        sets = e[group + 'Sets']
        for name, value in incoming:
            if any(_same(group, v, value) for n, v in sets if n.lower() == name.lower()):
                report['same'] += 1
                continue
            if len(sets) >= autoloot.MAX_SETS:
                report['full'] += 1
                continue
            new = _free_name(name, {n.lower() for n, _v in sets})
            if new != name:
                report['renamed'].append((name, new))
            sets.append([new, value])
            report['added'].append(new)
        if not report['added']:
            return False, None
        return True, None
    lists._change(char, fn)
    return _message(report)


def _message(r):
    n = len(r['added'])
    if not n:
        if r['full']:
            return False, 'You have %d saved sets already; delete some first.' % autoloot.MAX_SETS
        return False, 'Nothing new: every set in that file is here already.'
    parts = ['Imported %d set%s: %s.' % (n, '' if n == 1 else 's', ', '.join('"%s"' % x for x in r['added']))]
    for old, new in r['renamed']:
        parts.append('"%s" was taken, so it\'s "%s".' % (old, new))
    if r['same']:
        parts.append('%d %s here already.' % (r['same'], 'was' if r['same'] == 1 else 'were'))
    if r['full']:
        parts.append('%d left out: you have %d sets now (the most).' % (r['full'], autoloot.MAX_SETS))
    parts.append('Load one to use it.')
    return True, ' '.join(parts)


# ------------------------------------------------------------------ PC

def add_buttons(window, row):
    """Export... / Import... in an auto lists window (autoloot.ListsWindow),
    on their own row under the saved-set buttons."""
    import tkinter as tk
    from tkinter import ttk
    import mogwatch_gamecmd as gamecmd
    th = gamecmd.THEME
    own = tk.Frame(row.master, bg=th['BG'])
    own.pack(fill='x', padx=12, pady=(0, 6), after=row)
    ttk.Button(own, text='Export...', command=lambda: export_pc(window)).pack(side='left')
    ttk.Button(own, text='Import...', command=lambda: import_pc(window)).pack(side='left', padx=(4, 0))
    tk.Label(own, text='a file of these lists and saved sets', bg=th['BG'], fg=th['MUTED'],
             font=(th['FONT'], 8)).pack(side='left', padx=(8, 0))
    return own


def export_pc(window, filedialog=None):
    if filedialog is None:
        from tkinter import filedialog
    lists, group, char = window.lists, window.group, window.current_char()
    e = lists.entry(char)
    if not e[group + 'Sets'] and not any(e[k] for k in autoloot.GROUPS[group]):
        window._say('Nothing to export yet: the lists are empty and there are no saved sets.', False)
        return None
    path = filedialog.asksaveasfilename(
        parent=window, title='Export ' + autoloot.TITLES[group].lower(), defaultextension='.json',
        initialfile=file_name(lists, char, group), filetypes=[('MogWatch lists', '*.json'), ('All files', '*.*')])
    if not path:
        return None
    try:
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(export_text(lists, char, group))
    except OSError as err:
        window._say('Couldn\'t save the file: %s' % err, False)
        return None
    n = len(e[group + 'Sets'])
    window._say('Exported the lists and %d saved set%s.' % (n, '' if n == 1 else 's'), True)
    return path


def import_pc(window, filedialog=None):
    if filedialog is None:
        from tkinter import filedialog
    path = filedialog.askopenfilename(
        parent=window, title='Import ' + autoloot.TITLES[window.group].lower(),
        filetypes=[('MogWatch lists', '*.json'), ('All files', '*.*')])
    if not path:
        return None
    try:
        with open(path, 'rb') as f:
            raw = f.read(MAX_BYTES + 1)
        text = raw.decode('utf-8-sig')
    except (OSError, UnicodeDecodeError):
        window._say('Couldn\'t read that file.', False)
        return None
    ok, message = import_data(window.lists, window.current_char(), window.group, text)
    window._say(message, ok)
    window.refresh()
    return ok


autoloot.EXTRA_SET_BUTTONS.append(add_buttons)


# ------------------------------------------------------------------ phones

class Phone:
    """POST /api/autolists/share: {action: 'export' | 'import', group, char, data}."""

    def __init__(self, lists):
        self.lists = lists

    def post(self, path, body):
        if path != '/api/autolists/share':
            return None
        char = body.get('char') if isinstance(body.get('char'), str) else None
        group = body.get('group')
        if group not in autoloot.GROUPS:
            return 400, {'ok': False, 'error': 'Unknown list.'}
        if body.get('action') == 'export':
            return 200, {'ok': True, 'file': export_data(self.lists, char, group),
                         'name': file_name(self.lists, char, group)}
        if body.get('action') == 'import':
            ok, msg = import_data(self.lists, char, group, body.get('data'))
            reply = {'ok': ok, 'msg': msg, 'error': '' if ok else msg}
            reply.update(self.lists.extra_for(char))
            return (200 if ok else 400), reply
        return 400, {'ok': False, 'error': 'Unknown action.'}
