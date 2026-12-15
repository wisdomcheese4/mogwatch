"""MogWatch viewer: map pins (1.10.0, PC and phone).

Drop a pin with a note anywhere on the map: right-click the map on the PC
(Drop a pin here...), or press and hold it on a phone. Pins are kept per
zone on this PC, so every character and every phone sees the same ones,
and they come back whenever you're in that zone. Right-click (or press and
hold) near a pin to change its note or remove it.

Kept in the settings file: {'mapPins': {zone id: [{'id', 'x', 'y', 'z',
'note'}, ...]}}, world coordinates like the map dots. Nothing goes to the game.
"""
import itertools
import threading
import time
import tkinter as tk

import mogwatch_dialogs as dialogs
import mogwatch_gamecmd as gamecmd

SETTING = 'mapPins'
MAX_PER_ZONE = 100
NOTE_LEN = 80
PIN_COLOR = '#ff4fa3'
NEAR_PX = 12


def clean_note(note):
    return ' '.join(gamecmd.clean(str(note or '')).split())[:NOTE_LEN]


class Pins:
    """The pins, shared by the PC map and phones (server threads)."""

    def __init__(self, load_settings, save_settings):
        self.load_settings, self.save_settings = load_settings, save_settings
        self._lock = threading.Lock()
        self._ids = itertools.count(int(time.time() * 1000) % 10 ** 9)
        self.rev = 0
        self._zones = None

    def _all(self):
        if self._zones is None:
            raw = self.load_settings().get(SETTING)
            zones = {}
            for z, pins in (raw.items() if isinstance(raw, dict) else []):
                good = []
                for p in pins if isinstance(pins, list) else []:
                    if (isinstance(p, dict) and isinstance(p.get('x'), (int, float))
                            and isinstance(p.get('y'), (int, float))):
                        good.append({'id': str(p.get('id') or next(self._ids)), 'x': float(p['x']),
                                     'y': float(p['y']),
                                     'z': float(p['z']) if isinstance(p.get('z'), (int, float)) else None,
                                     'map': int(p['map']) if isinstance(p.get('map'), int) else None,
                                     'note': clean_note(p.get('note'))})
                if good:
                    zones[str(z)] = good
            self._zones = zones
        return self._zones

    def _save(self):
        s = self.load_settings()
        s[SETTING] = self._zones
        self.save_settings(s)
        self.rev += 1

    def for_zone(self, zone_id):
        if zone_id is None:
            return []
        with self._lock:
            return [dict(p) for p in self._all().get(str(int(zone_id)), [])]

    def add(self, zone_id, x, y, z, note, map_num=None):
        if zone_id is None or not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            return False, 'No map position here.'
        note = clean_note(note)
        if not note:
            return False, 'Type a note for the pin.'
        with self._lock:
            pins = self._all().setdefault(str(int(zone_id)), [])
            if len(pins) >= MAX_PER_ZONE:
                return False, 'This zone has %d pins already; remove one first.' % MAX_PER_ZONE
            pins.append({'id': str(next(self._ids)), 'x': round(float(x), 2), 'y': round(float(y), 2),
                         'z': round(float(z), 2) if isinstance(z, (int, float)) else None,
                         'map': int(map_num) if isinstance(map_num, int) else None, 'note': note})
            self._save()
        return True, 'Pin dropped.'

    def edit(self, zone_id, pin_id, note):
        note = clean_note(note)
        if not note:
            return False, 'Type a note for the pin.'
        with self._lock:
            for p in self._all().get(str(zone_id), []):
                if p['id'] == str(pin_id):
                    p['note'] = note
                    self._save()
                    return True, 'Note changed.'
        return False, 'That pin is gone.'

    def remove(self, zone_id, pin_id):
        with self._lock:
            pins = self._all().get(str(zone_id), [])
            keep = [p for p in pins if p['id'] != str(pin_id)]
            if len(keep) == len(pins):
                return False, 'That pin is gone.'
            if keep:
                self._all()[str(zone_id)] = keep
            else:
                self._all().pop(str(zone_id), None)
            self._save()
        return True, 'Pin removed.'

    # -- phones ---------------------------------------------------------------

    def extra_for(self, payload):
        zone = ((payload or {}).get('player') or {}).get('zoneId')
        zone = int(zone) if isinstance(zone, (int, float)) else None
        return {'pins': {'zone': zone, 'list': self.for_zone(zone)}}

    def post(self, path, body):
        """POST /api/pins {action: add|edit|remove, zone, x, y, z, note, id}."""
        if path != '/api/pins':
            return None
        try:
            zone = int(body.get('zone'))
        except (TypeError, ValueError):
            return 400, {'ok': False, 'error': 'No zone.'}
        action = body.get('action')

        def num(k):
            v = body.get(k)
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        if action == 'add':
            m = num('map')
            ok, msg = self.add(zone, num('x'), num('y'), None, body.get('note'), int(m) if m is not None else None)
        elif action == 'edit':
            ok, msg = self.edit(zone, body.get('id'), body.get('note'))
        elif action == 'remove':
            ok, msg = self.remove(zone, body.get('id'))
        else:
            return 400, {'ok': False, 'error': 'Unknown action.'}
        return (200 if ok else 400), {'ok': ok, 'error': '' if ok else msg, 'msg': msg}


def draw_pin(canvas, px, py, color=PIN_COLOR):
    """A map pin: a round head on a short stem, its point on the spot."""
    canvas.create_line(px, py, px, py - 10, fill='#1a1a1a', width=3)
    canvas.create_line(px, py, px, py - 10, fill='white', width=1.5)
    canvas.create_oval(px - 5, py - 17, px + 5, py - 7, fill=color, outline='white', width=1.5)


def install(view, pins):
    """Pins on a MapView: drawn on top, with notes; right-click to add, edit, remove."""
    def drawn(v, P, on_this_map):
        entry = v._current_map_entry()
        num = entry['num'] if entry else None
        for p in pins.for_zone(v._zone_id):
            # dropped on a floor's map: shown on that map; else by map.ini's boxes
            if p.get('map') is not None and num is not None and len({m['num'] for m in v._available_maps}) > 1:
                if p['map'] != num:
                    continue
            elif not on_this_map(p['x'], p['y'], p.get('z')):
                continue
            px, py = P(p['x'], p['y'])
            draw_pin(v.canvas, px, py)
            short = p['note'] if len(p['note']) <= 24 else p['note'][:23] + '…'
            v.canvas.create_text(px + 8, py - 12, text=short, anchor='w', fill='white',
                                 font=('Segoe UI', 8, 'bold'))
            v._drawn_dots.append((px, py - 12, '📍 ' + p['note']))
    view.after_dots_hooks.append(drawn)

    def near(v, cx, cy):
        best = None
        t = v._transform_now
        if not t:
            return None
        ax, bx, ay, by, sx, sy = t
        for p in pins.for_zone(v._zone_id):
            px, py = (ax * p['x'] + bx) * sx, (ay * p['y'] + by) * sy
            d = min(abs(px - cx) + abs(py - cy), abs(px - cx) + abs(py - 12 - cy))
            if d <= NEAR_PX * 2 and (best is None or d < best[0]):
                best = (d, p)
        return best[1] if best else None

    def menu_hook(v, menu, x, y, z, canvas_xy):
        if v._zone_id is None:
            return
        zone = v._zone_id
        p = near(v, *canvas_xy)
        if p is not None:
            def edit():
                note = dialogs.ask_string(v, 'Map pin', 'Note for this pin:', initial=p['note'])
                if note is not None:
                    ok, msg = pins.edit(zone, p['id'], note)
                    if not ok:
                        dialogs.show_error(v, 'Map pin', msg)
                    v._draw()

            def remove():
                if dialogs.ask_yes_no(v, 'Map pin', 'Remove the pin "%s"?' % p['note'], yes='Remove', no='Keep it'):
                    pins.remove(zone, p['id'])
                    v._draw()
            menu.add_command(label='Change pin note...', command=edit)
            menu.add_command(label='Remove pin', command=remove)
            menu.add_separator()

        def add():
            note = dialogs.ask_string(v, 'Map pin', 'Note for the pin (e.g. "Ix\'Aern camp", "??? here"):')
            if note is None:
                return
            entry = v._current_map_entry()
            ok, msg = pins.add(zone, x, y, None, note, entry['num'] if entry else None)
            if not ok:
                dialogs.show_error(v, 'Map pin', msg)
            v._draw()
        menu.add_command(label='Drop a pin here...', command=add)
    view.menu_hooks.append(menu_hook)

    key = getattr(view, 'key_box', None)
    if key is not None:
        tk.Label(key, text='📍 pin: right-click the map', bg=key.cget('bg'), fg=PIN_COLOR, anchor='w',
                 font=('Segoe UI', 8)).pack(fill='x', padx=8)
