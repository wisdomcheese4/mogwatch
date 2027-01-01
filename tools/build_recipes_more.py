"""Builds viewer/mogwatch_recipes_more_data.py: the recipes LandSandBoat's list
lacks (craft sets, crafting shields, newer gear), for Craft > Recipes.

    python tools/build_recipes_more.py <Windower's res/items.lua> <pages.json>...

Each pages.json is {page: [[yield lines], [requirement lines], [ingredient
lines]]...}: the recipe tables of BG-Wiki's guild pages (Clothcraft,
Woodworking...), the crafting shields' own pages and the sphere table on its
Escutcheons page, as text. Only facts are
kept: item numbers, how many, craft and level. A recipe is added when
mogwatch_recipes_data.json.gz (tools/build_recipes.py) has none with the same
crystal and ingredients for that item. Names that Windower's item list doesn't
have are printed and left out.
"""
import collections
import gzip
import json
import os
import re
import sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'viewer')
BOOK = os.path.join(HERE, 'mogwatch_recipes_data.json.gz')
OUT = os.path.join(HERE, 'mogwatch_recipes_more_data.py')
CRAFTS = ('Woodworking', 'Smithing', 'Goldsmithing', 'Clothcraft', 'Leathercraft', 'Bonecraft', 'Alchemy', 'Cooking')
LINE = re.compile(r'^\s*\[(\d+)\] = \{id=\d+,en="((?:[^"\\]|\\.)*)".*?,enl="((?:[^"\\]|\\.)*)"')
SKILL = re.compile(r'(%s)(?:\s*-\s*\(([^)]*)\))?' % '|'.join(CRAFTS))
# BG-Wiki's wording -> Windower's full name
ALIASES = {'Lightweight Steel Sheet': 'sheet of lightweight steel', "Oberon's Gold Ingot": "ingot of Oberon's gold",
           "Oberon's Gold Sheet": "sheet of Oberon's gold", 'Spirit Orichalcum': 'spirit orichalcum ingot',
           'Frigid Orichalcum': 'frigid orichalcum ingot', 'Phrygian Gold': 'Phrygian gold ingot',
           'Black Chocobo Fletchings': 'bag of blk. chocobo fletchings', 'Startling Memory': 'remnant of a startling memory',
           'Four-Leaf Korringan Bud': 'four-leaf korrigan bud', "San d'Orian Grape": "bunch of San d'Orian grapes",
           'Angel Flute +1': "angel's flute +1", 'Federation Baghnakh': 'Federation baghnakhs',
           'Dark Adaman Sheet': 'sheet of dark adaman', 'Alumine Solerets': 'alumine sollerets',
           'Igqira Lappa': 'igqira lappas', 'Genie Lappa': 'genie lappas', 'Ap. Cuisses': 'apathy cuisses',
           'Tortilla Bueno': 'tortilla buena', 'Pet Food Gamma': 'Pet Food Gamma biscuit',
           'Pet Food Epsilon': 'Pet Food Epsilon biscuit', 'Ham and Ch. Crepe': 'ham and cheese crepe',
           'Adoulin Soup': 'bowl of Adoulinian soup', 'C. Grasshopper Broth': 'jug of chirping grasshopper broth'}
ALIASES.update({'Broken %s Rod' % n: 'broken %s fishing rod' % n for n in (
    'Willow', 'Bamboo', 'Yew', 'Fastwater', 'Tarutaru', "Lu Shang's", 'Hume', 'Mithran', 'Carbon')})
FIRST_YIELD = {'Raetic Arrow': 33}     # the guild page leaves the number out, the item's page has it
KIT = re.compile(r'^(?:Wood|Smith|Gold|Cloth|Leath|Bone|Alch|Cook)\. (Kit|Set) \d+$')


def norm(name):
    name = re.sub(r'\s*\((?:item|food|furnishing|ingredient|weapon|armor)\)$', '', name, flags=re.I)
    return re.sub(r'[^a-z0-9+]', '', name.lower().replace('\u2019', "'"))


class Names:
    def __init__(self, path):
        self.ids, self.name = collections.defaultdict(list), {}
        by_full, puppet = {}, {}
        loose = collections.defaultdict(list)
        with open(path, encoding='utf-8') as f:
            for line in f:
                m = LINE.match(line)
                if m:
                    iid = int(m.group(1))
                    self.name[iid] = m.group(2)
                    (puppet if 'category="Automaton"' in line else by_full)[m.group(3).lower()] = iid
                    full = m.group(3)           # "piece of arrowwood lumber": also as "arrowwood lumber"
                    short = re.split(r' of ', full, maxsplit=1)[-1]
                    for n in {norm(m.group(2)), norm(full)}:
                        self.ids[n].append(iid)
                    loose[norm(short)].append(iid)
        # an attachment is listed twice: the item you hold, and the automaton's own entry
        self.puppet = {i: by_full[n] for n, i in puppet.items() if n in by_full}
        for n, ids in loose.items():
            if n not in self.ids:
                self.ids[n] = ids
        self.unknown = collections.Counter()

    def pick(self, text, used):
        """(item id, how many) for "Silk Cloth x2"; of two items with one name, one already in recipes."""
        m = re.match(r'(.*?)(?:\s+x\s*(\d+)?)?$', text.strip())
        if re.search(r'\sx$', text.strip()):        # "Raetic Arrow x": how many isn't known
            if m.group(1) not in FIRST_YIELD:
                self.unknown[text] += 1
                return None
            text = '%s x%d' % (m.group(1), FIRST_YIELD[m.group(1)])
            m = re.match(r'(.*?)\s+x(\d+)$', text)
        name = re.sub(r' Beads( \+\d)$', r' bead necklace\1', ALIASES.get(m.group(1), m.group(1)).replace(': Smth.', ': Smith.'))
        ids = [i for i in self.ids.get(norm(name)) or () if i not in self.puppet]
        if not ids:
            self.unknown[m.group(1)] += 1
            return None
        return max(ids, key=lambda i: (used[i], i)), int(m.group(2) or 1)


def level(text):
    text = (text or '').strip()
    text = re.sub(r'^~\s*(\d+)$', '≤\\1', re.sub(r'^(\d+)\s*~$', r'\1+', text)).replace('~', '-')
    return int(text) if text.isdigit() else text if re.search(r'\w', text) else '?'


def convert(row, names, made, used):
    yields, needs, ingredients = row
    results = []
    for y in yields:
        m = re.match(r'(NQ|HQ\d?)\s*:\s*(.+)', y)
        if m and m.group(1) != 'NQ' and re.search(r'\sx$', m.group(2)):
            continue        # an HQ result without its number
        got = names.pick(m.group(2), made) if m else None
        if got is None and (not m or m.group(1) == 'NQ'):
            return None
        if got and list(got) not in results[-1:]:
            results.append(list(got))
    items = [names.pick(i, used) for i in ingredients]
    if not results or len(items) < 2 or None in items:
        return None
    needs = ' / '.join(needs)
    skills = [[c, level(lv)] for c, lv in SKILL.findall(needs.split('Key Item')[0].replace('Blacksmithing', 'Smithing'))]
    count = collections.Counter()
    for iid, n in items[1:]:
        count[iid] += n
    if sum(count.values()) > 8:
        return None
    if not skills and needs == 'Any craft':     # the spheres for a crafting shield's last phase
        skills = [['Any craft', '?']]
    if not skills:
        return None
    return [0, int('Key Item' in needs), skills, items[0][0], [[i, n] for i, n in count.items()], results]


def differs(a, b):
    """How many items two recipes don't share (the crystal counts as one)."""
    x, y = (collections.Counter(dict([(r[3], 1)] + [(i, n) for i, n in r[4]])) for r in (a, b))
    return sum(((x - y) + (y - x)).values())


def main(items, pages):
    names = Names(items)
    with gzip.open(BOOK, 'rt', encoding='utf-8') as f:
        book = json.load(f)['recipes']
    made, used = collections.Counter(), collections.Counter()
    for r in book:
        used.update([r[3]] + [i for i, _n in r[4]])
        if not r[0]:
            made.update({i for i, _n in r[5]})
    same = lambda r: (names.name.get(r[3]), tuple(sorted((names.name.get(i), n) for i, n in r[4])))
    have = collections.defaultdict(set)
    for r in book:
        for i, _n in r[5]:
            have[names.name.get(i)].add(same(r))
    by_result = collections.defaultdict(list)
    for r in book:
        if not r[0]:
            for i in {i for i, _n in r[5]}:
                by_result[i].append(r)
    out, seen, total, skipped, other = [], set(), 0, [], []
    for path in pages:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        for rows in data.values():
            for row in rows:
                total += 1
                r = convert(row, names, made, used)
                if r is None:
                    skipped.append(row)
                    continue
                k = (r[5][0][0], same(r))
                if k in seen or same(r) in have[names.name.get(r[5][0][0])]:
                    continue
                seen.add(k)
                close = [b for b in by_result[r[5][0][0]] if differs(b, r) <= 4]
                if close:       # the same recipe, but the two sources disagree on part of it: keep the book's
                    other.append((r, close[0]))
                    continue
                out.append(r)
    out.sort(key=lambda r: (r[5][0][0], str(r[2])))
    kit_sets = {}
    by_name = {n: i for i, n in names.name.items() if KIT.match(n)}
    for n, iid in sorted(by_name.items(), key=lambda x: x[1]):
        if ' Kit ' in n:
            kit_sets[iid] = by_name.get(n.replace(' Kit ', ' Set '), 0)
    body = ',\n'.join(json.dumps(r, separators=(',', ':')) for r in out)
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write('"""MogWatch viewer: data for mogwatch_recipes_more.py, made by tools/build_recipes_more.py.\n\n'
                'Facts (items, amounts, crafts, levels) from BG-Wiki (www.bg-wiki.com). One recipe a line:\n'
                '[desynth, key item, [[craft, level or rank]...], crystal, [[ingredient, n]...], [[result, n]...]]\n"""\n'
                "# guild kit: the set of its level (0: there's none)\nKIT_SETS = %r\n\n"
                "# an automaton's own entry for an attachment: the item you make\nATTACHMENTS = %r\n\n"
                "ROWS = '''[\n%s\n]'''\n" % (kit_sets, names.puppet, body))
    return dict(out=out, other=other, skipped=skipped, unknown=names.unknown, total=total, names=names, book=book)


if __name__ == '__main__':
    got = main(sys.argv[1], sys.argv[2:])
    print('%d recipes read, %d added, %d kept as the book has them (the sources differ), %d left out'
          % (got['total'], len(got['out']), len(got['other']), len(got['skipped'])))
    print('unknown names:', dict(got['unknown']))
