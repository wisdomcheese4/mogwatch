"""MogWatch viewer: Lot and Pass on the Treasure pool page.

Each item gets Lot and Pass buttons, and Lot all / Pass all sit above the
list. One tap sends one request (addon: modules/lotpass.lua): Lot or Pass on
that item once, or, for Lot all / Pass all, once on each item you haven't
lotted or passed on yet, half a second apart. Nothing repeats. It's a game
command: off until you turn game commands on, and it needs the PIN.
"""
import tkinter as tk
from tkinter import ttk

import mogwatch_gamecmd as gamecmd
import mogwatch_fontsize as fontsize


def check(args):
    a = gamecmd.clean(args[0]) if args else ''
    if a == 'all' or (a.isdigit() and 0 <= int(a) <= 9):
        return None
    return 'Pick a treasure pool item.'


gamecmd.EXTRA_CHECKS['lot'] = check
gamecmd.EXTRA_CHECKS['pass'] = check

BUTTON_W = 56
GAP = 6


def my_choice(entry, me):
    """'lot' / 'pass' / None: what this character has done on a pool item."""
    for l in entry.get('lots') or []:
        if isinstance(l, dict) and l.get('n') and me and l['n'].lower() == me.lower():
            return 'pass' if l.get('pass') else 'lot'
    return None


def attach(view, cmds, current_char, open_settings, my_name):
    """Adds Lot all / Pass all and the per-item buttons to a TreasureView.
    my_name() gives the name of the character on screen."""
    th = gamecmd.THEME
    bar = tk.Frame(view, bg=th['BG'])
    bar.pack(fill='x', padx=10, pady=(0, 6), before=view.canvas)
    off = gamecmd.OffNote(bar, open_settings, 'lot and pass from here')
    on = tk.Frame(bar, bg=th['BG'])
    ttk.Button(on, text='Lot all', command=lambda: send('lot', 'all', 'lot on everything')).pack(side='left')
    ttk.Button(on, text='Pass all', command=lambda: send('pass', 'all', 'pass on everything')).pack(
        side='left', padx=(6, 0))
    result = gamecmd.ResultLabel(on, cmds)
    result.pack(side='left', padx=(10, 0), fill='x', expand=True)
    view.lotpass_result = result

    def send(action, which, what):
        ok, message = cmds.request(action, which, char=current_char(), what=what, report=result.show)
        result.show(message, None if ok else False)

    state = {'on': None}

    def refresh(*_a):
        enabled = cmds.enabled()
        if enabled != state['on']:
            state['on'] = enabled
            (off if enabled else on).pack_forget()
            (on if enabled else off).pack(fill='x')
            view._sig = None
    refresh()
    cmds.listen(lambda text, ok: refresh() if ok is None else None)

    bound = {}        # tag -> its click/hover callbacks, so a redraw can drop them

    def unbind(c, tag):
        # A tag's bindings outlive its items: without this, a Lotted or Passed
        # button drawn where Lot or Pass was would still send the old request,
        # and every redraw would leak the callbacks.
        funcids = bound.pop(tag, None)
        if not funcids:
            return
        for seq in ('<Button-1>', '<Enter>', '<Leave>'):
            c.tag_unbind(tag, seq)
        for f in funcids:
            try:
                c.deletecommand(f)
            except tk.TclError:
                pass

    def row_hook(c, entry, y, width):
        if not cmds.enabled() or not isinstance(entry.get('slot'), int):
            if isinstance(entry.get('slot'), int):
                for action in ('pass', 'lot'):
                    unbind(c, 'lp_%s_%d' % (action, entry['slot']))
            return
        mine = my_choice(entry, my_name())
        x = width - 10
        bw, bh, gap = fontsize.px(BUTTON_W), fontsize.px(22), fontsize.px(GAP)     # grow with the font size
        for action, label in (('pass', 'Pass'), ('lot', 'Lot')):
            done = mine == action or (action == 'lot' and mine == 'pass')
            fill = th['PANEL_BG'] if not done else th['BG']
            fg = th['GOLD_LIGHT'] if not done else th['MUTED']
            tag = 'lp_%s_%d' % (action, entry['slot'])
            unbind(c, tag)
            c.create_rectangle(x - bw, y, x, y + bh, fill=fill, outline=th['GOLD'] if not done else th['MUTED'],
                               tags=(tag,))
            c.create_text(x - bw / 2, y + bh / 2, text={'lot': 'Lotted', 'pass': 'Passed'}[action] if mine == action else label,
                          fill=fg, font=(th['FONT'], 9, 'bold'), tags=(tag,))
            if not done:
                name = entry.get('name') or 'that item'
                bound[tag] = [
                    c.tag_bind(tag, '<Button-1>', lambda e, a=action, s=entry['slot'], n=name:
                               send(a, str(s), '%s on %s' % (a, n))),
                    c.tag_bind(tag, '<Enter>', lambda e: c.configure(cursor='hand2')),
                    c.tag_bind(tag, '<Leave>', lambda e: c.configure(cursor=''))]
            x -= bw + gap

    view.row_hook = row_hook
    view.right_reserve = fontsize.px(2 * BUTTON_W + GAP) + 8
    view.extra_sig = lambda: (state['on'], my_name())
    return bar
