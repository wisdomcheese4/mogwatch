"""MogWatch viewer: what your target is weak to (1.10.0, PC and phone).

Under the target's HP bar: its family, whether it's aggressive and links,
how it detects you, its elemental weaknesses and resistances, and what it's
immune to (Sleep, Bind, Gravity, Silence...). From the mob facts in
mogwatch_mobinfo.py, matched by the target's entity ID; players, NPCs and
mobs the facts don't know show nothing.

Resistance ranks: a minus rank means it takes more from that element (the
lower, the weaker), a plus rank that it resists it (the higher, the
stronger).
"""
import tkinter as tk

import mogwatch_fontsize as fontsize
import mogwatch_mobinfo as mobinfo

WEAK_COLOR = '#7bd88f'
RESIST_COLOR = '#ff9e80'
IMMUNE_COLOR = '#c5a3ff'


def element_list(pairs):
    """[('Ice', -3), ('Wind', -1)] -> 'Ice (very), Wind'."""
    out = []
    for name, rank in pairs:
        out.append(name + (' (very)' if abs(rank) >= 3 else ''))
    return ', '.join(out)


def lines_for(target):
    """[(label, text, color)] for a target dict from the addon, or []."""
    if not isinstance(target, dict) or target.get('isNpc') is False:
        return []
    mob = mobinfo.info(target.get('id'))
    if not mob:
        return []
    head = mob['family'] + (' (notorious monster)' if mob['nm'] else '')
    behav = ['aggressive' + (' at any level' if mob['always'] else '') if mob['aggressive'] else 'not aggressive',
             'links' if mob['links'] else 'doesn\'t link']
    lv = mobinfo.levels_text(mob)
    if lv:
        behav.append(lv)
    out = [('Family', head + ' · ' + ', '.join(behav), None)]
    if mob['detects']:
        out.append(('Detects', mobinfo.detect_text(mob), None))
    out.append(('Weak to', element_list(mob['weak']) or 'nothing in particular', WEAK_COLOR))
    if mob['resists']:
        out.append(('Resists', element_list(mob['resists']), RESIST_COLOR))
    out.append(('Immune to', ', '.join(mob['immune']) or 'nothing listed', IMMUNE_COLOR))
    return out


def for_phone(target):
    rows = lines_for(target)
    return [[a, b, c or ''] for a, b, c in rows] if rows else None


def attach(view, colors):
    """Adds the facts box under a TargetView's HP bar."""
    bg, muted, text = colors['PANEL_BG'], colors['MUTED'], colors['TEXT']
    box = tk.Frame(view.target_card, bg=bg)
    labels = []
    state = {'sig': None}
    original = view.update_payload

    def update(payload):
        original(payload)
        target = payload.get('target') if isinstance(payload, dict) else None
        rows = lines_for(target)
        sig = tuple(rows)
        if sig == state['sig']:
            return
        state['sig'] = sig
        for w in labels:
            w.destroy()
        labels.clear()
        if not rows:
            box.pack_forget()
            return
        for i, (label, value, color) in enumerate(rows):
            a = tk.Label(box, text=label, bg=bg, fg=muted, font=('Segoe UI', 8), anchor='nw')
            b = tk.Label(box, text=value, bg=bg, fg=color or text, font=('Segoe UI', 9), anchor='w',
                         justify='left', wraplength=fontsize.px(230))
            a.grid(row=i, column=0, sticky='nw', padx=(0, 8))
            b.grid(row=i, column=1, sticky='w')
            labels.extend((a, b))
        box.columnconfigure(1, weight=1)
        if not box.winfo_ismapped():
            box.pack(fill='x', padx=10, pady=(0, 8), after=view.target_hp_bar)
    view.update_payload = update
    return box
