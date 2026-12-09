"""MogWatch viewer: the Party button on the map.

Press Party and the game is asked, once, where your faraway party and
alliance members are -- the same request it sends when you open its own map
(addon: modules/partymapcmd.lua). The game answers with a marker for each
member more than about 50 yalms away, and those show on the map as before
(people closer than that already show live). It never asks again on its own.
Sending it is a game command (needs game commands on and the PIN), like
Widescan; how it went shows on the line under the buttons.
"""
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_widescan as widescan

gamecmd.EXTRA_CHECKS['partymap'] = lambda args: None


def attach(map_view, cmds, current_char, open_settings):
    """Adds the Party button to the map's top row, just left of Widescan."""
    top = map_view.options_btn.master
    result = widescan.message_line(map_view)

    def ask():
        if not cmds.enabled():
            open_settings()
            return
        ok, message = cmds.request('partymap', char=current_char(), what='party positions', report=result.show)
        result.show(message, None if ok else False)

    btn = ttk.Button(top, text='Party', width=6, command=ask)
    btn.pack(side='right', padx=(0, 4), before=map_view.options_btn)     # Options, Party, Widescan, List
    map_view.party_btn = btn
    return btn
