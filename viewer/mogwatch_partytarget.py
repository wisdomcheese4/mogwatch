"""
MogWatch: tap a party member on the Party page to target them in game.

One click is one /target command (the addon turns the name into <p1>,
<a12>...). It goes through game commands (mogwatch_gamecmd.py), so it's off
until turned on with a PIN, and nothing happens by itself.
"""

import mogwatch_gamecmd as gamecmd


def _bind_tree(widget, fn):
    widget.bind('<Button-1>', fn, add='+')
    try:
        widget.config(cursor='hand2')
    except Exception:
        pass
    for child in widget.winfo_children():
        _bind_tree(child, fn)


def attach_party_target(party_view, cmds, current_char):
    """Makes each member's card on the Party page clickable: click to
    target them. party_view is a PartyView (not the compact sidebar one)."""
    result = gamecmd.ResultLabel(party_view, cmds)
    result.pack(fill='x', padx=10, pady=(0, 6), after=party_view.body)

    def target(row):
        name = row['name_var'].get().strip()
        if not name or name == '?':
            return
        ok, message = cmds.request('target', name, char=current_char(), what='target %s' % name,
                                    report=result.show)
        result.show(message, None if ok else False)

    for row in party_view.rows:
        _bind_tree(row['card'], lambda e, r=row: target(r))
    return result
