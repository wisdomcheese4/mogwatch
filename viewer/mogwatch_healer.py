"""
MogWatch healer view
--------------------
Everyone in your party with their HP and the status ailments on them,
each with the spell that removes it. Used by the
PC window and, through the phone server, by the phone page, so both show
the same thing.

No tkinter here, so it can be tested on its own.
"""

import math

CAST_RANGE = 20.8   # yalms; -na spells and Cure reach about this far

# Status ailment (as the game names it, any case) -> what removes it.
_NA = {
    'poison': 'Poisona',
    'paralysis': 'Paralyna',
    'paralyze': 'Paralyna',
    'blindness': 'Blindna',
    'blind': 'Blindna',
    'silence': 'Silena',
    'petrification': 'Stona',
    'petrify': 'Stona',
    'gradual petrification': 'Stona',
    'disease': 'Viruna',
    'plague': 'Viruna',
    'curse': 'Cursna',
    'curse ii': 'Cursna',
    'zombie': 'Cursna',
    'doom': 'Cursna',
    'bane': 'Cursna',
}
_ERASE = {
    'dia', 'dia ii', 'dia iii', 'bio', 'bio ii', 'bio iii', 'slow', 'weight', 'gravity',
    'bind', 'elegy', 'requiem', 'threnody', 'burn', 'choke', 'frost', 'rasp', 'shock',
    'drown', 'addle', 'flash', 'helix', 'kaustra', 'nocturne', 'inhibit tp',
}
# Ailments no spell removes; a hint instead.
_HINT = {
    'sleep': 'wake with damage',
    'sleep ii': 'wake with damage',
    'lullaby': 'wake with damage',
    'nightmare': 'wake with damage',
    'charm': 'wears off',
    'charm ii': 'wears off',
}


def cure_for(name):
    """(spell, kind) for a status ailment: kind is 'na' (a -na spell),
    'erase', 'hint' (no spell; spell is a hint) or None when unknown."""
    n = (name or '').strip().lower()
    if not n:
        return None, None
    if n in _NA:
        return _NA[n], 'na'
    if n in _ERASE or n.endswith(' down'):
        return 'Erase', 'erase'
    if n in _HINT:
        return _HINT[n], 'hint'
    return None, None


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _distance(me, m):
    if me is m:
        return 0.0
    if m.get('zoneId') != me.get('zoneId'):
        return None
    xs = (me.get('locationX'), me.get('locationY'), m.get('locationX'), m.get('locationY'))
    if not all(_num(v) for v in xs):
        return None
    return math.hypot(xs[2] - xs[0], xs[3] - xs[1])


def _row(me, m):
    hpp = m.get('hpp')
    if not _num(hpp):
        mx, cur = m.get('maxHp'), m.get('currentHp')
        hpp = round(cur * 100 / mx) if _num(mx) and mx and _num(cur) else 0
    mpp = m.get('mpp')
    if not _num(mpp):
        mx, cur = m.get('maxMp'), m.get('currentMp')
        mpp = round(cur * 100 / mx) if _num(mx) and mx and _num(cur) else None
    away = me.get('zoneId') is not None and m.get('zoneId') not in (None, 0, me.get('zoneId'))
    dist = None if away else _distance(me, m)
    ails = []
    for b in m.get('activeBuffs') or []:
        if not isinstance(b, dict):
            continue
        name = b.get('name') or ''
        spell, kind = cure_for(name)
        if b.get('harmful') or kind:
            ails.append({'name': name or '#%s' % b.get('id'), 'spell': spell, 'kind': kind})
    order = {'na': 0, 'erase': 1, 'hint': 2, None: 3}
    ails.sort(key=lambda a: order[a['kind']])
    job = m.get('job') or ''
    if m.get('subjob'):
        job += '/' + m['subjob']
    return {
        'name': m.get('name') or '?', 'job': job,
        'hp': m.get('currentHp'), 'maxHp': m.get('maxHp'), 'hpp': int(max(0, min(100, hpp))),
        'mpp': None if mpp is None else int(max(0, min(100, mpp))),
        'tp': m.get('tp'), 'trust': bool(m.get('trust')),
        'away': bool(away), 'dist': None if dist is None else round(dist, 1),
        'far': dist is not None and dist > CAST_RANGE,
        'ails': ails,
    }


def healer_rows(payload):
    """Rows for the healer view: your party, you first. (The game doesn't
    send status effects for the other alliance parties, so they're left out.)"""
    payload = payload or {}
    me = payload.get('player') or {}
    rows = []
    party = [m for m in (payload.get('partyMembers') or []) if isinstance(m, dict)]
    if not party and me:
        party = [me]
    return [_row(me, m) for m in party]


def esuna_hint(rows):
    """A -na ailment two or more of your party share (Esuna/Afflatus Misery
    removes it from everyone in range at once), or None."""
    seen = {}
    for r in rows:
        if r['far'] or r['away']:
            continue
        for a in r['ails']:
            if a['kind'] == 'na':
                seen.setdefault(a['name'].lower(), set()).add(r['name'])
    best = max(seen.items(), key=lambda kv: len(kv[1]), default=None)
    if best and len(best[1]) >= 2:
        return {'ail': best[0], 'who': sorted(best[1])}
    return None
