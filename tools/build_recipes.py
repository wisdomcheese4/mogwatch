"""Builds viewer/mogwatch_recipes_data.json.gz: every recipe, for Craft > Recipes
(mogwatch_recipebook.py).

    python tools/build_recipes.py <synth_recipes.sql>

The file is LandSandBoat's sql/synth_recipes.sql (GPL-3.0,
https://github.com/LandSandBoat/server). Only facts are kept: item numbers,
how many, craft levels. Columns are found by name, from its CREATE TABLE.

Output: {"recipes": [[desynth, key item, [[craft, level]...], crystal,
                      [[ingredient, n]...], [[result, n]...]]...]}
"""
import gzip
import json
import os
import re
import sys

CRAFTS = (('Wood', 'Woodworking'), ('Smith', 'Smithing'), ('Gold', 'Goldsmithing'), ('Cloth', 'Clothcraft'),
          ('Leather', 'Leathercraft'), ('Bone', 'Bonecraft'), ('Alchemy', 'Alchemy'), ('Cook', 'Cooking'))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'viewer', 'mogwatch_recipes_data.json.gz')
VALUE = re.compile(r"\s*(?:'((?:[^'\\]|\\.|'')*)'|([^,()']+))\s*(,|\))")


def rows(sql):
    table = re.search(r'CREATE TABLE[^(]*`synth_recipes`\s*\((.*?)\n\)', sql, re.S).group(1)
    columns = re.findall(r'^\s*`(\w+)`', table, re.M)
    for m in re.finditer(r'^INSERT INTO `synth_recipes` VALUES\s*', sql, re.M):
        at = m.end()
        while sql[at] == '(':
            at, values = at + 1, []
            while True:
                v = VALUE.match(sql, at)
                values.append(v.group(1) if v.group(1) is not None else v.group(2).strip())
                at = v.end()
                if v.group(3) == ')':
                    break
            assert len(values) == len(columns), values
            yield dict(zip(columns, values))
            while sql[at] in ', \r\n':
                at += 1


def number(v):
    return int(v) if v and v != 'NULL' else 0


def recipe(r):
    count = {}
    for k in range(1, 9):
        iid = number(r['Ingredient%d' % k])
        if iid:
            count[iid] = count.get(iid, 0) + 1
    results = [[number(r['Result']), number(r['ResultQty'])]]
    for k in range(1, 4):
        results.append([number(r['ResultHQ%d' % k]), number(r['ResultHQ%dQty' % k])])
    results = [x for k, x in enumerate(results) if x[0] and (not k or x != results[k - 1])]     # HQ tiers alike: once
    skills = [[name, number(r[col])] for col, name in CRAFTS if number(r[col])]
    skills.sort(key=lambda s: -s[1])
    return [number(r['Desynth']), number(r['KeyItem']), skills, number(r['Crystal']),
            [[i, n] for i, n in count.items()], results]


def main(path):
    with open(path, encoding='utf-8') as f:
        out = [recipe(r) for r in rows(f.read())]
    out = [r for r in out if r[3] and r[4] and r[5]]
    data = json.dumps({'recipes': out}, separators=(',', ':')).encode()
    with open(OUT, 'wb') as f:
        f.write(gzip.compress(data, 9, mtime=0))
    print('%d recipes, %d bytes' % (len(out), os.path.getsize(OUT)))


if __name__ == '__main__':
    main(sys.argv[1])
