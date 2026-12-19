"""Corrections to LandSandBoat's mob behaviour for MogWatch's map (1.12.1), used by
tools/build_mobdata.py.

LandSandBoat's data is a server's best guess, and a few mobs are marked as
aggressive or linking when they aren't in the game. Each correction below is
checked against BG-Wiki's page for that mob (its info box's Behavior row),
and the first one against what players saw in game. Only mobs with a BG-Wiki
page that says otherwise are listed; the rest keep LandSandBoat's values.

    (zone folder, template name): {behaviour: value}

Values: 'aggressive', 'links', 'true_detection' (True / False), 'detects' (a list).

Most corrections are found by tools/check_mobdata_bgwiki.py, which compares every mob on
the maps with its BG-Wiki page and writes tools/mobdata_bgwiki.json; the few below were
checked by hand.
"""
import json
import os

CORRECTIONS = {
    # https://www.bg-wiki.com/ffxi/Locus_Dire_Bat: passive, no Links (and they don't link in game)
    ('king_ranperres_tomb', 'Locus_Dire_Bat'): {'aggressive': False, 'links': False},
    # https://www.bg-wiki.com/ffxi/Locus_Armet_Beetle: passive, no Links
    ('king_ranperres_tomb', 'Locus_Armet_Beetle'): {'links': False},
    # https://www.bg-wiki.com/ffxi/Locus_Colibri: passive, no Links
    ('bhaflau_thickets', 'Locus_Colibri'): {'links': False},
}


def _bgwiki():
    """The corrections tools/check_mobdata_bgwiki.py found on BG-Wiki: {(zone, template): {...}}."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mobdata_bgwiki.json')
    try:
        with open(path, encoding='utf-8') as f:
            fixes = json.load(f).get('fixes') or {}
    except (OSError, ValueError):
        return {}
    return {tuple(k.split('/', 1)): v for k, v in fixes.items()}


BGWIKI = _bgwiki()


def apply(zone, template, behaviors):
    """`behaviors` with this mob's corrections, if it has any (a new dict; the input is left alone).
    The checked list from BG-Wiki first, then the hand-checked ones above."""
    out = dict(behaviors)
    out.update(BGWIKI.get((zone, template)) or {})
    out.update(CORRECTIONS.get((zone, template)) or {})
    return out
