"""MogWatch viewer: mob facts for the map's aggro rings and the Target
panel (1.10.0).

Reads mogwatch_mobdata.json.gz (built by tools/build_mobdata.py from the
LandSandBoat project's mob data, GPL-3.0; see CREDITS.md). Each mob is found
by its in-game entity ID, so a map dot or your target is matched exactly.

    info(entity_id) -> dict or None:
        family, ecosystem, detects (['Sight', 'Sound', ...]), true (sees
        through Sneak / Invisible), aggressive, links, always (aggressive at
        any level), nm, lmin, lmax, weak / resists ([(element, rank)]),
        immune (['Sleep', 'Bind', ...])
    verdict(info, my_level, known_level=None) -> 'yes' | 'maybe' | 'no' | None
        Would it aggro you at your level? None: it isn't aggressive.
        Mobs that check Too Weak don't aggro.

Nothing here talks to the game: it only reads the data file.
"""
import gzip
import json
import os
import sys
import threading

FILE = 'mogwatch_mobdata.json.gz'
ELEMENT_NAMES = {'fire': 'Fire', 'ice': 'Ice', 'wind': 'Wind', 'earth': 'Earth', 'thunder': 'Thunder',
                 'water': 'Water', 'light': 'Light', 'dark': 'Dark'}
DETECT_NAMES = {'sight': 'Sight', 'hearing': 'Sound', 'magic': 'Magic', 'scent': 'Scent',
                'lowhp': 'Low HP', 'ability': 'Job abilities'}
# Short marks drawn next to a mob's dot on the map.
DETECT_MARKS = {'sight': 'S', 'hearing': 'H', 'magic': 'M', 'scent': 'Sc', 'lowhp': 'B', 'ability': 'A'}
IMMUNE_NAMES = {'sleep': 'Sleep', 'bind': 'Bind', 'gravity': 'Gravity', 'silence': 'Silence',
                'paralyze': 'Paralyze', 'slow': 'Slow', 'poison': 'Poison', 'blind': 'Blind', 'stun': 'Stun',
                'elegy': 'Elegy', 'requiem': 'Requiem', 'petrify': 'Petrify', 'terror': 'Terror'}

_data = None
_lock = threading.Lock()
_cache = {}


def _paths():
    here = os.path.dirname(os.path.abspath(__file__))
    out = [os.path.join(getattr(sys, '_MEIPASS', here), FILE), os.path.join(here, FILE)]
    if getattr(sys, 'frozen', False):
        out.append(os.path.join(os.path.dirname(sys.executable), FILE))
    return out


def load(path=None):
    """The data (loaded once). An empty table when the file is missing."""
    global _data
    with _lock:
        if _data is not None and path is None:
            return _data
        for p in ([path] if path else _paths()):
            try:
                with gzip.open(p, 'rb') as f:
                    _data = json.loads(f.read().decode('utf-8'))
                    _cache.clear()
                    return _data
            except (OSError, ValueError):
                continue
        _data = {'mobs': {}, 'kinds': [], 'families': []}
        return _data


def available():
    return bool(load().get('mobs'))


def _bits(value, names):
    return [n for i, n in enumerate(names) if value & (1 << i)]


def info(entity_id):
    if not isinstance(entity_id, (int, float)) or isinstance(entity_id, bool):
        return None
    entity_id = int(entity_id)
    if entity_id in _cache:
        return _cache[entity_id]
    d = load()
    m = d.get('mobs', {}).get(str(entity_id))
    out = None
    if m:
        ti, lmin, lmax = m
        fi, det, flags, ranks, imm = d['kinds'][ti]
        fam, eco = d['families'][fi]
        elements = d['elements']
        detects = _bits(det, d['detects'])
        out = {
            'family': fam, 'ecosystem': eco,
            'detect_keys': detects,
            'detects': [DETECT_NAMES.get(k, k) for k in detects],
            'aggressive': bool(flags & 1), 'links': bool(flags & 2), 'true': bool(flags & 4),
            'always': bool(flags & 8), 'nm': bool(flags & 16),
            'lmin': lmin, 'lmax': lmax,
            'weak': sorted([(ELEMENT_NAMES[e], r) for e, r in zip(elements, ranks) if r < 0], key=lambda x: x[1]),
            'resists': sorted([(ELEMENT_NAMES[e], r) for e, r in zip(elements, ranks) if r > 0], key=lambda x: -x[1]),
            'immune': [IMMUNE_NAMES.get(k, k) for k in _bits(imm, d['immune'])],
        }
    _cache[entity_id] = out
    return out


def lowest_not_too_weak(my_level):
    t = load().get('notTooWeak') or []
    if not isinstance(my_level, (int, float)) or my_level < 1 or not t:
        return None
    return t[min(int(my_level), len(t) - 1)]


def verdict(mob, my_level, known_level=None):
    """'yes' / 'maybe' / 'no' -- would it aggro you at your level? None when
    it isn't aggressive (or unknown)."""
    if not mob or not mob['aggressive']:
        return None
    if mob['always']:
        return 'yes'
    floor = lowest_not_too_weak(my_level)
    if floor is None:
        return 'maybe'
    if isinstance(known_level, (int, float)) and known_level > 0:
        return 'yes' if known_level >= floor else 'no'
    lo, hi = mob['lmin'] or 0, mob['lmax'] or mob['lmin'] or 0
    if hi and hi < floor:
        return 'no'
    if lo and lo >= floor:
        return 'yes'
    return 'maybe'


def detect_text(mob):
    if not mob or not mob['detects']:
        return ''
    text = ', '.join(mob['detects'])
    return text + (' (true: sees through Sneak and Invisible)' if mob['true'] else '')


def detect_mark(mob):
    """'S', 'H M', 'tS' ... for the map: t = true detection."""
    if not mob:
        return ''
    marks = [DETECT_MARKS.get(k, '') for k in mob['detect_keys'] if k in DETECT_MARKS]
    marks = [m for m in marks if m]
    if not marks:
        return ''
    return ('t' if mob['true'] else '') + ''.join(marks)


VERDICT_TEXT = {'yes': 'would aggro you', 'maybe': 'may aggro you (depends on its level)',
                'no': 'too weak to aggro you'}


def levels_text(mob, known_level=None):
    if isinstance(known_level, (int, float)) and known_level > 0:
        return 'Lv.%d' % known_level
    if not mob or not mob['lmin']:
        return ''
    return 'Lv.%d' % mob['lmin'] if mob['lmin'] == mob['lmax'] else 'Lv.%d-%d' % (mob['lmin'], mob['lmax'])


def map_line(mob, my_level, known_level=None):
    """The extra line for a map dot's hover / tap text."""
    if not mob:
        return ''
    parts = [mob['family']]
    v = verdict(mob, my_level, known_level)
    if not mob['aggressive']:
        parts.append('not aggressive')
    else:
        parts.append('aggressive' + (' at any level' if mob['always'] else ''))
    if mob['detects']:
        parts.append('detects by ' + ', '.join(mob['detects']).lower() + (' (true)' if mob['true'] else ''))
    parts.append('links' if mob['links'] else 'doesn\'t link')
    lv = levels_text(mob, known_level)
    if lv:
        parts.append(lv)
    if v:
        parts.append(VERDICT_TEXT[v])
    return ' · '.join(parts)


def for_phone(mob, my_level, known_level=None):
    """Compact per-dot facts for the phone map: [verdict, mark, links, text]."""
    if not mob:
        return None
    return [verdict(mob, my_level, known_level) or '', detect_mark(mob), 1 if mob['links'] else 0,
            map_line(mob, my_level, known_level)]
