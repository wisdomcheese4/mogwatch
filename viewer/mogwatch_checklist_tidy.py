"""MogWatch viewer: Checklist tidy-up (1.12.0), applied to every list before it's shown.

    strata(items)        Voidwatch strata: the game takes the lower stratum key items away
                         once you get a higher one, so every stratum below the highest one
                         you have (in the same colour) counts as done.
    obtainable(spells)   Trusts: leaves out the Unity Concord ones ("(UC)") and the special
                         ones only handed to everyone for a limited time (BG-Wiki's trust
                         pages list when: Cornelia, Matsui-P, Fujito-PD).
    once(areas)          Key items: each name only once (the game's key item list repeats
                         some, e.g. voidstone six times): the first one stays where it is,
                         counted as owned if any copy is. Not used for quests or missions:
                         ones that share a name there are different quests (each nation's own).
"""
import re

LIMITED_TRUSTS = {'cornelia', 'matsui-p', 'fujito-pd'}

_STRATUM = re.compile(r'^(\w+) stratum abyssite(?: ([IVX]+))?$', re.I)
_ROMAN = {'I': 1, 'V': 5, 'X': 10}
_RANK = {'done': 3, 'prog': 2, 'todo': 1, 'unk': 0}


def roman(text):
    n, last = 0, 0
    for ch in reversed(text.upper()):
        v = _ROMAN.get(ch, 0)
        n, last = (n - v, last) if v < last else (n + v, v)
    return n


def stratum(name):
    """(colour, tier) for a stratum abyssite key item, or None."""
    m = _STRATUM.match((name or '').strip())
    return (m.group(1).lower(), roman(m.group(2)) if m.group(2) else 1) if m else None


def strata(items):
    """Marks every stratum below the highest one owned (same colour) as done. Changes the items in place."""
    best = {}
    for i in items:
        s = stratum(i['name'])
        if s and i['status'] == 'done' and s[1] > best.get(s[0], (0, ''))[0]:
            best[s[0]] = (s[1], i['name'])
    for i in items:
        s = stratum(i['name'])
        if s and i['status'] != 'done' and s[1] < best.get(s[0], (0, ''))[0]:
            i['status'] = 'done'
            i['detail'] = 'Counted as done: you have %s' % best[s[0]][1]
    return items


def obtainable(name):
    n = (name or '').strip().lower()
    return not n.endswith('(uc)') and n not in LIMITED_TRUSTS


def _key(name):
    return (name or '').lstrip('♪').strip().lower()


def once(areas):
    """The areas with each item name kept only once in the whole section (areas with nothing left are dropped)."""
    first = {}
    out = []
    for a in areas:
        items = []
        for i in a['items']:
            k = _key(i['name'])
            keep = first.get(k)
            if keep is None:
                keep = first[k] = dict(i)
                items.append(keep)
            elif _RANK.get(i['status'], 0) > _RANK.get(keep['status'], 0):
                keep['status'] = i['status']
                if i.get('detail'):
                    keep['detail'] = i['detail']
        if items or not a['items']:
            out.append(dict(a, items=items))
    return out
