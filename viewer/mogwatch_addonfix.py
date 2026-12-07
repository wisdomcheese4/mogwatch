"""MogWatch viewer: making sure the Windower addon has every file it needs.

An update has to leave the addon whole, whatever version it came from. Two
ways it can end up short of files:

  * An update from MogWatch 1.3.0, whose updater only replaced mogwatch.lua.
    The new mogwatch.lua then waits in game for its module files, and this
    MogWatch (which carries them) adds them. It has to find the addon
    first, and Windower can be anywhere (D:\\FINAL FANTASY XI\\Windower...).
    Three ways, all used:
      - the waiting mogwatch.lua tells MogWatch its folder: a short message
        to MogWatch on this PC (127.0.0.1 only; anything from elsewhere is
        ignored), every few seconds while it waits;
      - a quick search of each drive for a Windower folder with
        addons\\mogwatch in it (a few folders deep, and deeper only inside
        folders named like FINAL FANTASY, PlayOnline, Square Enix or FFXI);
      - the folders MogWatch already knew (saved, running Windower, usual
        places).
    MogWatch keeps checking for as long as it's open.
  * Anything going wrong while files are written: check() lists what's
    missing or wrong, so the updater can put it right or say so clearly.

    WAITING_TAG                     what the waiting addon's message starts with
    parse_waiting(data, address)    -> addon folder, or None
    note_waiting(folder) / waiting_folders()
    search_drives(roots=None, budget=4.0) -> [addons\\mogwatch folders]
    required_files(main_lua)        -> ['mogwatch.lua', 'modules/text.lua', ...]
    check(folder, version, expected=None) -> [(file, problem)]
"""
import os
import re
import string
import sys
import threading
import time

WAITING_TAG = b'MOGWATCH-WAITING'
SEP = b'\x1f'
MAX_WAITING = 8
_lock = threading.Lock()
_waiting = []

MODULE_LIST = re.compile(rb'local MODULES = \{(.*?)\}', re.S)
ADDON_VERSION = re.compile(rb"_addon\.version = '([^']*)'")
MODULE_VERSION = re.compile(rb"return \{ version = '([^']*)'")


# ---------------------------------------------------------------- the waiting addon's message

def _is_this_pc(address):
    host = address[0] if isinstance(address, (tuple, list)) and address else address
    return isinstance(host, str) and (host.startswith('127.') or host in ('::1', 'localhost'))


def _decode_path(raw):
    for codec in ('utf-8', 'mbcs' if sys.platform == 'win32' else 'latin-1', 'latin-1'):
        try:
            return raw.decode(codec)
        except (UnicodeDecodeError, LookupError):
            continue
    return None


def parse_waiting(data, address):
    """The addon folder from a waiting mogwatch.lua's message
    (MOGWATCH-WAITING <version> <folder>), or None: not that message, not
    from this PC, or not an addons\\mogwatch folder with a mogwatch.lua."""
    if not isinstance(data, (bytes, bytearray)) or not data.startswith(WAITING_TAG + SEP):
        return None
    if not _is_this_pc(address) or len(data) > 1024:
        return None
    parts = bytes(data).split(SEP)
    if len(parts) < 3:
        return None
    folder = _decode_path(parts[2])
    if not folder or not os.path.isabs(folder):
        return None
    folder = os.path.normpath(folder)
    if (os.path.basename(folder).lower() != 'mogwatch'
            or os.path.basename(os.path.dirname(folder)).lower() != 'addons'
            or not os.path.isfile(os.path.join(folder, 'mogwatch.lua'))):
        return None
    return folder


def note_waiting(folder):
    """Remembers a folder a waiting addon reported (the newest few)."""
    if not folder:
        return
    key = os.path.normcase(folder)
    with _lock:
        _waiting[:] = [f for f in _waiting if os.path.normcase(f) != key][-(MAX_WAITING - 1):] + [folder]


def waiting_folders():
    with _lock:
        return list(_waiting)


# ---------------------------------------------------------------- searching the drives

SKIP = {'windows', '$recycle.bin', 'system volume information', 'recovery', 'perflogs', 'programdata',
        'users', 'appdata', 'node_modules', '$windows.~bt', '$windows.~ws', 'msocache', 'config.msi'}
DEEPER = ('final fantasy', 'ffxi', 'playonline', 'square enix', 'squareenix', 'squaresoft')


def fixed_drives():
    """C:\\, D:\\... the local hard drives (not DVD or network drives)."""
    if sys.platform != 'win32':
        return ['/']
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        mask = kernel32.GetLogicalDrives()
        out = []
        for i, letter in enumerate(string.ascii_uppercase):
            if mask & (1 << i):
                root = letter + ':\\'
                if kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) == 3:     # DRIVE_FIXED
                    out.append(root)
        return out
    except Exception:
        return [d + ':\\' for d in 'CDEFGH' if os.path.isdir(d + ':\\')]


def user_folders():
    home = os.path.expanduser('~')
    return [os.path.join(home, name) for name in ('Documents', 'Desktop', 'Downloads', 'Games')]


def _subfolders(path):
    try:
        with os.scandir(path) as it:
            return [(e.name, e.path) for e in it if e.is_dir(follow_symlinks=False)]
    except OSError:
        return []


def search_drives(roots=None, depth=3, budget=4.0):
    """addons\\mogwatch folders (with a mogwatch.lua) under a Windower
    folder up to `depth` folders down from each root (each fixed drive and
    the user's Documents, Desktop, Downloads and Games), two more inside
    folders named like FINAL FANTASY / PlayOnline / Square Enix / FFXI.
    Stops after `budget` seconds."""
    if roots is None:
        roots = [(r, depth) for r in fixed_drives()] + [(r, 2) for r in user_folders()]
    else:
        roots = [(r, depth) for r in roots]
    end = time.monotonic() + budget
    found, seen = [], set()
    queue = list(roots)
    while queue and time.monotonic() < end:
        path, left = queue.pop(0)
        for name, sub in _subfolders(path):
            low = name.lower()
            if low in SKIP or low.startswith('$'):
                continue
            if low.startswith('windower'):
                candidate = os.path.join(sub, 'addons', 'mogwatch')
                key = os.path.normcase(candidate)
                if key not in seen and os.path.isfile(os.path.join(candidate, 'mogwatch.lua')):
                    seen.add(key)
                    found.append(candidate)
                continue
            more = left - 1
            if any(low.startswith(d) for d in DEEPER):
                more = max(more, 2)
            if more > 0:
                queue.append((sub, more))
    return found


# ---------------------------------------------------------------- what the addon needs

def addon_version(main_lua):
    m = ADDON_VERSION.search(main_lua or b'')
    return m.group(1).decode('ascii', 'replace') if m else None


def module_names(main_lua):
    m = MODULE_LIST.search(main_lua or b'')
    return [n.decode('ascii') for n in re.findall(rb"'([a-z0-9_]+)'", m.group(1))] if m else []


def required_files(main_lua):
    """Every file the addon can't start without: mogwatch.lua and each
    module it loads."""
    return ['mogwatch.lua'] + ['modules/%s.lua' % n for n in module_names(main_lua)]


def check(folder, version, expected=None):
    """What's wrong with an addon folder for this version: [(file, problem)],
    empty when it's whole. Checks mogwatch.lua and every module it loads
    are there and carry `version`; with `expected` ({'modules/x.lua': bytes,
    'CREDITS.md': bytes...}), also that each of those files is there with
    exactly that content."""
    problems = []
    try:
        with open(os.path.join(folder, 'mogwatch.lua'), 'rb') as f:
            main = f.read()
    except OSError:
        return [('mogwatch.lua', 'missing')]
    got = addon_version(main)
    if got != version:
        problems.append(('mogwatch.lua', 'is version %s, not %s' % (got or '?', version)))
    for rel in required_files(main)[1:]:
        try:
            with open(os.path.join(folder, *rel.split('/')), 'rb') as f:
                head = f.read(4096)
        except OSError:
            problems.append((rel, 'missing'))
            continue
        m = MODULE_VERSION.search(head)
        v = m.group(1).decode('ascii', 'replace') if m else None
        if v != version:
            problems.append((rel, 'is version %s, not %s' % (v or '?', version)))
    for rel, data in sorted((expected or {}).items()):
        if any(rel == p for p, _ in problems):
            continue
        try:
            with open(os.path.join(folder, *rel.split('/')), 'rb') as f:
                same = f.read() == data
        except OSError:
            problems.append((rel, 'missing'))
            continue
        if not same:
            problems.append((rel, 'is not the new version'))
    return problems


def describe(problems, limit=6):
    """'modules/text.lua (missing), mogwatch.lua (is version 1.3.0, not 1.5.0)'."""
    shown = ['%s (%s)' % (f, p) for f, p in problems[:limit]]
    if len(problems) > limit:
        shown.append('and %d more' % (len(problems) - limit))
    return ', '.join(shown)
