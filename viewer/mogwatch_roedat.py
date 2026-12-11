"""MogWatch viewer: Records of Eminence objectives from the game's own files.

Windower's res folder (roe_objectives.lua) is made from the game's files by
Windower's team, so after a game update it can be days behind: new
objectives show only as "Objective #3780" and retired ones stay listed.
The game keeps the same list in its own files, which the game updates
itself, so MogWatch reads the names, goals and rewards from there too and
lets them win where the two differ.

Where the list is (found by looking at the files; Windower's
ResourceExtractor reads the same records the same way):
  * The objectives are in the game's item files (0x1400-byte records, every
    byte rotated by 5 bits, like the item icons in mogwatch_icons.py), with
    record numbers 0xE000 + the objective number. One file has the English
    text, another the Japanese; which is which is told by the text itself.
  * A record: 00 number (2 bytes), 04 date (YYYYMMDD), 08 repeatable,
    0C goal, 10 sparks, 14 exp, 18 capacity points, 1C accolades, then at
    0x20 its text: a count, then for each text an offset (from 0x20) and a
    type; type 0 text starts 0x1C bytes after its offset and ends with a 0
    byte. Text 0 is the name, text 4 the description.
  * An objective the game has retired (or not filled in) is named ".".

    read(ffxi_dir) -> ({objective: {'name', 'count', 'repeatable', 'sparks',
                        'exp', 'cp', 'accolades', 'desc'}}, retired ids)
    read_categories(ffxi_dir) -> ({category: {'name', 'subs', 'objs'}}, order)
    stamp(ffxi_dir) -> the files' dates and sizes (to see when the game
                       updated them)
"""
import os
import struct

import mogwatch_icons as icons

RECORD = 0x1400
FIRST, LAST = 0xE000, 0xEFFF
# The files the objectives have been in (English and Japanese, and a small
# extra one); any of them may be missing on an older or newer install.
FILES = ('307/16', '307/15', '314/89', '314/88')
TEXT_AT = 0x20


def _path(ffxi_dir, rel):
    return os.path.join(ffxi_dir, 'ROM', *rel.split('/')) + '.DAT'


def stamp(ffxi_dir):
    out = []
    for rel in FILES + CAT_FILES:
        try:
            st = os.stat(_path(ffxi_dir, rel))
            out.append((rel, st.st_mtime, st.st_size))
        except OSError:
            pass
    return tuple(out)


def _text(rec, k):
    """Text number k of an objective record (bytes), or None."""
    return _text_at(rec, TEXT_AT, k)


def _text_at(rec, at, k):
    """Text number k of the texts starting at `at` in a record, or None."""
    try:
        count = struct.unpack_from('<I', rec, at)[0]
        if k >= count or count > 16:
            return None
        off, kind = struct.unpack_from('<ii', rec, at + 4 + 8 * k)
        if kind != 0 or off <= 0:
            return None
        start = at + off + 0x1C
        end = rec.index(b'\0', start)
        return rec[start:end]
    except (struct.error, ValueError):
        return None


def _clean(raw):
    """English text from the game's bytes: plain letters as they are; the
    odd Japanese-encoded symbol decoded; control codes dropped."""
    s = raw.decode('cp932', errors='replace')
    return ''.join(ch for ch in s if ch == '\n' or ch >= ' ').replace('�', '').strip()


def _records(path):
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except OSError:
        return []
    out = []
    for r in range(len(data) // RECORD):
        head = icons.unrotate(data[r * RECORD:r * RECORD + 0x30])
        number = struct.unpack_from('<H', head, 0)[0]
        if not FIRST <= number <= LAST:
            continue
        out.append((number - FIRST, icons.unrotate(data[r * RECORD:(r + 1) * RECORD])))
    return out


def _english(recs):
    """True when a file's names are English (plain letters), not Japanese."""
    names = [_text(rec, 0) for _i, rec in recs[:400]]
    names = [n for n in names if n and n != b'.']
    if not names:
        return False
    plain = sum(1 for n in names if all(b < 0x80 for b in n))
    return plain >= 0.9 * len(names)


def read(ffxi_dir):
    """The objectives in the game's English file(s), and the numbers the
    game has retired (named ".")."""
    objectives, retired = {}, set()
    if not ffxi_dir:
        return objectives, retired
    for rel in FILES:
        recs = _records(_path(ffxi_dir, rel))
        if not recs or not _english(recs):
            continue
        for i, rec in recs:
            raw = _text(rec, 0)
            if raw is None:
                continue
            if raw.strip() in (b'', b'.'):
                if i not in objectives:
                    retired.add(i)
                continue
            repeatable = rec[8] != 0
            count, sparks, exp, cp, accolades = struct.unpack_from('<5i', rec, 0x0C)
            desc = _text(rec, 4)
            objectives[i] = {'id': i, 'name': _clean(raw), 'count': max(1, count), 'repeatable': repeatable,
                             'sparks': sparks, 'exp': exp, 'cp': cp, 'accolades': accolades,
                             'desc': _clean(desc) if desc and desc.strip() != b'.' else ''}
            retired.discard(i)
    return objectives, retired


CAT_FIRST, CAT_LAST = 0xF200, 0xF5FF
CAT_FILES = ('307/24', '307/23')
CAT_TEXT_AT = 0x238          # after the child count and 28 children of 0x14 bytes


def read_categories(ffxi_dir):
    """The game's own objective categories, like Windower's
    roe_categories.lua: ({category: {'name', 'subs', 'objs'}}, file order).
    Each record: 04 how many children, then 28 children of 0x14 bytes (a
    number, 0xF200 + a category or 0xE000 + an objective, and four
    requirements), then the name."""
    if not ffxi_dir:
        return {}, []
    for rel in CAT_FILES:
        try:
            with open(_path(ffxi_dir, rel), 'rb') as f:
                data = f.read()
        except OSError:
            continue
        recs = []
        for r in range(len(data) // RECORD):
            rec = icons.unrotate(data[r * RECORD:(r + 1) * RECORD])
            number = struct.unpack_from('<H', rec, 0)[0]
            if CAT_FIRST <= number <= CAT_LAST:
                recs.append((number - CAT_FIRST, rec))
        names = [(_text_at(rec, CAT_TEXT_AT, 0) or b'') for _c, rec in recs]
        names = [n for n in names if n and n != b'.']
        if not names or sum(1 for n in names if all(b < 0x80 for b in n)) < 0.9 * len(names):
            continue                    # the Japanese file
        cats, order = {}, []
        for cid, rec in recs:
            raw = _text_at(rec, CAT_TEXT_AT, 0)
            if not raw or raw.strip() == b'.':
                continue
            n = min(28, max(0, struct.unpack_from('<i', rec, 4)[0]))
            kids = [struct.unpack_from('<i', rec, 8 + k * 0x14)[0] for k in range(n)]
            cats[cid] = {'name': _clean(raw), 'subs': [c - CAT_FIRST for c in kids if c >= CAT_FIRST],
                         'objs': [c - FIRST for c in kids if FIRST <= c < CAT_FIRST]}
            order.append(cid)
        if cats:
            return cats, order
    return {}, []


def game_dir(payload=None):
    """The game's folder: the one the addon reported, else from the registry."""
    found = icons.ffxi_paths((payload or {}).get('ffxiPath') if isinstance(payload, dict) else None)
    return found[0] if found else None
