"""MogWatch viewer: prices, sales and recipes from FFXIAH (www.ffxiah.com).

Only an item's own page is read (https://www.ffxiah.com/item/<id>), which
FFXIAH's robots.txt allows; its search, API and graph pages are not used.
A page is read only when you tap something that needs it (AH price, a
recipe lookup, the AH listings' Refresh), at most one request every
REQUEST_GAP seconds, and each answer is kept for CACHE_FOR seconds. The
server is the one picked in Menu > AH price server (FFXIAH picks it from
a 'sid' cookie). Everything shown comes from FFXIAH: credit them.

    servers()                   [(id, name)] in name order
    server() / set_server(id)   the server picked (None until one is)
    configure(load, save)       once at startup (the settings file)
    fetch(item_id, stack=False) {'sales': [...], 'recipes': [...], 'stack': bool,
                                 'median': n or None, 'stock': n or None, 'name': str, 'at': when}
    stock_text(result, stack)   "On the AH now: ..." from the page's Stock row (1.9.0)
                                (raises FfxiahError; call it off the Tk thread)
    fetch_async(widget, item_id, stack, done)   done(result, error) on the Tk thread
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request

BASE = 'https://www.ffxiah.com'
CREDIT = 'Prices and sales from FFXIAH.com'
REQUEST_GAP = 2.0
CACHE_FOR = 15 * 60
TIMEOUT = 15
USER_AGENT = 'Mozilla/5.0 (compatible; MogWatch)'
SETTING = 'ffxiahServer'

SERVERS = {1: 'Bahamut', 2: 'Shiva', 5: 'Phoenix', 6: 'Carbuncle', 7: 'Fenrir', 8: 'Sylph', 9: 'Valefor',
           11: 'Leviathan', 12: 'Odin', 16: 'Quetzalcoatl', 17: 'Siren', 20: 'Ragnarok', 23: 'Cerberus',
           25: 'Bismarck', 27: 'Lakshmi', 28: 'Asura'}

_store = {'load': None, 'save': None}
_cache = {}                 # (server, item, stack) -> result
_lock = threading.Lock()
_net = threading.Lock()     # one request at a time
_last = [0.0]
_opener = [None]            # tests swap this for a fake: fn(url, headers) -> html text


class FfxiahError(Exception):
    pass


def configure(load, save):
    _store['load'], _store['save'] = load, save


def servers():
    return sorted(SERVERS.items(), key=lambda kv: kv[1])


def server():
    load = _store['load']
    try:
        sid = (load() if load else {}).get(SETTING)
    except Exception:
        sid = None
    return sid if sid in SERVERS else None


def server_name(sid=None):
    return SERVERS.get(sid if sid is not None else server(), '')


def set_server(sid):
    load, save = _store['load'], _store['save']
    if load is None or save is None or (sid is not None and sid not in SERVERS):
        return False
    s = load()
    s[SETTING] = sid
    save(s)
    return True


def _get(url, sid):
    if _opener[0] is not None:
        return _opener[0](url, {'Cookie': 'sid=%d' % sid})
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Cookie': 'sid=%d' % sid,
                                               'Accept': 'text/html'})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:       # follows the redirect to /item/<id>/<name>
        return r.read().decode('utf-8', 'replace')


def _json_after(html, name):
    """The JSON value assigned to `name` in the page's script (Item.sales = [...];)."""
    m = re.search(r'%s\s*=\s*' % re.escape(name), html)
    if not m:
        return None
    try:
        value, _end = json.JSONDecoder().raw_decode(html, m.end())
    except ValueError:
        return None
    return value


def _num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse(html):
    """The parts MogWatch uses from an item page."""
    sales = []
    for s in _json_after(html, 'Item.sales') or []:
        if not isinstance(s, dict):
            continue
        sales.append({'price': _num(s.get('price')), 'at': _num(s.get('saleon')),
                      'seller': str(s.get('seller_name') or ''), 'buyer': str(s.get('buyer_name') or '')})
    recipes = []
    for r in _json_after(html, 'Item.recipes') or []:
        if isinstance(r, dict):
            recipes.append(_recipe(r))
    stack = _json_after(html, 'Item.stack')
    name = ''
    m = re.search(r'<title>\s*([^<|]+?)\s*(?:\||-|<)', html)
    if m:
        name = m.group(1).strip()
    prices = [s['price'] for s in sales if s['price']]
    median = sorted(prices)[len(prices) // 2] if prices else None
    return {'sales': sales, 'recipes': recipes, 'stack': bool(stack), 'median': median, 'name': name,
            'stock': _stock(html)}


def _stock(html):
    """How many are up on the AH now, from the page's Stock row (for the view
    asked for: single, or stacks with ?stack=1). None when the page has none."""
    m = re.search(r'<td>\s*Stock\s*</td>\s*<td>\s*<span\s+class=[\'"]?stock[\'"]?\s*>\s*([\d,]+)\s*</span>', html)
    return _num(m.group(1).replace(',', '')) if m else None


def stock_text(result, stack):
    """The line for the AH price window: how many are for sale now, or that
    FFXIAH doesn't say (never a guess)."""
    n = (result or {}).get('stock')
    if not isinstance(n, int):
        return "On the AH now: FFXIAH doesn't give a count"
    if stack:
        return 'On the AH now: %d stack%s' % (n, '' if n == 1 else 's')
    return 'On the AH now: %d single' % n


def _item(d):
    d = d if isinstance(d, dict) else {}
    return {'id': _num(d.get('int_id')), 'name': str(d.get('en_name') or ''), 'median': _num(d.get('median')),
            'stack_median': _num(d.get('stack_median'))}


def _recipe(r):
    mats = r.get('materials') if isinstance(r.get('materials'), dict) else {}
    results = r.get('results') if isinstance(r.get('results'), dict) else {}
    ingredients = []
    for k in range(1, 9):
        iid, q = _num(r.get('i%d' % k)), _num(r.get('i%dq' % k)) or 1
        if iid:
            info = _item(mats.get(str(iid)))
            info['id'] = iid
            ingredients.append(dict(info, n=q))
    made = []
    for k in range(1, 5):
        iid, q = _num(r.get('r%d' % k)), _num(r.get('r%dq' % k)) or 1
        if iid:
            info = _item(results.get(str(iid)))
            info['id'] = iid
            made.append(dict(info, n=q))
    skills = []
    for s in r.get('skills') or []:
        if isinstance(s, dict):
            skills.append({'craft': str(s.get('guild_name') or ''), 'level': _num(s.get('level'))})
    crystal = _item(r.get('crystal'))
    return {'id': _num(r.get('recipe_id')), 'crystal': crystal, 'ingredients': ingredients, 'results': made,
            'skills': skills}


def fetch(item_id, stack=False, sid=None, now=time.time):
    sid = sid if sid is not None else server()
    if sid is None:
        raise FfxiahError('no server')
    item_id = int(item_id)
    key = (sid, item_id, bool(stack))
    with _lock:
        hit = _cache.get(key)
        if hit is not None and now() - hit['at'] < CACHE_FOR:
            return hit
    url = '%s/item/%d%s' % (BASE, item_id, '?stack=1' if stack else '')
    with _net:
        with _lock:             # asked for meanwhile (PC and phone at once): one request, not two
            hit = _cache.get(key)
            if hit is not None and now() - hit['at'] < CACHE_FOR:
                return hit
        wait = REQUEST_GAP - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            html = _get(url, sid)
        except urllib.error.HTTPError as e:
            raise FfxiahError('FFXIAH answered %d' % e.code)
        except Exception as e:     # no connection, timeout
            raise FfxiahError('could not reach FFXIAH (%s)' % (getattr(e, 'reason', None) or e))
        finally:
            _last[0] = time.monotonic()
    result = parse(html)
    result['at'] = now()
    result['server'] = sid
    result['item'] = item_id
    with _lock:
        _cache[key] = result
        if len(_cache) > 300:
            for k, _v in sorted(_cache.items(), key=lambda kv: kv[1]['at'])[:100]:
                _cache.pop(k, None)
    return result


def cached(item_id, stack=False, sid=None, now=time.time):
    sid = sid if sid is not None else server()
    hit = _cache.get((sid, int(item_id), bool(stack)))
    return hit if hit is not None and now() - hit['at'] < CACHE_FOR else None


def fetch_async(widget, item_id, stack, done):
    """Fetches on a thread; done(result, error_text) runs on the Tk thread
    (the widget checks for the answer: Tk can't be called from the thread)."""
    box = []

    def work():
        try:
            box.append((fetch(item_id, stack), None))
        except FfxiahError as e:
            box.append((None, str(e)))
        except Exception as e:   # pragma: no cover - a page FFXIAH changed
            box.append((None, "FFXIAH's page could not be read (%s)" % e))

    def poll():
        try:
            if not widget.winfo_exists():
                return
        except Exception:
            return
        if box:
            done(*box[0])
        else:
            widget.after(60, poll)
    threading.Thread(target=work, daemon=True).start()
    widget.after(60, poll)


def when_text(at, now=None):
    if not at:
        return ''
    now = now or time.time()
    gap = max(0, now - at)
    if gap < 3600:
        return '%d min ago' % max(1, gap // 60)
    if gap < 86400:
        return '%d h ago' % (gap // 3600)
    if gap < 86400 * 60:
        return '%d days ago' % (gap // 86400)
    return time.strftime('%b %d %Y', time.localtime(at))


def gil(n):
    return '{:,}'.format(n) if isinstance(n, int) else '—'
