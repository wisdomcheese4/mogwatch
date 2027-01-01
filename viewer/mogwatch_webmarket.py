"""MogWatch viewer: crafting and the market on phones and tablets.

The phone page's Craft group (Synth log, Craft skills, Recipes, Bazaar
sales, AH listings) and its AH price sheet get their data from here:

    extra_for(char)             each frame's 'craft' part for one character
                                (mogwatch_multi.Character's books, kept on the PC)
    Market(send_line, char_for, name_for)
        .get(path, query)       -> (status, body) or None (not one of these)
        .post(path, body)       -> (status, body) or None

    GET  /api/ahprice?item=&stack=     last 10 FFXIAH sales on your server, and how many are up now
    GET  /api/recipes/search?q=        item names (Windower's item list)
    GET  /api/recipes/item?item=       the recipes that make it (FFXIAH, and the recipe book)
    POST /api/have {char, ids}         ask the addon what's in your bags
    POST /api/ahlist/refresh {char}    look for your sales on FFXIAH
    POST /api/ahlist/clear {char}      drop the listings that are over
    POST /api/ahlist/remove {char, k}  drop one listing (one the game no longer has)
    POST /api/bazaar/clear {char}      empty the bazaar's Sold list

Everything FFXIAH is looked up only when the phone asks (a tap), through
the same rate limit and cache as the PC (mogwatch_ffxiah.py). The Synth
button goes through /api/gamecmd like every other game command (PIN,
local network only, mogwatch_gamecmd.py).
"""
import mogwatch_ahlistings as ahlistings
import mogwatch_bazaarprice as bazaarprice
import mogwatch_ffxiah as ffxiah
import mogwatch_itemnames as itemnames
import mogwatch_recipebook as recipebook
import mogwatch_recipes as recipes
import mogwatch_recipes_more as more
import mogwatch_synthlog as synthlog

ROWS = 60
NO_SERVER = 'Pick your server on the PC first: Menu > AH price server.'


def _synth(book):
    if book is None:
        return None
    rows = []
    for e in book.history[-ROWS:][::-1]:
        rows.append({'at': e.get('at'), 'res': synthlog.result_text(e), 'ok': e.get('r') == 0, 'q': e.get('q') or 0,
                     'it': e.get('it'),
                     'made': '%s%s' % (e.get('name') or '', ' x%d' % e['n'] if e.get('r') == 0 and (e.get('n') or 0) > 1 else ''),
                     'lost': synthlog.lost_text(e), 'su': synthlog.skillup_text(e)})
    return {'sum': synthlog.summary_text(book.stats()), 'rows': rows, 'lost': book.lost_rows(), 'rev': book.rev}


def _skills(book):
    if book is None:
        return None
    return [{'id': sid, 'n': name, 'lv': lv, 'rk': rank, 'cap': cap, 'p': prog, 's': sess}
            for sid, name, lv, rank, cap, prog, sess in book.rows()]


def _bazaar(book, store=None):
    """For sale (in your bazaar now, from the inventory) and Sold (one row per
    item and price, with the list's total)."""
    if book is None:
        return None
    groups = book.sold_groups()
    sold = [{'it': g['it'], 'name': g['name'], 'n': g['n'], 'p': g['p'], 'g': g['g'], 'at': g['at'], 'by': g['by']}
            for g in groups[:ROWS]]
    sale = bazaarprice.for_sale(store) if store is not None else None
    return {'session': book.session_total(), 'soldTotal': sum(g['g'] or 0 for g in groups),
            'soldN': sum(g['n'] for g in groups), 'sold': sold, 'sale': sale}


def _ah(book):
    if book is None:
        return None
    return [{'name': l.get('name') or 'Item #%s' % l.get('it'), 'it': l.get('it'), 'n': l.get('n'), 'p': l.get('p'),
             't': l.get('t'), 'st': ahlistings.STATUS.get(l['st'], l['st']), 'sold': l['st'] == 'sold',
             'c': l['st'] if l['st'] in ahlistings.COLOR else '',
             'buyer': l.get('buyer') or '', 'how': l.get('how') or '', 'k': l.get('k')}
            for l in book.listings[-ROWS:][::-1]]


def extra_for(char):
    if char is None or getattr(char, 'synth', None) is None:
        return None
    return {'synth': _synth(char.synth), 'skills': _skills(char.crafts), 'bazaar': _bazaar(char.bazaar, getattr(char, 'inventory', None)),
            'ah': _ah(char.ah), 'have': getattr(char, 'have', None) or {}, 'server': ffxiah.server_name() or None}


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class Market:
    def __init__(self, send_line, char_for, name_for):
        self.send_line = send_line          # (line, char key) -> bool
        self.char_for = char_for            # char key or None -> Character or None
        self.name_for = name_for            # char key or None -> its name

    def get(self, path, q):
        one = lambda k: (q.get(k) or [None])[0]
        if path == '/api/ahprice':
            item = _int(one('item'))
            if item is None or item <= 0:
                return 400, {'error': 'bad item'}
            if ffxiah.server() is None:
                return 200, {'error': NO_SERVER, 'server': None}
            itemnames.ensure()
            try:
                r = ffxiah.fetch(item, stack=one('stack') == '1')
            except ffxiah.FfxiahError as e:
                return 200, {'error': 'No prices: %s.' % e}
            sales = [s for s in r['sales'] if s.get('price')][:10]
            return 200, {'server': ffxiah.server_name(), 'sales': sales, 'at': r['at'], 'stack': itemnames.stack(item),
                         'name': itemnames.name(item) or r.get('name') or '', 'stock': r.get('stock'),
                         'stockText': ffxiah.stock_text(r, one('stack') == '1')}
        if path == '/api/recipes/search':
            if not itemnames.ready():
                itemnames.ensure()
                if not itemnames._state['root']:
                    return 200, {'error': "Windower's item list wasn't found on the PC (it comes from Windower's res folder).", 'hits': []}
                return 200, {'loading': True, 'hits': []}
            return 200, {'hits': [[i, n] for i, n in itemnames.search(one('q') or '', 30, recipebook.has)]}
        if path == '/api/recipes/item':
            item = _int(one('item'))
            if item is None or item <= 0:
                return 400, {'error': 'bad item'}
            r, note = {}, ''
            if ffxiah.server() is None:
                error = note = NO_SERVER
            else:
                try:
                    r, error = ffxiah.fetch(item), None
                except ffxiah.FfxiahError as e:
                    error, note = 'No recipe: %s.' % e, 'No prices: %s.' % e
            found = recipes.recipes_making(r, item)
            if error and not found:
                return 200, {'error': error}
            out = [dict(rc, skill=recipes.skill_text(rc), spec=recipes.spec(rc)) for rc in found]
            note = ' '.join(t for t in (more.note(item), note) if t)
            return 200, {'recipes': out, 'name': itemnames.name(item) or r.get('name') or '', 'note': note}
        return None

    def post(self, path, body):
        char = body.get('char') if isinstance(body.get('char'), str) else None
        if path == '/api/have':
            ids = [i for i in (body.get('ids') or []) if isinstance(i, int) and not isinstance(i, bool) and 0 < i < 65536][:40]
            if not ids:
                return 400, {'ok': False}
            ok = bool(self.send_line('MOGREQ1 have ' + ','.join(str(i) for i in ids), char))
            return 200, {'ok': ok}
        if path == '/api/bazaar/clear':
            book = getattr(self.char_for(char), 'bazaar', None)
            n = book.clear_sold() if book is not None else 0
            return 200, {'ok': True, 'msg': ('Cleared %d sale%s.' % (n, '' if n == 1 else 's')) if n else
                         'Nothing sold to clear.'}
        if path == '/api/ahlist/clear':
            book = getattr(self.char_for(char), 'ah', None)
            n = book.clear_finished() if book is not None else 0
            return 200, {'ok': True, 'msg': ('Cleared %d finished listing%s.' % (n, '' if n == 1 else 's')) if n else
                         'Nothing finished to clear.'}
        if path == '/api/ahlist/remove':
            book = getattr(self.char_for(char), 'ah', None)
            k = body.get('k') if isinstance(body, dict) else None
            ok = book is not None and isinstance(k, str) and book.remove(k)
            return 200, {'ok': bool(ok), 'msg': 'Removed it from this list.' if ok else 'That listing is already gone.'}
        if path == '/api/ahlist/refresh':
            c = self.char_for(char)
            book = getattr(c, 'ah', None)
            if book is None:
                return 200, {'ok': False, 'msg': 'No listings yet.'}
            todo = book.open()
            if not todo:
                return 200, {'ok': True, 'msg': 'Nothing on auction to check.'}
            if ffxiah.server() is None:
                return 200, {'ok': False, 'msg': NO_SERVER}
            found, failed = ahlistings.check_ffxiah(book, todo, self.name_for(char) or '')
            return 200, {'ok': not failed, 'msg': ('FFXIAH: %s' % failed) if failed else
                         ('FFXIAH: %d sold' % found if found else 'FFXIAH: no new sales')}
        return None
