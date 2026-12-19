"""Builds viewer/mogwatch_mobdata.json.gz, the mob facts behind the map's
aggro rings and the Target panel's weaknesses (MogWatch 1.10.0).

The facts come from the LandSandBoat server project
(https://github.com/LandSandBoat/server, GPL-3.0): each zone's
data/zones/<zone>/mobs.yaml, data/ecosystems.yaml, and the base experience
table in scripts/data/experience_table.lua (itself from wiki.ffo.jp). This
script only reads those files and writes plain facts: no code from them is
used or shipped.

    python tools/build_mobdata.py <LandSandBoat checkout> <experience_table.lua> [out]

What's kept, per mob (keyed by its in-game entity ID, so a map dot or your
target is matched exactly):
  - its family and ecosystem
  - how it detects you (sight, sound, magic, scent, low HP, job abilities)
    and whether that's true detection (sees through Sneak / Invisible)
  - aggressive, links, always aggressive, notorious monster ('no_assist' mobs
    don't link; a few mobs corrected in tools/mobdata_corrections.py)
  - its level range in that spot
  - elemental weaknesses / resistances (resistance ranks)
  - status immunities (sleep, bind, gravity, ...)
And, per player level, the lowest mob level that doesn't check Too Weak
(mobs that check Too Weak don't aggro).
"""
import glob
import gzip
import json
import os
import re
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mobdata_corrections  # noqa: E402  mobs LandSandBoat marks wrong, checked on BG-Wiki (1.12.1)

LOADER = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
ELEMENTS = ['fire', 'ice', 'wind', 'earth', 'thunder', 'water', 'light', 'dark']
DETECTS = ['sight', 'hearing', 'magic', 'scent', 'lowhp', 'ability']
IMMUNE = ['sleep', 'bind', 'gravity', 'silence', 'paralyze', 'slow', 'poison', 'blind', 'stun',
          'elegy', 'requiem', 'petrify', 'terror']
IMMUNE_ALIAS = {'light_sleep': 'sleep', 'dark_sleep': 'sleep'}


def load(path):
    with open(path, encoding='utf-8') as f:
        return yaml.load(f, Loader=LOADER)


def merge_attrs(*layers):
    """detects, element ranks and immunities, later layers winning."""
    out = {'detects': None, 'ranks': [0] * 8, 'immune': set()}
    for a in layers:
        if not isinstance(a, dict):
            continue
        if isinstance(a.get('detects'), list):
            out['detects'] = list(a['detects'])
        res = a.get('resists') if isinstance(a.get('resists'), dict) else {}
        re_ = res.get('rank_element')
        if isinstance(re_, dict):
            for i, e in enumerate(ELEMENTS):
                if isinstance(re_.get(e), int):
                    out['ranks'][i] = re_[e]
        for s in res.get('immune_status') or []:
            s = IMMUNE_ALIAS.get(s, s)
            if s in IMMUNE:
                out['immune'].add(s)
    return out


def bits(names, table):
    v = 0
    for n in names or []:
        if n in table:
            v |= 1 << table.index(n)
    return v


def species_table(eco_path):
    d = load(eco_path)
    fams, species = [], {}
    for eco_name, eco in (d.get('ecosystems') or {}).items():
        for fam_name, fam in (eco.get('families') or {}).items():
            fi = len(fams)
            fams.append([fam_name.replace('_', ' ').title(), eco_name.replace('_', ' ').title()])
            fa = fam.get('attributes') or {}
            for sp_name, sp in (fam.get('species') or {}).items():
                species[sp_name] = (fi, fa, sp.get('attributes') or {})
    return fams, species


def too_weak_table(lua_path):
    """For player levels 1-99: the lowest mob level that doesn't check Too
    Weak. Base exp by level difference, as in the game's /check: no base exp
    is Too Weak, and below mob level 56 under 60 base exp is too."""
    rows = {}
    for m in re.finditer(r'\[\s*(-?\d+)\]\s*=\s*\{([^}]*)\}', open(lua_path, encoding='utf-8').read()):
        rows[int(m.group(1))] = [int(x) for x in m.group(2).split(',') if x.strip()]
    lo, hi = min(rows), max(rows)
    out = [0]
    for lvl in range(1, 100):
        col = (lvl - 1) // 5
        found = None
        for mob in range(1, 160):
            diff = max(lo, min(hi, mob - lvl))
            base = rows[diff][col] if diff in rows else 0
            if base >= 60 or (base >= 1 and mob >= 56):
                found = mob
                break
        out.append(found or 999)
    return out


def build(lsb, exp_lua):
    fams, species = species_table(os.path.join(lsb, 'data', 'ecosystems.yaml'))
    templates, tindex, mobs = [], {}, {}
    for path in sorted(glob.glob(os.path.join(lsb, 'data', 'zones', '**', 'mobs.yaml'), recursive=True)):
        d = load(path) or {}
        zone = os.path.basename(os.path.dirname(path))
        tpls = d.get('templates') or {}
        for ent_id, sp in (d.get('spawns') or {}).items():
            if not isinstance(sp, dict) or not isinstance(ent_id, int):
                continue
            t = tpls.get(sp.get('template'))
            if not isinstance(t, dict):
                continue
            spec = species.get(t.get('species'))
            if spec is None:
                continue
            fi, fa, sa = spec
            ta = t.get('attributes') or {}
            m = merge_attrs(fa, sa, ta)
            beh = mobdata_corrections.apply(zone, sp.get('template'), ta.get('behaviors') or {})
            if isinstance(beh.get('detects'), list):            # corrected detection (BG-Wiki)
                m['detects'] = beh['detects']
            # 'no_assist': the server never lets it join a fight, so it doesn't link whatever 'links' says
            links = beh.get('links') and 'no_assist' not in (beh.get('flags') or [])
            mods = ta.get('mob_mods') or {}
            types = t.get('type') or []
            flags = ((1 if beh.get('aggressive') else 0) | (2 if links else 0)
                     | (4 if beh.get('true_detection') else 0)
                     | (8 if beh.get('always_aggro') or mods.get('always_aggro') else 0)
                     | (16 if 'notorious' in types else 0))
            key = (fi, bits(m['detects'], DETECTS), flags, tuple(m['ranks']), bits(sorted(m['immune']), IMMUNE))
            ti = tindex.get(key)
            if ti is None:
                ti = tindex[key] = len(templates)
                templates.append([key[0], key[1], key[2], list(key[3]), key[4]])
            lv = sp.get('level') or [0, 0]
            lmin, lmax = (lv + [0, 0])[:2] if isinstance(lv, list) else (lv, lv)
            mobs[str(ent_id)] = [ti, int(lmin or 0), int(lmax or lmin or 0)]
    return {
        'source': 'LandSandBoat (github.com/LandSandBoat/server, GPL-3.0)',
        'elements': ELEMENTS, 'detects': DETECTS, 'immune': IMMUNE,
        'families': fams, 'kinds': templates, 'mobs': mobs,
        'notTooWeak': too_weak_table(exp_lua),
    }


def main():
    lsb, exp_lua = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(__file__), '..', 'viewer',
                                                             'mogwatch_mobdata.json.gz')
    data = build(lsb, exp_lua)
    raw = json.dumps(data, separators=(',', ':'), sort_keys=True).encode('utf-8')
    with gzip.GzipFile(out, 'wb', mtime=0) as f:      # same bytes every build
        f.write(raw)
    print('%d mobs, %d kinds, %d families -> %s (%d bytes)' % (
        len(data['mobs']), len(data['kinds']), len(data['families']), out, os.path.getsize(out)))


if __name__ == '__main__':
    main()
