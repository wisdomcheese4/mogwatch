"""MogWatch viewer: the recipe book (Craft > Recipes, 1.12.2).

An FFXIAH item page lists five recipes at most, and for a common material
they're nearly all recipes that use it: Bronze Ingot's page has none that
makes one, so MogWatch said there was no recipe. This is a list of every
recipe that comes with MogWatch (mogwatch_recipes_data.json.gz, built from
LandSandBoat's public game data by tools/build_recipes.py). FFXIAH's own
recipes are still used when its page has them, with their prices; the book
adds the ones it leaves out, and is there with no server picked or no
connection too.

    making(item_id)                  the book's recipes that make an item, in the same
                                     form as mogwatch_ffxiah.parse gives them
    merge(found, item_id, page)      FFXIAH's recipes for it and the book's others
    has(item_id)                     whether the book has a recipe that makes it
"""
import gzip
import json
import os
import sys
import threading

import mogwatch_itemnames as itemnames

FILE = 'mogwatch_recipes_data.json.gz'
_lock = threading.Lock()
_book = {'by_result': None}


def _path():
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in (getattr(sys, '_MEIPASS', here), here):
        path = os.path.join(folder, FILE)
        if os.path.isfile(path):
            return path
    return None


def _load():
    with _lock:
        if _book['by_result'] is None:
            by_result = {}
            try:
                with gzip.open(_path() or FILE, 'rt', encoding='utf-8') as f:
                    rows = json.load(f)['recipes']
            except (OSError, ValueError, KeyError):
                rows = []
            for row in rows:
                for iid in {r[0] for r in row[5]}:
                    by_result.setdefault(iid, []).append(row)
            _book['by_result'] = by_result
        return _book['by_result']


def known_prices(page):
    """{item id: (median, stack median)} from every recipe on an FFXIAH page."""
    out = {}
    for r in (page or {}).get('recipes') or []:
        for it in [r['crystal']] + r['ingredients'] + r['results']:
            if it.get('id') and it.get('median'):
                out[it['id']] = (it['median'], it.get('stack_median'))
    return out


def _item(iid, n, prices):
    median, stack = prices.get(iid, (None, None))
    return {'id': iid, 'name': itemnames.name(iid) or 'Item #%d' % iid, 'median': median, 'stack_median': stack, 'n': n}


def making(item_id, prices=None):
    prices = prices or {}
    out = []
    for desynth, key_item, skills, crystal, ingredients, results in _load().get(int(item_id), []):
        out.append({'id': None, 'crystal': _item(crystal, 1, prices),
                    'ingredients': [_item(i, n, prices) for i, n in ingredients],
                    'results': [_item(i, n, prices) for i, n in results],
                    'skills': [{'craft': c, 'level': lv} for c, lv in skills],
                    'desynth': bool(desynth), 'key_item': bool(key_item)})
    return sorted(out, key=_order)


def has(item_id):
    """Whether the book has a recipe that makes this item."""
    return item_id in _load()


def _order(r):
    """Synths before desynths, then the easiest first."""
    return bool(r.get('desynth')), max([s['level'] or 0 for s in r['skills']] or [0])


def _same(r):
    """What makes two recipes the same one: the crystal and the ingredients."""
    count = {}
    for i in r['ingredients']:
        count[i['id']] = count.get(i['id'], 0) + i['n']
    return r['crystal']['id'], tuple(sorted(count.items()))


def merge(found, item_id, page=None):
    book = making(item_id, known_prices(page))
    by_key = {_same(r): r for r in book}
    out = []
    for r in found:
        known = by_key.get(_same(r))
        if known is not None:
            r = dict(r, desynth=known['desynth'], key_item=known['key_item'])
            # FFXIAH writes 255 for a craft level it doesn't know
            if any((s['level'] or 255) >= 255 for s in r['skills']):
                r['skills'] = known['skills']
        out.append(r)
    have = {_same(r) for r in found}
    # FFXIAH's own first (they have prices), but every synth before the desynths
    return sorted(out + [r for r in book if _same(r) not in have], key=lambda r: bool(r.get('desynth')))
