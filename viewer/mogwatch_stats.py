"""The Player Stats rows, shared by the PC window and the phone/tablet page
(so both show the same numbers). Totals from the game, and stats added
up from your gear, from the addon's `stats` frame."""


# Stats added up from your gear (the game never sends a total for these).
# key, label, unit, cap (a gear cap shown next to the value; None where
# BG Wiki gives no cap). The II stats are separate from the plain ones and
# have their own lines and caps.
GEAR_STAT_ROWS = (
    ('macc', 'M.Acc.', '+', None),
    ('meva', 'M.Eva.', '+', None),
    ('mab', 'MAB', '+', None),
    ('mdmg', 'Magic damage', '+', None),
    ('mdb', 'MDB', '+', None),
    ('haste', 'Haste', '%', 25),
    ('da', 'Double Attack', '%', None),
    ('ta', 'Triple Attack', '%', None),
    ('qa', 'Quad Attack', '%', None),
    ('stp', 'Store TP', '+', None),
    ('dw', 'Dual wield', '+', None),
    ('crit', 'Crit rate', '%', None),
    ('critdmg', 'Crit damage', '%', None),
    ('wsd', 'WSD', '%', None),
    ('tpb', 'TP Bonus', '+', None),
    ('scb', 'Skillchain bonus', '%', 50),
    ('pdl', 'PDL', '%', None),
    ('regain', 'Regain', '+', None),
    ('counter', 'Counter', '%', None),
    ('kick', 'Kick attacks', '%', None),
    ('ma', 'Martial arts', '+', None),
    ('snap', 'Snapshot', '%', 70),
    ('rapid', 'Rapid shot', '%', None),
    ('pdt', 'PDT', '%', -50),
    ('mdt', 'MDT', '%', -50),
    ('dt2', 'DT II', '%', None),
    ('pdt2', 'PDT II', '%', None),
    ('mdt2', 'MDT II', '%', None),
    ('fc', 'Fast cast', '%', None),
    ('cure', 'Cure pot.', '%', 50),
    ('cure2', 'Cure pot. II', '%', 30),
    ('curercv', 'Cure received', '%', 30),
    ('cmp', 'Conserve MP', '+', None),
    ('mbd', 'MB damage', '%', 40),
    ('mbd2', 'MB damage II', '%', None),
    ('sb', 'Subtle blow', '+', 50),
    ('sb2', 'Subtle blow II', '+', 50),
    ('enmity', 'Enmity', '+', None),
    ('refresh', 'Refresh', '+', None),
    ('regen', 'Regen', '+', None),
    ('th', 'TH', '+', None),
)
STAT_NAMES = ('STR', 'DEX', 'VIT', 'AGI', 'INT', 'MND', 'CHR')


def stats_rows(stats):
    """The Stats section's two lists from a player's 'stats' payload:
    (totals from the game, totals from your gear). Each row is
    (label, value text, extra text, color key) where color key is
    None, 'cap' (at the cap) or 'muted'."""
    stats = stats if isinstance(stats, dict) else {}
    base = stats.get('base') if isinstance(stats.get('base'), dict) else {}
    added = stats.get('added') if isinstance(stats.get('added'), dict) else {}
    check = stats.get('check') if isinstance(stats.get('check'), dict) else {}
    gear = stats.get('gear') if isinstance(stats.get('gear'), dict) else {}

    def num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    attrs = []
    for n in STAT_NAMES:
        b, a = base.get(n), added.get(n)
        if num(b):
            a = a if num(a) else 0
            attrs.append((n, '{:,}'.format(int(b + a)), ('%+d' % a) if a else '', None))
        else:
            attrs.append((n, '\u2026', '', 'muted'))
    combat_rows = []

    def pair(label_a, key_a, label_b, key_b, fallback_a=None, fallback_b=None, optional=False):
        va = check.get(key_a, fallback_a)
        vb = check.get(key_b, fallback_b)
        if optional and not (num(va) and va > 0):
            return
        for label, v in ((label_a, va), (label_b, vb)):
            combat_rows.append((label, '{:,}'.format(int(v)) if num(v) else '\u2026', '',
                                None if num(v) else 'muted'))
    pair('Accuracy', 'acc', 'Attack', 'att', None, stats.get('attack'))
    pair('Evasion', 'eva', 'Defense', 'def', None, stats.get('defense'))
    pair('Off-hand acc.', 'acc2', 'Off-hand atk.', 'att2', optional=True)
    pair('Ranged acc.', 'racc', 'Ranged atk.', 'ratt', optional=True)
    if num(check.get('ilvl')) and check['ilvl'] > 0:
        combat_rows.append(('Item level', str(int(check['ilvl'])), '', None))
    game = []
    for i in range(max(len(attrs), len(combat_rows))):
        game.append((attrs[i] if i < len(attrs) else None, combat_rows[i] if i < len(combat_rows) else None))

    g = {k: v for k, v in gear.items() if num(v)}
    dt = g.get('dt', 0)
    if dt or 'pdt' in g:
        g['pdt'] = g.get('pdt', 0) + dt
    if dt or 'mdt' in g:
        g['mdt'] = g.get('mdt', 0) + dt
    gear_rows = []
    for key, label, unit, cap in GEAR_STAT_ROWS:
        v = g.get(key)
        if not v:
            continue
        v = int(v)
        text = ('%+d%%' % v) if unit == '%' and v < 0 else (('%d%%' % v) if unit == '%' else ('%+d' % v))
        extra, color = '', None
        if cap is not None:
            at_cap = v <= cap if cap < 0 else v >= cap
            extra = 'cap' if at_cap else ('/%d' % cap)
            color = 'cap' if at_cap else 'muted'
        gear_rows.append((label, text, extra, color))
    return game, gear_rows
