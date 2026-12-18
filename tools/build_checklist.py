"""Builds viewer/mogwatch_checklist_data.json: the quests and missions the
Checklist lists (MogWatch 1.12.0).

The names and numbers come from LandSandBoat's public server data
(https://github.com/LandSandBoat/server, GPL-3.0): scripts/globals/quests.lua
and scripts/globals/missions.lua, where each quest and mission has the
number the game uses for it in the quest and mission log. Their names are
written as code (A_SENTRYS_PERIL), so they're turned into titles here
(A Sentrys Peril); apostrophes aren't in the source, so they're missing.

    python tools/build_checklist.py <quests.lua> <missions.lua> [out.json]
"""
import json
import os
import re
import sys

QUEST_AREAS = [   # LandSandBoat's area key, the name shown
    ('sandoria', "San d'Oria"), ('bastok', 'Bastok'), ('windurst', 'Windurst'), ('jeuno', 'Jeuno'),
    ('otherAreas', 'Other Areas'), ('outlands', 'Outlands'), ('ahtUrhgan', 'Aht Urhgan'),
    ('crystalWar', 'Crystal War'), ('abyssea', 'Abyssea'), ('adoulin', 'Adoulin'), ('coalition', 'Coalition')]
QUEST_KEYS = {'SANDORIA': 'sandoria', 'BASTOK': 'bastok', 'WINDURST': 'windurst', 'JEUNO': 'jeuno',
              'OTHER_AREAS': 'otherAreas', 'OUTLANDS': 'outlands', 'AHT_URHGAN': 'ahtUrhgan',
              'CRYSTAL_WAR': 'crystalWar', 'ABYSSEA': 'abyssea', 'ADOULIN': 'adoulin', 'COALITION': 'coalition'}
MISSION_LOGS = [
    ('sandoria', "San d'Oria Missions"), ('bastok', 'Bastok Missions'), ('windurst', 'Windurst Missions'),
    ('zilart', 'Rise of the Zilart'), ('cop', 'Chains of Promathia'), ('toau', 'Treasures of Aht Urhgan'),
    ('assault', 'Assault'), ('wotg', 'Wings of the Goddess'), ('acp', 'A Crystalline Prophecy'),
    ('amk', 'A Moogle Kupo d\'Etat'), ('asa', 'A Shantotto Ascension'), ('soa', 'Seekers of Adoulin'),
    ('rov', 'Rhapsodies of Vana\'diel'), ('tvr', 'The Voracious Resurgence')]

SMALL = {'a', 'an', 'and', 'as', 'at', 'by', 'for', 'from', 'in', 'into', 'of', 'on', 'or', 'the', 'to', 'with'}
ROMAN = {'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII'}


def title(code):
    words = [w for w in code.split('_') if w]
    out = []
    for i, w in enumerate(words):
        if w in ROMAN:
            out.append(w)
        elif i and w.lower() in SMALL:
            out.append(w.lower())
        elif w.isdigit():
            out.append(w)
        else:
            out.append(w[:1] + w[1:].lower())
    return ' '.join(out)


ENTRY = re.compile(r'^\s*([A-Z][A-Z0-9_]*)\s*=\s*(\d+)\s*,')


def blocks(text, header):
    """{key: [(number, code)]} for each `[header[...KEY]] = { ... }` block."""
    out, key, depth = {}, None, 0
    for line in text.splitlines():
        m = re.match(r'^\s*\[%s\[[^\]]*\.([A-Z_]+)\]\]\s*=\s*$' % re.escape(header), line)
        if m and key is None:
            key, depth = m.group(1), 0
            out[key] = []
            continue
        if key is None:
            continue
        depth += line.count('{') - line.count('}')
        if depth <= 0 and '}' in line:
            key = None
            continue
        if line.strip().startswith('--'):
            continue
        e = ENTRY.match(line)
        if e and e.group(1) != 'NONE' and int(e.group(2)) < 65535:     # NONE = 65535: no mission
            out[key].append((int(e.group(2)), e.group(1)))
    return out


def build(quests_lua, missions_lua):
    q = blocks(open(quests_lua, encoding='utf-8').read(), 'xi.quest.area')
    m = blocks(open(missions_lua, encoding='utf-8').read(), 'xi.mission.area')
    quests = []
    for code, key in QUEST_KEYS.items():
        rows = sorted(set(q.get(code, [])))
        label = dict(QUEST_AREAS)[key]
        quests.append([key, label, [[n, title(c)] for n, c in rows]])
    quests.sort(key=lambda r: [k for k, _l in QUEST_AREAS].index(r[0]))
    missions = []
    for key, label in MISSION_LOGS:
        rows = sorted(set(m.get(key.upper(), [])))
        if rows:
            missions.append([key, label, [[n, title(c)] for n, c in rows]])
    return {'source': 'LandSandBoat (github.com/LandSandBoat/server), GPL-3.0: scripts/globals/quests.lua and missions.lua',
            'quests': quests, 'missions': missions}


if __name__ == '__main__':
    data = build(sys.argv[1], sys.argv[2])
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(__file__), '..', 'viewer',
                                                             'mogwatch_checklist_data.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print('quests', sum(len(r[2]) for r in data['quests']), 'missions', sum(len(r[2]) for r in data['missions']),
          '->', out, os.path.getsize(out))
