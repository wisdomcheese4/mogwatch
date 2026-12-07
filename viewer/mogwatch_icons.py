"""MogWatch viewer: item icons from the player's own FFXI game files.

The game keeps every item's 32x32 icon in its item data files (ROM/*.DAT).
MogWatch reads an item's icon from there the first time it's needed, saves
it as a PNG in the "icons" folder next to MogWatch, and uses that file from
then on, so each item is read from the game files only once. Phones get the
same PNGs from the viewer (/icon/<id>.png). If the game files can't be read,
an icon set from the lootpopup addon (addons/lootpopup/icons/<id>.png) is
used instead, when it's there.

The idea of reading the icons from the game's item files comes from the
equipviewer Windower addon; this is MogWatch's own reader.

How an item record is laid out (found by looking at the files):
  * Item files are made of 0x1400-byte records, one per item, in item-number
    order. Every byte of a record is stored rotated by 5 bits.
  * The record's first 4 bytes (after un-rotating) are its item number.
  * At 0x295 is a Windows BITMAPINFOHEADER (40 bytes) for a 32x32, 8-bit
    image, followed by a 256-colour palette (blue, green, red, alpha; the
    game's alpha runs 0-128) and 32 rows of 32 palette indexes, bottom row
    first.
"""
import os
import re
import struct
import sys
import threading
import zlib

RECORD = 0x1400
BIH_AT = 0x295
ICON_END = BIH_AT + 40 + 1024 + 1024

# Which item file holds which item numbers: (first, last, file under ROM).
# (Where the game keeps each range of item numbers; the same table every
# icon tool uses.)
ITEM_FILES = [
    (0x0000, 0x0FFF, '118/106'),     # general items
    (0x1000, 0x1FFF, '118/107'),     # usable items
    (0x2000, 0x21FF, '118/110'),     # automaton parts
    (0x2200, 0x27FF, '301/115'),     # general items 2
    (0x2800, 0x3FFF, '118/109'),     # armor
    (0x4000, 0x59FF, '118/108'),     # weapons
    (0x5A00, 0x6FFF, '286/73'),      # armor 2
    (0x7000, 0x73FF, '217/21'),      # maze items
    (0x7400, 0x77FF, '288/80'),      # instinct items
    (0xF000, 0xF1FF, '288/67'),      # monipulator items
    (0xFFFF, 0xFFFF, '174/48'),      # gil
]

_ROT = bytes(((b >> 5) | (b << 3)) & 0xFF for b in range(256))


def unrotate(data):
    return data.translate(_ROT)


def item_file(item_id):
    """(ROM-relative file, record number) for an item, or None."""
    for first, last, path in ITEM_FILES:
        if first <= item_id <= last:
            return path, item_id - first
    return None


def ffxi_paths(reported=None):
    """Folders that may be the game's "FINAL FANTASY XI" folder: the one the
    addon reported, then the PlayOnline installs listed in the registry."""
    out = []
    if reported:
        out.append(reported)
    if sys.platform == 'win32':
        try:
            import winreg
            for root in ('SOFTWARE\\WOW6432Node', 'SOFTWARE'):
                for region in ('PlayOnlineUS', 'PlayOnlineEU', 'PlayOnline'):
                    try:
                        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, '%s\\%s\\InstallFolder' % (root, region)) as k:
                            out.append(winreg.QueryValueEx(k, '0001')[0])
                    except OSError:
                        pass
        except ImportError:
            pass
    seen, good = set(), []
    for p in out:
        if p and isinstance(p, str):
            p = os.path.normpath(p)
            if p.lower() not in seen and os.path.isfile(os.path.join(p, 'ROM', '118', '106.DAT')):
                seen.add(p.lower())
                good.append(p)
    return good


def read_icon(ffxi_dir, item_id):
    """An item's icon from the game files: (32, 32, rgba bytes, top row
    first), or None."""
    where = item_file(item_id)
    if where is None:
        return None
    path = os.path.join(ffxi_dir, 'ROM', *where[0].split('/')) + '.DAT'
    try:
        with open(path, 'rb') as f:
            f.seek(where[1] * RECORD)
            raw = f.read(RECORD)
    except OSError:
        return None
    if len(raw) < ICON_END:
        return None
    rec = unrotate(raw[:ICON_END])
    if struct.unpack_from('<I', rec, 0)[0] != item_id:
        return None             # not the record we expected: better no icon than a wrong one
    size, width, height, _planes, bits = struct.unpack_from('<IiiHH', rec, BIH_AT)
    if size != 40 or width != 32 or abs(height) != 32 or bits != 8:
        return None
    pal_at = BIH_AT + 40
    palette = []
    for i in range(256):
        b, g, r, a = rec[pal_at + i * 4:pal_at + i * 4 + 4]
        palette.append(bytes((r, g, b, min(255, a * 2))))
    pix_at = pal_at + 1024
    rows = [rec[pix_at + y * 32:pix_at + y * 32 + 32] for y in range(32)]
    if height > 0:
        rows.reverse()          # stored bottom row first
    return 32, 32, b''.join(palette[p] for row in rows for p in row)


def png_bytes(width, height, rgba):
    """A PNG file of an RGBA image (written by hand: no image library needed)."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF)
    stride = width * 4
    raw = b''.join(b'\x00' + rgba[y * stride:(y + 1) * stride] for y in range(height))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


ID_RE = re.compile(r'^\d{1,5}$')


class IconStore:
    """Item icons as PNG files: icons/<id>.png next to MogWatch.

    cache_dir: where the PNGs go. get_ffxi(): the FFXI folder the addon
    reported (or None). get_addon_dir(): the mogwatch addon folder (for the
    lootpopup fallback), or None."""

    def __init__(self, cache_dir, get_ffxi=None, get_addon_dir=None):
        self.cache_dir = cache_dir
        self.get_ffxi = get_ffxi or (lambda: None)
        self.get_addon_dir = get_addon_dir or (lambda: None)
        self._missing = set()       # items with no icon anywhere (asked once per run)
        self._lock = threading.Lock()
        self._ffxi = None

    def _game_dir(self):
        if self._ffxi is None or not os.path.isdir(self._ffxi):
            found = ffxi_paths(self.get_ffxi())
            self._ffxi = found[0] if found else ''
        return self._ffxi

    def _fallback(self, item_id):
        addon = self.get_addon_dir()
        if not addon:
            return None
        path = os.path.join(os.path.dirname(os.path.normpath(addon)), 'lootpopup', 'icons', '%d.png' % item_id)
        return path if os.path.isfile(path) else None

    def available(self):
        """True when icons can be had at all (game files or the fallback set)."""
        if self._game_dir():
            return True
        addon = self.get_addon_dir()
        return bool(addon and os.path.isdir(os.path.join(os.path.dirname(os.path.normpath(addon)), 'lootpopup',
                                                          'icons')))

    def path(self, item_id):
        """The PNG file for an item, made from the game files the first time
        it's asked for; None when there's no icon."""
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            return None
        if not 0 < item_id <= 0xFFFF or item_id in self._missing:
            return None
        target = os.path.join(self.cache_dir, '%d.png' % item_id)
        if os.path.isfile(target):
            return target
        with self._lock:
            if os.path.isfile(target):
                return target
            game = self._game_dir()
            icon = read_icon(game, item_id) if game else None
            if icon is not None:
                try:
                    os.makedirs(self.cache_dir, exist_ok=True)
                    tmp = target + '.tmp'
                    with open(tmp, 'wb') as f:
                        f.write(png_bytes(*icon))
                    os.replace(tmp, target)
                    return target
                except OSError:
                    pass
            fallback = self._fallback(item_id)
            if fallback:
                return fallback
            self._missing.add(item_id)
            return None

    def png(self, item_id):
        """The PNG bytes for an item, or None (for the phone page)."""
        p = self.path(item_id)
        if not p:
            return None
        try:
            with open(p, 'rb') as f:
                return f.read()
        except OSError:
            return None


class TkIcons:
    """Tk images of the icons, made once per item and size."""

    def __init__(self, store, size=32):
        self.store = store
        self.size = size
        self._images = {}

    def get(self, item_id, size=None):
        size = size or self.size
        key = (item_id, size)
        if key in self._images:
            return self._images[key]
        img = None
        p = self.store.path(item_id)
        if p:
            try:
                from PIL import Image, ImageTk
                with Image.open(p) as im:
                    im = im.convert('RGBA')
                    if im.size != (size, size):
                        im = im.resize((size, size), Image.LANCZOS)
                    img = ImageTk.PhotoImage(im)
            except Exception:       # no Pillow, or an unreadable file: plain Tk
                try:
                    import tkinter as tk
                    img = tk.PhotoImage(file=p)
                    if size and img.width() >= size * 2:
                        img = img.subsample(img.width() // size)
                except Exception:
                    img = None
        self._images[key] = img
        return img
