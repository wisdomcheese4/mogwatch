"""MogWatch viewer: aggro on the map (1.10.0, PC and phone).

Each mob dot shows how that mob detects you and whether it would aggro you
at your level, from the mob facts in mogwatch_mobinfo.py:

  - a red ring: aggressive, and it doesn't check Too Weak to you, so it
    would aggro you
  - a dashed amber ring: aggressive, but whether it checks Too Weak depends
    on its level (a range in that spot); widescan levels settle it
  - no ring: not aggressive, or too weak to aggro you
  - small letters by the dot: how it detects you. S sight, H sound
    (hearing), M magic, Sc scent, B low HP (blood), A job abilities;
    a leading t means true detection (sees through Sneak and Invisible).
    A trailing + means it links (others of its kind join in).

Hovering a dot (tapping on a phone) adds a line with the family, aggressive
or not, how it detects, whether it links, its level and the verdict.
Map > Options > Aggro rings and marks turns it all off and on.

Only reads the map's own data and the facts file: nothing is sent to the game.
"""
import tkinter as tk

import mogwatch_mobinfo as mobinfo

RING = {'yes': '#ff5252', 'maybe': '#ffb74d'}
MARK_COLOR = {'yes': '#ffb3b3', 'maybe': '#ffd9a0', 'no': '#b0b8cc', '': '#b0b8cc'}
SETTING = 'mapAggro'
STATE = {'on': True}           # the Options switch, for the phone map too


def my_level(payload):
    p = (payload or {}).get('player') or {}
    lv = p.get('level')
    return lv if isinstance(lv, (int, float)) and lv > 0 else None


def scanned_levels(payload):
    """Map index -> level from the last widescan."""
    ws = (payload or {}).get('widescan') or {}
    out = {}
    for e in ws.get('d') or []:
        if isinstance(e, dict) and e.get('i') is not None and isinstance(e.get('l'), (int, float)) and e['l'] > 0:
            out[e['i']] = e['l']
    return out


def mark_text(mob):
    return mobinfo.detect_mark(mob) + ('+' if mob and mob['links'] else '')


def install(view, load_settings, save_settings):
    """Adds the rings, marks, tooltip line and the Options toggle to a MapView."""
    on = tk.BooleanVar(value=load_settings().get(SETTING, True) is not False)
    STATE['on'] = bool(on.get())

    def toggled():
        STATE['on'] = bool(on.get())
        s = load_settings()
        s[SETTING] = bool(on.get())
        save_settings(s)
        view._draw()
    view.options_menu.insert_checkbutton(0, label='Aggro rings and marks', variable=on, command=toggled)
    cache = {'payload': None, 'levels': {}}

    def hook(v, d, px, py):
        if d.get('t') != 'mob' or not on.get():
            return ''
        mob = mobinfo.info(d.get('id'))
        if not mob:
            return ''
        payload = getattr(v, '_last_payload', None)
        if cache['payload'] is not payload:
            cache['payload'], cache['levels'] = payload, scanned_levels(payload)
        known = cache['levels'].get(d.get('i'))
        verdict = mobinfo.verdict(mob, my_level(payload), known)
        c = v.canvas
        if verdict in RING:
            c.create_oval(px - 7, py - 7, px + 7, py + 7, outline=RING[verdict], width=2,
                          dash=(3, 2) if verdict == 'maybe' else None)
        mark = mark_text(mob)
        if mark:
            c.create_text(px + 6, py + 5, text=mark, anchor='nw', fill=MARK_COLOR.get(verdict or ''),
                          font=('Segoe UI', 7, 'bold'))
        return mobinfo.map_line(mob, my_level(payload), known)
    view.dot_hooks.append(hook)

    key = getattr(view, 'key_box', None)
    if key is not None:
        bg = key.cget('bg')
        for text, color in (('◯ would aggro you (dashed: may)', RING['yes']),
                            ('S sight H sound M magic, t true, + links', MARK_COLOR['no'])):
            tk.Label(key, text=text, bg=bg, fg=color, anchor='w', font=('Segoe UI', 8)).pack(fill='x', padx=8)
    return on


def phone_extra(payload, enabled=None):
    """For the phone map: {dot key: [verdict, mark, links, text]} for mob dots."""
    if enabled is None:
        enabled = STATE['on']
    if not enabled or not mobinfo.available():
        return {}
    lv, levels, out = my_level(payload), scanned_levels(payload), {}
    for d in (payload or {}).get('mapDots') or []:
        if not isinstance(d, dict) or d.get('t') != 'mob':
            continue
        mob = mobinfo.info(d.get('id'))
        if not mob:
            continue
        k = str(d['i']) if d.get('i') is not None else 'id%s' % d.get('id')
        row = mobinfo.for_phone(mob, lv, levels.get(d.get('i')))
        row[1] = mark_text(mob)
        out[k] = row
    return out
