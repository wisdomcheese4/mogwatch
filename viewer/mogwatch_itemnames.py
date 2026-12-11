"""MogWatch viewer: item names and stack sizes, from Windower's own item list.

The recipe lookup searches items by name, and the AH price popup needs to
know if an item stacks. Both come from Windower's res/items.lua (next to
the addons folder; the frame says where the addon is). It's read once, on a
thread, the first time something asks; only id, name and stack size are
kept.

    note_payload(payload)        where Windower is (the frame's addonPath)
    ensure(done=None)            start reading (done() when there)
    ready()
    name(id) / stack(id)
    search(text, limit=40)       [(id, name)] best matches first
"""
import os
import re
import threading

_LINE = re.compile(r'^\s*\[(\d+)\]\s*=\s*\{id=\d+,en="((?:[^"\\]|\\.)*)"(.*)$')
_STACK = re.compile(r'[,{]stack=(\d+)')

_state = {'root': None, 'names': None, 'stack': None, 'loading': False, 'waiting': []}
_lock = threading.Lock()


def note_payload(payload):
    path = payload.get('addonPath') if isinstance(payload, dict) else None
    if not path or _state['root']:
        return
    root = os.path.normpath(os.path.join(str(path), os.pardir, os.pardir))
    if os.path.isfile(os.path.join(root, 'res', 'items.lua')):
        _state['root'] = root


def _guess_root():
    """MogWatch runs from inside Windower (addons/mogwatch, or its dist folder):
    look up from there for res/items.lua."""
    import sys
    for start in (os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.abspath(sys.executable))):
        d = start
        for _ in range(5):
            if os.path.isfile(os.path.join(d, 'res', 'items.lua')):
                return d
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    return None


def set_root(root):
    _state['root'] = root


def ready():
    return _state['names'] is not None


def _read():
    names, stacks = {}, {}
    root = _state['root']
    if root:
        try:
            with open(os.path.join(root, 'res', 'items.lua'), encoding='utf-8', errors='replace') as f:
                for line in f:
                    m = _LINE.match(line)
                    if not m:
                        continue
                    iid = int(m.group(1))
                    names[iid] = m.group(2).replace('\\"', '"')
                    s = _STACK.search(m.group(3))
                    if s:
                        stacks[iid] = int(s.group(1))
        except OSError:
            pass
    return names, stacks


def ensure(done=None):
    with _lock:
        if _state['names'] is not None:
            if done:
                done()
            return True
        if done:
            _state['waiting'].append(done)
        if not _state['root']:
            _state['root'] = _guess_root()
        if _state['loading'] or not _state['root']:
            return False
        _state['loading'] = True

    def work():
        names, stacks = _read()
        with _lock:
            _state['names'], _state['stack'] = (names or None), stacks
            _state['loading'] = False
            waiting, _state['waiting'] = _state['waiting'], []
        for fn in waiting:
            try:
                fn()
            except Exception:
                pass
    threading.Thread(target=work, daemon=True).start()
    return False


def name(iid):
    names = _state['names'] or {}
    return names.get(iid)


def stack(iid):
    return (_state['stack'] or {}).get(iid)


def search(text, limit=40):
    q = (text or '').strip().lower()
    names = _state['names'] or {}
    if not q:
        return []
    words = q.split()
    hits = []
    for iid, n in names.items():
        low = n.lower()
        if all(w in low for w in words):
            hits.append((0 if low == q else 1 if low.startswith(q) else 2, len(n), n, iid))
    hits.sort()
    seen, out = set(), []
    for _rank, _len, n, iid in hits:
        if n in seen:           # the same name twice (an older copy of the item): keep the first
            continue
        seen.add(n)
        out.append((iid, n))
        if len(out) >= limit:
            break
    return out
