"""MogWatch viewer: every currency, without gaining any first (PC and phone).

The addon asks the game for the same two lists its Currencies menu shows
(modules/currencymenu.lua) a few seconds after it loads, and again when a
Currency page opens here or on a phone (at most once every 30 seconds). It
only asks for the lists; nothing in the game changes. The answer comes in
the frame as 'curm': {'s': n, 'a': {label: number}, 'b': {label: number}}
(Currencies and Currencies 2, labels as Windower's packets library names
them).

Currencies the Currency page already knew (sparks, accolades, bayld...)
take their totals from the lists; every other one gets a row of its own.
The chat-line tracker (mogwatch_currency.py) keeps counting what you gain
in between, and the totals are saved for each character.

    install(app)          once, after the app's command server exists
    ask(send, char)       sends the request line (send(line, char)), at most every GAP seconds
"""
import threading
import time

import mogwatch_currency as currency

LINE = 'MOGREQ1 currencies'
GAP = 30
SETTING = 'currencyMenu'
# labels in the game's lists -> the Currency page's own rows
KNOWN = {'Sparks of Eminence': 'sparks', 'Unity Accolades': 'accolades', 'Imperial Standing': 'standing',
         'Allied Notes': 'notes', 'Bayld': 'bayld', 'Cruor': 'cruor', 'Escha Beads': 'beads', 'Escha Silt': 'silt',
         'Mweya Plasm Corpuscles': 'plasm', 'Hallmarks': 'hallmarks', 'Potpourri': 'potpourri',
         'Gallimaufry': 'gallimaufry', 'Kinetic Units': 'kinetic', 'Therion Ichor': 'ichor',
         'Resistance Credits': 'credits', 'Mog Segments': 'segments', 'Zeni': 'zeni', 'Login Points': 'login',
         'Domain Points': 'domain', 'Voidstones': 'voidstones'}

_asked = {}
_lock = threading.Lock()


def ask(send, char):
    """Asks the character's addon for the lists, unless it was asked less
    than GAP seconds ago. Returns True when the line went out."""
    now = time.time()
    with _lock:
        if now - _asked.get(char, -GAP) < GAP:
            return False
        _asked[char] = now
    try:
        return bool(send(LINE, char))
    except Exception:
        return False


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0


def _menu(book):
    """The book's other currencies (label -> {'t', 'at'}), loaded for its character once."""
    if getattr(book, '_menu_for', None) != book.name:
        book._menu_for = book.name
        book.menu = {}
        load = currency._store['load']
        if load is not None and book.name:
            try:
                saved = (load().get(SETTING) or {}).get(book.name) or {}
            except Exception:
                saved = {}
            for label, v in (saved.items() if isinstance(saved, dict) else ()):
                if isinstance(v, dict) and _num(v.get('t')):
                    book.menu[label] = {'t': int(v['t']), 'at': v.get('at') if _num(v.get('at')) else None}
    return book.menu


def _save_menu(book):
    load, save = currency._store['load'], currency._store['save']
    if load is None or save is None or not book.name:
        return
    with currency._lock:
        s = load()
        all_ = s.get(SETTING) if isinstance(s.get(SETTING), dict) else {}
        all_[book.name] = book.menu
        s[SETTING] = all_
        save(s)


def feed_menu(book, curm):
    """The frame's 'curm' part. Returns True when a total changed."""
    if not isinstance(curm, dict) or curm.get('s') is None:
        return False
    values = {}
    for part in ('a', 'b'):
        d = curm.get(part)
        if isinstance(d, dict):
            values.update({str(k): int(v) for k, v in d.items() if _num(v)})
    if not values:
        return False
    menu, now = _menu(book), book.clock()
    totals_changed = menu_changed = False
    for label, v in values.items():
        key = KNOWN.get(label)
        if key is not None:
            old = book.totals.get(key)
            if not old or old['t'] != v:
                book.totals[key] = {'t': v, 'at': now}
                totals_changed = True
        else:
            old = menu.get(label)
            if not old or old['t'] != v:
                menu[label] = {'t': v, 'at': now}
                menu_changed = True
    if totals_changed:
        book._save()
    if menu_changed:
        _save_menu(book)
    return totals_changed or menu_changed


_rows = currency.CurrencyBook.rows


def rows(book):
    """The page's rows, then every other currency from the game's lists, by name."""
    out = _rows(book)
    for label in sorted(_menu(book), key=str.lower):
        m = book.menu[label]
        out.append(['m:' + label, label, m['t'], 0, m['at']])
    return out


currency.CurrencyBook.rows = rows
currency.CurrencyBook.feed_menu = feed_menu

_init = currency.CurrencyView.__init__
_app = {'app': None}


def _view_init(view, *a, **k):
    _init(view, *a, **k)
    # the page opening: ask for fresh lists (at most every GAP seconds)
    view.bind('<Map>', lambda e: _ask_current(), add='+')


def _ask_current():
    app = _app['app']
    if app is not None:
        ask(app.command_server.send_command, app._current_char_key())


currency.CurrencyView.__init__ = _view_init


def install(app):
    _app['app'] = app
