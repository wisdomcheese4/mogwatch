"""MogWatch: KO watch in the Healer view (1.11.0), PC and phone.

A party member who is KO'd (0 HP, in your zone) moves to the top of the
Healer view in red, with how long they've been down and the Raise to use:

    Rhaek   KO'd 1:42  →  Raise II

The Raise is the strongest one you can cast right now (the addon works it
out from your jobs, levels and the spells you've learned: modules/kowatch.lua,
the frame's 'kow'); when you can't raise, it just says Raise.

"Down for" counts from when MogWatch first saw them at 0 HP. It's worked out
here, so the PC window and the phone show the same thing: install() wraps
mogwatch_healer.healer_rows, which both use. No tkinter here.
"""
import time

import mogwatch_healer as healer

KO_COLOR = '#ff4d4d'
FORGET_AFTER = 600          # seconds: someone not seen KO'd for this long starts fresh

_down_since = {}            # name -> when MogWatch first saw them KO'd
_last_seen = {}             # name -> when they were last seen KO'd


def down_text(secs):
    secs = max(0, int(secs))
    h, rest = divmod(secs, 3600)
    m, s = divmod(rest, 60)
    return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_ko(row, member=None):
    """KO'd: 0 HP in your zone. With the member's own data, the game must
    really have said 0 (not just nothing yet)."""
    if row.get('hpp') != 0 or row.get('away') or (row.get('hp') or 0):
        return False
    if member is None:
        return True
    if _num(member.get('hpp')):
        return member['hpp'] == 0
    return _num(member.get('maxHp')) and member['maxHp'] > 0 and member.get('currentHp') == 0


def mark(rows, payload, now=None):
    """Adds KO watch to healer rows (in place) and moves the KO'd to the top.
    Returns the rows."""
    now = time.time() if now is None else now
    kow = (payload or {}).get('kow') if isinstance(payload, dict) else None
    spell = kow.get('r') if isinstance(kow, dict) and kow.get('r') else None
    members = {}
    for m in ((payload or {}).get('partyMembers') or []) if isinstance(payload, dict) else []:
        if isinstance(m, dict) and m.get('name'):
            members[m['name']] = m
    if not members and isinstance((payload or {}).get('player'), dict):
        members[payload['player'].get('name')] = payload['player']
    for r in rows:
        name = r.get('name') or '?'
        if is_ko(r, members.get(name)):
            if name not in _down_since or now - _last_seen.get(name, now) > FORGET_AFTER:
                _down_since[name] = now
            _last_seen[name] = now
            r['ko'] = True
            r['downFor'] = int(now - _down_since[name])
            r['raise'] = spell
            r['ails'] = [{'name': 'KO\'d %s' % down_text(r['downFor']), 'spell': spell or 'Raise', 'kind': 'ko'}] + \
                [a for a in r.get('ails') or [] if a.get('kind') != 'ko']
        else:
            _down_since.pop(name, None)
            _last_seen.pop(name, None)
    rows.sort(key=lambda r: 0 if r.get('ko') else 1)       # stable: everyone else keeps their order
    return rows


def install():
    """Makes healer.healer_rows (PC and phone) include KO watch. Once."""
    if getattr(healer.healer_rows, 'ko_watch', False):
        return
    plain = healer.healer_rows

    def healer_rows(payload):
        return mark(plain(payload), payload)

    healer_rows.ko_watch = True
    healer.healer_rows = healer_rows


def summary_bits(rows):
    """['1 KO\'d'] for the Healer view's summary line."""
    n = sum(1 for r in rows if r.get('ko'))
    return ['%d KO\'d' % n] if n else []
