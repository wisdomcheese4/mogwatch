"""MogWatch viewer: favorite items, so they can't be tossed by accident.

Right-click an item in Loot > Inventory (tap it on a phone) and pick
"Add to favorites". A gold star shows to the left of its picture, and Toss
isn't offered for it any more. To toss it after all, pick "Remove from
favorites" first.

The protection doesn't rely on the menus alone: MogWatch checks every toss
request (from the PC window or a phone) before it goes to the game, and
refuses one for a favorite. Favorites are kept on the PC by item (every
character, every bag) in MogWatch's settings file; phones and tablets
read them from the PC.

Marking favorites isn't a game command: it changes nothing in the game and
works with game commands off.

    install(load, save)              once at startup (after mogwatch_bagmove)
    is_favorite(item_id) -> bool
    set_favorite(item_id, on) -> sorted list of favorite ids
    ids() -> sorted list of favorite ids
    add_menu_item(menu, parent, entry, changed) -> the menu (a new one if None)
    row_image(icons, item_id, size, bazaar=False) -> a Tk image: star, bazaar bag (or a blank) + icon
    STAR                             the star character, for rows without pictures
"""
import threading
import tkinter as tk

import mogwatch_gamecmd as gamecmd

SETTING = 'favorites'
STAR = '★'
STAR_COLOR = (232, 190, 74, 255)        # gold, like the window's trim
MAX = 2000

_lock = threading.Lock()
_ids = set()
_store = {'load': None, 'save': None}
_images = {}


def _item_id(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if 0 < n < 65536 else None


def install(load, save):
    """Reads the favorites and makes toss requests check them."""
    _store['load'], _store['save'] = load, save
    try:
        stored = load().get(SETTING)
    except Exception:
        stored = None
    with _lock:
        _ids.clear()
        for v in stored if isinstance(stored, list) else []:
            n = _item_id(v)
            if n is not None:
                _ids.add(n)
    original = gamecmd.EXTRA_CHECKS.get('toss')
    if original is None or getattr(original, '_favorites', False):
        return

    def check_toss(args):
        problem = original(args)
        if problem:
            return problem
        where = str(args[1]) if len(args) > 1 else ''
        if is_favorite(where.split(':', 1)[0]):
            return "That item is a favorite, so it can't be tossed. Remove it from favorites first."
        return None

    check_toss._favorites = True
    gamecmd.EXTRA_CHECKS['toss'] = check_toss


def is_favorite(item_id):
    n = _item_id(item_id)
    with _lock:
        return n is not None and n in _ids


def ids():
    with _lock:
        return sorted(_ids)


def set_favorite(item_id, on):
    n = _item_id(item_id)
    if n is None:
        return ids()
    with _lock:
        if on and len(_ids) < MAX:
            _ids.add(n)
        elif not on:
            _ids.discard(n)
        now = sorted(_ids)
    load, save = _store['load'], _store['save']
    if load is not None and save is not None:
        settings = load()
        settings[SETTING] = now
        save(settings)
    return now


def entry_id(entry):
    """The item number of an inventory entry ([name, count, id, ...]), or None."""
    return _item_id(entry[2]) if isinstance(entry, (list, tuple)) and len(entry) > 2 else None


# -- PC: the item menu and the star ---------------------------------------------

def add_menu_item(menu, parent, entry, changed):
    """Adds "Add to favorites" (or "Remove from favorites") to an item's
    right-click menu. changed() redraws the list."""
    n = entry_id(entry)
    if n is None:
        return menu
    th = gamecmd.THEME
    if menu is None:
        menu = tk.Menu(parent, tearoff=0, bg=th['PANEL_BG'], fg=th['TEXT'], activebackground=th['GOLD'],
                       activeforeground=th['BG'], font=(th['FONT'], 9))
    else:
        menu.add_separator()
    if is_favorite(n):
        menu.add_command(label='Remove from favorites', command=lambda: (set_favorite(n, False), changed()))
    else:
        menu.add_command(label=STAR + ' Add to favorites (can\'t be tossed or sold)',
                         command=lambda: (set_favorite(n, True), changed()))
    return menu


def _star(size):
    """A gold five-pointed star, size x size (Pillow)."""
    import math
    from PIL import Image, ImageDraw
    scale = 4                                   # drawn large, then shrunk: smooth edges
    big = size * scale
    im = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    cx, cy, r_out = big / 2, big / 2 + big * 0.04, big * 0.48
    r_in = r_out * 0.4
    points = []
    for i in range(10):
        r = r_out if i % 2 == 0 else r_in
        a = -math.pi / 2 + i * math.pi / 5
        points.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    ImageDraw.Draw(im).polygon(points, fill=STAR_COLOR)
    return im.resize((size, size), Image.LANCZOS)


def _bag(size):
    """MogWatch's own bazaar mark: a small tied coin pouch, size x size (Pillow)."""
    from PIL import Image, ImageDraw
    scale = 4
    b = size * scale
    im = Image.new('RGBA', (b, b), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    edge, body, tie = (92, 58, 26, 255), (214, 160, 86, 255), (240, 206, 92, 255)
    w = max(2, b // 14)
    d.polygon([(b * .26, b * .04), (b * .38, b * .09), (b * .50, b * .04), (b * .62, b * .09), (b * .74, b * .04),
               (b * .60, b * .30), (b * .40, b * .30)], fill=body, outline=edge, width=w)   # the gathered top
    d.ellipse((b * .10, b * .30, b * .90, b * .97), fill=body, outline=edge, width=w)   # the pouch
    d.rounded_rectangle((b * .30, b * .23, b * .70, b * .35), radius=b * .05, fill=tie, outline=edge, width=w)  # the tie
    d.text((b * .5, b * .66), 'G', fill=edge, anchor='mm', font=_font(int(b * .42)))
    return im.resize((size, size), Image.LANCZOS)


def _font(px):
    from PIL import ImageFont
    for name in ('georgiab.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            pass
    return ImageFont.load_default()


def row_image(icons, item_id, size=22, bazaar=False):
    """The picture for an item's row: a gold star for a favorite, a bazaar
    bag for an item in your bazaar (or a blank the same width, so the
    pictures line up) and then the item's icon. None if there's nothing to
    show; falls back to the plain icon without Pillow."""
    icon = icons.get(item_id, size) if icons is not None and item_id else None
    fav = is_favorite(item_id)
    mark = 'bazaar' if bazaar else ('fav' if fav else '')
    key = (item_id, size, mark, icon is not None)
    if key in _images:
        return _images[key]
    image = icon
    try:
        from PIL import Image, ImageTk
        star_size = max(10, size * 2 // 3)
        gap = 3
        im = Image.new('RGBA', (star_size + gap + size, size), (0, 0, 0, 0))
        if mark:
            im.alpha_composite((_bag if mark == 'bazaar' else _star)(star_size), (0, (size - star_size) // 2))
        path = icons.store.path(item_id) if icon is not None else None
        if path:
            with Image.open(path) as src:
                im.alpha_composite(src.convert('RGBA').resize((size, size), Image.LANCZOS), (star_size + gap, 0))
        if mark or path:
            image = ImageTk.PhotoImage(im)
    except Exception:
        image = icon
    _images[key] = image
    return image
