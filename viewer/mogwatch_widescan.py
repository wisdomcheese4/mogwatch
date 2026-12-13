"""MogWatch viewer: the Widescan button on the map, and the results list.

Press Widescan and the game does one widescan, the same as its own Widescan
menu (addon: modules/widescancmd.lua). The results show on the map as rings
(as before), and in a list over the map (press List): name, hex ID, level and how far away,
nearest first, with a box to narrow it down by name. It never scans again on its own. Sending the scan is a
game command (needs game commands on and the PIN); the list also shows
scans you do in the game yourself.
"""
import math
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_rows as rows_ui
import mogwatch_fontsize as fontsize
import mogwatch_hexid as hexid

gamecmd.EXTRA_CHECKS['widescan'] = lambda args: None

KINDS = {0: 'Other', 1: 'Friendly', 2: 'Enemy'}
ENEMY = '#ff8080'           # enemies' names in the list


hex_id = hexid.hex_id      # a mob's hex ID, like 0C7 (mogwatch_hexid.py)


def rows(ws, me, query=''):
    """The results as [(name, level, distance or None, kind, entry)],
    nearest first. me: (x, y) or None."""
    out = []
    q = (query or '').strip().lower()
    for e in (ws or {}).get('d') or []:
        if not isinstance(e, dict):
            continue
        name = str(e.get('n') or '?')
        if q and q not in name.lower():
            continue
        dist = None
        if me and isinstance(e.get('x'), (int, float)) and isinstance(e.get('y'), (int, float)):
            dist = math.hypot(e['x'] - me[0], e['y'] - me[1])
        lvl = e.get('l') if isinstance(e.get('l'), (int, float)) and e.get('l') > 0 else None
        out.append((name, lvl, dist, KINDS.get(e.get('k'), ''), e))
    out.sort(key=lambda r: (r[2] is None, r[2] or 0, r[0].lower()))
    return out


def message_line(map_view):
    """The line under the map's buttons where game command answers show
    (one per map, made the first time it's asked for)."""
    line = getattr(map_view, 'cmd_result', None)
    if line is not None:
        return line
    top = map_view.options_btn.master
    row = tk.Frame(top.master, bg=gamecmd.THEME['BG'], height=fontsize.px(16))
    row.pack(fill='x', padx=8, pady=(0, 2), after=top)
    row.pack_propagate(False)      # the same height empty or not: the map doesn't move either
    line = gamecmd.ResultLabel(row, None)
    line.pack(side='right', fill='y')
    map_view.cmd_result = line
    return line


def attach(map_view, cmds, current_char, open_settings):
    """Adds the Widescan button to the map's top row and the results list
    over the map."""
    th = gamecmd.THEME
    top = map_view.options_btn.master
    state = {'ws': None, 'me': None, 'shown': False, 'sig': None, 'asked': 0}

    panel = tk.Frame(map_view.canvas.master, bg=th['PANEL_BG'], highlightthickness=1,
                     highlightbackground=th['GOLD'])
    head = tk.Frame(panel, bg=th['PANEL_BG'])
    head.pack(fill='x', padx=6, pady=(4, 2))
    title = tk.Label(head, text='WIDESCAN', bg=th['PANEL_BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 8, 'bold'))
    title.pack(side='left')
    tk.Button(head, text='✕', command=lambda: show(False), bg=th['PANEL_BG'], fg=th['MUTED'], bd=0,
              activebackground=th['PANEL_BG'], cursor='hand2', font=(th['FONT'], 9)).pack(side='right')
    query = tk.StringVar()
    find = ttk.Entry(panel, textvariable=query, width=24)
    find.pack(fill='x', padx=6, pady=(0, 4))
    # Listed like the phone: the name (enemies in red), the level, and how
    # far away at the right, with a thin line under each.
    tree = rows_ui.RowList(panel, 'line', width=fontsize.px(240))
    tree.canvas.configure(height=fontsize.px(270))
    tree.pack(fill='both', expand=True, padx=6, pady=(0, 6))
    panel.widescan_list = tree
    note = tk.Label(panel, text='', bg=th['PANEL_BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                    justify='left', wraplength=fontsize.px(230))
    note.pack(fill='x', padx=6, pady=(0, 4))
    found = []

    def show(on):
        state['shown'] = on
        if on:
            panel.place(in_=map_view.canvas, relx=1.0, x=-8, y=8, anchor='ne')
            panel.lift()
            fill()
        else:
            panel.place_forget()

    def fill():
        if not state['shown']:
            return
        ws, me = state['ws'], state['me']
        found[:] = rows(ws, me, query.get())
        sig = (repr([(r[0], r[4].get('i'), r[1], None if r[2] is None else int(r[2])) for r in found]), query.get(),
               hexid.enabled())
        if sig != state['sig']:
            state['sig'] = sig
            # a little wider while hex IDs show, so names keep their room
            tree.canvas.configure(width=fontsize.px(280 if hexid.enabled() else 240))
            tree.set_rows([{'key': str(i), 'name': name, 'kind': kind, 'after': hexid.label(_e.get('i')),     # only while Hex ID is ticked
                            'name_color': ENEMY if kind == 'Enemy' else None,
                            'tail': 'Lv %s' % lvl if lvl else '',
                            'right': '' if dist is None else '%d y' % dist}
                           for i, (name, lvl, dist, kind, _e) in enumerate(found)])
        total = len((ws or {}).get('d') or [])
        if ws is None:
            waiting = time.monotonic() - state['asked'] < 10
            note.config(text='Scanning...' if waiting else
                        'No widescan results. Press Widescan (or scan in the game).')
            title.config(text='WIDESCAN')
        else:
            age = ws.get('s') if isinstance(ws.get('s'), (int, float)) else 0
            title.config(text='WIDESCAN  ·  %d found  ·  %s ago' % (total, '%ds' % age if age < 60 else
                                                                     '%dm' % (age // 60)))
            note.config(text='Nearest first. The rings on the map show where each one was when scanned.')

    hexid.on_change(panel, fill)        # ticking Hex ID on the map shows or hides the IDs here
    cb = query.trace_add('write', lambda *a: fill())
    # the trace's callback is kept by Tcl, not the page: drop it with the page, or a closed window stays in memory
    panel.bind('<Destroy>', lambda e, v=query, cb=cb: v.trace_remove('write', cb) if e.widget is panel else None,
              add='+')

    # How the request went shows on its own line under the buttons, so the
    # buttons never move (shared with the Party button, mogwatch_partymap.py).
    result = message_line(map_view)

    def scan():
        if not cmds.enabled():
            open_settings()
            return
        map_view.widescan_var.set(True)
        state['asked'] = time.monotonic()
        ok, message = cmds.request('widescan', char=current_char(), what='widescan', report=result.show)
        result.show(message, None if ok else False)   # the list opens only from List

    btn = ttk.Button(top, text='Widescan', command=scan)
    btn.pack(side='right', padx=(0, 4), before=map_view.options_btn)
    list_btn = ttk.Button(top, text='List', width=5, command=lambda: show(not state['shown']))
    list_btn.pack(side='right', padx=(0, 4), before=btn)

    feed = map_view.update_payload

    def update_payload(payload):
        feed(payload)
        ws = payload.get('widescan')
        state['ws'] = ws if isinstance(ws, dict) and isinstance(ws.get('d'), list) else None
        state['me'] = map_view._player_pos
        fill()

    map_view.update_payload = update_payload
    map_view.widescan_panel = panel
    map_view.widescan_show = show
    return btn
