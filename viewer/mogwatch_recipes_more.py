"""MogWatch viewer: recipes the recipe book lacked (Craft > Recipes, 1.12.3).

LandSandBoat's list, which the book is built from, has no craft sets (made
with Analysis Crystals, for crafting shields), no crafting shields and not
the newest gear. Those come from BG-Wiki's guild pages, as facts only: which
items, how many, the craft and its level (mogwatch_recipes_more_data.py,
made by tools/build_recipes_more.py). mogwatch_recipebook.py adds them to
its own list.

It also answers for guild kits. A kit ("Cloth. Kit 45") can't be made: the
guild sells it, and it holds everything for one synthesis. What you make for
a crafting shield is the set of that level ("Cloth. Set 45"). Picking a kit
shows both the set and what the kit makes, with a line that says so.

    rows()                   the extra recipes, in the recipe book's form
    kit_rows(item_id, all)   for a kit: the set of its level, then what the kit makes
    item(item_id)            the same item's other number, where the list has two
    note(item_id)            the line to show with a kit, or ''
"""
import json

import mogwatch_itemnames as itemnames
import mogwatch_recipes_more_data as data

KITS = data.KIT_SETS            # the guild kits' item numbers
_kits = {}


def rows():
    return json.loads(data.ROWS)


def item(item_id):
    """The item to look up: an automaton attachment is in the item list twice."""
    return data.ATTACHMENTS.get(item_id, item_id)


def _results(row):
    return {r[0] for r in row[5]}


def kit_rows(item_id, all_rows):
    """[recipes] for a kit, or [] when it isn't one."""
    if item_id not in KITS:
        return []
    if not _kits:
        for row in all_rows:
            if not row[0]:
                for iid, _n in row[4]:
                    if iid in KITS:
                        _kits.setdefault(iid, []).append(row)
    made = _kits.get(item_id, [])
    a_set = data.KIT_SETS.get(item_id)
    return [r for r in all_rows if a_set and a_set in _results(r)] + made


def note(item_id):
    if item_id not in KITS:
        return ''
    a_set = data.KIT_SETS.get(item_id)
    text = "A kit can't be made: the guild sells it, with everything for one synthesis inside. "
    if a_set:
        return text + 'For a crafting shield you make the set, %s, and trade it to the guild for Crafter Points.' \
            % (itemnames.name(a_set) or 'of the same level')
    return text + 'For a crafting shield you make sets, not kits: search for "set" and your craft.'
