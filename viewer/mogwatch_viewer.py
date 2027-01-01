#!/usr/bin/env python3
"""
MogWatch Windows Viewer
------------------------
A standalone desktop window that listens for the MogWatch UDP status frames
the Windower addon (mogwatch.lua) sends, and displays them live. Meant for
the loopback / same-machine case (default 127.0.0.1:8080), which needs no
pairing or encryption.

Run with a normal Python 3 install (no extra packages required for
PNG/GIF/PPM/PGM maps -- install Pillow with `pip install Pillow` to also
support JPEG/BMP/TIFF/WEBP map images):
    python mogwatch_viewer.py
    python mogwatch_viewer.py --port 9090        (if you changed the port)

Drag the window to your second monitor and leave it open while you play.
Click "Open Map" for a separate window that shows whichever map image(s)
you've supplied for your current zone, from a "Maps" folder next to this
script -- see scan_maps_folder() below for the naming convention. Each map
can be calibrated (two or more clicks where you're standing) to show your
live position on it -- see MapWindow.
"""

import argparse
import json
import math
import os
import re
import socket
import struct
import sys
import threading
import time
import types
import queue
import webbrowser
import urllib.request
import urllib.error
from fractions import Fraction
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox, simpledialog

# Bump this with every release. Compared against GitHub's latest release
# tag to check for updates -- see check_for_updates() below.
MOGWATCH_VERSION = '1.12.3'
ADDON_REPAIR_EVERY = 5        # s: how often MogWatch checks the addon has all its files
ADDON_SEARCH_EVERY = 600      # s: how often it searches the drives for Windower folders

# Fill in once the repo exists -- e.g. 'yourname/mogwatch'. Update checks
# are skipped entirely (no network call, no error) if this is left as the
# placeholder, so this is safe to ship before the repo is actually live.
GITHUB_REPO = 'wisdomcheese4/mogwatch'


def feedback_url(kind, where='PC window'):
    """GitHub page for a bug report ('bug'), a suggestion ('idea') or a
    question ('ask'). Bug reports come with the version filled in."""
    from urllib.parse import urlencode
    base = 'https://github.com/%s' % GITHUB_REPO
    if kind == 'ask':
        return base + '/discussions'
    if kind == 'idea':
        return base + '/issues/new?' + urlencode({'template': 'suggestion.yml'})
    return base + '/issues/new?' + urlencode({'template': 'bug_report.yml', 'version': MOGWATCH_VERSION, 'where': where})

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# Phones and tablets: the web server lives in mogwatch_web.py next to this
# file, and the QR code on the pairing screen uses the small `qrcode`
# package. Both are optional -- the PC window works without them.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import mogwatch_web
except ImportError:
    mogwatch_web = None
try:
    import qrcode
except ImportError:
    qrcode = None
try:
    import mogwatch_update
except ImportError:
    mogwatch_update = None
import mogwatch_combat as combat
from mogwatch_sidebar import ScrollingSidebar
import mogwatch_multi as multi
import mogwatch_healer as healer
import mogwatch_kowatch as kowatch
kowatch.install()     # KO watch in the Healer view, PC and phone (1.11.0)
import mogwatch_gamecmd as gamecmd
import mogwatch_tells as tells
import mogwatch_quickuse as quickuse
import mogwatch_tempitems as tempitems
import mogwatch_mhmove as mhmove
import mogwatch_tossany as tossany
import mogwatch_bazaarprice as bazaarprice
import mogwatch_rows as rows
import mogwatch_quicksets as quicksets
import mogwatch_partytarget as partytarget
import mogwatch_lockstyle as lockstyle
import mogwatch_dialogs as dialogs
import mogwatch_icons as icons
import mogwatch_lotpass as lotpass
import mogwatch_bagmove as bagmove
import mogwatch_exp as exp_page
import mogwatch_exemplar  # noqa: F401  (exemplar points in the EXP tracker)
import mogwatch_sidecollapse as sidecollapse
import mogwatch_currency as currency
import mogwatch_roe as roe
import mogwatch_roecatalog  # noqa: F401  (the full RoE catalog, by category)
import mogwatch_roefiling  # noqa: F401  (limited-time first, Vanabout hidden when off, the rest filed)
import mogwatch_currencymenu as currencymenu
import mogwatch_widescan as widescan
import mogwatch_hexid as hexid
import mogwatch_ffxiconfig as ffxiconfig
import mogwatch_padhelper as padhelper
import mogwatch_perfnotes as perfnotes
import mogwatch_livehits as livehits
import mogwatch_trustsets as trustsets          # 1.11.0: Trust sets on the Party tab
import mogwatch_runvalue as runvalue            # 1.11.0: Run value in the Counter
import mogwatch_instancetimer as instancetimer  # 1.11.0: time left in an instance
import mogwatch_autoloot as autoloot          # 1.10.0: auto loot / pass, auto toss
import mogwatch_autoshare as autoshare        # 1.10.0: export / import those lists
import mogwatch_countershare as countershare  # 1.10.0: export / import Counter sets
import mogwatch_mapaggro as mapaggro          # 1.10.0: aggro on the map
import mogwatch_mapadd as mapadd              # 1.11.0: maps added after the map pack
import mogwatch_mapparts as mapparts          # 1.12.0: one picture, several map.ini lines (Riverne #B01)
import mogwatch_checklist as checklist        # 1.12.0: Checklist
import mogwatch_tailscale as tailscale        # 1.12.0: phone & tablet page over Tailscale (off to start with)
import mogwatch_mappins as mappins            # 1.10.0: map pins
import mogwatch_mapkey as mapkey              # 1.12.1: the map's key can be minimized
import mogwatch_targetinfo as targetinfo      # 1.10.0: target weaknesses
import mogwatch_partymap as partymap
import mogwatch_burstcolors as burstcolors
import mogwatch_smoothmove as smoothmove
import mogwatch_charpopouts as charpopouts
import mogwatch_autosort as autosort
import mogwatch_popups as popups
import mogwatch_layouts as layouts
import mogwatch_frontpage as frontpage
import mogwatch_sideparty as sideparty
import mogwatch_favorites as favorites
import mogwatch_addonfix as addonfix
import mogwatch_countericons as countericons
# Crafting and the market (1.7.0): each its own file.
import mogwatch_ffxiah as ffxiah
import mogwatch_fontsize as fontsize
import mogwatch_itemnames as itemnames
import mogwatch_ahprice as ahprice
import mogwatch_synthlog as synthlog
import mogwatch_craftskills as craftskills
import mogwatch_recipes as recipes
import mogwatch_bazaarlog as bazaarlog
import mogwatch_ahlistings as ahlistings
import mogwatch_webmarket as webmarket
import mogwatch_fights as fights
import mogwatch_roehide as roehide
from mogwatch_stats import GEAR_STAT_ROWS, STAT_NAMES, stats_rows  # noqa: F401

# Formats Tkinter can open natively (no extra libraries needed) vs. formats
# that need Pillow. Both are matched by scan_maps_folder() so a map still
# *shows up* in the dropdown even without Pillow installed -- it just won't
# load until it's either converted to PNG or Pillow is installed (or, once
# this is packaged as a standalone .exe via PyInstaller, Pillow just needs
# to be installed in the environment PyInstaller runs in -- it gets bundled
# into the .exe automatically, no separate install step for end users).
NATIVE_IMAGE_EXTENSIONS = ('png', 'gif', 'ppm', 'pgm')
PILLOW_IMAGE_EXTENSIONS = ('jpg', 'jpeg', 'bmp', 'tiff', 'tif', 'webp')


def app_dir():
    """Directory the script (or, once packaged, the .exe) lives in -- used
    for finding the Maps folder and settings files alongside it. Handles
    both the normal `python mogwatch_viewer.py` case and a PyInstaller
    --onefile .exe, where __file__ points into a temporary extraction
    directory rather than next to the actual .exe on disk."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def bundled_asset_dir():
    """Directory for read-only assets bundled INTO the .exe itself (like
    mogwatch.ico) via PyInstaller's --add-data, as opposed to app_dir()'s
    user-writable files that live next to the portable .exe. PyInstaller
    extracts --add-data files to a temporary folder at runtime, exposed as
    sys._MEIPASS -- NOT the same location as sys.executable, so this is
    deliberately a separate helper from app_dir() rather than reusing it.
    Falls back to app_dir() when not frozen, since running the plain
    script just needs mogwatch.ico sitting next to it."""
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', app_dir())
    return app_dir()


def flow_row(frame, gap=4):
    """Lays out a row of widgets (packed side by side) like words: what
    doesn't fit in the frame's width goes on the next line, so nothing is
    cut off in a narrow window (the map's Show row, 1.11.0)."""
    kids = frame.pack_slaves()
    for k in kids:
        k.pack_forget()
    seen = {'w': None}

    def relayout(_e=None):
        width = frame.winfo_width()
        if width <= 1 or width == seen['w']:
            return
        seen['w'] = width
        x = y = line_h = 0
        for k in kids:
            w, h = k.winfo_reqwidth(), k.winfo_reqheight()
            if x and x + w > width:
                x, y, line_h = 0, y + line_h, 0
            k.place(x=x, y=y)
            x, line_h = x + w + gap, max(line_h, h)
        frame.configure(height=y + line_h)
    frame.configure(height=max([k.winfo_reqheight() for k in kids] or [1]))
    frame.bind('<Configure>', relayout, add='+')


class ImageLoadError(Exception):
    pass


def load_base_image(path):
    """Returns a tk.PhotoImage for natively-supported formats, or a PIL
    Image for everything else (if Pillow is installed -- bundled
    automatically once this is packaged with PyInstaller). Raises
    ImageLoadError with a clear, actionable message otherwise."""
    ext = os.path.splitext(path)[1].lower().lstrip('.')
    # Prefer Pillow whenever it's installed, even for PNG/GIF: it resizes
    # to any exact ratio with proper filtering, where native Tk images can
    # only zoom/subsample by whole-number fractions.
    if PIL_AVAILABLE:
        try:
            return Image.open(path).convert('RGB')
        except Exception:
            pass  # fall through to the native loader / error below
    if ext in NATIVE_IMAGE_EXTENSIONS:
        try:
            return tk.PhotoImage(file=path)
        except tk.TclError as exc:
            raise ImageLoadError('Could not open %s: %s' % (path, exc))
    if PIL_AVAILABLE:
        try:
            return Image.open(path).convert('RGB')
        except Exception as exc:
            raise ImageLoadError('Could not open %s: %s' % (path, exc))
    raise ImageLoadError(
        '.%s files need the Pillow library -- Tkinter alone can only open '
        'PNG/GIF/PPM/PGM directly.\n\nEither convert this file to PNG, or '
        'install Pillow once with:\n    pip install Pillow\nand restart '
        'the viewer.' % ext.upper())

PROTOCOL_MAGIC = b'MOG'
MY_CHAR_COLOR = '#ffb347'     # your other characters on the map (multi-box)
TYPE_STATUS = 1
TYPE_COMMAND = 2
TYPE_HELLO = 3

VALUE_NULL = 0
VALUE_FALSE = 1
VALUE_TRUE = 2
VALUE_POS_INT = 3
VALUE_NEG_INT = 4
VALUE_FLOAT = 5
VALUE_STRING = 6
VALUE_LIST = 7
VALUE_MAP = 8

# --- Color palette -----------------------------------------------------
# "Vana'diel classic": deep navy windows, lighter navy panels with a
# silver-blue frame, gold trim for anything active or selected -- modelled
# on FFXI's own menu windows.
BG = '#0b1530'              # window background (deep navy)
PANEL_BG = '#142352'        # panels / cards
PANEL_BORDER = '#6d7fb3'    # panel frame (silver-blue)
INSET_BG = '#0a1430'        # bar troughs, text fields, lists
INSET_BORDER = '#3b4d80'
TEXT = '#ffffff'
MUTED = '#93a2cc'
GOLD = '#c9a75a'            # trim, active/selected state
GOLD_LIGHT = '#f3dfa8'      # gold text (labels, button text)
BUTTON_BG = '#1d2f5e'
BUTTON_HOVER = '#26407a'
HP_COLOR = '#7fd27f'        # 75-100% HP (green)
HP_MID_COLOR = '#e8d36a'    # 50-74% HP (yellow)
HP_ORANGE_COLOR = '#e8995a' # 25-49% HP (orange)
HP_LOW_COLOR = '#e07060'    # <25% HP (red), and the "on" state of the <=10% flash
HP_FLASH_DIM_COLOR = '#4a1a20'  # the "off" state of the <=10% flash
MP_COLOR = '#e7a4d8'        # always pink, as in game
TP_COLOR = '#7fb8f0'        # always light blue
TARGET_COLOR = '#e07060'
ACCENT = GOLD
GRID = INSET_BG

# Georgia ships with every Windows install and gives the serif, storybook
# feel of FFXI's menus. FFXI character and mob names are Latin-only, so
# they're safe in it; chat (which can contain Japanese) keeps CJK_FONT.
UI_FONT = 'Georgia'
gamecmd.set_theme(BG=BG, PANEL_BG=PANEL_BG, TEXT=TEXT, MUTED=MUTED, GOLD=GOLD, GOLD_LIGHT=GOLD_LIGHT,
                  BAD=HP_LOW_COLOR, GOOD=HP_COLOR, FONT=UI_FONT)

# Tkinter's default UI font (Segoe UI) has no Japanese glyphs, so Japanese
# text (player names, chat) shows up as empty boxes even though the
# underlying text is valid UTF-8 -- Windower already converts everything
# from Shift-JIS before it reaches an addon. MS Gothic covers both Latin
# and Japanese and ships with every version of Windows since XP, so it's
# used anywhere player/NPC-supplied text (names, chat) might appear.
CJK_FONT = 'MS Gothic'


class DecodeError(Exception):
    pass


def _parse_version(version_string):
    """Parses 'v1.2.3' or '1.2.3' into (1, 2, 3) for proper numeric
    comparison -- a plain string comparison would wrongly say "1.9.0" is
    newer than "1.10.0"."""
    cleaned = version_string.strip().lstrip('vV')
    parts = []
    for part in cleaned.split('.'):
        digits = ''.join(ch for ch in part if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def check_for_updates(timeout=5):
    """Checks GitHub's public releases API for a newer version than
    MOGWATCH_VERSION. Returns (is_newer, latest_version_tag, release_url),
    or (False, None, None) on absolutely any failure -- no repo configured
    yet, no internet, rate-limited, malformed response, whatever. This is
    a background convenience check and must never surface an error or
    interrupt normal use; the whole point is that not being able to check
    is indistinguishable from "no update available" to the rest of the
    app."""
    if '/' not in GITHUB_REPO or GITHUB_REPO.startswith('YOUR_'):
        return False, None, None
    url = 'https://api.github.com/repos/%s/releases/latest' % GITHUB_REPO
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'MogWatch-UpdateCheck'})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode('utf-8'))
        tag = data.get('tag_name', '')
        release_url = data.get('html_url') or ('https://github.com/%s/releases' % GITHUB_REPO)
        if not tag:
            return False, None, None
        is_newer = _parse_version(tag) > _parse_version(MOGWATCH_VERSION)
        return is_newer, tag, release_url
    except Exception:
        # Deliberately broad: any failure here (network, JSON, timeout,
        # unexpected response shape) should just mean "couldn't check",
        # never a crash or a visible error for what's a background
        # convenience feature.
        return False, None, None


def decode_varuint(data, index):
    value = 0
    multiplier = 1
    while True:
        if index >= len(data):
            raise DecodeError('truncated varuint')
        byte = data[index]
        value += (byte % 128) * multiplier
        index += 1
        if byte < 128:
            return value, index
        multiplier *= 128


def decode_string(data, index):
    length, index = decode_varuint(data, index)
    end = index + length
    if end > len(data):
        raise DecodeError('truncated string')
    return data[index:end].decode('utf-8', errors='replace'), end


def decode_value(data, index):
    if index >= len(data):
        raise DecodeError('truncated value')
    value_type = data[index]
    index += 1

    if value_type == VALUE_NULL:
        return None, index
    if value_type == VALUE_FALSE:
        return False, index
    if value_type == VALUE_TRUE:
        return True, index
    if value_type == VALUE_POS_INT:
        return decode_varuint(data, index)
    if value_type == VALUE_NEG_INT:
        v, index = decode_varuint(data, index)
        return -v, index
    if value_type == VALUE_FLOAT:
        s, index = decode_string(data, index)
        return float(s), index
    if value_type == VALUE_STRING:
        return decode_string(data, index)
    if value_type == VALUE_LIST:
        length, index = decode_varuint(data, index)
        values = []
        for _ in range(length):
            item, index = decode_value(data, index)
            values.append(item)
        return values, index
    if value_type == VALUE_MAP:
        length, index = decode_varuint(data, index)
        values = {}
        for _ in range(length):
            key, index = decode_string(data, index)
            item, index = decode_value(data, index)
            values[key] = item
        return values, index

    raise DecodeError('unknown value type %d' % value_type)


def decode_frame(data):
    if len(data) < 10 or data[0:3] != PROTOCOL_MAGIC:
        raise DecodeError('not a MogWatch frame')
    payload_length = struct.unpack('>I', data[6:10])[0]
    if len(data) != 10 + payload_length:
        raise DecodeError('frame length mismatch')
    message_type = data[4]
    payload, end = decode_value(data, 10)
    if end != len(data):
        raise DecodeError('trailing bytes')
    return message_type, payload


def udp_listener(port, out_queue, stop_event):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(('0.0.0.0', port))
    sock.settimeout(0.5)
    out_queue.put(('status_text', 'Listening on UDP %d ...' % port))
    while not stop_event.is_set():
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        if data.startswith(addonfix.WAITING_TAG):
            # an addon on this PC waiting for its files (mogwatch_addonfix.py)
            addonfix.note_waiting(addonfix.parse_waiting(data, addr))
            continue
        try:
            message_type, payload = decode_frame(data)
        except DecodeError as exc:
            out_queue.put(('status_text', 'Bad frame: %s' % exc))
            continue
        except Exception as exc:
            # An unexpected (non-DecodeError) failure here used to be able
            # to kill this entire background thread silently -- no more
            # UDP data would ever be processed again, with nothing visible
            # anywhere to explain why the whole app just stopped updating.
            import traceback
            traceback.print_exc()
            out_queue.put(('status_text', 'Unexpected decode error: %s (see console)' % exc))
            continue
        if message_type == TYPE_STATUS and isinstance(payload, dict):
            out_queue.put(('payload', payload))
    sock.close()


class CommandServer:
    """Lets the viewer send plain text commands (e.g. "//counter reset x")
    back into the game. The addon connects OUT to us as a TCP client (see
    connect_client() in mogwatch.lua) -- we're the server here, accepting
    that connection and writing newline-terminated command lines to it.

    Several game windows can be connected at once (multi-boxing). Each
    addon's hello frame says which character it plays, so a command meant
    for one character goes to that character's window only.

    This only implements the loopback/unencrypted case, matching how the
    addon's own receive_commands() falls back to treating each line as a
    plain command when no pairing is required -- the same default setup
    this whole tool is built around. If the addon hasn't connected yet (not
    loaded, mid-reload, etc), send_command() just silently does nothing
    rather than erroring -- there's nothing actionable for the user to do
    about a momentarily-missing connection."""

    def __init__(self, port, status_queue):
        self.port = port
        self.status_queue = status_queue
        self._server_sock = None
        self._clients = {}           # socket -> {'key': character key or None, 'since': time}
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        with self._lock:
            socks = list(self._clients) + [self._server_sock]
            self._clients.clear()
        for sock in socks:
            if sock:
                try:
                    sock.close()
                except OSError:
                    pass

    def _run(self):
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(('0.0.0.0', self.port))
            srv.listen(8)
            srv.settimeout(0.5)
        except OSError as exc:
            self.status_queue.put(
                ('status_text', 'Command server could not start on port %d: %s' % (self.port, exc)))
            return
        self._server_sock = srv
        while not self._stop_event.is_set():
            try:
                conn, _addr = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self._lock:
                self._clients[conn] = {'key': None, 'since': time.monotonic()}
            threading.Thread(target=self._read_client, args=(conn,), daemon=True).start()
        try:
            srv.close()
        except OSError:
            pass

    def _read_client(self, conn):
        """Reads the addon's hello frames (which character it plays) and
        notices when the window goes away."""
        buf = b''
        try:
            conn.settimeout(None)
            while not self._stop_event.is_set():
                data = conn.recv(4096)
                if not data:
                    break
                buf += data
                while len(buf) >= 10:
                    if buf[0:3] != PROTOCOL_MAGIC:
                        buf = b''       # not a frame (an older addon, or noise): ignore
                        break
                    total = 10 + struct.unpack('>I', buf[6:10])[0]
                    if total > 65536:
                        buf = b''
                        break
                    if len(buf) < total:
                        break
                    frame, buf = buf[:total], buf[total:]
                    try:
                        message_type, payload = decode_frame(frame)
                    except Exception:
                        continue
                    if message_type == TYPE_HELLO and isinstance(payload, dict):
                        key = multi.char_key(payload.get('charId'), payload.get('charName'))
                        if key != 'solo':
                            with self._lock:
                                if conn in self._clients:
                                    self._clients[conn]['key'] = key
        except OSError:
            pass
        with self._lock:
            self._clients.pop(conn, None)
        try:
            conn.close()
        except OSError:
            pass

    def characters(self):
        """Keys of the characters whose game windows are connected."""
        with self._lock:
            return [i['key'] for i in self._clients.values() if i['key']]

    def _pick(self, char):
        with self._lock:
            clients = sorted(self._clients.items(), key=lambda kv: kv[1]['since'])
        if not clients:
            return None
        if char:
            for sock, info in clients:
                if info['key'] == char:
                    return sock
            # Not known by name (an older addon): only safe with one window.
            return clients[0][0] if len(clients) == 1 else None
        return clients[-1][0]

    def _send_to(self, sock, command_text):
        try:
            sock.sendall((command_text.strip() + '\n').encode('utf-8'))
            return True
        except OSError:
            with self._lock:
                self._clients.pop(sock, None)
            return False

    def send_command(self, command_text, char=None):
        """Sends a command to `char`'s game window (a character key), or,
        with no character given, to the most recently connected one."""
        sock = self._pick(char)
        if sock is None:
            return False
        return self._send_to(sock, command_text)

    def send_all(self, command_text):
        """Sends a command to every connected game window."""
        with self._lock:
            socks = list(self._clients)
        sent = False
        for sock in socks:
            sent = self._send_to(sock, command_text) or sent
        return sent


class CommandTarget:
    """What views use to send commands: goes to the character on screen."""

    def __init__(self, server, current_key):
        self.server = server
        self.current_key = current_key     # function returning the character key

    def send_command(self, command_text):
        return self.server.send_command(command_text, char=self.current_key())


# --- Small drawn widgets (nicer than plain ttk labels/progressbars) ----

class StatBar(tk.Canvas):
    """A rounded, labeled HP/MP/TP-style bar drawn on a canvas.

    Pass dynamic_hp=True for an HP-style bar that changes color by percent
    (51-100% green, 26-50% yellow, 11-25% red, <=10% flashing red) instead
    of a fixed color. MP/TP bars should NOT set this -- they stay whatever
    fixed color they're constructed with."""

    def __init__(self, parent, color, low_color=None, height=20, dynamic_hp=False, **kwargs):
        super().__init__(parent, height=fontsize.px(height), bg=PANEL_BG,     # taller with a bigger font size
                          highlightthickness=0, **kwargs)
        self.color = color
        self.low_color = low_color
        self.dynamic_hp = dynamic_hp
        self.fraction = 0.0
        self.label_text = ''
        self._flash_on = True
        self._flash_job = None
        self._shown = None          # (fraction, label) last drawn
        self.bind('<Configure>', lambda e: self._redraw())
        self.bind('<Destroy>', lambda e: self._stop_flash())

    def set(self, current, maximum, label=None):
        try:
            current = float(current)
            maximum = float(maximum)
            self.fraction = max(0.0, min(1.0, current / maximum)) if maximum > 0 else 0.0
        except (TypeError, ValueError):
            self.fraction = 0.0
        if label is not None:
            self.label_text = label
        else:
            self.label_text = '%s / %s' % (int(current), int(maximum)) if maximum else '--'
        if self.dynamic_hp:
            self._manage_flashing()
        if self._shown != (self.fraction, self.label_text):     # unchanged: nothing to draw
            self._redraw()

    def set_fraction(self, fraction, label=''):
        self.fraction = max(0.0, min(1.0, fraction))
        self.label_text = label
        if self.dynamic_hp:
            self._manage_flashing()
        if self._shown != (self.fraction, self.label_text):
            self._redraw()

    def _hp_color_for_fraction(self, fraction):
        pct = fraction * 100
        if pct <= 10:
            return HP_LOW_COLOR if self._flash_on else HP_FLASH_DIM_COLOR
        elif pct < 25:
            return HP_LOW_COLOR
        elif pct < 50:
            return HP_ORANGE_COLOR
        elif pct < 75:
            return HP_MID_COLOR
        else:
            return HP_COLOR

    def _manage_flashing(self):
        is_critical = 0 < self.fraction * 100 <= 10
        if is_critical and self._flash_job is None:
            self._start_flash()
        elif not is_critical and self._flash_job is not None:
            self._stop_flash()

    def _start_flash(self):
        def tick():
            self._flash_on = not self._flash_on
            self._redraw()
            self._flash_job = self.after(400, tick)
        self._flash_job = self.after(400, tick)

    def _stop_flash(self):
        if self._flash_job is not None:
            try:
                self.after_cancel(self._flash_job)
            except Exception:
                pass
            self._flash_job = None
        self._flash_on = True

    def _redraw(self):
        """FFXI-style gauge: a square-edged dark trough with a thin frame,
        the fill inset by a pixel, a lighter sheen along the top of the
        fill, and the value in white with a dark drop shadow so it reads
        over any fill color."""
        self.delete('all')
        self._shown = None
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1 or h <= 1:
            return
        self._shown = (self.fraction, self.label_text)
        self.create_rectangle(0, 0, w - 1, h - 1, fill=INSET_BG, outline=INSET_BORDER)
        if self.dynamic_hp:
            color = self._hp_color_for_fraction(self.fraction)
        else:
            color = self.color
            if self.low_color and self.fraction <= 0.25:
                color = self.low_color
        fill_w = (w - 4) * self.fraction
        if fill_w > 0:
            self.create_rectangle(2, 2, 2 + fill_w, h - 2, fill=color, outline='')
            sheen_h = max(1, (h - 4) // 3)
            self.create_rectangle(2, 2, 2 + fill_w, 2 + sheen_h,
                                  fill=self._lighten(color, 0.35), outline='')
        if self.label_text:
            font = (UI_FONT, 9)
            self.create_text(w / 2 + 1, h / 2 + 1, text=self.label_text, fill='#000000', font=font)
            self.create_text(w / 2, h / 2, text=self.label_text, fill=TEXT, font=font)

    @staticmethod
    def _lighten(hex_color, amount):
        r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
        r, g, b = (int(c + (255 - c) * amount) for c in (r, g, b))
        return '#%02x%02x%02x' % (r, g, b)

    def _round_rect(self, x1, y1, x2, y2, r, **kwargs):
        r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
        if r <= 0:
            self.create_rectangle(x1, y1, x2, y2, **kwargs)
            return
        points = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        self.create_polygon(points, smooth=True, **kwargs)


# --- Map image discovery ------------------------------------------------
#
# Map images live in a "Maps" folder next to this script. Nothing here
# downloads, bundles, or reproduces anyone's map art -- you put files there
# yourself, named to match the in-game zone name:
#
#   Maps/Bastok Markets.png              <- single map, no suffix needed
#   Maps/Beadeaux - Map 1.png            <- first floor/area of a multi-map zone
#   Maps/Beadeaux - Map 2.png            <- second floor/area
#
# The area name must match the zone name MogWatch reports (case and
# whitespace don't matter, everything else does -- e.g. apostrophes in
# names like "Ru'Lude Gardens" must match exactly).

# --- Map image discovery ------------------------------------------------
#
# Map images live in a "Maps" folder next to this script. Nothing here
# downloads, bundles, or reproduces anyone's map art -- you put files there
# yourself, named to match the in-game zone name:
#
#   Maps/Bastok Markets.png                  <- single map, no suffix needed
#   Maps/Beadeaux - Map 1.png                <- multi-map area, first map
#   Maps/Beadeaux - Map 2.png                <- second map
#   Maps/Beadeaux - Map 1 v2.png             <- an alternate version of Map 1
#                                                (e.g. different info drawn on it)
#
# The area name must match the zone you're currently in (case/whitespace
# don't matter, everything else does -- e.g. apostrophes in names like
# "Ru'Lude Gardens" matter).

NPC_TRACKING_FILE = os.path.join(app_dir(), 'mogwatch_npc_tracking.json')
MAP_FILENAME_RE = re.compile(
    r'^(?P<area>.+?)'
    r'(?:\s*-\s*Map\s*(?P<num>\d+))?'
    r'(?:\s*v(?P<version>\d+))?'
    r'\.(?P<ext>' + '|'.join(NATIVE_IMAGE_EXTENSIONS + PILLOW_IMAGE_EXTENSIONS) + r')$',
    re.IGNORECASE)

# Where the Maps folder is. Normally right next to MogWatch, but a copy of
# MogWatch started from somewhere else (Downloads, a second shortcut, a
# fresh install) still finds it: a folder you picked once is remembered
# per Windows user (not per copy), and the usual places are searched.
MAPS_LOCATION_FILE = os.path.join(os.environ.get('APPDATA') or app_dir(), 'MogWatch', 'maps_location.txt')


def looks_like_maps_folder(folder):
    try:
        if os.path.isfile(os.path.join(folder, 'map.ini')):
            return True
        return sum(1 for f in os.listdir(folder) if MAP_FILENAME_RE.match(f)) >= 20
    except OSError:
        return False


def remembered_maps_folder():
    try:
        with open(MAPS_LOCATION_FILE, 'r', encoding='utf-8') as f:
            return f.read().strip() or None
    except OSError:
        return None


def remember_maps_folder(folder):
    try:
        os.makedirs(os.path.dirname(MAPS_LOCATION_FILE), exist_ok=True)
        with open(MAPS_LOCATION_FILE, 'w', encoding='utf-8') as f:
            f.write(folder)
    except OSError:
        pass


def _maps_folder_candidates():
    here = app_dir()
    yield os.path.join(here, 'Maps')
    yield remembered_maps_folder()
    # unzipped into its own folder next to MogWatch
    yield os.path.join(here, 'MogWatch-Maps', 'Maps')
    yield os.path.join(here, 'MogWatch-Maps')
    parent = os.path.dirname(here)
    yield os.path.join(parent, 'Maps')
    yield os.path.join(parent, 'dist', 'Maps')
    # the Windower addon folder, wherever Windower is installed
    drives = [d + ':\\' for d in 'CDEFGH' if os.path.isdir(d + ':\\')]
    for drive in drives:
        for program_files in ('Program Files (x86)', 'Program Files', 'Games', ''):
            for windower in ('Windower', 'Windower4', 'Windower 4'):
                base = os.path.join(drive, program_files, windower, 'addons', 'mogwatch')
                yield os.path.join(base, 'dist', 'Maps')
                yield os.path.join(base, 'Maps')
    home = os.path.expanduser('~')
    for place in ('Desktop', 'Downloads', 'Documents', os.path.join('OneDrive', 'Desktop'),
                  os.path.join('OneDrive', 'Documents')):
        for tail in ('Maps', os.path.join('MogWatch', 'Maps'), os.path.join('MogWatch-Maps', 'Maps'),
                     'MogWatch-Maps'):
            yield os.path.join(home, place, tail)


def find_maps_folder():
    seen = set()
    for folder in _maps_folder_candidates():
        if folder and folder not in seen:
            seen.add(folder)
            if os.path.isdir(folder) and looks_like_maps_folder(folder):
                return folder
    return os.path.join(app_dir(), 'Maps')


MAPS_FOLDER = find_maps_folder()


def set_maps_folder(folder):
    """Use this Maps folder from now on (and remember it for next time)."""
    global MAPS_FOLDER, MAP_INI_FILE
    MAPS_FOLDER = folder
    MAP_INI_FILE = os.path.join(folder, 'map.ini')
    remember_maps_folder(folder)


def normalize_zone_name(name):
    # Windower names past/alternate zones "Bastok Markets [S]"; the map
    # pack files are named "Bastok Markets (S)" (brackets aren't safe in
    # every tool). Treat the two bracket styles as the same.
    name = (name or '').replace('[', '(').replace(']', ')')
    return ' '.join(name.strip().casefold().split())


# Zones like "Outer Ra'Kaznar [U3]" (Sortie) share a layout with the other
# [U#] versions of the zone (map.ini calibrates them all the same), but the
# map pack has images for only some of them. Missing maps are borrowed from
# another [U#] version first (those are the Sortie maps), and only then from
# the base zone (whose own layout is different, so it's the last resort).
SAME_LAYOUT_SUFFIX_RE = re.compile(r'\s*\(u(\d+)\)$')


def maps_for_zone(found, key):
    """The map images for a zone (normalized name) from scan_maps_folder(),
    with any map numbers it lacks filled in when it's a [U1]/[U2]/[U3]
    version of a zone: from the other [U#] versions, then the base zone."""
    own = list(found.get(key, []))
    m = SAME_LAYOUT_SUFFIX_RE.search(key or '')
    if not m:
        return own
    base = key[:m.start()]
    siblings = []
    for other in found:
        om = SAME_LAYOUT_SUFFIX_RE.search(other)
        if other != key and om and other[:om.start()] == base:
            siblings.append((int(om.group(1)), other))
    donors = [k for _, k in sorted(siblings)] + [base]
    have = {e['num'] for e in own}
    result = own
    for donor in donors:
        add = [e for e in found.get(donor, []) if e['num'] not in have]
        result = result + add
        have |= {e['num'] for e in add}
    return sorted(result, key=lambda e: (e['num'], e['version']))


# Maps folders the bundled maps were already offered to (once each).
_MAPS_ADDED_TO = set()


def scan_maps_folder():
    """Returns {normalized_area_name: [{'label', 'path', 'num', 'version'}, ...]},
    each inner list sorted by (map number, version), built by matching every
    image file in MAPS_FOLDER against the naming convention above."""
    found = {}
    if not os.path.isdir(MAPS_FOLDER):
        return found
    if MAPS_FOLDER not in _MAPS_ADDED_TO and looks_like_maps_folder(MAPS_FOLDER):
        _MAPS_ADDED_TO.add(MAPS_FOLDER)
        mapadd.add_missing(MAPS_FOLDER, MAP_FILENAME_RE, normalize_zone_name)
    for fname in sorted(os.listdir(MAPS_FOLDER)):
        match = MAP_FILENAME_RE.match(fname)
        if not match:
            continue
        area = match.group('area').strip()
        num = int(match.group('num')) if match.group('num') else 1
        version = int(match.group('version')) if match.group('version') else 1
        label = 'Map %d' % num
        if version != 1:
            label += ' (v%d)' % version
        key = normalize_zone_name(area)
        found.setdefault(key, []).append({
            'label': label,
            'path': os.path.join(MAPS_FOLDER, fname),
            'num': num,
            'version': version,
        })
    for key in found:
        found[key].sort(key=lambda e: (e['num'], e['version']))
    return found


def _colorref(hex_color):
    r, g, b = int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16)
    return b << 16 | g << 8 | r


def theme_title_bar(window):
    """Windows 11: paint the window's title bar navy with gold text so it
    matches the theme instead of the default white. Silently does nothing
    on older Windows or other platforms."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        window.update_idletasks()
        hwnd = int(window.wm_frame(), 16)
        dwm = ctypes.windll.dwmapi
        for attribute, value in ((20, 1),                         # dark mode (Win10 fallback)
                                 (34, _colorref(INSET_BORDER)),   # border
                                 (35, _colorref(BG)),             # caption background
                                 (36, _colorref(GOLD_LIGHT))):    # caption text
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


VIEWER_SETTINGS_FILE = os.path.join(app_dir(), 'mogwatch_viewer_settings.json')


# The settings file's text, kept so the many reads each status frame don't
# open the file every time: (path, modified time, size, text).
_settings_cache = [None, None, None, None]
_settings_lock = threading.Lock()


def load_viewer_settings():
    """A fresh copy of the settings each call (callers change it and save)."""
    path = VIEWER_SETTINGS_FILE
    try:
        st = os.stat(path)
        with _settings_lock:
            path_, mtime, size, text = _settings_cache
            if path_ != path or mtime != st.st_mtime_ns or size != st.st_size:
                with open(path, 'r', encoding='utf-8') as f:
                    text = f.read()
                _settings_cache[:] = [path, st.st_mtime_ns, st.st_size, text]
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_viewer_settings(settings):
    try:
        with _settings_lock:
            _settings_cache[0] = None       # read it again next time
            with open(VIEWER_SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(settings, f, indent=2)
    except OSError:
        pass


def desktop_folder():
    """The real Desktop folder, including when Windows has moved it into
    OneDrive (a hard-coded ~/Desktop would miss that)."""
    if sys.platform == 'win32':
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0:  # CSIDL_DESKTOPDIRECTORY
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser('~'), 'Desktop')


def desktop_shortcut_path():
    return os.path.join(desktop_folder(), 'MogWatch.lnk')


def create_desktop_shortcut():
    """Creates (or refreshes) a MogWatch shortcut on the Desktop pointing at
    this .exe -- or, when running the .py, at pythonw + this script so no
    console window appears. Uses Windows' own shortcut maker through
    PowerShell, so no extra libraries are needed. Returns (ok, message)."""
    if sys.platform != 'win32':
        return False, 'Desktop shortcuts are only supported on Windows.'
    if getattr(sys, 'frozen', False):
        target, arguments = sys.executable, ''
        icon = sys.executable + ',0'
    else:
        pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
        target = pythonw if os.path.exists(pythonw) else sys.executable
        script = os.path.abspath(__file__)
        arguments = '"%s"' % script
        ico = os.path.join(os.path.dirname(script), 'mogwatch.ico')
        icon = (ico + ',0') if os.path.exists(ico) else target + ',0'
    # Paths travel as environment variables, never pasted into the command
    # text, so folder names with spaces or quotes can't break it.
    script_text = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:MW_LINK);"
        "$s.TargetPath = $env:MW_TARGET; $s.Arguments = $env:MW_ARGS;"
        "$s.WorkingDirectory = $env:MW_DIR; $s.IconLocation = $env:MW_ICON;"
        "$s.Description = 'MogWatch companion viewer'; $s.Save()")
    env = dict(os.environ, MW_LINK=desktop_shortcut_path(), MW_TARGET=target,
               MW_ARGS=arguments, MW_DIR=app_dir(), MW_ICON=icon)
    try:
        import subprocess
        result = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-Command', script_text],
            env=env, capture_output=True, text=True, timeout=30,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except Exception as exc:
        return False, 'Could not create the shortcut: %s' % exc
    if result.returncode != 0 or not os.path.exists(desktop_shortcut_path()):
        detail = (result.stderr or result.stdout or '').strip().splitlines()
        return False, 'Could not create the shortcut.' + ('\n\n' + detail[-1] if detail else '')
    return True, 'Added "MogWatch" to your desktop.'


CREDITS_TEXT = (
    "MogWatch and Counter by wisdomcheese4.\n\n"
    "Maps: Brehanin's community map pack, drawn by many Japanese, North "
    "American, and European players, with many maps from FFXIAtlas.com "
    "(Vana'diel Atlas).\n\n"
    "Map calibration: the community map.ini, built by the FFXI community "
    "and maintained by KenshiDRK.\n\n"
    "Techniques from the Windower addons widescantool (Mujihina), InfoBar "
    "(Kenshi), and DistancePlus (Sammeh). Item icons read from your game "
    "files, an idea from Equipviewer (Tako and Rubenator). Saved pop-out "
    "layouts, the front page and the font size: ideas from Asura.Hinox (FFXIAH). "
    "RoE Hide done and widescan hex IDs: ideas from Quetzalcoatl.Mrsnafu. Auto "
    "sort: an idea from Treasury (Ihina). Prices, sales and recipes from "
    "FFXIAH.com (read only when you tap). The Synth button's request fields: "
    "from the craft addon (Mojo). Built on "
    "Windower, Python, Tkinter, Pillow, and PyInstaller.\n\n"
    "FINAL FANTASY XI is a registered trademark of Square Enix Holdings "
    "Co., Ltd. MogWatch is a fan-made tool, not affiliated with Square Enix.")


def apply_theme(root):
    """ttk styling for the whole app (buttons, dropdowns, scrollbars...).
    The stock Windows look ignores colors, so this uses the 'clam' theme,
    which honors them."""
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except tk.TclError:
        pass
    font = (UI_FONT, 9)
    style.configure('TFrame', background=BG)
    style.configure('Panel.TFrame', background=PANEL_BG)
    style.configure('TLabel', background=BG, foreground=TEXT, font=font)
    style.configure('Panel.TLabel', background=PANEL_BG, foreground=TEXT)
    style.configure('Muted.TLabel', background=PANEL_BG, foreground=MUTED)
    style.configure('TButton', background=BUTTON_BG, foreground=GOLD_LIGHT, font=font,
                    bordercolor=INSET_BORDER, lightcolor=BUTTON_BG, darkcolor=BUTTON_BG,
                    focuscolor=BUTTON_BG, relief='flat', padding=(10, 3))
    style.map('TButton',
              background=[('pressed', INSET_BG), ('active', BUTTON_HOVER)],
              lightcolor=[('pressed', INSET_BG), ('active', BUTTON_HOVER)],
              darkcolor=[('pressed', INSET_BG), ('active', BUTTON_HOVER)],
              bordercolor=[('active', GOLD)],
              foreground=[('disabled', MUTED)])
    # text fields like the phone's: dark inset, gold border when typing in them
    style.configure('TEntry', fieldbackground=INSET_BG, foreground=TEXT, insertcolor=TEXT,
                    bordercolor=INSET_BORDER, lightcolor=INSET_BG, darkcolor=INSET_BG, padding=(5, 3))
    style.map('TEntry', bordercolor=[('focus', GOLD)], lightcolor=[('focus', INSET_BG)])
    style.configure('TCombobox', fieldbackground=INSET_BG, background=BUTTON_BG,
                    foreground=TEXT, arrowcolor=GOLD_LIGHT, bordercolor=INSET_BORDER,
                    lightcolor=INSET_BG, darkcolor=INSET_BG, insertcolor=TEXT,
                    selectbackground=INSET_BG, selectforeground=TEXT, padding=(4, 2))
    style.map('TCombobox',
              fieldbackground=[('readonly', INSET_BG)],
              foreground=[('readonly', TEXT)],
              background=[('active', BUTTON_HOVER)],
              bordercolor=[('focus', GOLD), ('active', GOLD)])
    root.option_add('*TCombobox*Listbox.background', INSET_BG)
    root.option_add('*TCombobox*Listbox.foreground', TEXT)
    root.option_add('*TCombobox*Listbox.selectBackground', GOLD)
    root.option_add('*TCombobox*Listbox.selectForeground', BG)
    root.option_add('*TCombobox*Listbox.font', font)
    for orient in ('Vertical', 'Horizontal'):
        name = '%s.TScrollbar' % orient
        style.configure(name, background=BUTTON_BG, troughcolor=INSET_BG,
                        bordercolor=INSET_BG, lightcolor=BUTTON_BG, darkcolor=BUTTON_BG,
                        arrowcolor=GOLD_LIGHT, gripcount=0, arrowsize=12)
        style.map(name, background=[('active', BUTTON_HOVER), ('pressed', GOLD)])
    style.configure('Treeview', background=PANEL_BG, fieldbackground=PANEL_BG,
                    foreground=TEXT, borderwidth=0, rowheight=26, font=(UI_FONT, 10))     # the phone's font
    style.configure('Treeview.Heading', background=BG, foreground=MUTED, borderwidth=0, font=(UI_FONT, 9))
    style.map('Treeview', background=[('selected', BUTTON_HOVER)])
    style.configure('TRadiobutton', background=BG, foreground=TEXT, font=font)
    style.configure('TNotebook', background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure('TNotebook.Tab', background=BUTTON_BG, foreground=MUTED,
                    font=(UI_FONT, 10), padding=(12, 5), bordercolor=INSET_BORDER,
                    lightcolor=BUTTON_BG, darkcolor=BUTTON_BG, focuscolor=BUTTON_BG)
    style.map('TNotebook.Tab',
              background=[('selected', PANEL_BG), ('active', BUTTON_HOVER)],
              foreground=[('selected', GOLD_LIGHT), ('active', TEXT)],
              lightcolor=[('selected', GOLD)],
              bordercolor=[('selected', PANEL_BORDER)])
    theme_title_bar(root)
    # Every pop-out window gets the themed title bar once Windows has
    # actually created it (theming before that point is silently ignored).
    root.bind_class('Toplevel', '<Map>', lambda e: theme_title_bar(e.widget), add='+')


def add_topmost_toggle(window):
    """Adds a small 'Stay on top' checkbox to the very top of a window, so
    it can be overlaid on the game and stay visible instead of dropping
    behind it when the game regains focus. Off by default -- normal
    window behavior until explicitly turned on. Works the same way across
    every window in the app (the main viewer and every pop-out), since
    tk.Tk and tk.Toplevel both support the same -topmost attribute."""
    var = tk.BooleanVar(value=False)

    def on_toggle():
        window.attributes('-topmost', var.get())

    row = tk.Frame(window, bg=BG)
    row.pack(fill='x', side='top')
    tk.Checkbutton(
        row, text='Stay on top', variable=var, command=on_toggle,
        bg=BG, fg=MUTED, selectcolor=PANEL_BG, activebackground=BG,
        activeforeground=TEXT, font=(UI_FONT, 8),
    ).pack(side='right', padx=6, pady=(4, 0))
    # Every window calls this, so it's the one place to theme title bars.
    window.after_idle(lambda: theme_title_bar(window))
    return var


def calibration_path(image_path):
    """Calibration for a map image lives next to it, e.g.
    'Bastok Markets.png' -> 'Bastok Markets.png.calib.json'."""
    return image_path + '.calib.json'


def load_calibration(image_path):
    try:
        with open(calibration_path(image_path), 'r', encoding='utf-8') as f:
            data = json.load(f)
        points = [p for p in data.get('points', [])
                  if all(isinstance(p.get(k), (int, float)) for k in ('wx', 'wy', 'px', 'py'))]
        return points
    except (OSError, ValueError, AttributeError):
        return []


def _read_calibration_file(image_path):
    try:
        with open(calibration_path(image_path), 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_calibration_file(image_path, data):
    try:
        with open(calibration_path(image_path), 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        return True
    except OSError:
        return False


def save_calibration(image_path, points):
    data = _read_calibration_file(image_path)
    data['points'] = points
    return _write_calibration_file(image_path, data)


def load_ini_offset(image_path):
    """Fine-tune correction (base-image pixels) added on top of map.ini's
    offset for this image. map.ini's scales are right but its offsets are
    rounded community values, typically a pixel or two off."""
    off = _read_calibration_file(image_path).get('ini_offset')
    if (isinstance(off, list) and len(off) == 2
            and all(isinstance(v, (int, float)) for v in off)):
        return float(off[0]), float(off[1])
    return 0.0, 0.0


def save_ini_offset(image_path, dx, dy):
    data = _read_calibration_file(image_path)
    data['ini_offset'] = [round(dx, 2), round(dy, 2)]
    data.setdefault('points', [])
    return _write_calibration_file(image_path, data)


# Minimum spread (in yalms) the calibration points must cover on EACH world
# axis. Two points close together on one axis make that axis's scale wildly
# sensitive to a few pixels of click error -- the "random directions"
# failure mode -- so we refuse to use a calibration until it's spread out.
CALIBRATION_MIN_SPREAD = 15.0


def solve_calibration(points):
    """Fits pixel = scale * world + offset independently per axis (FFXI
    maps are drawn north-up and axis-aligned, so no rotation term is
    needed). Least squares, so extra points average out click error.

    Returns ((ax, bx), (ay, by)) mapping world x -> pixel x and world y ->
    pixel y, or None plus a reason string if the points can't support it."""
    if len(points) < 2:
        return None, 'need at least 2 points (have %d)' % len(points)

    def fit(ws, ps):
        n = len(ws)
        mw = sum(ws) / n
        mp = sum(ps) / n
        var = sum((w - mw) ** 2 for w in ws)
        cov = sum((w - mw) * (p - mp) for w, p in zip(ws, ps))
        a = cov / var
        return a, mp - a * mw

    wxs = [p['wx'] for p in points]
    wys = [p['wy'] for p in points]
    spread_x = max(wxs) - min(wxs)
    spread_y = max(wys) - min(wys)
    if spread_x < CALIBRATION_MIN_SPREAD or spread_y < CALIBRATION_MIN_SPREAD:
        return None, ('points too close together (east-west spread %.0f, north-south '
                      'spread %.0f yalms; need %.0f+ on both -- pick spots diagonally '
                      'apart)' % (spread_x, spread_y, CALIBRATION_MIN_SPREAD))
    ax, bx = fit(wxs, [p['px'] for p in points])
    ay, by = fit(wys, [p['py'] for p in points])
    if ax == 0 or ay == 0:
        return None, 'degenerate calibration (two clicks on the same pixel?)'
    return ((ax, bx), (ay, by)), None


MAP_INI_FILE = os.path.join(MAPS_FOLDER, 'map.ini')
MAP_INI_LINE_RE = re.compile(r'^\s*([0-9a-fA-F]+)_(\d+)\s*=\s*([-0-9.,\s]+)$')


def load_map_ini():
    """Parses the community map.ini (Mappy/FFAssist format) that ships with
    the map pack. Each line is

        <zone id hex>_<map index>=A,B,C,D, x1,h1,z1,x2,h2,z2 [, more boxes]

    where, in 256-pixel map units, pixel_x = A*x + B and pixel_y = C*y + D
    (A..D verified against hand calibration of Eastern Adoulin to within
    ~2px). The ini's own axis names put height in the middle of each box,
    so a box's (x, h, z) is Windower's (x, z, y). Boxes say which map of a
    multi-map zone a position belongs to.

    Returns {(zone_id, map_index): {'coef': (A, B, C, D), 'boxes': [...]}}."""
    table = {}
    try:
        with open(MAP_INI_FILE, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
    except OSError:
        return table
    for line in lines:
        match = MAP_INI_LINE_RE.match(line)
        if not match:
            continue
        try:
            nums = [float(v) for v in match.group(3).split(',') if v.strip()]
        except ValueError:
            continue
        if len(nums) < 4:
            continue
        boxes = []
        rest = nums[4:]
        for i in range(0, len(rest) - 5, 6):
            x1, h1, y1, x2, h2, y2 = rest[i:i + 6]
            boxes.append((min(x1, x2), max(x1, x2), min(h1, h2), max(h1, h2),
                          min(y1, y2), max(y1, y2)))
        table[(int(match.group(1), 16), int(match.group(2)))] = {
            'coef': tuple(nums[:4]), 'boxes': boxes}
    return table


def map_index_for_position(ini_table, zone_id, x, y, height):
    """Which map index of this zone the position falls in, per map.ini's
    bounding boxes, or None. Height sign convention between map.ini and
    Windower isn't verified, so if nothing matches with Windower's z as-is,
    it retries with the sign flipped."""
    if zone_id is None or x is None or y is None:
        return None
    candidates = sorted(idx for (zid, idx) in ini_table if zid == zone_id)
    heights = [height, -height] if isinstance(height, (int, float)) else [None]
    for h in heights:
        for idx in candidates:
            for (x1, x2, h1, h2, y1, y2) in ini_table[(zone_id, idx)]['boxes']:
                if x1 <= x <= x2 and y1 <= y <= y2 and (h is None or h1 <= h <= h2):
                    return idx
    return None


# Map dot colors, matching the in-game map: NPCs/objects green, mobs red,
# players blue. Mobs claimed by someone outside your party are purple, as
# their names are in game. Edit here to taste.
DOT_STYLES = {
    'npc':   {'fill': '#3ddc5a', 'label': 'NPCs / objects'},
    'mob':   {'fill': '#ff4040', 'label': 'Mobs'},
    'pc':    {'fill': '#3d7bff', 'label': 'Players'},
    'party': {'fill': '#7fd8ff', 'label': 'Party / trusts'},
}
DOT_CLAIMED_OTHER = '#b04dff'
DOT_TARGET = '#ffffff'          # whatever you have selected
WS_TRACK_COLOR = '#ff4fd8'      # the entity you're tracking with widescan (same pink as the watch list)
# Widescan result kinds (packet 0x0F4 'Type'): 0 other, 1 friendly, 2 enemy.
WS_KIND_COLORS = {0: DOT_STYLES['npc']['fill'], 1: DOT_STYLES['npc']['fill'],
                  2: DOT_STYLES['mob']['fill']}
WS_FADE_SECONDS = 60            # rings turn dashed after this long
WS_HIDE_SECONDS = 150           # ...and disappear 2.5 minutes after the scan


WATCH_COLOR = '#ff4fd8'


def watch_lists_path():
    """Saved named lists live in the file the old Nearby NPCs window used,
    so lists saved there carry over.
    When running the .py from the addon folder, the .exe's copy in dist\\
    is used if that's the only one, so lists saved there aren't lost."""
    if os.path.exists(NPC_TRACKING_FILE):
        return NPC_TRACKING_FILE
    dist_copy = os.path.join(app_dir(), 'dist', os.path.basename(NPC_TRACKING_FILE))
    return dist_copy if os.path.exists(dist_copy) else NPC_TRACKING_FILE


def load_watch_lists():
    try:
        with open(watch_lists_path(), 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {k: [n for n in v if isinstance(n, str)]
                    for k, v in data.items() if isinstance(v, list)}
    except (OSError, ValueError):
        pass
    return {}


def save_watch_lists(lists):
    try:
        with open(watch_lists_path(), 'w', encoding='utf-8') as f:
            json.dump(lists, f, indent=2)
        return True
    except OSError:
        return False


def current_watch_path():
    return os.path.join(os.path.dirname(watch_lists_path()), 'mogwatch_map_watch.json')


def load_current_watch():
    try:
        with open(current_watch_path(), 'r', encoding='utf-8') as f:
            names = json.load(f).get('current', [])
        return [n for n in names if isinstance(n, str)]
    except (OSError, ValueError, AttributeError):
        return []


def save_current_watch(names):
    try:
        with open(current_watch_path(), 'w', encoding='utf-8') as f:
            json.dump({'current': sorted(names, key=str.lower)}, f, indent=2)
    except OSError:
        pass


def watch_matches(name, patterns):
    """Case-insensitive, part-of-name match: 'bhoot' matches
    'Cachaemic Bhoot'. patterns are pre-lowercased."""
    if not name or not patterns:
        return False
    lowered = name.lower()
    if any(p in lowered for p in patterns):
        return True
    # Spacing-insensitive fallback, for shortened widescan names like
    # "Cachaemic_Bhoot" / "CachaemicBhoot".
    squashed = re.sub(r'[\s_]+', '', lowered)
    return any(re.sub(r'[\s_]+', '', p) in squashed for p in patterns)


class WatchListWindow(tk.Toplevel):
    """Edit which mob/NPC names the map highlights. Changes apply
    immediately via on_change(names)."""

    def __init__(self, master, names, on_change):
        super().__init__(master)
        self.title('MogWatch - Watch List')
        self.geometry(fontsize.geometry(self, 440, 460))
        self.configure(bg=BG)
        self.on_change = on_change
        self.names = list(names)

        tk.Label(self, text='Names to highlight on the map (part of a name works, '
                 'capitals don\'t matter):', bg=BG, fg=MUTED, font=(UI_FONT, 8),
                 wraplength=fontsize.px(310), justify='left').pack(anchor='w', padx=10, pady=(10, 4))

        add_row = tk.Frame(self, bg=BG)
        add_row.pack(fill='x', padx=10)
        self.entry = tk.Entry(add_row, bg=INSET_BG, fg=TEXT, insertbackground=TEXT, relief='flat',
                              highlightthickness=1, highlightbackground=INSET_BORDER,
                              highlightcolor=GOLD, font=(UI_FONT, 10))
        self.entry.pack(side='left', fill='x', expand=True, ipady=3)
        self.entry.bind('<Return>', lambda e: self._add())
        ttk.Button(add_row, text='Add', command=self._add).pack(side='left', padx=(4, 0))
        self.entry.focus_set()

        self.listbox = tk.Listbox(self, bg=INSET_BG, fg=WATCH_COLOR, selectmode='extended',
                                  relief='flat', highlightthickness=1,
                                  highlightbackground=INSET_BORDER, highlightcolor=INSET_BORDER,
                                  font=(UI_FONT, 10), activestyle='none',
                                  selectbackground=GOLD, selectforeground=BG)
        self.listbox.pack(fill='both', expand=True, padx=10, pady=6)
        self.listbox.bind('<Delete>', lambda e: self._remove())

        btn_row = tk.Frame(self, bg=BG)
        btn_row.pack(fill='x', padx=10)
        ttk.Button(btn_row, text='Remove Selected', command=self._remove).pack(side='left')
        ttk.Button(btn_row, text='Clear All', command=self._clear).pack(side='left', padx=(4, 0))

        tk.Label(self, text='SAVED LISTS', bg=BG, fg=MUTED,
                 font=(UI_FONT, 8, 'bold')).pack(anchor='w', padx=10, pady=(10, 2))
        lists_row = tk.Frame(self, bg=BG)
        lists_row.pack(fill='x', padx=10, pady=(0, 10))
        self.list_var = tk.StringVar(value='')
        self.list_combo = ttk.Combobox(lists_row, textvariable=self.list_var,
                                       state='readonly', width=14)
        self.list_combo.pack(side='left')
        ttk.Button(lists_row, text='Load', command=self._load).pack(side='left', padx=(4, 0))
        ttk.Button(lists_row, text='Save As...', command=self._save_as).pack(side='left', padx=(4, 0))
        ttk.Button(lists_row, text='Delete', command=self._delete).pack(side='left', padx=(4, 0))

        self._refresh_lists()
        self._render()

    def _render(self):
        self.names.sort(key=str.lower)
        self.listbox.delete(0, 'end')
        for n in self.names:
            self.listbox.insert('end', n)

    def _changed(self):
        self._render()
        self.on_change(list(self.names))

    def _add(self):
        name = self.entry.get().strip()
        if name and name.lower() not in {n.lower() for n in self.names}:
            self.names.append(name)
            self._changed()
        self.entry.delete(0, 'end')

    def _remove(self):
        drop = {self.listbox.get(i) for i in self.listbox.curselection()}
        if drop:
            self.names = [n for n in self.names if n not in drop]
            self._changed()

    def _clear(self):
        if self.names:
            self.names = []
            self._changed()

    def _refresh_lists(self):
        self.list_combo.config(values=sorted(load_watch_lists().keys(), key=str.lower))

    def _load(self):
        names = load_watch_lists().get(self.list_var.get())
        if names is not None:
            # Merge, so you can combine lists (e.g. two Sortie bosses sets).
            have = {n.lower() for n in self.names}
            self.names += [n for n in names if n.lower() not in have]
            self._changed()

    def _save_as(self):
        name = dialogs.ask_string(self, 'Save Watch List', 'Name for this list:', self.list_var.get())
        if not name or not name.strip():
            return
        lists = load_watch_lists()
        lists[name.strip()] = sorted(self.names, key=str.lower)
        if not save_watch_lists(lists):
            dialogs.show_error(self, 'Save Watch List', 'Could not write %s' % watch_lists_path())
            return
        self._refresh_lists()
        self.list_var.set(name.strip())

    def _delete(self):
        name = self.list_var.get()
        lists = load_watch_lists()
        if name in lists and dialogs.ask_yes_no(self, 'Delete List', 'Delete saved list "%s"?' % name):
            del lists[name]
            save_watch_lists(lists)
            self._refresh_lists()
            self.list_var.set('')


class PopoutWindow(tk.Toplevel):
    """A separate window hosting one view (map, party, counter, chat).
    Unknown attributes are forwarded to the view, so a pop-out can be used
    like the view itself (popout.canvas, popout.update_payload, ...)."""

    def __init__(self, master, title, geometry, build_view, on_close=None, scroll=False):
        super().__init__(master)
        self.title(title)
        m = re.match(r'^(\d+)x(\d+)$', geometry or '')
        if m:       # a pop-out's normal size grows with the font size (a saved layout's size is kept)
            geometry = fontsize.geometry(master, int(m.group(1)), int(m.group(2)))
        self.geometry(geometry)
        self.configure(bg=BG)
        add_topmost_toggle(self)
        # scroll=True: the view sits in a column that scrolls when it's
        # taller than the window (Player with a long Stats list, Target).
        self.scroller = None
        if scroll:
            self.scroller = ScrollingSidebar(self, width=None, bg=BG)
            self.scroller.pack(fill='both', expand=True)
            self.view = build_view(self.scroller.inner)
        else:
            self.view = build_view(self)
        self.view.pack(fill='both', expand=True)
        self.protocol('WM_DELETE_WINDOW', on_close or self.destroy)

    def update_payload(self, payload):
        self.view.update_payload(payload)

    def __getattr__(self, name):
        view = self.__dict__.get('view')
        if view is None:
            raise AttributeError(name)
        return getattr(view, name)


def MapWindow(master):
    """The map in its own window (also what older code/tests open)."""
    return PopoutWindow(master, 'MogWatch - Map', '620x720', MapView)


class MapView(tk.Frame):
    """Map browser for the zone you're currently in (images auto-matched
    by name from the Maps folder), with zoom and a dropdown for zones that
    have more than one map or version. Lives either in the dashboard's Map
    tab or in its own pop-out window.

    Live position: map.ini calibrates most maps automatically; any map can
    also be calibrated by standing on a spot in game and clicking the same
    spot on the map. Uses Windower's x/y (ground plane); z is height and
    is only used to tell floors apart."""

    def __init__(self, master):
        super().__init__(master, bg=BG)
        self.zoom_factor = 1.0
        self.auto_fit = True
        self._tile = None                  # see _update_tile
        self._recenter_on_player = False   # after a map change while zoomed in
        self.follow = bool(load_viewer_settings().get('mapFollow'))   # keep me centered
        self._map_photo_cache = {}
        self._scaled_photo_cache = {}
        self._current_display_photo = None
        self._last_payload = None
        self._current_zone_key = None
        self._current_zone_name = ''
        self._available_maps = []
        self._maps_by_zone = scan_maps_folder()
        self._calibrations = {}      # image path -> list of points
        self._calibrating = False
        self._player_pos = None      # (x, y) world, ground plane
        self._player_heading = None  # radians, Windower convention
        self._player_height = None   # Windower z
        self._zone_id = None
        self._map_ini = load_map_ini()
        self._base_sizes = {}        # image path -> (w, h)
        self._offsets = {}           # image path -> (dx, dy) map.ini fine-tune
        self._manual_hold_idx = None # map index you were on when you picked by hand
        self._dots = []              # mapDots from the addon
        self._drawn_dots = []        # (canvas x, canvas y, tooltip text) this frame
        self._mouse = None           # canvas coords of the pointer, for tooltips
        self.dot_vars = {kind: tk.BooleanVar(value=True) for kind in DOT_STYLES}
        self.widescan_var = tk.BooleanVar(value=True)
        self._target_index = None
        self._widescan = None        # {'s': age secs, 'm': mode, 'd': [...]}
        self._ws_track = None        # {'i', 'n', 'x', 'y', 'z'}
        self._party_marks = []       # [{'n', 'x', 'y', 'z', 's': age secs}], from the game's map markers
        self._pulse = 0
        self._watch_names = load_current_watch()
        self._watch_patterns = [n.lower() for n in self._watch_names]
        self.watch_window = None
        self._finetuning = False
        self.auto_map_var = tk.BooleanVar(value=True)

        top = tk.Frame(self, bg=BG)
        top.pack(fill='x', padx=8, pady=(8, 4))
        tk.Label(top, text='Map:', bg=BG, fg=MUTED, font=(UI_FONT, 9)).pack(side='left')
        self.variant_var = tk.StringVar(value='')
        self.variant_combo = ttk.Combobox(top, textvariable=self.variant_var,
                                           state='readonly', width=18)
        self.variant_combo.bind('<<ComboboxSelected>>', self._on_variant_selected)
        self.variant_combo.pack(side='left', padx=(6, 6))
        self.map_count_label = tk.Label(top, text='', bg=BG, fg=MUTED, font=(UI_FONT, 8))
        self.map_count_label.pack(side='left', padx=(0, 10))
        self.watch_btn = ttk.Button(top, command=self._open_watch_list)
        self.watch_btn.pack(side='right')
        self.options_btn = ttk.Button(top, text='Options \u25be', command=self._show_options_menu)
        self.options_btn.pack(side='right', padx=(0, 4))
        self._update_watch_button()

        # Rarely-needed map tools live in this menu now that map.ini
        # calibrates almost every map on its own.
        menu_style = dict(tearoff=0, bg=PANEL_BG, fg=TEXT, activebackground=GOLD,
                          activeforeground=BG, selectcolor=GOLD_LIGHT, bd=1,
                          relief='solid', font=(UI_FONT, 9))
        self.options_menu = tk.Menu(self, **menu_style)
        self.options_menu.add_checkbutton(label='Auto-switch map by floor',
                                          variable=self.auto_map_var, command=self._draw)
        self.options_menu.add_separator()
        self.options_menu.add_command(label='Calibrate this map by hand...',
                                      command=self._toggle_calibrate)
        self.options_menu.add_command(label='Fine-tune position (one click)...',
                                      command=self._toggle_finetune)
        self.options_menu.add_command(label='Clear calibration', command=self._clear_calibration)
        self.options_menu.add_separator()
        self.options_menu.add_command(label='Rescan Maps folder', command=self._rescan)
        self.options_menu.add_command(label='Choose Maps folder...', command=self._choose_maps_folder)

        status_row = tk.Frame(self, bg=BG)
        status_row.pack(fill='x', padx=8, pady=(0, 2))
        # Only shown while calibrating / fine-tuning, next to the instructions.
        self.calib_btn = ttk.Button(status_row, text='Done', command=self._toggle_calibrate)
        self.finetune_btn = ttk.Button(status_row, text='Cancel', command=self._toggle_finetune)
        self.calib_status = tk.Label(status_row, text='', bg=BG, fg=MUTED, anchor='w',
                                     justify='left', font=(UI_FONT, 8))
        self.calib_status.pack(side='left', fill='x', expand=True)
        # Wrap to the window's width rather than a fixed guess.
        status_row.bind('<Configure>',
                        lambda e: self.calib_status.config(wraplength=max(200, e.width - 90)))

        dots_row = tk.Frame(self, bg=BG)
        dots_row.pack(fill='x', padx=8, pady=(0, 2))
        tk.Label(dots_row, text='Show:', bg=BG, fg=MUTED, font=(UI_FONT, 8)).pack(side='left')
        for kind, style in DOT_STYLES.items():
            tk.Checkbutton(
                dots_row, text='● ' + style['label'], variable=self.dot_vars[kind],
                command=self._draw, bg=BG, fg=style['fill'], selectcolor=PANEL_BG,
                activebackground=BG, activeforeground=style['fill'], font=(UI_FONT, 8),
            ).pack(side='left', padx=(4, 0))
        tk.Checkbutton(
            dots_row, text='○ Widescan', variable=self.widescan_var,
            command=self._draw, bg=BG, fg=GOLD_LIGHT, selectcolor=PANEL_BG,
            activebackground=BG, activeforeground=GOLD_LIGHT, font=(UI_FONT, 8),
        ).pack(side='left', padx=(4, 0))
        hexid.add_checkbox(dots_row, self._draw, load_viewer_settings, save_viewer_settings,   # mogwatch_hexid.py
                           bg=BG, fg=TEXT, selectcolor=PANEL_BG, activebackground=BG,
                           activeforeground=TEXT, font=(UI_FONT, 8))
        mapaggro.add_marks_checkbox(dots_row, self._draw, load_viewer_settings, save_viewer_settings,  # mogwatch_mapaggro.py
                                    bg=BG, fg=TEXT, selectcolor=PANEL_BG, activebackground=BG,
                                    activeforeground=TEXT, font=(UI_FONT, 8))
        flow_row(dots_row)          # wraps onto a second line in a narrow map window
        body = tk.Frame(self, bg=BG)
        body.pack(fill='both', expand=True, padx=8, pady=8)
        hbar = ttk.Scrollbar(body, orient='horizontal')
        vbar = ttk.Scrollbar(body, orient='vertical')
        def on_x(*a):
            hbar.set(*a)
            self._update_tile()

        def on_y(*a):
            vbar.set(*a)
            self._update_tile()
        self.canvas = tk.Canvas(body, bg=PANEL_BG, highlightthickness=0,
                                 xscrollcommand=on_x, yscrollcommand=on_y)
        hbar.config(command=self.canvas.xview)
        vbar.config(command=self.canvas.yview)
        hbar.pack(side='bottom', fill='x')
        vbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)

        # Floating panels over the map, in the in-game window style.
        def overlay(**place):
            frame = tk.Frame(body, bg=PANEL_BG, highlightthickness=1,
                             highlightbackground=PANEL_BORDER)
            frame.place(in_=self.canvas, **place)
            return frame

        zoom_box = overlay(x=8, y=8)
        small = dict(bg=PANEL_BG, fg=GOLD_LIGHT, activebackground=BUTTON_HOVER,
                     activeforeground=GOLD_LIGHT, bd=0, relief='flat', cursor='hand2',
                     font=(UI_FONT, 10), padx=7, pady=1)
        self.zoom_out_btn = tk.Button(zoom_box, text='−', command=self._zoom_out, **small)
        self.zoom_out_btn.pack(side='left')
        self.zoom_label = tk.Label(zoom_box, text='Fit', bg=PANEL_BG, fg=TEXT, width=9,
                                   font=(UI_FONT, 9))
        self.zoom_label.pack(side='left')
        self.zoom_in_btn = tk.Button(zoom_box, text='+', command=self._zoom_in, **small)
        self.zoom_in_btn.pack(side='left')
        tk.Frame(zoom_box, bg=INSET_BORDER, width=1).pack(side='left', fill='y', pady=3)
        self.zoom_reset_btn = tk.Button(zoom_box, text='Fit', command=self._zoom_fit, **small)
        self.zoom_reset_btn.pack(side='left')
        tk.Frame(zoom_box, bg=INSET_BORDER, width=1).pack(side='left', fill='y', pady=3)
        self.follow_btn = tk.Button(zoom_box, text='\u25ce Follow', command=lambda: self._set_follow(not self.follow),
                                    **small)
        self.follow_btn.pack(side='left')
        self._paint_follow()

        key_box = overlay(relx=1.0, rely=1.0, x=-8, y=-8, anchor='se')
        self.key_box = key_box
        for text, color in (('● claimed by others', DOT_CLAIMED_OTHER),
                            ('● your target', DOT_TARGET),
                            ('○ widescan result', MUTED),
                            ('◎ widescan tracked', WS_TRACK_COLOR),
                            ('◆ party map marker', DOT_STYLES['party']['fill']),
                            ('◎ watched', WATCH_COLOR),
                            ('● your other characters', MY_CHAR_COLOR)):
            tk.Label(key_box, text=text, bg=PANEL_BG, fg=color, anchor='w',
                     font=(UI_FONT, 8)).pack(fill='x', padx=8, pady=0)
        tk.Frame(key_box, bg=PANEL_BG, height=4).pack()
        # Added by other files (1.10.0): dot_hooks fn(view, dot, px, py) ->
        # an extra tooltip line or '' (drawn under the dot: aggro rings,
        # mogwatch_mapaggro.py); after_dots_hooks fn(view, P, on_this_map)
        # draws more on top (map pins, mogwatch_mappins.py), where P(x, y)
        # gives canvas coordinates and on_this_map(x, y, z) says whether a
        # spot is on the map shown; menu_hooks fn(view, menu, x, y, z) add
        # to the right-click menu at that world spot.
        self.dot_hooks = []
        self.after_dots_hooks = []
        self.menu_hooks = []
        self._transform_now = None
        self.canvas.bind('<Button-3>', self._on_right_click)
        self.canvas.bind('<Configure>', lambda e: self._draw())
        self.canvas.bind('<MouseWheel>', self._on_mousewheel_zoom)
        self.canvas.bind('<Control-MouseWheel>', self._on_mousewheel_zoom)
        self.canvas.bind('<Button-1>', self._on_canvas_click)
        self.canvas.bind('<B1-Motion>', self._on_drag)
        self.canvas.bind('<Motion>', self._on_mouse_move)
        self.canvas.bind('<Leave>', self._on_mouse_leave)
        # The canvas takes keyboard focus when a calibration mode starts,
        # so Esc reaches it whether the map is docked or popped out.
        self.canvas.bind('<Escape>', lambda e: (self._stop_calibrate(), self._stop_finetune()))

        self._draw()

    # -- Folder / zone matching ------------------------------------------

    def _choose_maps_folder(self):
        from tkinter import filedialog
        folder = filedialog.askdirectory(parent=self, title='Choose the Maps folder (the one with map.ini in it)',
                                         initialdir=MAPS_FOLDER if os.path.isdir(MAPS_FOLDER) else app_dir())
        if not folder:
            return
        folder = os.path.normpath(folder)
        # Picked the folder that contains Maps? Use the Maps inside it.
        if not looks_like_maps_folder(folder) and looks_like_maps_folder(os.path.join(folder, 'Maps')):
            folder = os.path.join(folder, 'Maps')
        if not looks_like_maps_folder(folder):
            if not dialogs.ask_yes_no(self, 'Maps folder', 'That folder has no map.ini and hardly any map '
                                      'images. Use it anyway?'):
                return
        set_maps_folder(folder)
        if self.on_maps_folder_change is not None:
            self.on_maps_folder_change()
        self._rescan()

    # Set by the app so the phone/tablet server picks up a new Maps folder.
    on_maps_folder_change = None

    def _rescan(self):
        global MAPS_FOLDER, MAP_INI_FILE
        if not looks_like_maps_folder(MAPS_FOLDER):
            # Maybe the map pack was unzipped since MogWatch started: look again.
            found = find_maps_folder()
            if found != MAPS_FOLDER and looks_like_maps_folder(found):
                MAPS_FOLDER, MAP_INI_FILE = found, os.path.join(found, 'map.ini')
                if self.on_maps_folder_change is not None:
                    self.on_maps_folder_change()
        self._maps_by_zone = scan_maps_folder()
        self._map_ini = load_map_ini()
        self._calibrations.clear()
        self._offsets.clear()
        self._refresh_variant_list()
        self._draw()

    def update_payload(self, payload):
        """Called by the main viewer on every status frame: picks the
        zone's maps and records the player's ground position/heading."""
        self._last_payload = payload
        player = payload.get('player') or {}
        zone_name = player.get('location') or ''
        zone_key = normalize_zone_name(zone_name)
        if zone_key != self._current_zone_key:
            self._current_zone_key = zone_key
            self._current_zone_name = zone_name
            self._stop_calibrate()
            self._stop_finetune()
            self._manual_hold_idx = None
            self._refresh_variant_list()
            self._recenter_on_player = True
        x, y = player.get('locationX'), player.get('locationY')
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            self._player_pos = (float(x), float(y))
        else:
            self._player_pos = None
        heading = player.get('heading')
        self._player_heading = float(heading) if isinstance(heading, (int, float)) else None
        elevation = player.get('elevation')
        self._player_height = float(elevation) if isinstance(elevation, (int, float)) else None
        zone_id = player.get('zoneId')
        self._zone_id = int(zone_id) if isinstance(zone_id, (int, float)) else None
        dots = payload.get('mapDots')
        self._dots = [d for d in dots if isinstance(d, dict)] if isinstance(dots, list) else []
        target = payload.get('target')
        self._target_index = target.get('index') if isinstance(target, dict) else None
        ws = payload.get('widescan')
        self._widescan = ws if isinstance(ws, dict) and isinstance(ws.get('d'), list) else None
        track = payload.get('wsTrack')
        self._ws_track = track if isinstance(track, dict) else None
        marks = payload.get('partyMarks')
        self._party_marks = [m for m in marks if isinstance(m, dict)] if isinstance(marks, list) else []
        mine = payload.get('myChars')
        self._my_chars = [c for c in mine if isinstance(c, dict)] if isinstance(mine, list) else []
        self._pulse = (self._pulse + 1) % 6
        if self.auto_map_var.get() and not self._calibrating:
            self._auto_select_map()
        self._draw()

    def _auto_select_map(self):
        """Multi-map zones: switch to whichever map map.ini's boxes say
        you're standing in. If you picked a map by hand, that choice holds
        until the detected map changes (i.e. you move to another floor),
        then auto-switching resumes. Keeps your version choice (v2 etc.)
        when the new map number has the same version."""
        if len(self._available_maps) < 2 or self._player_pos is None:
            self._set_floor_label('')
            return
        idx = map_index_for_position(self._map_ini, self._zone_id,
                                     self._player_pos[0], self._player_pos[1],
                                     self._player_height)
        if idx is None:
            height = ('%.1f' % self._player_height) if self._player_height is not None else '?'
            self._set_floor_label('auto: no floor match (height %s)' % height)
            return
        want_num = idx + 1
        self._set_floor_label('auto: Map %d' % want_num)

        if self._manual_hold_idx is not None:
            if idx == self._manual_hold_idx:
                self._set_floor_label('auto: Map %d (holding your pick)' % want_num)
                return
            self._manual_hold_idx = None  # you changed floors -- resume

        current = self._current_map_entry()
        if current is not None and current['num'] == want_num:
            return
        want_version = current['version'] if current is not None else 1
        same_num = [m for m in self._available_maps if m['num'] == want_num]
        if not same_num:
            self._set_floor_label('auto: Map %d (no image for it)' % want_num)
            return
        chosen = next((m for m in same_num if m['version'] == want_version), same_num[0])
        self.variant_var.set(chosen['label'])
        self._update_calib_status()
        # Keep your zoom on the new floor (only Fit resets it), centered on you.
        self._recenter_on_player = True

    def _set_floor_label(self, text):
        if len(self._available_maps) > 1:
            text = '(%d maps) %s' % (len(self._available_maps), text)
        if self.map_count_label.cget('text') != text:
            self.map_count_label.config(text=text)

    # -- Watch list --------------------------------------------------------

    def _show_options_menu(self):
        btn = self.options_btn
        popups.popup_under(self.options_menu, btn)

    def _update_watch_button(self):
        n = len(self._watch_names)
        self.watch_btn.config(text='Watch list (%d)' % n if n else 'Watch list...')

    def _open_watch_list(self):
        if self.watch_window is not None and self.watch_window.winfo_exists():
            self.watch_window.lift()
            return
        self.watch_window = WatchListWindow(self, self._watch_names, self._set_watch_names)
        dialogs.place_over(self.watch_window, self, keep_on_top=False)       # by the button you clicked

    # Set by the app so phones and tablets hear about watch-list edits made here.
    on_watch_change = None

    def _set_watch_names(self, names):
        self._watch_names = names
        self._watch_patterns = [n.lower() for n in names]
        save_current_watch(names)
        self._update_watch_button()
        self._draw()
        if self.on_watch_change is not None:
            self.on_watch_change()

    def _draw_watch_ring(self, px, py):
        # Pulses with the 5-per-second status updates, offset from the
        # widescan-track pulse so the two never look identical.
        phase = (self._pulse + 3) % 6
        rr = 7 + (phase if phase <= 3 else 6 - phase) * 1.5
        self.canvas.create_oval(px - rr, py - rr, px + rr, py + rr,
                                outline=WATCH_COLOR, width=2)

    # -- Calibration -------------------------------------------------------

    def _points_for(self, entry):
        path = entry['path']
        if path not in self._calibrations:
            self._calibrations[path] = load_calibration(path)
        return self._calibrations[path]

    def _toggle_finetune(self):
        if self._finetuning:
            self._stop_finetune()
            return
        entry = self._current_map_entry()
        if entry is None:
            return
        _t, source, _r = self._transform_for(entry)
        if source == 'manual':
            self.calib_status.config(
                text='This map is calibrated by hand, which overrides map.ini. Use Calibrate '
                     'to add points instead, or Clear Calibration to go back to map.ini.',
                fg=HP_LOW_COLOR)
            return
        if self._transform_for(entry, raw_ini=True)[0] is None:
            self.calib_status.config(
                text='Fine-tune needs a map.ini entry for this map; use Calibrate instead.',
                fg=HP_LOW_COLOR)
            return
        self._stop_calibrate()
        self._finetuning = True
        self.canvas.focus_set()
        self.finetune_btn.pack(side='right', padx=(6, 0), before=self.calib_status)
        self.canvas.config(cursor='crosshair')
        self.calib_status.config(
            text='FINE-TUNE: stand still, then click exactly where you are on this map '
                 '(compare with the in-game map). One click; Esc to cancel.', fg=ACCENT)

    def _stop_finetune(self):
        if not self._finetuning:
            return
        self._finetuning = False
        self.finetune_btn.pack_forget()
        self.canvas.config(cursor='')
        self._update_calib_status()

    def _apply_finetune_click(self, entry, px, py):
        raw, _s, _r = self._transform_for(entry, raw_ini=True)
        if raw is None or self._player_pos is None:
            self._stop_finetune()
            return
        (ax, bx), (ay, by) = raw
        wx, wy = self._player_pos
        dx = px - (ax * wx + bx)
        dy = py - (ay * wy + by)
        if save_ini_offset(entry['path'], dx, dy):
            self._offsets[entry['path']] = (dx, dy)
        else:
            self.calib_status.config(text='Could not save fine-tune next to the map image.',
                                     fg=HP_LOW_COLOR)
        self._finetuning = False
        self.finetune_btn.pack_forget()
        self.canvas.config(cursor='')
        self._update_calib_status()
        self._draw()

    def _toggle_calibrate(self):
        if self._calibrating:
            self._stop_calibrate()
            return
        entry = self._current_map_entry()
        if entry is None:
            return
        self._stop_finetune()
        self._calibrating = True
        self.canvas.focus_set()
        self.calib_btn.pack(side='right', padx=(6, 0), before=self.calib_status)
        self.canvas.config(cursor='crosshair')
        self._update_calib_status()

    def _stop_calibrate(self):
        if not self._calibrating:
            return
        self._calibrating = False
        self.calib_btn.pack_forget()
        self.canvas.config(cursor='')
        self._update_calib_status()

    def _clear_calibration(self):
        entry = self._current_map_entry()
        if entry is None:
            return
        if not dialogs.ask_yes_no(self, 'Clear Calibration',
                                  'Remove all calibration points for %s?' % entry['label']):
            return
        self._calibrations[entry['path']] = []
        self._offsets[entry['path']] = (0.0, 0.0)
        try:
            os.remove(calibration_path(entry['path']))
        except OSError:
            pass
        self._update_calib_status()
        self._draw()

    def _on_canvas_click(self, event):
        # Outside calibration modes a click starts a drag-to-pan.
        if not self._finetuning and not self._calibrating:
            self._on_drag_start(event)
            return
        if self._finetuning:
            entry = self._current_map_entry()
            if entry is not None:
                self._apply_finetune_click(entry, *self._canvas_to_base(event))
            return
        if not self._calibrating:
            return
        entry = self._current_map_entry()
        if entry is None:
            return
        if self._player_pos is None:
            self.calib_status.config(
                text='No position from the addon yet -- reload the addon after updating it.',
                fg=HP_LOW_COLOR)
            return
        # Store in base-image pixels so the calibration is independent of zoom.
        px, py = self._canvas_to_base(event)
        wx, wy = self._player_pos
        points = self._points_for(entry)
        points.append({'wx': round(wx, 2), 'wy': round(wy, 2),
                       'px': round(px, 1), 'py': round(py, 1)})
        if not save_calibration(entry['path'], points):
            self.calib_status.config(text='Could not save calibration file next to the map image.',
                                     fg=HP_LOW_COLOR)
            return
        self._update_calib_status()
        self._draw()

    def _transform_for(self, entry, raw_ini=False):
        """Returns (transform, source, reason). Your own clicks win when
        they form a valid calibration; otherwise map.ini's line for this
        zone and map number is used, scaled from its 256px units to the
        image's real size. map.ini only describes the game's square map
        framing, so non-square images (custom/remastered art) need clicks."""
        points = self._points_for(entry)
        manual, manual_reason = solve_calibration(points)
        if manual is not None and not raw_ini:
            return manual, 'manual', None
        ini = mapparts.ini_row(self._map_ini, self._zone_id, entry['num'], self._player_pos)   # mogwatch_mapparts.py
        if ini is None:
            return None, None, ('no map.ini entry for this map' if not points else manual_reason)
        size = self._base_sizes.get(entry['path'])
        if size is None:
            return None, None, 'image not loaded yet'
        w, h = size
        if w != h:
            return None, None, ('image is %dx%d, not square, so map.ini doesn\'t fit it '
                                '-- click Calibrate' % (w, h))
        f = w / 256.0
        a, b, c, d = ini['coef']
        if raw_ini:
            return ((a * f, b * f), (c * f, d * f)), 'ini', None
        dx, dy = self._offset_for(entry)
        source = 'ini-tuned' if (dx or dy) else 'ini'
        return ((a * f, b * f + dx), (c * f, d * f + dy)), source, None

    def _offset_for(self, entry):
        path = entry['path']
        if path not in self._offsets:
            self._offsets[path] = load_ini_offset(path)
        return self._offsets[path]

    def _update_calib_status(self):
        entry = self._current_map_entry()
        if entry is None:
            self.calib_status.config(text='')
            return
        points = self._points_for(entry)
        transform, source, reason = self._transform_for(entry)
        if self._finetuning:
            return
        if source == 'ini' and not self._calibrating:
            self.calib_status.config(
                text='Auto-calibrated from map.ini. Slightly off? Click Fine-tune once.', fg=MUTED)
            return
        if source == 'ini-tuned' and not self._calibrating:
            dx, dy = self._offset_for(entry)
            self.calib_status.config(
                text='Auto-calibrated from map.ini, fine-tuned (%+.1f, %+.1f px).' % (dx, dy),
                fg=MUTED)
            return
        if self._calibrating:
            transform, reason = solve_calibration(points)
            text = ('CALIBRATING (%d point%s): stand on a spot you can recognize on the map, '
                    'then click that exact spot. Use spots far apart diagonally. Click Done '
                    'or press Esc when finished.' % (len(points), '' if len(points) == 1 else 's'))
            if transform is None and points:
                text += '  [%s]' % reason
            self.calib_status.config(text=text, fg=ACCENT)
        elif transform is None:
            self.calib_status.config(
                text='Not calibrated (%s). Click Calibrate to set it by hand.' % reason, fg=MUTED)
        else:
            self.calib_status.config(
                text='Calibrated by hand (%d points) -- Clear Calibration to use map.ini '
                     'instead, if it has this map.' % len(points), fg=MUTED)

    def _refresh_variant_list(self):
        self._available_maps = maps_for_zone(self._maps_by_zone, self._current_zone_key)
        labels = [m['label'] for m in self._available_maps]
        self.variant_combo.config(values=labels)
        if labels:
            if self.variant_var.get() not in labels:
                self.variant_var.set(labels[0])
            self.map_count_label.config(
                text=('(%d maps found)' % len(labels)) if len(labels) > 1 else '')
        else:
            self.variant_var.set('')
            self.map_count_label.config(text='')
        self._update_calib_status()

    def _on_variant_selected(self, event=None):
        # Picking a map by hand means you want that one -- hold it while
        # you stay on the floor you're on now, so auto-switch doesn't flip
        # it straight back; moving to another floor resumes auto-switching.
        if self._player_pos is not None:
            self._manual_hold_idx = map_index_for_position(
                self._map_ini, self._zone_id, self._player_pos[0], self._player_pos[1],
                self._player_height)
        self._stop_calibrate()
        self._update_calib_status()
        # Keep your zoom (only Fit resets it), centered on you.
        self._recenter_on_player = True
        self._draw()

    def _current_map_entry(self):
        label = self.variant_var.get()
        for m in self._available_maps:
            if m['label'] == label:
                return m
        return None

    # -- Follow: keep yourself in the middle as you move ------------------

    def _paint_follow(self):
        on = self.follow
        self.follow_btn.config(bg=GOLD if on else PANEL_BG, fg=BG if on else GOLD_LIGHT,
                               activebackground=GOLD_LIGHT if on else BUTTON_HOVER)

    def _set_follow(self, on, redraw=True):
        on = bool(on)
        if on and self.auto_fit:
            # Following the whole map makes no sense: zoom in on you first.
            self.zoom_factor = min(MAP_ZOOM_MAX, max(self.zoom_factor * 3, 1.5))
        if on:
            self.auto_fit = False
            self._recenter_on_player = True
        self.follow = on
        self._paint_follow()
        settings = load_viewer_settings()
        if bool(settings.get('mapFollow')) != on:
            settings['mapFollow'] = on
            save_viewer_settings(settings)
        if redraw:
            self._draw()

    # -- Zoom (manual, and auto-fit-to-window as the default) ------------

    def _zoom_in(self):
        self.auto_fit = False
        self.zoom_factor = min(MAP_ZOOM_MAX, self.zoom_factor * 1.25)
        self._draw()

    def _zoom_out(self):
        self.auto_fit = False
        self.zoom_factor = max(0.1, self.zoom_factor / 1.25)
        self._draw()

    def _zoom_fit(self):
        self.auto_fit = True
        if self.follow:
            self._set_follow(False, redraw=False)
        self._draw()

    def _on_mousewheel_zoom(self, event):
        """Wheel zooms toward the point under the cursor, so whatever you're
        pointing at stays under the pointer. Returns 'break' so the Counter
        window's app-wide wheel binding doesn't also scroll it."""
        if self._current_map_entry() is None or not hasattr(self, '_display_scale'):
            return 'break'
        step = 1.15 if event.delta > 0 else 1 / 1.15
        if self.follow:
            self.auto_fit = False
            self.zoom_factor = max(0.1, min(MAP_ZOOM_MAX, self.zoom_factor * step))
            self._draw()
            return 'break'
        base_x, base_y = self._canvas_to_base(event)
        new_zoom = max(0.1, min(MAP_ZOOM_MAX, self.zoom_factor * step))
        if new_zoom == self.zoom_factor:
            return 'break'
        self.auto_fit = False
        self.zoom_factor = new_zoom
        self._draw()
        sx, sy = self._display_scale
        region = self.canvas.cget('scrollregion').split()
        if len(region) == 4:
            rx0, ry0, rx1, ry1 = (float(v) for v in region)
            if rx1 > rx0:
                self.canvas.xview_moveto(max(0.0, (base_x * sx - event.x - rx0) / (rx1 - rx0)))
            if ry1 > ry0:
                self.canvas.yview_moveto(max(0.0, (base_y * sy - event.y - ry0) / (ry1 - ry0)))
        self._draw_tooltip()
        return 'break'

    def _on_drag_start(self, event):
        self._drag_from = (event.x, event.y)
        self.canvas.scan_mark(event.x, event.y)

    def _on_drag(self, event):
        if self._calibrating or self._finetuning or getattr(self, '_drag_from', None) is None:
            return
        if self.follow and abs(event.x - self._drag_from[0]) + abs(event.y - self._drag_from[1]) > 6:
            self._set_follow(False, redraw=False)
        self.canvas.scan_dragto(event.x, event.y, gain=1)
        self._mouse = None
        self.canvas.delete('tooltip')

    # -- Drawing -----------------------------------------------------------

    def _message(self, text, color=MUTED):
        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), 1)
        self.canvas.config(scrollregion=(0, 0, w, h))
        self.canvas.create_text(12, 12, anchor='nw', fill=color, font=(UI_FONT, 10),
                                 width=w - 24 if w > 40 else 420, text=text)

    def _image_size(self, img):
        if PIL_AVAILABLE and isinstance(img, Image.Image):
            return img.size
        return img.width(), img.height()

    def _draw(self):
        self.canvas.delete('all')

        if not self._current_zone_name:
            self._message('Waiting for a status update from the addon...')
            return

        if not self._available_maps:
            self._message(
                'No map image found for "%s".\n\n'
                'Add one to the Maps folder named either:\n'
                '  %s.png\n'
                'or, for multiple maps in this area:\n'
                '  %s - Map 1.png\n'
                '  %s - Map 2.png\n'
                'or, for alternate versions of the same map:\n'
                '  %s - Map 1 v2.png\n\n'
                'Maps folder: %s%s' % (
                    self._current_zone_name, self._current_zone_name,
                    self._current_zone_name, self._current_zone_name,
                    self._current_zone_name, MAPS_FOLDER,
                    '' if looks_like_maps_folder(MAPS_FOLDER) else
                    '\n\nThis doesn\'t look like the MogWatch map pack. If you unzipped it '
                    'somewhere else, use Options > Choose Maps folder...'))
            return

        entry = self._current_map_entry()
        if entry is None:
            self._message('Select a map from the dropdown above.')
            return

        base_photo = self._map_photo_cache.get(entry['path'])
        if base_photo is None:
            try:
                base_photo = load_base_image(entry['path'])
            except ImageLoadError as exc:
                self._message(str(exc), HP_LOW_COLOR)
                return
            self._map_photo_cache[entry['path']] = base_photo

        bw, bh = self._image_size(base_photo)
        if entry['path'] not in self._base_sizes:
            self._base_sizes[entry['path']] = (bw, bh)
            self._update_calib_status()

        if self.auto_fit:
            cw = max(self.canvas.winfo_width(), 1)
            ch = max(self.canvas.winfo_height(), 1)
            # Fit the whole image to fill the window, preserving aspect
            # ratio (never stretched non-uniformly) -- scales up as well as
            # down. Capped at 4x so a small image in a huge window doesn't
            # get scaled up into a massive intermediate image.
            fit = min(cw / bw, ch / bh) if bw and bh else 1.0
            self.zoom_factor = max(0.1, min(4.0, fit))
            self.zoom_label.config(text='%d%% (fit)' % round(self.zoom_factor * 100))
        else:
            self.zoom_label.config(text='%d%%' % round(self.zoom_factor * 100))

        big_w, big_h = max(1, round(bw * self.zoom_factor)), max(1, round(bh * self.zoom_factor))
        if PIL_AVAILABLE and isinstance(base_photo, Image.Image) and big_w * big_h > MAP_TILE_PIXELS:
            # Zoomed in a long way: scaling the whole map would make a huge
            # image, so only the part around the view is drawn, and redrawn
            # as you scroll (_update_tile).
            dw, dh = big_w, big_h
            self._current_display_photo = None
            # Same map at the same zoom as last time (you moved, a dot
            # changed): keep the part already drawn instead of scaling the
            # image again on every update -- that made big maps (Sortie's
            # are 2048x2048) slow down the whole PC.
            old = getattr(self, '_tile', None)
            keep = (old is not None and old.get('path') == entry['path'] and old['dw'] == dw
                    and old['dh'] == dh and old.get('photo') is not None and old.get('rect'))
            self._tile = {'img': base_photo, 'dw': dw, 'dh': dh, 'bw': bw, 'bh': bh, 'path': entry['path'],
                          'rect': old['rect'] if keep else None, 'photo': old['photo'] if keep else None,
                          'item': self.canvas.create_image(0, 0, anchor='nw', tags='maptile')}
            if keep:
                self.canvas.itemconfig(self._tile['item'], image=self._tile['photo'])
                self.canvas.coords(self._tile['item'], self._tile['rect'][0], self._tile['rect'][1])
        else:
            self._tile = None
            display_photo = self._get_display_photo(entry['path'], base_photo)
            self._current_display_photo = display_photo
            dw, dh = self._image_size(display_photo)
            self.canvas.create_image(0, 0, anchor='nw', image=display_photo)
        # Center the map when it's smaller than the view: widen the scroll
        # region equally on both sides instead of moving the image, so all
        # image/canvas coordinate math stays the same.
        cw = max(self.canvas.winfo_width(), 1)
        ch = max(self.canvas.winfo_height(), 1)
        x0 = -(cw - dw) / 2.0 if dw < cw else 0
        y0 = -(ch - dh) / 2.0 if dh < ch else 0
        self.canvas.config(scrollregion=(x0, y0, x0 + max(dw, cw), y0 + max(dh, ch)))
        # The scale the image was ACTUALLY drawn at. Not zoom_factor:
        # native Tk images can only scale by small fractions (e.g. 0.82
        # becomes 4/5), and pixel rounding does the rest -- using the
        # requested zoom made the dot drift every time the window resized.
        self._display_scale = (dw / float(bw), dh / float(bh))
        if self._recenter_on_player or (self.follow and not self.auto_fit):
            self._center_on_player(entry, x0, y0, max(dw, cw), max(dh, ch), cw, ch)
        self._update_tile()
        self._draw_overlay(entry)

    def _update_tile(self):
        """When zoomed in a long way, draws the part of the map around the
        view (half a view extra on each side, so dragging stays smooth) and
        only redraws once the view gets near the edge of what's drawn."""
        t = getattr(self, '_tile', None)
        if not t or not self.canvas.find_withtag('maptile'):
            return
        cw = max(self.canvas.winfo_width(), 1)
        ch = max(self.canvas.winfo_height(), 1)
        vx0, vy0 = self.canvas.canvasx(0), self.canvas.canvasy(0)
        r = t['rect']
        if r and vx0 >= r[0] and vy0 >= r[1] and vx0 + cw <= r[2] and vy0 + ch <= r[3]:
            return
        dw, dh = t['dw'], t['dh']
        x0 = max(0, int(vx0 - cw / 2)); y0 = max(0, int(vy0 - ch / 2))
        x1 = min(dw, int(vx0 + cw * 1.5) + 1); y1 = min(dh, int(vy0 + ch * 1.5) + 1)
        if x1 <= x0 or y1 <= y0:
            return
        sx, sy = dw / float(t['bw']), dh / float(t['bh'])
        part = t['img'].resize((x1 - x0, y1 - y0), Image.BICUBIC,
                               box=(x0 / sx, y0 / sy, x1 / sx, y1 / sy))
        t['photo'] = ImageTk.PhotoImage(part)
        self.canvas.itemconfig(t['item'], image=t['photo'])
        self.canvas.coords(t['item'], x0, y0)
        self.canvas.tag_lower(t['item'])
        t['rect'] = (x0, y0, x1, y1)

    def _center_on_player(self, entry, x0, y0, region_w, region_h, cw, ch):
        """Scrolls so you're in the middle of the view (used after the map
        changes while zoomed in, so you don't have to go looking for yourself)."""
        transform, _source, _reason = self._transform_for(entry)
        if self.auto_fit or transform is None or self._player_pos is None:
            self._recenter_on_player = False
            return
        (ax, bx), (ay, by) = transform
        sx, sy = self._display_scale
        px = (ax * self._player_pos[0] + bx) * sx
        py = (ay * self._player_pos[1] + by) * sy
        if region_w > cw:
            self.canvas.xview_moveto(max(0.0, (px - cw / 2.0 - x0) / region_w))
        if region_h > ch:
            self.canvas.yview_moveto(max(0.0, (py - ch / 2.0 - y0) / region_h))
        self._recenter_on_player = False

    def _canvas_to_base(self, event):
        sx, sy = getattr(self, '_display_scale', (self.zoom_factor, self.zoom_factor))
        return self.canvas.canvasx(event.x) / sx, self.canvas.canvasy(event.y) / sy

    def _draw_overlay(self, entry):
        sx, sy = self._display_scale
        points = self._points_for(entry)

        # Calibration clicks, shown while calibrating so you can see them.
        if self._calibrating:
            for p in points:
                cx, cy = p['px'] * sx, p['py'] * sy
                self.canvas.create_line(cx - 6, cy, cx + 6, cy, fill=ACCENT, width=2)
                self.canvas.create_line(cx, cy - 6, cx, cy + 6, fill=ACCENT, width=2)

        self._drawn_dots = []
        transform, _source, _reason = self._transform_for(entry)
        if transform is None or self._player_pos is None:
            return
        (ax, bx), (ay, by) = transform

        self._draw_dots(entry, ax, bx, ay, by, sx, sy)

        wx, wy = self._player_pos
        cx = (ax * wx + bx) * sx
        cy = (ay * wy + by) * sy

        r = 6
        self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                fill='#4fc3f7', outline='white', width=2)
        if self._player_heading is not None:
            # Facing direction in world x/y, verified against in-game
            # readings: heading h faces (cos h, -sin h). Pushed through the
            # calibration's per-axis scales so a flipped image axis (map y
            # grows downward, world y grows north) flips the arrow too.
            h = self._player_heading
            dx = ax * math.cos(h)
            dy = ay * -math.sin(h)
            length = math.hypot(dx, dy)
            if length > 0:
                dx, dy = dx / length, dy / length
                tip = 18
                self.canvas.create_line(cx, cy, cx + dx * tip, cy + dy * tip,
                                        fill='white', width=3, arrow='last',
                                        arrowshape=(8, 10, 4))
        self._draw_tooltip()

    def _draw_dots(self, entry, ax, bx, ay, by, sx, sy):
        # In multi-map zones, only show entities on the map being viewed
        # (same map.ini boxes the auto-switch uses). Entities that match no
        # box are shown rather than hidden, so gaps in map.ini don't lose dots.
        current_idx = entry['num'] - 1
        filter_floors = (len({m['num'] for m in self._available_maps}) > 1
                         and (self._zone_id, current_idx) in self._map_ini)
        live_indexes = {d.get('i') for d in self._dots if d.get('i') is not None}
        self._draw_widescan(live_indexes, ax, bx, ay, by, sx, sy)

        r = 3.5
        # mobs drawn over NPCs, and your target over everything
        mobs_last = sorted(self._dots, key=lambda d: (
            d.get('i') is not None and d.get('i') == self._target_index, d.get('t') == 'mob'))
        for d in mobs_last:
            kind = d.get('t')
            style = DOT_STYLES.get(kind)
            x, y = d.get('x'), d.get('y')
            if (style is None or not self.dot_vars[kind].get()
                    or not isinstance(x, (int, float)) or not isinstance(y, (int, float))):
                continue
            if filter_floors:
                idx = map_index_for_position(self._map_ini, self._zone_id, x, y, d.get('z'))
                if idx is not None and idx != current_idx:
                    continue
            fill = style['fill']
            outline = '#1a1a1a'
            width = 1
            dr = r
            is_target = d.get('i') is not None and d.get('i') == self._target_index
            if is_target:
                fill, dr, width = DOT_TARGET, r + 1, 1.5
            elif kind == 'mob' and d.get('c') == 2:
                fill = DOT_CLAIMED_OTHER
            elif kind == 'mob' and d.get('c') == 1:
                outline, width = 'white', 1.5  # claimed by you / your party
            px = (ax * x + bx) * sx
            py = (ay * y + by) * sy
            extra_lines = []
            for hook in self.dot_hooks:
                try:
                    line = hook(self, d, px, py)
                except Exception:
                    line = ''
                if line:
                    extra_lines.append(line)
            watched = watch_matches(d.get('n'), self._watch_patterns)
            if watched:
                self._draw_watch_ring(px, py)
            if kind == 'party' and not is_target:
                # Party/alliance: bigger, white ring with a dark edge, so they
                # don't get lost among other players and NPCs.
                self.canvas.create_oval(px - 7, py - 7, px + 7, py + 7, fill=BG, outline='')
                dr, outline, width = r + 1, 'white', 2
            self.canvas.create_oval(px - dr, py - dr, px + dr, py + dr, fill=fill,
                                    outline=outline, width=width)
            text = ('★ ' if watched else '') + (d.get('n') or '?')
            if kind == 'mob' and hexid.label(d.get('i')):
                text += '  ' + hexid.label(d.get('i'))      # the hex ID, like 0C7, while Hex ID is ticked
            if kind == 'mob' and isinstance(d.get('h'), (int, float)):
                text += '  %d%%' % d['h']
            if is_target:
                text += '  (target)'
            if extra_lines:
                text += '\n    ' + '\n    '.join(extra_lines)
            self._drawn_dots.append((px, py, text))

        self._transform_now = (ax, bx, ay, by, sx, sy)
        if self.after_dots_hooks:
            def P(x, y):
                return (ax * x + bx) * sx, (ay * y + by) * sy

            def on_this_map(x, y, z=None):
                if not filter_floors:
                    return True
                idx = map_index_for_position(self._map_ini, self._zone_id, x, y, z)
                return idx is None or idx == current_idx
            for hook in self.after_dots_hooks:
                try:
                    hook(self, P, on_this_map)
                except Exception:
                    pass

        if self.dot_vars['party'].get():
            self._draw_party_marks(filter_floors, current_idx, ax, bx, ay, by, sx, sy)
        self._draw_ws_track(ax, bx, ay, by, sx, sy)
        self._draw_my_chars(filter_floors, current_idx, ax, bx, ay, by, sx, sy)

    def _draw_my_chars(self, filter_floors, current_idx, ax, bx, ay, by, sx, sy):
        """Your other characters in this zone (multi-box): drawn like you,
        in their own color, with their name and the way they face."""
        for c in getattr(self, '_my_chars', []):
            x, y = c.get('x'), c.get('y')
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            if filter_floors:
                idx = map_index_for_position(self._map_ini, self._zone_id, x, y, c.get('z'))
                if idx is not None and idx != current_idx:
                    continue
            px = (ax * x + bx) * sx
            py = (ay * y + by) * sy
            h = c.get('h')
            if isinstance(h, (int, float)):
                dx, dy = ax * math.cos(h), ay * -math.sin(h)
                length = math.hypot(dx, dy)
                if length > 0:
                    dx, dy = dx / length, dy / length
                    self.canvas.create_line(px, py, px + dx * 15, py + dy * 15, fill='white', width=2,
                                            arrow='last', arrowshape=(6, 8, 3))
            r = 5
            self.canvas.create_oval(px - r, py - r, px + r, py + r, fill=MY_CHAR_COLOR, outline='white', width=2)
            name = c.get('n') or '?'
            self.canvas.create_text(px + 9, py - 9, text=name, anchor='w', fill=MY_CHAR_COLOR,
                                    font=(UI_FONT, 9, 'bold'))
            text = name + '  (your character' + (', %s' % c['job'] if c.get('job') else '') + ')'
            self._drawn_dots.append((px, py, text))

    def _draw_party_marks(self, filter_floors, current_idx, ax, bx, ay, by, sx, sy):
        """Last known spot of party/alliance members beyond live range, from
        the game's own map markers: a diamond in the party color."""
        for m in self._party_marks:
            x, y = m.get('x'), m.get('y')
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            if filter_floors:
                idx = map_index_for_position(self._map_ini, self._zone_id, x, y, m.get('z'))
                if idx is not None and idx != current_idx:
                    continue
            px = (ax * x + bx) * sx
            py = (ay * y + by) * sy
            r = 8
            self.canvas.create_polygon(px, py - r, px + r, py, px, py + r, px - r, py,
                                       fill=BG, outline='')
            r = 5.5
            self.canvas.create_polygon(px, py - r, px + r, py, px, py + r, px - r, py,
                                       fill=DOT_STYLES['party']['fill'], outline='white', width=2)
            text = '%s  (party marker, %s ago)' % (m.get('n') or '?', self._format_age(m.get('s') or 0))
            self._drawn_dots.append((px, py, text))

    def _draw_widescan(self, live_indexes, ax, bx, ay, by, sx, sy):
        """Hollow rings for the last widescan's results. Anything also in
        live range is skipped -- its live dot is more current."""
        ws = self._widescan
        if not ws or not self.widescan_var.get():
            return
        age = ws.get('s') if isinstance(ws.get('s'), (int, float)) else 0
        if age > WS_HIDE_SECONDS:
            return
        dash = (2, 3) if age > WS_FADE_SECONDS else None
        r = 4
        for e in ws['d']:
            if not isinstance(e, dict) or e.get('i') in live_indexes:
                continue
            x, y = e.get('x'), e.get('y')
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            px = (ax * x + bx) * sx
            py = (ay * y + by) * sy
            is_target = e.get('i') is not None and e.get('i') == self._target_index
            color = DOT_TARGET if is_target else WS_KIND_COLORS.get(e.get('k'), DOT_STYLES['npc']['fill'])
            watched = watch_matches(e.get('n'), self._watch_patterns)
            if watched:
                self._draw_watch_ring(px, py)
            self.canvas.create_oval(px - r, py - r, px + r, py + r, outline=color,
                                    width=2, dash=dash)
            text = ('★ ' if watched else '') + (e.get('n') or '?')
            if hexid.label(e.get('i')):
                text += '  ' + hexid.label(e.get('i'))      # the hex ID, like 0C7, while Hex ID is ticked
            if isinstance(e.get('l'), (int, float)) and e['l'] > 0:
                text += '  Lv.%d' % e['l']
            text += '  (scanned %s ago)' % self._format_age(age)
            self._drawn_dots.append((px, py, text))

    @staticmethod
    def _format_age(seconds):
        seconds = int(seconds)
        return '%ds' % seconds if seconds < 60 else '%dm %02ds' % (seconds // 60, seconds % 60)

    def _draw_ws_track(self, ax, bx, ay, by, sx, sy):
        """The widescan-tracked entity: a pulsing ring, live at any range."""
        t = self._ws_track
        if not t or not self.widescan_var.get():
            return
        x, y = t.get('x'), t.get('y')
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            return
        px = (ax * x + bx) * sx
        py = (ay * y + by) * sy
        pulse = 6 + (self._pulse if self._pulse <= 3 else 6 - self._pulse) * 1.5
        self.canvas.create_oval(px - pulse, py - pulse, px + pulse, py + pulse,
                                outline=WS_TRACK_COLOR, width=2)
        self.canvas.create_oval(px - 2.5, py - 2.5, px + 2.5, py + 2.5,
                                fill=WS_TRACK_COLOR, outline='#1a1a1a')
        text = (t.get('n') or '?') + '  (tracking)'
        if self._player_pos is not None:
            text += '  %.0f yalms' % math.hypot(x - self._player_pos[0], y - self._player_pos[1])
        self._drawn_dots.append((px, py, text))

    def _on_right_click(self, event):
        """Right-click on the map: a menu for that spot (1.10.0: map pins)."""
        t = self._transform_now
        if not t or not self.menu_hooks or self._calibrating or self._finetuning:
            return
        ax, bx, ay, by, sx, sy = t
        if not ax or not ay or not sx or not sy:
            return
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        x, y = (cx / sx - bx) / ax, (cy / sy - by) / ay
        menu = tk.Menu(self, tearoff=0, bg=PANEL_BG, fg=TEXT, activebackground=GOLD, activeforeground=BG,
                       bd=1, relief='solid', font=(UI_FONT, 9))
        for hook in self.menu_hooks:
            try:
                hook(self, menu, x, y, self._player_height, (cx, cy))
            except Exception:
                pass
        if menu.index('end') is not None:
            try:
                menu.tk_popup(event.x_root, event.y_root)
            finally:
                menu.grab_release()

    # -- Hover names -------------------------------------------------------

    def _on_mouse_move(self, event):
        self._mouse = (self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        self._draw_tooltip()

    def _on_mouse_leave(self, event=None):
        self._mouse = None
        self.canvas.delete('tooltip')

    def _draw_tooltip(self):
        self.canvas.delete('tooltip')
        if self._mouse is None or not self._drawn_dots:
            return
        mx, my = self._mouse
        near = [(math.hypot(px - mx, py - my), px, py, text)
                for px, py, text in self._drawn_dots]
        near = [n for n in near if n[0] <= 8]
        if not near:
            return
        near.sort()
        # Stack names when several dots overlap (e.g. a pack of mobs).
        lines = []
        for _dist, _px, _py, text in near[:6]:
            if text not in lines:
                lines.append(text)
        if len(near) > 6:
            lines.append('+%d more' % (len(near) - 6))
        _d, px, py = near[0][:3]
        label = self.canvas.create_text(px + 10, py - 10, anchor='sw', text='\n'.join(lines),
                                        fill='white', font=(UI_FONT, 9), tags='tooltip')
        x1, y1, x2, y2 = self.canvas.bbox(label)
        # Keep the tooltip inside the visible map: flip it to the left of
        # the dot near the right edge, and below the dot near the top.
        view_left = self.canvas.canvasx(0)
        view_top = self.canvas.canvasy(0)
        view_right = view_left + self.canvas.winfo_width()
        dx = (px - 10 - x2) if x2 + 6 > view_right else 0
        dy = (py + 10 - y1) if y1 - 4 < view_top else 0
        if dx or dy:
            self.canvas.move(label, dx, dy)
            x1, y1, x2, y2 = self.canvas.bbox(label)
        bg = self.canvas.create_rectangle(x1 - 5, y1 - 3, x2 + 5, y2 + 3, fill=PANEL_BG,
                                          outline=PANEL_BORDER, tags='tooltip')
        self.canvas.tag_lower(bg, label)

    def _get_display_photo(self, cache_key, base_photo):
        """Returns a Tk-displayable image at the current zoom level.

        For Pillow-backed images, this resizes to an exact arbitrary ratio
        (much better quality than Tkinter's native approach, and precise
        rather than approximated). For native tk.PhotoImage, Tkinter only
        scales by integer zoom()/subsample() factors, so an arbitrary zoom
        like 1.4x is approximated as a ratio (e.g. 7/5)."""
        target = round(self.zoom_factor, 3)
        full_key = (cache_key, target)
        cached = self._scaled_photo_cache.get(full_key)
        if cached is not None:
            return cached

        if PIL_AVAILABLE and isinstance(base_photo, Image.Image):
            if target == 1.0:
                result = ImageTk.PhotoImage(base_photo)
            else:
                w, h = base_photo.size
                new_w = max(1, round(w * target))
                new_h = max(1, round(h * target))
                resized = base_photo.resize((new_w, new_h), Image.LANCZOS)
                result = ImageTk.PhotoImage(resized)
        elif target == 1.0:
            result = base_photo
        else:
            frac = Fraction(target).limit_denominator(8)
            num, den = frac.numerator, frac.denominator
            result = base_photo
            if num != 1:
                result = result.zoom(num, num)
            if den != 1:
                result = result.subsample(den, den)

        self._scaled_photo_cache[full_key] = result
        if len(self._scaled_photo_cache) > 60:
            self._scaled_photo_cache.clear()
            self._scaled_photo_cache[full_key] = result
        return result

# How far the PC map zooms in, and the size (in pixels) above which only
# the part of the map around the view is drawn instead of the whole map.
MAP_ZOOM_MAX = 12.0
MAP_TILE_PIXELS = 2500000

# -- Chat types, colors and filters -------------------------------------
#
# Each chat line arrives with its type ('ty', fixed by the game's chat mode)
# and the time it arrived ('t'). Colors start at the game's default chat
# colors; FFXI keeps your own color settings inside the game client where
# addons can't read them, so each type also has a color picker.

CHAT_TYPES = [
    # key,         label,          default color (FFXI's defaults, approximately)
    ('say',        'Say',          '#ffffff'),
    ('shout',      'Shout',        '#ff9e58'),
    ('yell',       'Yell',         '#ffcc66'),
    ('tell',       'Tell',         '#ff8cff'),
    ('party',      'Party',        '#7ee3ff'),
    ('linkshell',  'Linkshell',    '#8dff8d'),
    ('linkshell2', 'Linkshell 2',  '#c8ffa8'),
    ('emote',      'Emote',        '#d6d6d6'),
    ('unity',      'Unity',        '#ffc07a'),
    ('assist',     'Assist',       '#a8d4ff'),
    ('system',     'System',       '#ffff8c'),
    ('npc',        'NPC',          '#b8f0b8'),
    ('other',      'Other',        '#c8c8c8'),
]
CHAT_TYPE_KEYS = [k for k, _l, _c in CHAT_TYPES]
CHAT_DEFAULT_COLORS = {k: c for k, _l, c in CHAT_TYPES}
CHAT_LABELS = {k: l for k, l, _c in CHAT_TYPES}
_LABEL_TO_CHAT_TYPE = {'say': 'say', 'shout': 'shout', 'yell': 'yell', 'tell': 'tell', 'party': 'party',
                       'linkshell': 'linkshell', 'linkshell2': 'linkshell2', 'linkshell 2': 'linkshell2',
                       'emote': 'emote', 'unity': 'unity', 'system': 'system', 'npc': 'npc',
                       'assist (j)': 'assist', 'assist (e)': 'assist'}


def _is_hex_color(value):
    return isinstance(value, str) and re.match(r'^#[0-9a-fA-F]{6}$', value) is not None


def chat_type_of(line):
    """The chat type of a line: from the addon (newer addons), else guessed
    from its label (older addons), else 'other'."""
    ty = line.get('ty')
    if ty in CHAT_DEFAULT_COLORS:
        return ty
    return _LABEL_TO_CHAT_TYPE.get(str(line.get('label') or '').strip().lower(), 'other')


def chat_line_time(line):
    """When the line arrived: the addon's timestamp, or when the viewer got it."""
    t = line.get('t')
    if isinstance(t, (int, float)) and t > 0:
        return t
    return line.get('rt') or time.time()


class StyleSettings:
    """Shown/hidden categories plus a color per category, saved in the
    viewer settings under a prefix. Views listen for changes so docked and
    popped-out copies stay in step. Used for chat and the battle log."""

    def __init__(self, prefix, categories, defaults, extra_flags=None):
        self.prefix, self.categories, self.defaults = prefix, list(categories), dict(defaults)
        s = load_viewer_settings()
        shown = s.get(prefix + 'Show') if isinstance(s.get(prefix + 'Show'), dict) else {}
        colors = s.get(prefix + 'Colors') if isinstance(s.get(prefix + 'Colors'), dict) else {}
        self.shown = {k: bool(shown.get(k, True)) for k in self.categories}
        self.colors = {k: (colors.get(k) if _is_hex_color(colors.get(k)) else self.defaults[k])
                       for k in self.defaults}
        self.flags = {}
        for name, default in (extra_flags or {}).items():
            self.flags[name] = bool(s.get(prefix + name[0].upper() + name[1:], default))
        self._listeners = []

    def listen(self, callback):
        self._listeners.append(callback)

    def unlisten(self, callback):
        if callback in self._listeners:
            self._listeners.remove(callback)

    def changed(self):
        s = load_viewer_settings()
        s[self.prefix + 'Show'] = dict(self.shown)
        s[self.prefix + 'Colors'] = {k: v for k, v in self.colors.items() if v != self.defaults.get(k)}
        for name, value in self.flags.items():
            s[self.prefix + name[0].upper() + name[1:]] = value
        save_viewer_settings(s)
        for cb in list(self._listeners):
            try:
                cb()
            except tk.TclError:
                self.unlisten(cb)


def clock_text(epoch, twelve_hour=False):
    """'18:05:09', or '6:05:09 PM' in 12-hour format."""
    lt = time.localtime(epoch)
    if twelve_hour:
        return '%d:%02d:%02d %s' % ((lt.tm_hour % 12) or 12, lt.tm_min, lt.tm_sec,
                                    'AM' if lt.tm_hour < 12 else 'PM')
    return time.strftime('%H:%M:%S', lt)


def TimeStyle():
    """12- or 24-hour timestamps, shared by the chat and the battle log."""
    return StyleSettings('time', [], {}, {'twelveHour': False})


def ChatStyle():
    """Chat filters, the Timestamps switch and chat colors."""
    return StyleSettings('chat', CHAT_TYPE_KEYS, CHAT_DEFAULT_COLORS, {'timestamps': False})


class ColorPickerWindow(tk.Toplevel):
    """One color per category, each with Change..., and a way back to the
    defaults. Used for chat types and battle log categories."""

    def __init__(self, master, title, entries, colors, defaults, on_change):
        super().__init__(master)
        self.title(title)
        self.configure(bg=BG)
        self.resizable(False, False)
        self.colors, self.defaults, self.on_change = colors, defaults, on_change
        tk.Label(self, text='Click Change to pick a color. The defaults follow the game\'s '
                 'default colors.', bg=BG, fg=MUTED, font=(UI_FONT, 8), wraplength=fontsize.px(360),
                 justify='left').pack(anchor='w', padx=12, pady=(10, 6))
        grid = tk.Frame(self, bg=BG)
        grid.pack(fill='x', padx=12)
        self.samples = {}
        for row, (key, label) in enumerate(entries):
            sample = tk.Label(grid, text=label, bg=INSET_BG, fg=colors[key], font=(UI_FONT, 10),
                              width=24, anchor='w', padx=6)
            sample.grid(row=row, column=0, sticky='w', pady=2)
            ttk.Button(grid, text='Change...', command=lambda k=key: self._pick(k)).grid(
                row=row, column=1, padx=(6, 0), pady=2)
            self.samples[key] = sample
        ttk.Button(self, text='Reset all to defaults', command=self._reset).pack(
            anchor='w', padx=12, pady=(8, 12))

    def _pick(self, key):
        from tkinter import colorchooser
        _rgb, hex_color = colorchooser.askcolor(color=self.colors[key], parent=self,
                                                title='Color for %s' % self.samples[key].cget('text'))
        if hex_color:
            self.colors[key] = hex_color.lower()
            self.samples[key].config(fg=self.colors[key])
            self.on_change()

    def _reset(self):
        for key in self.samples:
            self.colors[key] = self.defaults[key]
            self.samples[key].config(fg=self.colors[key])
        self.on_change()


class LogSearch:
    """The search bar under the chat and battle log filters: type words, a
    phrase or a player's name; matches are highlighted and counted,
    Older/Newer step through them, and "Show only matches" hides every other
    line. Clicking a player's name in the log searches for it.

    Used by ChatView and BattleView, which provide self.text (the log),
    self.style (its settings), self.names (a combat.NameBook) and
    _render_all(). The search itself isn't saved: it's cleared when
    MogWatch restarts, but stays when you pop a tab out or dock it."""

    def _build_search(self, parent):
        if not hasattr(self.style, 'search'):
            self.style.search = {'q': '', 'only': False}
        row = tk.Frame(parent, bg=BG)
        tk.Label(row, text='Search:', bg=BG, fg=MUTED, font=(UI_FONT, 8)).pack(side='left')
        self.search_var = tk.StringVar(value=self.style.search['q'])
        self.search_entry = tk.Entry(row, textvariable=self.search_var, bg=INSET_BG, fg=TEXT,
                                     insertbackground=TEXT, relief='flat', highlightthickness=1,
                                     highlightbackground=INSET_BORDER, highlightcolor=GOLD,
                                     font=(UI_FONT, 10), width=22)
        self.search_entry.pack(side='left', padx=(4, 0), ipady=2)
        self.search_entry.bind('<Return>', lambda e: self._search_step(-1))
        self.search_entry.bind('<Shift-Return>', lambda e: self._search_step(1))
        self.search_entry.bind('<Escape>', lambda e: self._search_clear())
        self._search_after = None
        cb = self.search_var.trace_add('write', lambda *_a: self._search_typed())
        # the trace's callback is kept by Tcl, not the page: drop it with the page, or a closed window stays in memory
        self.bind('<Destroy>', lambda e, v=self.search_var, cb=cb: v.trace_remove('write', cb) if e.widget is self else None,
                  add='+')
        ttk.Button(row, text='▲ Older', width=8, command=lambda: self._search_step(-1)).pack(side='left', padx=(4, 0))
        ttk.Button(row, text='▼ Newer', width=8, command=lambda: self._search_step(1)).pack(side='left', padx=(2, 0))
        ttk.Button(row, text='✕', width=3, command=self._search_clear).pack(side='left', padx=(2, 0))
        self.only_var = tk.BooleanVar(value=self.style.search['only'])
        tk.Checkbutton(row, text='Show only matches', variable=self.only_var, command=self._only_changed,
                       bg=BG, fg=GOLD_LIGHT, selectcolor=PANEL_BG, activebackground=BG,
                       activeforeground=GOLD_LIGHT, font=(UI_FONT, 8), bd=0,
                       highlightthickness=0).pack(side='left', padx=(8, 0))
        self.count_label = tk.Label(row, text='', bg=BG, fg=MUTED, font=(UI_FONT, 8))
        self.count_label.pack(side='left', padx=(8, 0))
        return row

    def _setup_search_tags(self):
        t = self.text
        t.tag_configure('name', underline=True)
        t.tag_bind('name', '<Enter>', lambda e: t.config(cursor='hand2'))
        t.tag_bind('name', '<Leave>', lambda e: t.config(cursor=''))
        t.tag_bind('name', '<Button-1>', self._name_clicked)
        t.tag_configure('hit', background='#6b5414')
        t.tag_configure('hitcur', background='#f0c040', foreground='#000000')
        t.tag_raise('hit')
        t.tag_raise('hitcur')

    # -- state
    def search_query(self):
        return self.style.search['q'].strip()

    def _line_hidden_by_search(self, text):
        q = self.search_query()
        return bool(q and self.style.search['only'] and not combat.find_matches(text, q))

    def _insert_searchable(self, text, tags):
        """Insert a line's text with its names marked and matches highlighted."""
        start = self.text.index('end-1c')
        self.text.insert('end', text, tags)
        for a, b in self.names.spans(text):
            self.text.tag_add('name', '%s+%dc' % (start, a), '%s+%dc' % (start, b))
        for a, b in combat.find_matches(text, self.search_query()):
            self.text.tag_add('hit', '%s+%dc' % (start, a), '%s+%dc' % (start, b))

    # -- typing, buttons
    def _search_typed(self):
        if self._search_after is not None:
            try:
                self.after_cancel(self._search_after)
            except tk.TclError:
                pass
        self._search_after = self.after(250, self._search_apply)

    def _search_apply(self):
        self._search_after = None
        try:
            q = self.search_var.get()
        except tk.TclError:
            return
        if q == self.style.search['q']:
            return
        self.style.search['q'] = q
        self._render_all()

    def set_search(self, query):
        """Fill the search bar and search now (also used by clicking a name)."""
        self.search_var.set(query)
        self._search_apply()

    def _search_clear(self):
        self.set_search('')
        return 'break'

    def _only_changed(self):
        self.style.search['only'] = self.only_var.get()
        self._render_all()

    def _name_clicked(self, event):
        t = self.text
        idx = t.index('@%d,%d' % (event.x, event.y))
        r = t.tag_prevrange('name', idx + '+1c')
        if r and t.compare(r[0], '<=', idx) and t.compare(idx, '<', r[1]):
            name = t.get(r[0], r[1])
            on_name_click = getattr(self, 'on_name_click', None)
            if on_name_click is not None:
                on_name_click(name)     # the chat log: start a tell (mogwatch_tells.py)
            else:
                self.set_search(name)
        return 'break'

    def _search_step(self, direction):
        """Go to the next match up (older, -1) or down (newer, +1), wrapping."""
        t = self.text
        cur = t.tag_ranges('hitcur')
        r = None
        if direction < 0:
            if cur:
                r = t.tag_prevrange('hit', cur[0])
            r = r or t.tag_prevrange('hit', 'end')
        else:
            if cur:
                r = t.tag_nextrange('hit', cur[1])
            r = r or t.tag_nextrange('hit', '1.0')
        if r:
            t.tag_remove('hitcur', '1.0', 'end')
            t.tag_add('hitcur', r[0], r[1])
            t.see(r[0])
        self._update_count()
        return 'break'

    def _update_count(self):
        if not self.search_query():
            self.count_label.config(text='', fg=MUTED)
            return
        hits = self.text.tag_ranges('hit')
        total = len(hits) // 2
        if not total:
            self.count_label.config(text='No matches', fg='#ff8a80')
            return
        cur = self.text.tag_ranges('hitcur')
        if cur:
            for i in range(0, len(hits), 2):
                if self.text.compare(hits[i], '<=', cur[0]) and self.text.compare(cur[0], '<', hits[i + 1]):
                    self.count_label.config(text='%d of %d' % (i // 2 + 1, total), fg=GOLD_LIGHT)
                    return
        self.count_label.config(text='%d match%s' % (total, '' if total == 1 else 'es'), fg=GOLD_LIGHT)


class ChatView(LogSearch, tk.Frame):
    """Relayed chat log. Best-effort: this rides the same UDP status
    frames as everything else, so a dropped packet means a dropped line --
    fine for a glance-at-it companion display, not a substitute for the
    game's own chat log if you need every line guaranteed.

    history: the app's chat history list (shared, so popping the chat out
    or docking it back, and changing filters, re-shows everything).
    style: the shared chat StyleSettings (filters, timestamps, colors)."""

    def __init__(self, master, history=None, style=None, time_style=None, names=None):
        super().__init__(master, bg=BG)
        self.history = history if history is not None else []
        self.style = style or ChatStyle()
        self.time_style = time_style or TimeStyle()
        self.names = names if names is not None else combat.NameBook()

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill='x', padx=10, pady=(8, 2))
        tk.Label(bar, text='Show:', bg=BG, fg=MUTED, font=(UI_FONT, 8)).grid(row=0, column=0, sticky='nw')
        self.type_vars = {}
        self.type_checks = {}
        for i, (key, label, _c) in enumerate(CHAT_TYPES):
            var = tk.BooleanVar(value=self.style.shown[key])
            cb = tk.Checkbutton(bar, text=label, variable=var, command=self._filters_changed,
                                bg=BG, fg=self.style.colors[key], selectcolor=PANEL_BG,
                                activebackground=BG, activeforeground=self.style.colors[key],
                                font=(UI_FONT, 8), bd=0, highlightthickness=0)
            cb.grid(row=i // 6, column=1 + i % 6, sticky='w', padx=(4, 0))
            self.type_vars[key], self.type_checks[key] = var, cb
        # Timestamps sits with the other chat filters.
        self.ts_var = tk.BooleanVar(value=self.style.flags['timestamps'])
        tk.Checkbutton(bar, text='Timestamps', variable=self.ts_var, command=self._filters_changed,
                       bg=BG, fg=GOLD_LIGHT, selectcolor=PANEL_BG, activebackground=BG,
                       activeforeground=GOLD_LIGHT, font=(UI_FONT, 8), bd=0,
                       highlightthickness=0).grid(row=2, column=1, sticky='w', padx=(4, 0))
        self.twelve_var = tk.BooleanVar(value=self.time_style.flags['twelveHour'])
        tk.Checkbutton(bar, text='12-hour', variable=self.twelve_var, command=self._time_changed,
                       bg=BG, fg=GOLD_LIGHT, selectcolor=PANEL_BG, activebackground=BG,
                       activeforeground=GOLD_LIGHT, font=(UI_FONT, 8), bd=0,
                       highlightthickness=0).grid(row=2, column=2, sticky='w', padx=(4, 0))
        ttk.Button(bar, text='Colors...', command=self._open_colors).grid(
            row=2, column=3, columnspan=2, sticky='w', padx=(4, 0), pady=(2, 0))
        tk.Label(self, text='Best-effort relay: a dropped packet means a dropped line.',
                 bg=BG, fg=MUTED, font=(UI_FONT, 8)).pack(anchor='w', padx=10, pady=(0, 2))
        self._build_search(self).pack(fill='x', padx=10, pady=(0, 6))

        body = tk.Frame(self, bg=BG)
        body.pack(fill='both', expand=True, padx=10, pady=(0, 10))
        vbar = ttk.Scrollbar(body, orient='vertical')
        self.text = tk.Text(body, bg=INSET_BG, fg=TEXT, wrap='word',
                             yscrollcommand=vbar.set, state='disabled',
                             font=(CJK_FONT, 10), relief='flat', padx=8, pady=6,
                             highlightthickness=1, highlightbackground=INSET_BORDER,
                             highlightcolor=INSET_BORDER)
        vbar.config(command=self.text.yview)
        vbar.pack(side='right', fill='y')
        self.text.pack(side='left', fill='both', expand=True)
        self.text.tag_configure('time', foreground=MUTED)
        self.text.tag_configure('mode', foreground=MUTED)
        self._apply_colors()
        self._setup_search_tags()
        self.style.listen(self._style_changed)
        self.time_style.listen(self._style_changed)
        self.bind('<Destroy>', lambda e: (self.style.unlisten(self._style_changed),
                                          self.time_style.unlisten(self._style_changed)) if e.widget is self else None,
                  add='+')
        self._render_all()

    # -- style ---------------------------------------------------------------

    def _apply_colors(self):
        for key in CHAT_TYPE_KEYS:
            color = self.style.colors[key]
            self.text.tag_configure('ty_' + key, foreground=color)
            self.type_checks[key].config(fg=color, activeforeground=color)

    def _filters_changed(self):
        for key, var in self.type_vars.items():
            self.style.shown[key] = var.get()
        self.style.flags['timestamps'] = self.ts_var.get()
        self.style.changed()

    def _style_changed(self):
        for key, var in self.type_vars.items():
            if var.get() != self.style.shown[key]:
                var.set(self.style.shown[key])
        if self.ts_var.get() != self.style.flags['timestamps']:
            self.ts_var.set(self.style.flags['timestamps'])
        if self.twelve_var.get() != self.time_style.flags['twelveHour']:
            self.twelve_var.set(self.time_style.flags['twelveHour'])
        self._apply_colors()
        self._render_all()

    def _time_changed(self):
        self.time_style.flags['twelveHour'] = self.twelve_var.get()
        self.time_style.changed()

    def _open_colors(self):
        win = getattr(self, '_color_window', None)
        if win is not None and win.winfo_exists():
            win.lift()
            return
        self._color_window = ColorPickerWindow(
            self, 'MogWatch - Chat colors', [(k, l) for k, l, _c in CHAT_TYPES],
            self.style.colors, CHAT_DEFAULT_COLORS, self.style.changed)
        dialogs.place_over(self._color_window, self, keep_on_top=False)      # by the button you clicked

    # -- lines -----------------------------------------------------------------

    def _insert(self, line):
        ty = chat_type_of(line)
        text = line.get('text', '')
        self.names.add(combat.chat_speaker(text))
        if not self.style.shown.get(ty, True) or self._line_hidden_by_search(text):
            return
        if self.style.flags['timestamps']:
            stamp = clock_text(chat_line_time(line), self.time_style.flags['twelveHour'])
            self.text.insert('end', '[%s] ' % stamp, ('time',))
        mode, label = line.get('mode'), line.get('label')
        if line.get('outgoing', False):
            prefix = 'You: '
        elif label:
            prefix = '%s: ' % label
        elif mode is not None:
            prefix = 'Mode %s: ' % mode
        else:
            prefix = ''
        self.text.insert('end', prefix, ('mode', 'ty_' + ty))
        self._insert_searchable(text, ('ty_' + ty,))
        self.text.insert('end', '\n', ('ty_' + ty,))

    def _render_all(self):
        self.text.config(state='normal')
        self.text.delete('1.0', 'end')
        for line in self.history:
            if isinstance(line, dict):
                self._insert(line)
        self.text.see('end')
        self.text.config(state='disabled')
        self._update_count()

    def update_payload(self, payload):
        self.names.learn_payload(payload)
        lines = payload.get('chat') or []
        if not lines:
            return
        self.text.config(state='normal')
        was_at_bottom = self.text.yview()[1] >= 0.999
        for line in lines:
            if isinstance(line, dict):
                self._insert(line)
        if was_at_bottom:
            self.text.see('end')
        self.text.config(state='disabled')
        self._update_count()


class PartyView(tk.Frame):
    """Party list: name, job/subjob, colored HP/MP/TP bars, and
    buffs/debuffs (separated, color-coded) per member. Uses grid with
    weighted rows/columns throughout, so resizing resizes everything
    proportionally.

    compact=True is a narrow version: thinner bars showing just the
    current value, and you're left out (your own panel is right above it).
    auto_size=True (pop-out only) grows/shrinks the window to fit the
    party. stretch=False (the Party tab's page) keeps each member's card
    at its natural height at the top instead of sharing out the space."""

    MAX_MEMBERS = 6
    ROW_HEIGHT_ESTIMATE = 100  # rough height of one member's card, used only if Tk can't say yet
    BASE_HEIGHT = 85           # title label + toggle row + padding, before any member rows

    def __init__(self, master, compact=False, auto_size=False, title='PARTY', stretch=True):
        super().__init__(master, bg=BG)
        self.compact = compact
        self.auto_size = auto_size
        self._last_member_count = -1  # forces the first update_payload to size correctly

        if title:
            tk.Label(self, text=title, bg=BG, fg=MUTED,
                     font=(UI_FONT, 9, 'bold')).pack(anchor='w', padx=10, pady=(10, 4))

        self.body = tk.Frame(self, bg=PANEL_BG, highlightbackground=PANEL_BORDER,
                              highlightthickness=1)
        if stretch:
            self.body.pack(fill='both', expand=True, padx=0 if compact else 10,
                           pady=(0, 0 if compact else 10))
        else:
            self.body.pack(fill='x', anchor='n', padx=10, pady=10)
        self.empty_label = tk.Label(self.body, text='Not in a party', bg=PANEL_BG,
                                    fg=MUTED, font=(UI_FONT, 9))

        # Rows start with zero weight -- a row only claims a share of the
        # window's resizable space once a real member actually occupies it
        # (set dynamically in update_payload as the party size changes),
        # rather than every one of the 6 possible slots claiming space
        # whether it's used or not.
        self.body.grid_columnconfigure(0, weight=1)

        self.rows = [self._build_row(self.body, i) for i in range(self.MAX_MEMBERS)]

    def _build_row(self, parent, index):
        card = tk.Frame(parent, bg=PANEL_BG, highlightbackground=GRID,
                         highlightthickness=1)
        card.grid(row=index, column=0, sticky='nsew', padx=4, pady=3)
        card.grid_columnconfigure(0, weight=0)  # name
        card.grid_columnconfigure(1, weight=0)  # job
        # HP/MP/TP bars share the remaining width equally and stretch with
        # the window -- this is what makes them actually scale on resize,
        # rather than sitting at a fixed pixel width.
        card.grid_columnconfigure(2, weight=1, uniform='bar')
        card.grid_columnconfigure(3, weight=1, uniform='bar')
        card.grid_columnconfigure(4, weight=1, uniform='bar')
        # Most of any extra vertical space goes to the bars row; the
        # buff/debuff text lines get a little too (helps if they wrap to
        # more than one line) but stay comparatively compact.
        card.grid_rowconfigure(0, weight=3)
        card.grid_rowconfigure(1, weight=1)
        card.grid_rowconfigure(2, weight=1)

        name_var = tk.StringVar(value='')
        job_var = tk.StringVar(value='')
        zone_var = tk.StringVar(value='')   # their area, when it isn't yours
        name_label = tk.Label(card, textvariable=name_var, bg=PANEL_BG, fg=TEXT,
                               font=(UI_FONT, 10), anchor='w')
        job_label = tk.Label(card, textvariable=job_var, bg=PANEL_BG, fg=MUTED,
                              font=(UI_FONT, 8), anchor='w')
        hp_bar = StatBar(card, HP_COLOR, dynamic_hp=True, height=18)
        mp_bar = StatBar(card, MP_COLOR, height=18)
        tp_bar = StatBar(card, TP_COLOR, height=18)

        # Name, job and (when they're elsewhere) their area on one line, and
        # the HP/MP/TP bars on their own line below, each a third of the
        # width, so the bars line up from member to member whatever the
        # name's length.
        if self.compact:
            for bar in (hp_bar, mp_bar, tp_bar):
                bar.configure(height=fontsize.px(14))
        card.grid_columnconfigure(0, weight=1, uniform='bar')
        card.grid_columnconfigure(1, weight=1, uniform='bar')
        card.grid_columnconfigure(2, weight=1, uniform='bar')
        card.grid_columnconfigure(3, weight=0, uniform='')
        card.grid_columnconfigure(4, weight=0, uniform='')
        head = tk.Frame(card, bg=PANEL_BG)
        head.grid(row=0, column=0, columnspan=3, sticky='ew', padx=6, pady=(4, 1))
        name_label.destroy()
        job_label.destroy()
        name_label = tk.Label(head, textvariable=name_var, bg=PANEL_BG, fg=TEXT,
                              font=(UI_FONT, 10), anchor='w')
        job_label = tk.Label(head, textvariable=job_var, bg=PANEL_BG, fg=GOLD,
                             font=(UI_FONT, 8), anchor='w')
        name_label.pack(side='left')
        job_label.pack(side='left', padx=(6, 0))
        zone_label = tk.Label(head, textvariable=zone_var, bg=PANEL_BG, fg=MUTED,
                              font=(UI_FONT, 8, 'italic'), anchor='w')
        zone_label.pack(side='left', padx=(6, 0))
        hp_bar.grid(row=1, column=0, sticky='ew', padx=(6, 1), pady=(0, 2))
        mp_bar.grid(row=1, column=1, sticky='ew', padx=1, pady=(0, 2))
        tp_bar.grid(row=1, column=2, sticky='ew', padx=(1, 6), pady=(0, 2))
        card.grid_rowconfigure(0, weight=0)
        card.grid_rowconfigure(1, weight=0)
        buff_row, debuff_row = 2, 3

        # Buffs and debuffs are separate labeled lines, color-matched to
        # the HP palette (green-ish for buffs, red for debuffs) so they're
        # distinguishable at a glance beyond just the text.
        buffs_var = tk.StringVar(value='Buffs: --')
        debuffs_var = tk.StringVar(value='Debuffs: --')
        buffs_label = tk.Label(card, textvariable=buffs_var, bg=PANEL_BG, fg=HP_COLOR,
                                font=(UI_FONT, 8), anchor='w', justify='left')
        debuffs_label = tk.Label(card, textvariable=debuffs_var, bg=PANEL_BG, fg=HP_LOW_COLOR,
                                  font=(UI_FONT, 8), anchor='w', justify='left')
        buffs_label.grid(row=buff_row, column=0, columnspan=5, sticky='ew', padx=6, pady=(0, 1))
        debuffs_label.grid(row=debuff_row, column=0, columnspan=5, sticky='ew', padx=6, pady=(0, 4))
        if self.compact:
            # Empty buff lines waste sidebar space; hide them until needed.
            buffs_label.grid_remove()
            debuffs_label.grid_remove()

        def on_resize(event, bl=buffs_label, dl=debuffs_label):
            wrap = max(event.width - 12, 50)
            bl.config(wraplength=wrap)
            dl.config(wraplength=wrap)
        card.bind('<Configure>', on_resize)

        return {
            'card': card, 'name_var': name_var, 'job_var': job_var, 'zone_var': zone_var,
            'zone_label': zone_label,
            'hp_bar': hp_bar, 'mp_bar': mp_bar, 'tp_bar': tp_bar,
            'buffs_var': buffs_var, 'debuffs_var': debuffs_var,
            'buffs_label': buffs_label, 'debuffs_label': debuffs_label,
        }

    @staticmethod
    def other_area(member, my_zone_id):
        """The member's area name if they're not in your zone, else ''."""
        zone_id = member.get('zoneId')
        if not isinstance(zone_id, (int, float)) or not zone_id or not my_zone_id or zone_id == my_zone_id:
            return ''
        return member.get('location') or 'another area'

    def _fit_window(self, count):
        """Pop-out only: make the window as tall as the members' cards
        need (the cards' real size, so a taller layout is never squashed).
        The window stays freely resizable; this just tracks the party size."""
        window = self.winfo_toplevel()
        if isinstance(window, tk.Tk):
            return      # on Home, inside the main window: never resize MogWatch itself
        try:
            current_width = window.winfo_width()
            if current_width <= 1:
                current_width = 520
            window.update_idletasks()
            new_height = window.winfo_reqheight()
        except tk.TclError:
            return
        if new_height <= 1:
            new_height = self.BASE_HEIGHT + max(1, count) * self.ROW_HEIGHT_ESTIMATE
        window.geometry('%dx%d' % (current_width, new_height))

    def update_payload(self, payload):
        members = [m for m in (payload.get('partyMembers') or []) if isinstance(m, dict)]
        my_zone_id = (payload.get('player') or {}).get('zoneId')
        if self.compact:
            members = members[1:]  # the first entry is you, shown just above
        count = len(members)
        if count == 0:
            self.empty_label.grid(row=0, column=0, sticky='w', padx=8, pady=6)
        else:
            self.empty_label.grid_remove()

        if count != self._last_member_count:
            self._last_member_count = count
            for i in range(self.MAX_MEMBERS):
                # Only rows actually holding a member claim a share of the
                # window's resizable space -- unused rows get weight 0, so
                # they don't stretch into blank space when the party is
                # smaller than a full 6.
                self.body.grid_rowconfigure(i, weight=1 if i < count else 0)

            resize = self.auto_size
        else:
            resize = False

        for i, row in enumerate(self.rows):
            if i >= len(members):
                row['card'].grid_remove()
                continue
            member = members[i]
            row['card'].grid()

            name = member.get('name', '?')
            job = member.get('job', '') or ''
            subjob = member.get('subjob', '') or ''
            job_text = job
            if subjob:
                job_text += '/' + subjob
            row['name_var'].set(name)
            row['job_var'].set(job_text or '--')
            area = self.other_area(member, my_zone_id)
            row['zone_var'].set(('in ' + area) if area else '')

            current_hp = member.get('currentHp', 0) or 0
            max_hp = member.get('maxHp', 0) or 0
            # Sidebar bars are narrow: show just the current value there.
            row['hp_bar'].set(current_hp, max_hp or 1,
                              label=str(int(current_hp)) if self.compact else None)

            current_mp = member.get('currentMp', 0) or 0
            max_mp = member.get('maxMp', 0) or 0
            row['mp_bar'].set(current_mp, max_mp or 1,
                              label=str(int(current_mp)) if self.compact else None)

            tp = member.get('tp', 0) or 0
            row['tp_bar'].set(tp, 3000, label=str(tp))

            buff_names = []
            debuff_names = []
            for b in (member.get('activeBuffs') or []):
                if not isinstance(b, dict):
                    continue
                label = b.get('name') or ('#%s' % b.get('id'))
                remaining = b.get('secondsRemaining')
                if isinstance(remaining, (int, float)):
                    minutes, secs = divmod(int(remaining), 60)
                    label = '%s (%d:%02d)' % (label, minutes, secs)
                if b.get('harmful'):
                    debuff_names.append(label)
                else:
                    buff_names.append(label)
            row['buffs_var'].set('Buffs: ' + (', '.join(buff_names) if buff_names else '--'))
            row['debuffs_var'].set('Debuffs: ' + (', '.join(debuff_names) if debuff_names else '--'))
            if self.compact:
                for names, label in ((buff_names, row['buffs_label']),
                                     (debuff_names, row['debuffs_label'])):
                    if names:
                        label.grid()
                    else:
                        label.grid_remove()
        if resize:
            self._fit_window(count)


class CounterView(tk.Frame):
    item_menu_extra = None   # fn(menu, item id, name): auto loot / pass / toss (mogwatch_autoloot, 1.10.0)
    share_buttons = None     # fn(view): Export / Import of the saved sets (mogwatch_countershare, 1.10.0)
    run_value_row = None     # fn(view): Run value at AH prices (mogwatch_runvalue, 1.11.0)
    """Shows Counter's tracked state as a MogWatch tab. Counter is merged
    directly into mogwatch.lua now (no separate addon file), reporting its
    state as part of the same regular status payload as player/target/
    party data. Interactive controls here send plain "counter ..."
    commands back through the viewer's CommandServer, which relays them
    into the game's chat input via windower.chat.input() -- FFXI then
    routes "//counter ..." to the merged command handler exactly as if
    typed directly, so this window itself contains no tracking/detection
    logic of its own."""

    FLASH_DURATION = 5.0  # seconds, matching the original addon's own timing

    def __init__(self, master, command_server):
        super().__init__(master, bg=BG)
        self.command_server = command_server

        # Flash-on-change state, tracked independently of the row widgets
        # themselves (which get destroyed and rebuilt on every update) --
        # keyed by (category, item_name) -> last known numeric value, and
        # (category, item_name) -> (color, expiry_time) for anything
        # currently flashing. Checked fresh against the wall clock each
        # time a row is rendered, rather than using a scheduled timer.
        self._last_values = {}
        self._flash_state = {}
        self._flash_rows = {}       # (category, item_name) -> (name label, count label): recolored in place
        self._last_item_snapshot = None
        self._has_rendered_once = False
        self._last_payload = {}

        header = tk.Frame(self, bg=BG)
        header.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(header, text='COUNTER', bg=BG, fg=MUTED,
                 font=(UI_FONT, 9, 'bold')).pack(side='left')
        self.player_var = tk.StringVar(value='')
        tk.Label(header, textvariable=self.player_var, bg=BG, fg=MUTED,
                 font=(UI_FONT, 8)).pack(side='left', padx=(8, 0))

        # Add-item row
        add_row = tk.Frame(self, bg=BG)
        add_row.pack(fill='x', padx=10, pady=(0, 4))
        self.add_entry = tk.Entry(add_row, bg=INSET_BG, fg=TEXT, insertbackground=TEXT,
                                   relief='flat', highlightthickness=1,
                                   highlightbackground=INSET_BORDER, highlightcolor=GOLD,
                                   font=(UI_FONT, 10))
        self.add_entry.pack(side='left', fill='x', expand=True, ipady=3)
        self.add_entry.bind('<Return>', lambda e: self._add_item())
        ttk.Button(add_row, text='Add', command=self._add_item).pack(side='left', padx=(4, 0))

        # Toggle row: auto-add categories
        toggle_row = tk.Frame(self, bg=BG)
        toggle_row.pack(fill='x', padx=10, pady=(0, 6))
        self.toggle_buttons = {}
        self.toggle_labels = {}
        for key, label in (('drop', 'Drop'), ('personal', 'Personal'), ('gil', 'Gil')):
            # Starts in the themed "off" look; the first counter update
            # repaints it gold if that category is on.
            btn = tk.Button(toggle_row, text=label, relief='flat',
                             command=lambda k=key: self._toggle_auto(k),
                             bg=BUTTON_BG, fg=MUTED, activebackground=BUTTON_HOVER,
                             activeforeground=TEXT, bd=0, highlightthickness=1,
                             highlightbackground=INSET_BORDER, font=(UI_FONT, 9),
                             padx=8, pady=2, cursor='hand2')
            btn.pack(side='left', padx=(0, 4))
            self.toggle_buttons[key] = btn
            self.toggle_labels[key] = label
        ttk.Button(toggle_row, text='Clear All', command=self._clear_all).pack(side='left', padx=(4, 0))

        # Scrollable body for the item sections
        outer = tk.Frame(self, bg=INSET_BG, highlightbackground=INSET_BORDER,
                          highlightthickness=1)
        outer.pack(fill='both', expand=True, padx=10, pady=(0, 6))
        canvas = tk.Canvas(outer, bg=INSET_BG, highlightthickness=0, height=fontsize.px(120))   # grows to fill; leaves room for Sets and Focus
        vbar = ttk.Scrollbar(outer, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vbar.set)
        vbar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        self.body = tk.Frame(canvas, bg=INSET_BG)
        body_window = canvas.create_window((0, 0), window=self.body, anchor='nw')
        self._list_canvas, self._list_window = canvas, body_window
        self.body.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfig(body_window, width=e.width))
        # Wheel scrolls the list only while the pointer is over it -- a
        # permanent app-wide binding would hijack scrolling everywhere
        # else in the dashboard.
        def wheel(e):
            canvas.yview_scroll(int(-e.delta / 60), 'units')
        outer.bind('<Enter>', lambda e: canvas.bind_all('<MouseWheel>', wheel))
        outer.bind('<Leave>', lambda e: canvas.unbind_all('<MouseWheel>'))

        self.gil_var = tk.StringVar(value='Gil: 0')
        self.gil_label = tk.Label(self.body, textvariable=self.gil_var, bg=INSET_BG, fg=TP_COLOR,
                                   font=(UI_FONT, 10, 'bold'))
        # Not packed here -- only shown once gil > 0, same as the item
        # categories.

        self.section_frames = {}
        self.section_headers = {}
        for key, title in (('dropItems', 'Item Drops'), ('personalItems', 'Personal Drops'),
                            ('ammoItems', 'Equipped Ammo'),
                            ('keyItems', 'Key Items')):
            header_label = tk.Label(self.body, text=title.upper(), bg=INSET_BG, fg=MUTED,
                                     font=(UI_FONT, 9, 'bold'))
            frame = tk.Frame(self.body, bg=INSET_BG)
            # Not packed here -- starts hidden. _render_section() packs a
            # category's header+frame the first time it actually has an
            # item, and unpacks it again if it becomes empty.
            self.section_frames[key] = frame
            self.section_headers[key] = header_label

        # Sets management
        sets_row = tk.Frame(self, bg=BG)
        sets_row.pack(fill='x', padx=10, pady=(0, 4))
        tk.Label(sets_row, text='Sets:', bg=BG, fg=MUTED, font=(UI_FONT, 8)).pack(side='left')
        self.sets_var = tk.StringVar(value='')
        self.sets_combo = ttk.Combobox(sets_row, textvariable=self.sets_var, state='readonly', width=14)
        self.sets_combo.pack(side='left', padx=(4, 4))
        ttk.Button(sets_row, text='Load', command=self._load_set).pack(side='left')
        ttk.Button(sets_row, text='Save As...', command=self._save_set).pack(side='left', padx=(4, 0))
        ttk.Button(sets_row, text='Delete', command=self._delete_set).pack(side='left', padx=(4, 0))
        if self.share_buttons is not None:
            self.share_buttons(self)
        if self.run_value_row is not None:     # Run value (mogwatch_runvalue.py, 1.11.0)
            self.run_value_row(self)

        # Focus item
        focus_row = tk.Frame(self, bg=BG)
        focus_row.pack(fill='x', padx=10, pady=(0, 10))
        tk.Label(focus_row, text='Focus:', bg=BG, fg=MUTED, font=(UI_FONT, 8)).pack(side='left')
        self.focus_var = tk.StringVar(value='(none)')
        tk.Label(focus_row, textvariable=self.focus_var, bg=BG, fg=TEXT,
                 font=(UI_FONT, 8)).pack(side='left', padx=(4, 8))
        ttk.Button(focus_row, text='Clear Focus', command=self._clear_focus).pack(side='left')

        self.after(1000, self._flash_expiry_tick)

    # -- Command helpers ---------------------------------------------------

    def _send(self, command_text):
        # queue_game_command() on the addon side passes this straight to
        # windower.chat_input() with no prefix added -- without the
        # leading "//" here, the text gets typed as a normal chat message
        # instead of being recognized as an addon command at all.
        if not self.command_server.send_command('//' + command_text):
            self.player_var.set('(not connected to game -- reload the addon?)')

    def _add_item(self):
        name = self.add_entry.get().strip()
        if not name:
            return
        self._send('counter add %s' % name)
        self.add_entry.delete(0, 'end')

    def _toggle_auto(self, key):
        current = {
            'drop': self._last_payload.get('autoAddDrop'),
            'personal': self._last_payload.get('autoAddPersonal'),
            'gil': self._last_payload.get('autoAddGil'),
        }.get(key)
        new_value = 'off' if current else 'on'
        self._send('counter auto %s %s' % (key, new_value))

    def _load_set(self):
        name = self.sets_var.get().strip()
        if name:
            self._send('counter set %s' % name)

    SET_NAME = re.compile(r"^[A-Za-z0-9 '\-.:,()&+#!?]{1,60}$")

    def _save_set(self):
        """Save As...: asks for the name (the selected set's, to start with), and
        asks before replacing a set with that name (1.10.0: it used the "Item to
        track" box, so with that empty nothing happened)."""
        name = dialogs.ask_string(self, 'Save set', 'Save the items now on the Counter as a set named:',
                                  self.sets_var.get().strip())
        name = (name or '').strip()
        if not name:
            return
        if not self.SET_NAME.match(name):
            dialogs.show_error(self, 'Save set', 'Set names can use letters, numbers, spaces and basic punctuation.')
            return
        have = [n for n in (self.sets_combo.cget('values') or ()) if str(n).lower() == name.lower()]
        if have and not dialogs.ask_yes_no(self, 'Save set', 'There is a set called "%s" already.\n\nReplace it with '
                                           'the items now on the Counter?' % have[0], yes='Replace', no='Cancel'):
            return
        self._send('counter addset %s' % (have[0] if have else name))
        self.sets_var.set(have[0] if have else name)

    def _delete_set(self):
        name = self.sets_var.get().strip()
        if name:
            self._send('counter deleteset %s' % name)

    def _clear_focus(self):
        self._send('counter unfocus')

    def _clear_all(self):
        if dialogs.ask_yes_no(
                self, 'Clear All Tracking',
                'This clears Item Drops, Personal Drops and '
                'Key Items entirely (only Equipped Ammo is unaffected, '
                'since it auto-tracks from what you have equipped). '
                'This cannot be undone. Continue?'):
            self._send('counter clear')

    # -- Data update --------------------------------------------------------

    def update_payload(self, counter_data):
        if not isinstance(counter_data, dict):
            return
        self._last_payload = counter_data

        player_name = counter_data.get('playerName') or ''
        self.player_var.set(player_name)

        gil = counter_data.get('gil', 0)
        if gil:
            self.gil_var.set('Gil: %s' % gil)
            if not self.gil_label.winfo_ismapped():
                self.gil_label.pack(anchor='w', padx=8, pady=(8, 6))
                self.after_idle(self._fit_list)
        elif self.gil_label.winfo_manager():
            self.gil_label.pack_forget()
            self.after_idle(self._fit_list)

        for key, is_on in (('drop', counter_data.get('autoAddDrop')),
                            ('personal', counter_data.get('autoAddPersonal')),
                            ('gil', counter_data.get('autoAddGil'))):
            btn = self.toggle_buttons.get(key)
            if btn is not None:
                base_label = self.toggle_labels.get(key, key)
                # Windows' native button theming frequently ignores a plain
                # tk.Button's bg= color entirely, so relying on color alone
                # (as this used to) can silently show no visible state
                # change at all. The label text itself always renders
                # correctly regardless of platform/theme, so state is
                # spelled out there; color is kept as a secondary cue where
                # the platform happens to honor it.
                state_word = 'ON' if is_on else 'OFF'
                # On = gold "lit" button, off = plain navy -- same language
                # as the rest of the theme instead of traffic-light colors.
                btn.configure(text='%s: %s' % (base_label, state_word),
                              bg=(GOLD if is_on else BUTTON_BG),
                              fg=(BG if is_on else MUTED),
                              activebackground=(GOLD_LIGHT if is_on else BUTTON_HOVER),
                              activeforeground=(BG if is_on else TEXT),
                              highlightthickness=1, highlightbackground=INSET_BORDER,
                              bd=0, font=(UI_FONT, 9), padx=8, pady=2)

        self.sets_combo.config(values=counter_data.get('savedSets') or [])

        focus_name = counter_data.get('focusItemName') or ''
        self.focus_var.set(focus_name if focus_name else '(none)')

        item_snapshot = (
            counter_data.get('dropItems'), counter_data.get('personalItems'),
            counter_data.get('ammoItems'),
            counter_data.get('keyItems'),
        )
        if item_snapshot != self._last_item_snapshot:
            self._last_item_snapshot = item_snapshot
            self._render_all_sections()

    def _render_all_sections(self):
        counter_data = self._last_payload
        self._flash_rows = {}
        # Unpack everything first, so _render_section's repacking below
        # always establishes the correct category order (Item Drops,
        # Personal, Ammo, Key), regardless of which categories
        # happened to receive their first item first.
        for key in ('dropItems', 'personalItems', 'ammoItems', 'keyItems'):
            self.section_headers[key].pack_forget()
            self.section_frames[key].pack_forget()

        self._render_section('dropItems', counter_data.get('dropItems') or [],
                              show_count=True, removable=True, resettable=True)
        self._render_section('personalItems', counter_data.get('personalItems') or [],
                              show_count=True, removable=True, resettable=True)
        self._render_section('ammoItems', counter_data.get('ammoItems') or [],
                              show_inventory=True, removable=False)
        self._render_section('keyItems', counter_data.get('keyItems') or [],
                              removable=False)

        self._has_rendered_once = True
        self.after_idle(self._fit_list)

    def _fit_list(self):
        """Sizes the scroll area to what the list holds now, and brings the
        view back into it (1.10.0). When the list got shorter (Clear All,
        then Load a set), it kept its old height and stayed scrolled down,
        so the rows were drawn above what you could see."""
        try:
            canvas, body = self._list_canvas, self.body
            body.update_idletasks()
            shown = [w for w in body.winfo_children() if w.winfo_manager()]
            h = max(1, body.winfo_reqheight()) if shown else 1
            canvas.itemconfigure(self._list_window, height=h)
            canvas.configure(scrollregion=(0, 0, max(1, canvas.winfo_width()), h))
            view_h = max(1, canvas.winfo_height())
            if h <= view_h:
                canvas.yview_moveto(0)
            else:
                canvas.yview_moveto(min(canvas.yview()[0], 1 - view_h / float(h)))
        except tk.TclError:
            pass        # closing

    def _flash_expiry_tick(self):
        try:
            if not self.winfo_exists():
                return  # this copy was replaced (popped out / docked back)
        except tk.TclError:
            return  # the app is closing
        # Rebuilding on every single incoming payload (up to ~5x/second)
        # caused visible flicker even when nothing had actually changed --
        # update_payload() now skips rebuilding unless the item data
        # itself changed. But a flash still needs to fade back to normal
        # after its 5-second window even if no new data arrives in the
        # meantime, so this runs independently, on its own much slower
        # 1-second timer, purely to catch expired flashes. It only recolors
        # the rows whose flash ended: rebuilding every row each second made
        # the whole list blink while anything was flashing.
        if self._flash_state and self._last_payload:
            self._fade_flashes()
        self.after(1000, self._flash_expiry_tick)

    def _fade_flashes(self):
        now = time.time()
        for state_key, (_color, expires_at) in list(self._flash_state.items()):
            if now < expires_at:
                continue
            self._flash_state.pop(state_key, None)
            label, count = self._flash_rows.get(state_key, (None, None))
            try:
                if label is not None:
                    label.configure(fg=TEXT)
                if count is not None:
                    count.configure(fg=MUTED)
            except tk.TclError:
                pass        # that row was rebuilt meanwhile (it drew its own color)

    def _render_section(self, key, items, show_count=False, show_inventory=False,
                         removable=False, resettable=False):
        frame = self.section_frames[key]
        header_label = self.section_headers.get(key)
        for child in frame.winfo_children():
            child.destroy()

        if not items:
            # Hide the whole category (header included) rather than showing
            # an empty "(none)" section -- only appears once you've
            # actually received something in it.
            frame.pack_forget()
            if header_label is not None:
                header_label.pack_forget()
            return

        if header_label is not None and not header_label.winfo_ismapped():
            header_label.pack(anchor='w', padx=12, pady=(10, 0))
        if not frame.winfo_ismapped():
            frame.pack(fill='x', padx=12)

        for item in items:
            if not isinstance(item, dict):
                continue
            name = item.get('name', '?')
            display_name = item.get('displayName') or name
            # One row like the phone's: icon, name, the count at the right,
            # and a thin line under it.
            row = tk.Frame(frame, bg=INSET_BG)
            row.pack(fill='x', pady=0)

            text = display_name
            count_text = ''
            tracked_value = None
            if show_count:
                session_count = item.get('sessionCount', 0)
                lifetime_count = item.get('count', 0)
                count_text = '%s [%s]' % (session_count, lifetime_count)
                tracked_value = lifetime_count
            elif show_inventory:
                inv_count = item.get('inventoryCount', 0)
                count_text = 'Inv: %s' % inv_count
                tracked_value = inv_count

            fg_color = TEXT
            if tracked_value is not None:
                fg_color = self._check_flash(key, name, tracked_value)

            number = countericons.item_id(item) if key != 'keyItems' else None    # for AH price
            menu_on = removable or resettable or number is not None
            if key != 'keyItems':      # the item's icon (key items aren't items)
                countericons.add(row, item, getattr(self, 'icon_for', None), INSET_BG,
                                 (lambda e, n=name, i=number, d=display_name: self._open_item_menu(e, n, resettable, removable, i, d))
                                 if menu_on else None)
            label = tk.Label(row, text=text, bg=INSET_BG, fg=fg_color, font=(UI_FONT, 11),
                              anchor='w', cursor='hand2' if menu_on else '')
            label.pack(side='left', fill='x', expand=True, pady=(5, 6))
            if count_text:
                count = tk.Label(row, text=count_text, bg=INSET_BG,
                                 fg=fg_color if fg_color != TEXT else MUTED, font=(UI_FONT, 10))
                count.pack(side='right', padx=(6, 4))
                label.count_label = count
            if tracked_value is not None:
                self._flash_rows[(key, name)] = (label, getattr(label, 'count_label', None))
            tk.Frame(row, bg=INSET_BORDER, height=1).place(relx=0, rely=1.0, y=-1, relwidth=1, height=1)

            if menu_on:
                for w in (label, getattr(label, 'count_label', None)):
                    if w is not None:
                        w.configure(cursor='hand2')
                        w.bind('<Button-1>',
                               lambda e, n=name, i=number, d=display_name: self._open_item_menu(e, n, resettable, removable, i, d))

    def _check_flash(self, category, item_name, current_value):
        """Compares current_value against what was last seen for this item
        and starts a flash if it changed (green for an increase, red for a
        decrease) -- including the item's very first appearance on the
        list (also green), UNLESS this is the first render ever (right
        when the window opens), where everything already present would
        otherwise incorrectly flash as "just added". Returns the color
        this row should currently render as -- either an active flash
        color, or the normal text color once the flash has expired. State
        is looked up by (category, item_name) rather than tied to any
        widget, since rows are destroyed and rebuilt on every update."""
        state_key = (category, item_name)
        last_value = self._last_values.get(state_key)

        if last_value is None:
            if self._has_rendered_once:
                # Genuinely new to the list, not just "window just opened
                # and this is the first time we've looked" -- flash green.
                self._flash_state[state_key] = (HP_COLOR, time.time() + self.FLASH_DURATION)
        elif current_value != last_value:
            color = HP_COLOR if current_value > last_value else HP_LOW_COLOR
            self._flash_state[state_key] = (color, time.time() + self.FLASH_DURATION)

        self._last_values[state_key] = current_value

        flash = self._flash_state.get(state_key)
        if flash is not None:
            color, expires_at = flash
            if time.time() < expires_at:
                return color
            del self._flash_state[state_key]

        return TEXT

    def _open_item_menu(self, event, item_name, resettable, removable, item_number=None, shown_name=None):
        menu = tk.Menu(self, tearoff=0, bg=PANEL_BG, fg=TEXT,
                        activebackground=ACCENT, activeforeground=BG)
        if item_number is not None:
            menu.add_command(label='AH price', command=lambda: ahprice.show(self, item_number, shown_name or item_name))
        if resettable:
            menu.add_command(label='Reset Count',
                              command=lambda: self._send('counter resetitem "%s"' % item_name))
        if removable:
            menu.add_command(label='Remove',
                              command=lambda: self._send('counter remove "%s"' % item_name))
        if self.item_menu_extra is not None and item_number is not None:
            self.item_menu_extra(menu, item_number, shown_name or item_name)
        popups.popup_at(menu, event.x_root, event.y_root, self)



class SmoothCountdown:
    """Steady countdowns from readings that arrive a little late and rounded
    (ability recasts come in whole seconds). Each reading says the end time
    is somewhere in a small range; the ranges are intersected, so the
    estimate gets more exact with every reading. What's shown eases toward
    the estimate (never faster than 15% of real time) instead of jumping,
    and leans to the late side so a timer never reads ready too soon.
    A reading that doesn't fit at all starts that timer over (used again,
    reset, a new skillchain)."""

    SLACK = 0.3      # how far off a reading can be and still be the same timer
    EASE = 0.15      # how fast the shown time may catch up, per second
    SNAP = 1.5       # bigger corrections than this happen at once

    def __init__(self):
        self.ends = {}      # key -> [earliest, latest, shown end, when shown]

    def feed(self, key, left, now, lo=-0.06, hi=0.06):
        a, b = now + left + lo, now + left + hi
        cur = self.ends.get(key)
        if cur is None or a > cur[1] + self.SLACK or b < cur[0] - self.SLACK:
            self.ends[key] = [a, b, None, now]
            return
        a, b = max(cur[0], a), min(cur[1], b)
        if a > b:           # a little late or early: meet in the middle
            a = b = (a + b) / 2.0
        cur[0], cur[1] = a, b

    def left(self, key, now):
        cur = self.ends.get(key)
        if cur is None:
            return None
        a, b, shown, when = cur
        goal = b - min((b - a) / 2.0, 0.08)
        if shown is None or abs(goal - shown) > self.SNAP:
            shown = goal
        else:
            step = self.EASE * max(0.0, now - when)
            shown += max(-step, min(step, goal - shown))
        cur[2], cur[3] = shown, now
        return shown - now

    def keep(self, keys):
        for k in [k for k in self.ends if k not in keys]:
            del self.ends[k]


def recast_range(r):
    """How exact a recast reading is: abilities come in whole seconds (the
    real time left is that many seconds or a bit more), spells to 0.1 s."""
    secs = r.get('s')
    if r.get('k') == 'ja' and float(secs).is_integer():
        return 0.0, 1.0
    return -0.06, 0.06


class ToggleSwitch(tk.Frame):
    """A small on/off switch with a label, e.g.  Stats (=O)."""

    def __init__(self, master, text, value, command, bg=PANEL_BG):
        super().__init__(master, bg=bg, cursor='hand2')
        self.value = bool(value)
        self.command = command
        self.label = tk.Label(self, text=text, bg=bg, fg=MUTED, font=(UI_FONT, 8), cursor='hand2')
        self.label.pack(side='left', padx=(0, 4))
        self.canvas = tk.Canvas(self, width=fontsize.px(28), height=fontsize.px(14), bg=bg, highlightthickness=0, cursor='hand2')
        self.canvas.pack(side='left')
        for w in (self, self.label, self.canvas):
            w.bind('<Button-1>', self._click)
        self._paint()

    def _paint(self):
        c = self.canvas
        c.delete('all')
        track = GOLD if self.value else PANEL_BORDER
        c.create_oval(0, 0, 14, 14, fill=track, outline=track)
        c.create_oval(14, 0, 28, 14, fill=track, outline=track)
        c.create_rectangle(7, 0, 21, 14, fill=track, outline=track)
        x = 16 if self.value else 2
        c.create_oval(x, 2, x + 10, 12, fill=TEXT if self.value else MUTED, outline='')
        if fontsize.factor() != 1:
            c.scale('all', 0, 0, fontsize.factor(), fontsize.factor())     # the switch grows with the font size
        self.label.config(fg=GOLD_LIGHT if self.value else MUTED)

    def set(self, value):
        self.value = bool(value)
        self._paint()

    def _click(self, _event=None):
        self.set(not self.value)
        if self.command:
            self.command(self.value)


class PlayerView(tk.Frame):
    """You: name, job, HP/MP/TP, zone, buffs and debuffs. Docked at the top
    of the sidebar, or in its own window."""

    def __init__(self, master, on_popout=None):
        super().__init__(master, bg=BG)
        card = tk.Frame(self, bg=PANEL_BG, highlightbackground=PANEL_BORDER, highlightthickness=1)
        card.pack(fill='both', expand=True)
        header = panel_header(card, 'PLAYER', on_popout)
        self.show_stats = bool(load_viewer_settings().get('playerStats', False))
        self.stats_switch = ToggleSwitch(header, 'Stats', self.show_stats, self._set_show_stats)
        self.stats_switch.pack(side='right', padx=(0, 10))
        self._card = card
        self._stats_key = None
        self._last_stats = None

        name_row = tk.Frame(card, bg=PANEL_BG)
        name_row.pack(fill='x', padx=10, pady=(4, 6))
        self.name_var = tk.StringVar(value='--')
        self.job_var = tk.StringVar(value='--')
        ttk.Label(name_row, textvariable=self.name_var, style='Panel.TLabel',
                  font=(UI_FONT, 15)).pack(side='left')
        ttk.Label(name_row, textvariable=self.job_var, style='Muted.TLabel',
                  font=(UI_FONT, 10)).pack(side='left', padx=(8, 0))

        bars = tk.Frame(card, bg=PANEL_BG)
        bars.pack(fill='x', padx=10, pady=(0, 8))
        self.hp_bar = StatBar(bars, HP_COLOR, dynamic_hp=True)
        self.hp_bar.pack(fill='x', pady=2)
        self.mp_bar = StatBar(bars, MP_COLOR)
        self.mp_bar.pack(fill='x', pady=2)
        self.tp_bar = StatBar(bars, TP_COLOR)
        self.tp_bar.pack(fill='x', pady=2)

        info_row = tk.Frame(card, bg=PANEL_BG)
        info_row.pack(fill='x', padx=10, pady=(0, 6))
        self.zone_var = tk.StringVar(value='--')
        ttk.Label(info_row, text='Zone:', style='Muted.TLabel').pack(side='left')
        ttk.Label(info_row, textvariable=self.zone_var, style='Panel.TLabel').pack(
            side='left', padx=(4, 0))

        ttk.Label(card, text='Buffs', style='Muted.TLabel').pack(
            anchor='w', padx=10, pady=(2, 0))
        self.buffs_var = tk.StringVar(value='(none)')
        self.buffs_label = tk.Label(card, textvariable=self.buffs_var, bg=PANEL_BG, fg=HP_COLOR,
                                    font=(UI_FONT, 9), wraplength=fontsize.px(290), justify='left')
        self.buffs_label.pack(anchor='w', padx=10, pady=(0, 4))

        ttk.Label(card, text='Debuffs', style='Muted.TLabel').pack(
            anchor='w', padx=10, pady=(0, 0))
        self.debuffs_var = tk.StringVar(value='(none)')
        self.debuffs_label = tk.Label(card, textvariable=self.debuffs_var, bg=PANEL_BG, fg=HP_LOW_COLOR,
                                      font=(UI_FONT, 9), wraplength=fontsize.px(290), justify='left')
        self.debuffs_label.pack(anchor='w', padx=10, pady=(0, 10))
        self.stats_box = tk.Frame(card, bg=PANEL_BG)
        if self.show_stats:
            self.stats_box.pack(fill='x', padx=10, pady=(0, 10))
        self._draw_stats(None)
        # In a wider pop-out the buff lists use the room.
        card.bind('<Configure>', lambda e: [l.config(wraplength=max(200, e.width - 30))
                                            for l in (self.buffs_label, self.debuffs_label)])

    def update_payload(self, payload):
        player = payload.get('player') or {}
        self.name_var.set(player.get('name', '--') or '--')
        job = player.get('job', '') or ''
        subjob = player.get('subjob', '') or ''
        level = player.get('level', '')
        job_text = job
        if subjob:
            job_text += '/' + subjob
        if level:
            job_text += '  Lv.%s' % level
        self.job_var.set(job_text or '--')

        self.hp_bar.set(player.get('currentHp', 0), player.get('maxHp', 0) or 1)
        self.mp_bar.set(player.get('currentMp', 0), player.get('maxMp', 0) or 1)
        tp = player.get('tp', 0) or 0
        # TP caps out at 3000 in FFXI (100% -> Skillchain/WS ready range).
        self.tp_bar.set(tp, 3000, label='TP %s' % tp)
        self.zone_var.set(player.get('location', '--') or '--')

        buffs = player.get('activeBuffs') or []

        def format_buff(b):
            label = b.get('name') or ('#%s' % b.get('id'))
            remaining = b.get('secondsRemaining')
            if isinstance(remaining, (int, float)):
                minutes, secs = divmod(int(remaining), 60)
                label = '%s (%d:%02d)' % (label, minutes, secs)
            return label
        buff_names = [format_buff(b) for b in buffs if isinstance(b, dict) and not b.get('harmful')]
        debuff_names = [format_buff(b) for b in buffs if isinstance(b, dict) and b.get('harmful')]
        self.buffs_var.set(', '.join(buff_names) if buff_names else '(none)')
        self.debuffs_var.set(', '.join(debuff_names) if debuff_names else '(none)')
        self._last_stats = payload.get('stats') or player.get('stats')
        if self.show_stats:
            self._draw_stats(self._last_stats)

    # -- Stats section -------------------------------------------------

    def _set_show_stats(self, on):
        self.show_stats = bool(on)
        settings = load_viewer_settings()
        settings['playerStats'] = self.show_stats
        save_viewer_settings(settings)
        if self.show_stats:
            self.stats_box.pack(fill='x', padx=10, pady=(0, 10))
            self._stats_key = None
            self._draw_stats(self._last_stats)
        else:
            self.stats_box.pack_forget()

    def _section(self, parent, title, note=None):
        tk.Label(parent, text=title, bg=PANEL_BG, fg=GOLD, font=(UI_FONT, 8, 'bold'),
                 anchor='w').pack(fill='x', pady=(6, 0))
        tk.Frame(parent, bg=PANEL_BORDER, height=1).pack(fill='x', pady=(1, 3))
        if note:
            tk.Label(parent, text=note, bg=PANEL_BG, fg=MUTED, font=(UI_FONT, 8), anchor='w',
                     justify='left', wraplength=fontsize.px(290)).pack(fill='x', pady=(0, 3))
        grid = tk.Frame(parent, bg=PANEL_BG)
        grid.pack(fill='x')
        for col in (0, 4):
            grid.grid_columnconfigure(col, weight=1)
        grid.grid_columnconfigure(3, minsize=14)
        return grid

    def _cell(self, grid, row, col, item, merge=False):
        if not item:
            return
        label, value, extra, color = item
        if merge and extra:
            # Value and cap note in one label, so two columns fit the sidebar.
            value, extra = '%s %s' % (value, extra), ''
            color = color if color == 'cap' else None
        fg = {'cap': HP_COLOR, 'muted': MUTED}.get(color, TEXT)
        tk.Label(grid, text=label, bg=PANEL_BG, fg=MUTED, font=(UI_FONT, 9), anchor='w').grid(
            row=row, column=col, sticky='w')
        tk.Label(grid, text=value, bg=PANEL_BG, fg=TEXT if color == 'muted' and extra else fg,
                 font=(UI_FONT, 9), anchor='e').grid(row=row, column=col + 1, sticky='e')
        tk.Label(grid, text=extra, bg=PANEL_BG, fg=fg if extra else MUTED, font=(UI_FONT, 8),
                 anchor='w').grid(row=row, column=col + 2, sticky='w', padx=(3, 0))

    def _draw_stats(self, stats):
        game, gear = stats_rows(stats)
        key = repr((game, gear))
        if key == self._stats_key:
            return
        self._stats_key = key
        for w in self.stats_box.winfo_children():
            w.destroy()
        grid = self._section(self.stats_box, 'TOTALS FROM THE GAME')
        for r, (left, right) in enumerate(game):
            self._cell(grid, r, 0, left)
            self._cell(grid, r, 4, right)
        grid = self._section(self.stats_box, 'FROM YOUR GEAR',
                             'The game has no total for these. Job traits, merits and buffs '
                             'aren\u2019t counted. PDT and MDT include DT.')
        if not gear:
            tk.Label(grid, text='(nothing on your gear)', bg=PANEL_BG, fg=MUTED,
                     font=(UI_FONT, 9)).grid(row=0, column=0, columnspan=7, sticky='w')
        half = (len(gear) + 1) // 2
        for r in range(half):
            self._cell(grid, r, 0, gear[r], merge=True)
            if r + half < len(gear):
                self._cell(grid, r, 4, gear[r + half], merge=True)


class TargetView(tk.Frame):
    """Your target: name, HP, distance, what it's casting or readying, its
    debuffs, and the skillchain helper. Docked in the sidebar, or in its
    own window."""

    def __init__(self, master, on_popout=None):
        super().__init__(master, bg=BG)
        card = tk.Frame(self, bg=PANEL_BG, highlightbackground=PANEL_BORDER, highlightthickness=1)
        card.pack(fill='both', expand=True)
        self.target_card = card
        panel_header(card, 'TARGET', on_popout)

        row = tk.Frame(card, bg=PANEL_BG)
        row.pack(fill='x', padx=10, pady=(4, 4))
        self.target_name_var = tk.StringVar(value='(no target)')
        ttk.Label(row, textvariable=self.target_name_var, style='Panel.TLabel',
                  font=(UI_FONT, 12)).pack(side='left')
        self.target_distance_var = tk.StringVar(value='')
        ttk.Label(row, textvariable=self.target_distance_var, style='Muted.TLabel').pack(
            side='right')

        self.target_hp_bar = StatBar(card, TARGET_COLOR)
        self.target_hp_bar.pack(fill='x', padx=10, pady=(0, 10))
        # What it's casting/readying, its debuffs, and the skillchain helper.
        # Shown only while there's something to show.
        self.target_doing = tk.Label(card, text='', bg=PANEL_BG, fg=combat.BATTLE_DEFAULT_COLORS['cast'],
                                     font=(UI_FONT, 10, 'bold'), anchor='w', justify='left', wraplength=fontsize.px(300))
        self.target_debuffs = tk.Label(card, text='', bg=PANEL_BG, fg=combat.BATTLE_DEFAULT_COLORS['buff'],
                                       font=(UI_FONT, 9), anchor='w', justify='left', wraplength=fontsize.px(300))
        self.sc_box = tk.Frame(card, bg=INSET_BG, highlightthickness=1, highlightbackground=GOLD)
        self.sc_title = tk.Label(self.sc_box, text='', bg=INSET_BG, fg=GOLD_LIGHT, font=(UI_FONT, 9, 'bold'),
                                 anchor='w', justify='left', wraplength=fontsize.px(290))
        self.sc_title.pack(fill='x', padx=6, pady=(4, 2))
        # Elements that magic burst the skillchain that just formed.
        self.sc_burst = tk.Label(self.sc_box, text='', bg=INSET_BG, fg=combat.BATTLE_DEFAULT_COLORS['mb'],
                                 font=(UI_FONT, 9, 'bold'), anchor='w', justify='left', wraplength=fontsize.px(290))
        self.sc_bar = StatBar(self.sc_box, combat.BATTLE_DEFAULT_COLORS['sc'], height=14)
        self.sc_bar.pack(fill='x', padx=6)
        self.sc_closers = tk.Label(self.sc_box, text='', bg=INSET_BG, fg=TEXT, font=(UI_FONT, 9),
                                   anchor='w', justify='left', wraplength=fontsize.px(290))
        self.sc_closers.pack(fill='x', padx=6, pady=(2, 5))
        card.bind('<Configure>', lambda e: [l.config(wraplength=max(200, e.width - 30))
                                            for l in (self.target_doing, self.target_debuffs, self.sc_title,
                                                      self.sc_burst, self.sc_closers)])
        self._target_info = None
        self._sc_window = None
        self._target_received = time.monotonic()
        self._sc_clock = SmoothCountdown()   # when the skillchain started, smoothed
        self._tick()

    @staticmethod
    def sc_key(sc):
        return (sc.get('ws'), sc.get('by'), sc.get('step'))

    def update_payload(self, payload):
        target = payload.get('target')
        if target:
            self.target_name_var.set(target.get('name', '?'))
            hpp = target.get('hpp', 0) or 0
            self.target_hp_bar.set_fraction(hpp / 100.0, label='%s%%' % hpp)
            distance = target.get('distance')
            self.target_distance_var.set(
                '%.1f\u2019' % distance if isinstance(distance, (int, float)) else '')
        else:
            self.target_name_var.set('(no target)')
            self.target_hp_bar.set_fraction(0, label='')
            self.target_distance_var.set('')
        info, sc = payload.get('targetInfo'), payload.get('scWindow')
        self._target_info = info if isinstance(info, dict) and target else None
        self._sc_window = sc if isinstance(sc, dict) and target else None
        now = time.monotonic()
        self._target_received = now
        if self._sc_window is not None and isinstance(self._sc_window.get('age'), (int, float)):
            key = self.sc_key(self._sc_window)
            # "ends" here is when the skillchain window started (age ago).
            self._sc_clock.feed(key, -self._sc_window['age'], now)
            self._sc_clock.keep({key})
        else:
            self._sc_clock.keep(set())

    def _sc_age(self, sc, now):
        start = self._sc_clock.left(self.sc_key(sc), now)
        if start is not None:
            return -start
        return (sc.get('age') or 0) + (now - self._target_received)

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            self._draw_target_extras()
            # Fast while a skillchain countdown is showing, so it moves smoothly.
            self.after(40 if self._sc_window else 200, self._tick)
        except tk.TclError:
            return  # the app is closing

    def _draw_target_extras(self):
        now = time.monotonic()
        elapsed = now - self._target_received
        info, sc = self._target_info or {}, self._sc_window
        doing = info.get('doing') if isinstance(info.get('doing'), dict) else None
        text = ''
        if doing:
            verb = 'Casting' if doing.get('k') == 'casting' else 'Readying'
            text = '%s %s' % (verb, doing.get('n') or '?')
        self._show(self.target_doing, text, before=self.target_debuffs)
        parts = []
        for d in info.get('debuffs') or []:
            left = d.get('left')
            if isinstance(left, (int, float)):
                left -= elapsed
                parts.append('%s %s' % (d.get('n'), fmt_secs(max(0, left)) if left > 0 else '(due)'))
            else:
                parts.append(str(d.get('n')))
        self._show(self.target_debuffs, ('Debuffs: ' + ', '.join(parts)) if parts else '', before=self.sc_box)
        if not sc:
            if self.sc_box.winfo_ismapped():
                self.sc_box.pack_forget()
            return
        age = self._sc_age(sc, now)
        opens, closes = sc.get('opens') or 3, sc.get('closes') or 10
        if age > closes:
            self._sc_window = None
            self.sc_box.pack_forget()
            return
        made = sc.get('result')
        props = ', '.join(sc.get('props') or []) or '?'
        if made:
            head = 'Skillchain! %s' % made
        else:
            head = 'Opener: %s' % props
        who = '%s (%s)' % (sc.get('ws') or '?', sc.get('by') or '?')
        who = ('Step %s: %s' % (sc.get('step'), who)) if made else ('from %s' % who)
        elements = combat.burst_elements(made) if made else ()
        burst_text = ('Burst: ' + ', '.join(elements)) if elements else ''
        if self.sc_burst.cget('text') != burst_text:
            self.sc_burst.config(text=burst_text)
        if burst_text and not self.sc_burst.winfo_ismapped():
            self.sc_burst.pack(fill='x', padx=6, pady=(0, 2), before=self.sc_bar)
        elif not burst_text and self.sc_burst.winfo_ismapped():
            self.sc_burst.pack_forget()
        if age < opens:
            title = '%s \u2014 opens in %s\n%s' % (head, fmt_secs(opens - age), who)
            self.sc_bar.set_fraction(0, label='opens in %s' % fmt_secs(opens - age))
        else:
            left = closes - age
            title = '%s \u2014 %s left\n%s' % (head, fmt_secs(left), who)
            self.sc_bar.set_fraction(left / max(closes - opens, 0.1), label=fmt_secs(left))
        if self.sc_title.cget('text') != title:
            self.sc_title.config(text=title)
        closers = sc.get('closers') or []
        if sc.get('closed'):
            # Level 4 or the fifth step: nothing can continue it.
            text = 'Chain complete: magic burst now.'
        elif closers:
            lines = ['%s \u2192 %s (Lv.%s)' % (c.get('n'), c.get('r'), c.get('l')) for c in closers[:3]]
            more = '\n(+%d more)' % (len(closers) - 3) if len(closers) > 3 else ''
            text = '\n'.join(lines) + more
        else:
            text = 'None of your weapon skills close it.'
        if self.sc_closers.cget('text') != text:
            self.sc_closers.config(text=text)
        if not self.sc_box.winfo_ismapped():
            self.sc_box.pack(fill='x', padx=10, pady=(0, 10))

    def _show(self, label, text, before=None):
        if label.cget('text') != text:
            label.config(text=text)
        if text and not label.winfo_ismapped():
            where = {'before': before} if before is not None and before.winfo_ismapped() else {}
            label.pack(fill='x', padx=10, pady=(0, 6), **where)
        elif not text and label.winfo_ismapped():
            label.pack_forget()


def panel_header(card, title, on_popout):
    """A sidebar panel's title, with a small Pop out button when docked."""
    row = tk.Frame(card, bg=PANEL_BG)
    row.pack(fill='x', padx=10, pady=(6, 0))
    ttk.Label(row, text=title, style='Muted.TLabel', font=(UI_FONT, 9, 'bold')).pack(side='left')
    if on_popout is not None:
        tk.Button(row, text='\u21f1 Pop out', command=on_popout, relief='flat', bd=0, cursor='hand2',
                  bg=PANEL_BG, fg=MUTED, activebackground=PANEL_BG, activeforeground=GOLD_LIGHT,
                  font=(UI_FONT, 8)).pack(side='right')
    return row


def fmt_secs(secs):
    """92 -> '1:32', 7.4 -> '7.4s'."""
    if secs is None:
        return ''
    if secs < 10:
        return '%.1fs' % max(0.0, secs)
    secs = int(round(secs))
    return '%d:%02d' % divmod(secs, 60) if secs < 3600 else '%d:%02d:%02d' % (secs // 3600, secs // 60 % 60, secs % 60)


def BattleStyle():
    """Battle log filters (kind and source), Timestamps switch and colors."""
    return StyleSettings('battle', combat.BATTLE_FILTER_KEYS, combat.BATTLE_DEFAULT_COLORS, {'timestamps': False})


class BattleView(LogSearch, tk.Frame):
    """The battle log: everything you, your party and alliance do, and what
    enemies do to you, colored like the game's battle text, with filters."""

    def __init__(self, master, history, style, time_style=None, names=None):
        super().__init__(master, bg=BG)
        self.history, self.style = history, style
        self.time_style = time_style or TimeStyle()
        self.names = names if names is not None else combat.NameBook()
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill='x', padx=10, pady=(8, 2))
        self.vars = {}
        tk.Label(bar, text='Show:', bg=BG, fg=MUTED, font=(UI_FONT, 8)).grid(row=0, column=0, sticky='nw')
        for i, (key, label) in enumerate(combat.BATTLE_KINDS):
            self._check(bar, key, label).grid(row=i // 5, column=1 + i % 5, sticky='w', padx=(4, 0))
        tk.Label(bar, text='Who:', bg=BG, fg=MUTED, font=(UI_FONT, 8)).grid(row=2, column=0, sticky='nw', pady=(3, 0))
        for i, (key, label) in enumerate(combat.BATTLE_SOURCES):
            self._check(bar, key, label).grid(row=2, column=1 + i, sticky='w', padx=(4, 0), pady=(3, 0))
        tools = tk.Frame(self, bg=BG)
        tools.pack(fill='x', padx=10, pady=(2, 4))
        self.ts_var = tk.BooleanVar(value=self.style.flags['timestamps'])
        tk.Checkbutton(tools, text='Timestamps', variable=self.ts_var, command=self._changed, bg=BG,
                       fg=GOLD_LIGHT, selectcolor=PANEL_BG, activebackground=BG, activeforeground=GOLD_LIGHT,
                       font=(UI_FONT, 8), bd=0, highlightthickness=0).pack(side='left')
        self.twelve_var = tk.BooleanVar(value=self.time_style.flags['twelveHour'])
        tk.Checkbutton(tools, text='12-hour', variable=self.twelve_var, command=self._time_changed, bg=BG,
                       fg=GOLD_LIGHT, selectcolor=PANEL_BG, activebackground=BG, activeforeground=GOLD_LIGHT,
                       font=(UI_FONT, 8), bd=0, highlightthickness=0).pack(side='left', padx=(6, 0))
        ttk.Button(tools, text='Colors...', command=self._open_colors).pack(side='left', padx=(8, 0))
        ttk.Button(tools, text='Clear', command=self._clear).pack(side='left', padx=(6, 0))
        self.empty = tk.Label(tools, text='', bg=BG, fg=MUTED, font=(UI_FONT, 8))
        self.empty.pack(side='right')
        self._build_search(self).pack(fill='x', padx=10, pady=(0, 6))

        body = tk.Frame(self, bg=BG)
        body.pack(fill='both', expand=True, padx=10, pady=(0, 10))
        vbar = ttk.Scrollbar(body, orient='vertical')
        self.text = tk.Text(body, bg=INSET_BG, fg=TEXT, wrap='word', yscrollcommand=vbar.set, state='disabled',
                            font=(CJK_FONT, 10), relief='flat', padx=8, pady=6, highlightthickness=1,
                            highlightbackground=INSET_BORDER, highlightcolor=INSET_BORDER)
        vbar.config(command=self.text.yview)
        vbar.pack(side='right', fill='y')
        self.text.pack(side='left', fill='both', expand=True)
        self.text.tag_configure('time', foreground=MUTED)
        self._apply_colors()
        self._setup_search_tags()
        self.style.listen(self._style_changed)
        self.time_style.listen(self._style_changed)
        self.bind('<Destroy>', lambda e: (self.style.unlisten(self._style_changed),
                                          self.time_style.unlisten(self._style_changed)) if e.widget is self else None,
                  add='+')
        self._render_all()

    def _check(self, parent, key, label):
        var = tk.BooleanVar(value=self.style.shown.get(key, True))
        self.vars[key] = var
        return tk.Checkbutton(parent, text=label, variable=var, command=self._changed, bg=BG, fg=TEXT,
                              selectcolor=PANEL_BG, activebackground=BG, activeforeground=TEXT,
                              font=(UI_FONT, 8), bd=0, highlightthickness=0)

    def _apply_colors(self):
        for key, color in self.style.colors.items():
            self.text.tag_configure('c_' + key, foreground=color)

    def _changed(self):
        for key, var in self.vars.items():
            self.style.shown[key] = var.get()
        self.style.flags['timestamps'] = self.ts_var.get()
        self.style.changed()

    def _style_changed(self):
        for key, var in self.vars.items():
            if var.get() != self.style.shown.get(key, True):
                var.set(self.style.shown.get(key, True))
        if self.ts_var.get() != self.style.flags['timestamps']:
            self.ts_var.set(self.style.flags['timestamps'])
        if self.twelve_var.get() != self.time_style.flags['twelveHour']:
            self.twelve_var.set(self.time_style.flags['twelveHour'])
        self._apply_colors()
        self._render_all()

    def _time_changed(self):
        self.time_style.flags['twelveHour'] = self.twelve_var.get()
        self.time_style.changed()

    def _open_colors(self):
        win = getattr(self, '_color_window', None)
        if win is not None and win.winfo_exists():
            win.lift()
            return
        self._color_window = ColorPickerWindow(
            self, 'MogWatch - Battle log colors', [(k, l) for k, l, _c in combat.BATTLE_COLORS],
            self.style.colors, combat.BATTLE_DEFAULT_COLORS, self.style.changed)
        dialogs.place_over(self._color_window, self, keep_on_top=False)      # by the button you clicked

    def _clear(self):
        del self.history[:]
        self._render_all()

    def _insert(self, line):
        self.names.add(line.get('a'))
        text = line.get('text') or ''
        if not combat.battle_line_shown(line, self.style.shown) or self._line_hidden_by_search(text):
            return
        if self.style.flags['timestamps']:
            when = line.get('t') if isinstance(line.get('t'), (int, float)) else line.get('rt', time.time())
            self.text.insert('end', '[%s] ' % clock_text(when, self.time_style.flags['twelveHour']), ('time',))
        color = ('c_' + combat.battle_color_key(line),)
        self._insert_searchable(text, color)
        self.text.insert('end', '\n', color)

    def _render_all(self):
        self.text.config(state='normal')
        self.text.delete('1.0', 'end')
        for line in self.history:
            self._insert(line)
        self.text.see('end')
        self.text.config(state='disabled')
        self.empty.config(text='' if self.history else 'Nothing yet: battle lines appear as you fight.')
        self._update_count()

    def update_payload(self, payload):
        self.names.learn_payload(payload)
        lines = [l for l in (payload.get('battle') or []) if isinstance(l, dict)]
        if not lines:
            return
        self.empty.config(text='')
        self.text.config(state='normal')
        at_bottom = self.text.yview()[1] >= 0.999
        for line in lines:
            self._insert(line)
        excess = int(self.text.index('end-1c').split('.')[0]) - 4000
        if excess > 0:
            self.text.delete('1.0', '%d.0' % (excess + 1))
        if at_bottom:
            self.text.see('end')
        self.text.config(state='disabled')
        self._update_count()


class MeterView(tk.Frame):
    """Damage meter: each party/alliance member's damage, share, accuracy,
    critical hit rate and weapon skill averages, from the battle log."""

    COLUMNS = (('total', 'Damage', 80), ('share', 'Share', 56), ('acc', 'Accuracy', 66), ('crit', 'Crit', 50),
               ('ws', 'WS', 36), ('wstotal', 'WS total', 76), ('wsavg', 'WS avg', 70), ('wsbest', 'WS best', 70), ('wsacc', 'WS acc', 58),
               ('sc', 'Skillchain', 70), ('magic', 'Magic', 64))

    def __init__(self, master, meter, on_reset):
        super().__init__(master, bg=BG)
        self.meter, self.on_reset = meter, on_reset
        top = tk.Frame(self, bg=BG)
        top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(top, text='DAMAGE METER', bg=BG, fg=MUTED, font=(UI_FONT, 9, 'bold')).pack(side='left')
        self.since = tk.Label(top, text='', bg=BG, fg=MUTED, font=(UI_FONT, 8))
        self.since.pack(side='left', padx=(10, 0))
        ttk.Button(top, text='Reset', command=self._reset).pack(side='right')
        # Boxed like the phone: name, damage and share, a gold bar, then the rates.
        self.list = rows.RowList(self, 'box', on_click=lambda k: self._show_detail())
        self.list.pack(fill='both', expand=True, padx=10)
        self.detail = tk.Label(self, text='Click a name to see each of their weapon skills.', bg=BG, fg=MUTED,
                               font=(UI_FONT, 9), justify='left', anchor='w', wraplength=fontsize.px(760))
        self.detail.pack(fill='x', padx=10, pady=(6, 10))
        self._last_sig = None
        self.refresh(force=True)

    def _reset(self):
        self.on_reset()
        self.refresh(force=True)
        self.detail.config(text='Click a name to see each of their weapon skills.')

    @staticmethod
    def _pct(v):
        return '' if v is None else '%d%%' % round(v * 100)

    @staticmethod
    def _num(v):
        return '' if not v else '{:,}'.format(int(round(v)))

    def refresh(self, force=False):
        rows = self.meter.rows()
        sig = tuple((a.name, a.total, a.melee_hits, a.melee_misses, a.ws_count, a.ws_total, a.ws_misses) for a, _s in rows)
        self.since.config(text='since %s' % time.strftime('%H:%M', time.localtime(self.meter.started)))
        if sig == self._last_sig and not force:
            return
        self._last_sig = sig
        selected = self.list.selected()
        if not rows:
            self.list.set_rows([{'note': 'No damage yet'}])
            return
        top = max((a.total or 0) for a, _s in rows) or 1
        dash = lambda v: v if v not in ('', None) else '–'
        out = []
        for a, share in rows:
            out.append({'key': a.name, 'icon': None, 'name': a.name,
                        'right': '%s  %s' % (self._num(a.total) or '0', self._pct(share)),
                        'bar': (a.total or 0) / top,
                        'stats': ['Acc %s' % dash(self._pct(a.accuracy)), 'Crit %s' % dash(self._pct(a.crit_rate)),
                                  'WS %s' % dash(a.ws_count or ''), 'WS total %s' % dash(self._num(a.ws_total)),
                                  'WS avg %s' % dash(self._num(a.ws_average)),
                                  'WS best %s' % dash(self._num(a.ws_best)), 'WS acc %s' % dash(self._pct(a.ws_accuracy)),
                                  'SC %s' % dash(self._num(a.sc_total)), 'Magic %s' % dash(self._num(a.magic_total))]
                        # Helix / Kaustra ticks MogWatch estimated (mogwatch_dotest.py), part of the total
                        + (['DoT est. %s' % self._num(a.est_total)] if getattr(a, 'est_total', 0) else [])})
        self.list.set_rows(out)
        if selected in self.list.keys():
            self.list.select(selected)

    def _show_detail(self):
        sel = self.list.selected()
        a = self.meter.actors.get(sel) if sel else None
        if a is None:
            return
        if not a.by_ws:
            self.detail.config(text='%s: no weapon skills yet.' % a.name)
            return
        parts = ['%s x%d, avg %s' % (ws, n, '{:,}'.format(int(total / n))) for ws, (n, total)
                 in sorted(a.by_ws.items(), key=lambda kv: -kv[1][1])]
        self.detail.config(text='%s: %s' % (a.name, '  |  '.join(parts)))

    def update_payload(self, payload):
        if payload.get('battle'):
            self.refresh()


class HealerView(tk.Frame):
    """Your party with their HP and the status ailments on each of them,
    beside the spell that removes it."""

    ROW_H = 46
    KIND_COLOR = {'na': '#9fd6ff', 'erase': '#c7b3ff', 'hint': MUTED, None: MUTED,
                  'ko': kowatch.KO_COLOR}       # KO watch (mogwatch_kowatch.py, 1.11.0)

    def __init__(self, master):
        super().__init__(master, bg=BG)
        head = tk.Frame(self, bg=BG)
        head.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(head, text='HEALER', bg=BG, fg=MUTED, font=(UI_FONT, 9, 'bold')).pack(side='left')
        self.summary = tk.Label(head, text='', bg=BG, fg=MUTED, font=(UI_FONT, 9))
        self.summary.pack(side='right')
        self.hint = tk.Label(self, text='', bg=BG, fg=GOLD_LIGHT, font=(UI_FONT, 10), anchor='w', justify='left')
        self.hint.pack(fill='x', padx=10)
        wrap = tk.Frame(self, bg=INSET_BG, highlightthickness=1, highlightbackground=INSET_BORDER)
        wrap.pack(fill='both', expand=True, padx=10, pady=(2, 10))
        self.canvas = tk.Canvas(wrap, bg=INSET_BG, highlightthickness=0)
        bar = ttk.Scrollbar(wrap, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self._draw(force=True))
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(int(-e.delta / 120), 'units'))
        self.rows = None
        self._sig = None

    def update_payload(self, payload):
        if not isinstance(payload.get('partyMembers'), list) and not payload.get('player'):
            return
        self.rows = healer.healer_rows(payload)
        self._draw()

    @staticmethod
    def hp_color(hpp):
        return HP_COLOR if hpp >= 75 else HP_MID_COLOR if hpp >= 50 else HP_ORANGE_COLOR if hpp >= 25 else HP_LOW_COLOR

    def _draw(self, force=False):
        c = self.canvas
        width = max(320, c.winfo_width())
        sig = repr((self.rows, width))
        if sig == self._sig and not force:
            return
        self._sig = sig
        c.delete('all')
        rows = self.rows
        if rows is None:
            c.create_text(fontsize.px(12), fontsize.px(14), anchor='nw', text='Waiting for the game...', fill=MUTED, font=(UI_FONT, 10))
            self.summary.config(text='')
            self.hint.config(text='')
            return
        hurt = sum(1 for r in rows if r['hpp'] < 75 and not r['away'])
        ailing = sum(1 for r in rows if r['ails'])
        bits = kowatch.summary_bits(rows)
        if hurt:
            bits.append('%d hurt' % hurt)
        if ailing:
            bits.append('%d with ailments' % ailing)
        self.summary.config(text='  ·  '.join(bits) or 'everyone OK')
        es = healer.esuna_hint(rows)
        self.hint.config(text=('%s on %s: Esuna clears it from all of them (needs Afflatus Misery, '
                               'or you having it too)' % (es['ail'].title(), ', '.join(es['who']))) if es else '')
        P = fontsize.px     # spacing grows with the font size
        y = P(6)
        name_w, bar_x = P(150), P(160)
        bar_w = max(P(120), min(P(260), width - bar_x - P(220)))
        for r in rows:
            dim = r['away'] or r['far']
            name_fg = MUTED if dim else (GOLD_LIGHT if r['hpp'] < 50 else TEXT)
            if r.get('ko'):
                name_fg = kowatch.KO_COLOR      # KO'd: red, at the top (mogwatch_kowatch.py)
            c.create_text(P(10), y + P(2), anchor='nw', text=r['name'], fill=name_fg, font=(UI_FONT, 11, 'bold'))
            sub = r['job'] + (' (trust)' if r['trust'] else '')
            if r['away']:
                sub = (sub + '  ' if sub else '') + 'other zone'
            elif r['dist'] is not None and r['dist'] > 0:
                sub = (sub + '  ' if sub else '') + "%.1f'" % r['dist'] + ('  out of range' if r['far'] else '')
            c.create_text(P(10), y + P(22), anchor='nw', text=sub, fill=HP_LOW_COLOR if r['far'] else MUTED,
                          font=(UI_FONT, 8))
            # HP bar
            c.create_rectangle(bar_x, y + P(4), bar_x + bar_w, y + P(20), fill=BG, outline=INSET_BORDER)
            if r['hpp'] > 0:
                c.create_rectangle(bar_x + 1, y + P(5), bar_x + 1 + (bar_w - 2) * r['hpp'] / 100.0, y + P(19),
                                   fill=self.hp_color(r['hpp']) if not r['away'] else '#56607e', outline='')
            hp_text = '%s%%' % r['hpp']
            if isinstance(r['hp'], (int, float)) and r['hp']:
                hp_text = '%s  (%s%%)' % (r['hp'], r['hpp'])
            c.create_text(bar_x + bar_w / 2, y + P(12), text=hp_text, fill='#0b1530' if r['hpp'] > 45 else TEXT,
                          font=(UI_FONT, 9, 'bold'))
            if r['mpp'] is not None:
                c.create_rectangle(bar_x, y + P(24), bar_x + bar_w, y + P(29), fill=BG, outline='')
                c.create_rectangle(bar_x, y + P(24), bar_x + bar_w * r['mpp'] / 100.0, y + P(29), fill=MP_COLOR, outline='')
            # ailments
            ax = bar_x + bar_w + P(14)
            line_y = y + P(2)
            if r['ails']:
                for a in r['ails']:
                    text = (a['name'] if a['kind'] == 'ko' else a['name'].title()) + ('  →  ' + a['spell'] if a['spell'] else '')
                    fg = self.KIND_COLOR.get(a['kind'], MUTED)
                    item = c.create_text(ax, line_y, anchor='nw', text=text, fill=fg,
                                         font=(UI_FONT, 10, 'bold' if a['kind'] in ('na', 'ko') else 'normal'))
                    bx = c.bbox(item)
                    if bx and bx[2] > width - P(10) and ax > bar_x + bar_w + P(14):
                        c.delete(item)
                        line_y += P(16)
                        ax = bar_x + bar_w + P(14)
                        item = c.create_text(ax, line_y, anchor='nw', text=text, fill=fg,
                                             font=(UI_FONT, 10, 'bold' if a['kind'] == 'na' else 'normal'))
                        bx = c.bbox(item)
                    ax = (bx[2] if bx else ax) + P(14)
            # a box grows with the lines its ailments take, so a long list
            # never runs into the next person's box
            y += max(P(self.ROW_H), line_y + P(16) - y + P(12))
            c.create_line(P(8), y - P(4), width - P(8), y - P(4), fill='#18254a')
        c.configure(scrollregion=(0, 0, width, y + 4))


burstcolors.install(TargetView)    # burst elements in their colors (mogwatch_burstcolors.py)


class TreasureView(tk.Frame):
    item_menu_extra = None   # fn(menu, item id, name): auto loot / pass / toss (mogwatch_autoloot, 1.10.0)
    """The treasure pool: each item with a countdown until it drops, the
    highest lot, and who has lotted or passed (and who hasn't yet)."""

    def __init__(self, master):
        super().__init__(master, bg=BG)
        head = tk.Frame(self, bg=BG)
        head.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(head, text='TREASURE POOL', bg=BG, fg=MUTED, font=(UI_FONT, 9, 'bold')).pack(side='left')
        self.count_label = tk.Label(head, text='', bg=BG, fg=MUTED, font=(UI_FONT, 9))
        self.count_label.pack(side='right')
        # Drawn on a canvas, not a text box: the countdowns change every
        # second, and a text box re-snaps its scroll position on every
        # change, which made the list jump while you were scrolling it.
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        scroll = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y', padx=(0, 10), pady=(0, 10))
        self.canvas.pack(fill='both', expand=True, padx=(10, 0), pady=(0, 10))
        c = self.canvas
        def wheel(e):
            if c.yview() != (0.0, 1.0):
                c.yview_scroll(int(-e.delta / 40), 'units')
        c.configure(yscrollincrement=8)
        c.bind('<Enter>', lambda e: c.bind_all('<MouseWheel>', wheel))
        c.bind('<Leave>', lambda e: c.unbind_all('<MouseWheel>'))
        c.bind('<Configure>', lambda e: self._width_changed(e.width))
        self._width = None
        self._clocks = []         # (canvas item, row number) for each countdown
        self.pool = None          # None = no data yet (or an older addon)
        self.recent = []
        self.party = []           # names who can lot (not trusts)
        self.received = time.monotonic()
        self._sig = None
        # Added by other files: icon_for(item id) -> image or None
        # (mogwatch_icons.py); row_hook(canvas, entry, y, width) draws Lot /
        # Pass on each item, keeping right_reserve pixels free at the right
        # (mogwatch_lotpass.py); extra_sig() redraws when it changes.
        self.icon_for = None
        self.row_hook = None
        self.right_reserve = 0
        self.extra_sig = None
        self._tick()

    def update_payload(self, payload):
        tr = payload.get('treasure')
        if isinstance(tr, dict):
            self.pool = sorted((e for e in (tr.get('pool') or []) if isinstance(e, dict)),
                               key=lambda e: (e.get('left') if isinstance(e.get('left'), (int, float)) else 1e9,
                                              e.get('slot') if isinstance(e.get('slot'), int) else 99))
            self.recent = [e for e in (tr.get('recent') or []) if isinstance(e, dict)]
            self.received = time.monotonic()
        members = payload.get('partyMembers')
        if isinstance(members, list):
            self.party = [m.get('name') for m in members if isinstance(m, dict) and m.get('name')
                          and not m.get('trust')]

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            self._draw()
            self.after(500, self._tick)
        except tk.TclError:
            pass

    @staticmethod
    def lot_lines(entry, party):
        """One line per person for a pool item: lots (highest first), then
        who passed, alphabetical. People who haven't lotted aren't listed.
        Returns [(text, tag)]: 'best' for the highest lot."""
        lots, passed = {}, set()
        for l in entry.get('lots') or []:
            if not isinstance(l, dict) or not l.get('n'):
                continue
            if l.get('pass'):
                passed.add(l['n'])
            elif isinstance(l.get('lot'), (int, float)):
                lots[l['n']] = l['lot']
        # the game's own "highest lot" (it may be someone we didn't see lot)
        if entry.get('hi') and isinstance(entry.get('hilot'), (int, float)) and entry['hi'] not in passed:
            lots[entry['hi']] = max(lots.get(entry['hi'], 0), entry['hilot'])
        out = []
        for i, (n, lot) in enumerate(sorted(lots.items(), key=lambda kv: (-kv[1], kv[0] != entry.get('hi'), kv[0].lower()))):
            out.append(('%s  %d' % (n, lot), 'best' if i == 0 else 'lots'))
        for n in sorted(passed, key=str.lower):
            out.append(('%s  passed' % n, 'pass'))
        return out

    @staticmethod
    def countdown(left):
        left = max(0, int(left))
        return '%d:%02d' % divmod(left, 60)

    # Look of each kind of line: (font, colour, indent, space above)
    STYLES = {
        'item': ((UI_FONT, 12), GOLD_LIGHT, 0, 8), 'best': ((UI_FONT, 10, 'bold'), HP_COLOR, 18, 0),
        'lots': ((UI_FONT, 10), TEXT, 18, 0), 'pass': ((UI_FONT, 10), MUTED, 18, 0),
        'wait': ((UI_FONT, 10, 'italic'), MUTED, 18, 0), 'head': ((UI_FONT, 9, 'bold'), MUTED, 0, 14),
        'done': ((UI_FONT, 10), MUTED, 6, 0), 'empty': ((UI_FONT, 10), MUTED, 0, 0),
    }
    CLOCK_COLORS = {'time': TEXT, 'soon': '#e8995a', 'urgent': HP_LOW_COLOR}

    def _width_changed(self, width):
        if width != self._width:
            self._width = width
            self._sig = None      # wrap to the new width
            self._draw()

    @staticmethod
    def countdown_tag(left):
        return 'urgent' if left < 60 else 'soon' if left < 120 else 'time'

    def _rows(self):
        elapsed = time.monotonic() - self.received
        return [(e, (e.get('left') or 0) - elapsed if isinstance(e.get('left'), (int, float)) else None)
                for e in (self.pool or [])]

    def _auto_click(self, event):
        hit = self.canvas.find_withtag('current')
        found = self._auto_items.get(hit[0]) if hit else None
        if found:
            self._item_menu(event, found[0], found[1])

    def _item_menu(self, event, item_id, name):
        menu = self.item_menu_extra(None, item_id, name or '')
        if menu is not None:
            try:
                popups.popup_at(menu, event.x_root, event.y_root, self)
            finally:
                menu.grab_release()

    def _draw(self):
        rows = self._rows()
        pool = self.pool or []
        # Everything except the countdowns: the list is only rebuilt when this
        # changes. The countdowns are changed in place each second.
        sig = repr(([(e.get('slot'), e.get('name'), e.get('count'), e.get('hi'), e.get('hilot'), e.get('lots'),
                      left is not None, e.get('item')) for e, left in rows],
                    [(r.get('name'), r.get('winner')) for r in self.recent], self.party, self.pool is None,
                    self.extra_sig() if self.extra_sig else None))
        c = self.canvas
        if sig == self._sig:
            for item, i in self._clocks:
                left = rows[i][1]
                text, color = self.countdown(left), self.CLOCK_COLORS[self.countdown_tag(left)]
                if c.itemcget(item, 'text') != text:
                    c.itemconfigure(item, text=text)
                if c.itemcget(item, 'fill') != color:
                    c.itemconfigure(item, fill=color)
            return
        self._sig = sig
        top = c.canvasy(0)          # where you've scrolled to, in pixels
        c.delete('all')
        self._auto_items = {}       # canvas item -> (item id, name), for clicks
        self._clocks = []
        width = max(self._width or c.winfo_width(), 120)
        y = [8]

        def line(text, style, x_extra=0, reserve=0):
            font, color, indent, above = self.STYLES[style]
            y[0] += above
            x = 10 + indent + x_extra
            item = c.create_text(x, y[0], anchor='nw', text=text, font=font, fill=color,
                                 width=max(40, width - x - 10 - reserve))
            return item

        def below(item):
            y[0] = c.bbox(item)[3] + 2

        self.count_label.config(text=('%d item%s' % (len(pool), '' if len(pool) == 1 else 's')) if pool else '')
        if self.pool is None:
            below(line('Waiting for the game... (the treasure pool needs the 1.3.0 addon)', 'empty'))
        elif not pool:
            below(line('The treasure pool is empty.', 'empty'))
        # Each item in its own box, like the phone: picture, name and the
        # time at the right; the lots under it beside a coloured line (each
        # lot at the right); the buttons along the bottom.
        for i, (e, left) in enumerate(rows):
            box_top = y[0] + (10 if i == 0 else 0)
            y[0] = box_top + 10
            x1 = width - 22                      # right edge of what's inside the box
            icon = self.icon_for(e.get('item')) if self.icon_for and e.get('item') else None
            clock_w = c.tk.call('font', 'measure', (UI_FONT, 13, 'bold'), '00:00') + 16 if left is not None else 0
            row_top = y[0]
            pic = c.create_image(20, row_top, anchor='nw', image=icon) if icon else None
            name_x = 20 + (40 if icon else 0)
            name = c.create_text(name_x, row_top + (16 if icon else 0), anchor='w' if icon else 'nw',
                                 text=e.get('name') or '?', font=(UI_FONT, 13), fill=GOLD_LIGHT,
                                 width=max(40, x1 - name_x - clock_w))
            if self.item_menu_extra is not None and e.get('item'):
                if not getattr(self, '_auto_bound', False):    # one binding for all (no callbacks per redraw)
                    self._auto_bound = True
                    c.tag_bind('autoitem', '<Button-1>', self._auto_click)
                    c.tag_bind('autoitem', '<Enter>', lambda ev: c.configure(cursor='hand2'))
                    c.tag_bind('autoitem', '<Leave>', lambda ev: c.configure(cursor=''))
                for part in (pic, name):        # click the picture or the name: auto loot / pass / toss
                    if part is not None:
                        c.addtag_withtag('autoitem', part)
                        self._auto_items[part] = (e.get('item'), e.get('name'))
            if left is not None:
                clock = c.create_text(x1, row_top + (16 if icon else 0), anchor='e' if icon else 'ne',
                                      text=self.countdown(left), font=(UI_FONT, 13, 'bold'),
                                      fill=self.CLOCK_COLORS[self.countdown_tag(left)])
                self._clocks.append((clock, i))
            y[0] = max(c.bbox(name)[3], row_top + (32 if icon else 0)) + 6
            lots = self.lot_lines(e, self.party)
            if lots:
                lots_top = y[0]
                for text, tag in lots:
                    font, color, _indent, _above = self.STYLES[tag]
                    who, _sp, what = text.rpartition('  ')
                    c.create_text(36, y[0], anchor='nw', text=who, font=font, fill=color)
                    c.create_text(x1, y[0], anchor='ne', text=what, font=font, fill=color)
                    y[0] += c.tk.call('font', 'metrics', font, '-linespace') + 4
                bar = HP_COLOR if lots[0][1] == 'best' else INSET_BORDER
                c.create_rectangle(24, lots_top, 26, y[0] - 4, fill=bar, outline='')
                y[0] += 4
            if self.row_hook:
                before = len(c.find_all())
                self.row_hook(c, e, y[0], width - 12)
                if len(c.find_all()) > before:
                    y[0] += fontsize.px(22) + 4         # the buttons' height (mogwatch_lotpass, mogwatch_ahprice)
            box = c.create_rectangle(8, box_top, width - 8, y[0] + 6, fill=INSET_BG, outline=INSET_BORDER)
            c.tag_lower(box)
            y[0] += 6 + 8
        if self.recent:
            below(line('JUST LEFT THE POOL', 'head'))
            y[0] += 2
            for r in self.recent:
                nm = r.get('name') or '?'
                if r.get('winner'):
                    text = '%s  →  %s%s' % (nm, r['winner'], ' (%s)' % r['lot'] if r.get('lot') else '')
                else:
                    text = '%s  →  nobody lotted, it was lost' % nm
                below(line(text, 'done'))
        total = y[0] + 8
        c.configure(scrollregion=(0, 0, width, total))
        if total > 0:
            c.yview_moveto(max(0.0, top) / total)


class InventoryView(tk.Frame):
    item_menu_extra = None   # fn(menu, item id, name, report): auto loot / pass / toss (mogwatch_autoloot, 1.10.0)
    """Every bag (inventory, Mog Safe, Storage, Locker, Satchel, Sack,
    Case, Wardrobes) with its free slots, and a search across all of them."""

    def __init__(self, master, get_store, game_cmds=None, current_char=None, open_settings=None, quick_use=None,
                 lockstyle_names=None, icons=None):
        super().__init__(master, bg=BG)
        self.icons = icons              # item icons (mogwatch_icons.TkIcons), or None
        self.get_store = get_store      # returns the inventory of the character on screen
        self.game_cmds = game_cmds      # equip, use and lockstyle (mogwatch_gamecmd.py)
        self.quick_use = quick_use      # Add to / Remove from quick use (mogwatch_quickuse.py)
        self.current_char = current_char or (lambda: None)
        self._rows = []
        self._rev = None
        head = tk.Frame(self, bg=BG)
        head.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(head, text='INVENTORY', bg=BG, fg=MUTED, font=(UI_FONT, 9, 'bold')).pack(side='left')
        self.gil_label = tk.Label(head, text='', bg=BG, fg=GOLD_LIGHT, font=(UI_FONT, 10))
        self.gil_label.pack(side='right')
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill='x', padx=10, pady=(0, 6))
        tk.Label(bar, text='Search all bags:', bg=BG, fg=TEXT, font=(UI_FONT, 9)).pack(side='left')
        self.query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.query, width=30)
        entry.pack(side='left', padx=(6, 4))
        entry.bind('<Escape>', lambda e: self.query.set(''))
        ttk.Button(bar, text='✕', width=3, command=lambda: self.query.set('')).pack(side='left')
        self.result_label = tk.Label(bar, text='', bg=BG, fg=MUTED, font=(UI_FONT, 9))
        self.result_label.pack(side='left', padx=(10, 0))
        cb = self.query.trace_add('write', lambda *a: self._fill_items())
        # the trace's callback is kept by Tcl, not the page: drop it with the page, or a closed window stays in memory
        self.bind('<Destroy>', lambda e, v=self.query, cb=cb: v.trace_remove('write', cb) if e.widget is self else None,
                  add='+')
        if game_cmds is not None:
            names = lockstyle_names or lockstyle.LockstyleNames(load_viewer_settings, save_viewer_settings)
            self.lockstyle = lockstyle.LockstyleBar(self, game_cmds, names, self.current_char, open_settings)
            self.lockstyle.pack(fill='x', padx=10, pady=(0, 6))
            autosort.attach(self, head, game_cmds, self.current_char, open_settings or (lambda: None),
                            self._picked_bag, self.lockstyle.result.show)

        body = tk.Frame(self, bg=BG)
        body.pack(fill='both', expand=True, padx=10, pady=(0, 10))
        self.bags = rows.RowList(body, 'line', on_click=lambda k: self._fill_items(), width=fontsize.px(230))
        self.bags.pack(side='left', fill='y')
        right = tk.Frame(body, bg=BG)
        right.pack(side='left', fill='both', expand=True, padx=(10, 0))
        # one under another with a thin line, like the phone (mogwatch_rows.py)
        self.items = rows.RowList(right, 'line', on_double=lambda k: self._item_menu(self.items.last_event),
                                  on_menu=lambda k, e: self._item_menu(e), icon_size=49 if icons is not None else 28)
        self.items.pack(side='left', fill='both', expand=True)
        self._temp_rows = []
        self.empty = tk.Label(self, text='', bg=BG, fg=MUTED, font=(UI_FONT, 9))
        self.empty.pack(anchor='w', padx=10, pady=(0, 6))
        self._tick()

    def update_payload(self, payload):
        pass        # the roster collects the bags; _tick redraws when they change

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            store = self.get_store()
            if store['rev'] != self._rev:
                self._rev = store['rev']
                self._fill_bags(store)
                self._fill_items()
            self.after(500, self._tick)
        except tk.TclError:
            pass

    def _fill_bags(self, store):
        sel = self.bags.selected() or '__all__'
        bags = multi.inventory_bags(store)
        total_used = sum(b['used'] or 0 for b in bags)
        total_max = sum(b['max'] or 0 for b in bags)
        out = [{'key': '__all__', 'name': 'All bags', 'right': '%d/%d' % (total_used, total_max) if total_max else '',
                'right_color': MUTED}]
        for b in bags:
            if b['it'] is None:
                out.append({'key': b['b'], 'name': b['n'], 'right': 'loading...', 'dim': True})
                continue
            color = HP_LOW_COLOR if b['free'] == 0 else '#e8995a' if b['free'] <= 5 else MUTED
            out.append({'key': b['b'], 'name': b['n'], 'right': '%d/%d' % (b['used'], b['max']), 'right_color': color,
                        'stats': ['full' if b['free'] == 0 else '%d free' % b['free']]})
        self.bags.set_rows(out)
        self.bags.select(sel if self.bags.row(sel) is not None else '__all__')
        gil = store.get('gil')
        self.gil_label.config(text='{:,} gil'.format(int(gil)) if isinstance(gil, (int, float)) else '')
        if not bags:
            self.empty.config(text='Waiting for the game... (the inventory needs the 1.3.0 addon; bags arrive one '
                                   'a second, so the first full list takes a few seconds)')
        else:
            missing = sum(1 for b in bags if b['it'] is None)
            self.empty.config(text=('Still receiving %d bag%s...' % (missing, '' if missing == 1 else 's'))
                              if missing else '')

    def _picked_bag(self):
        sel = self.bags.selected()
        return sel if sel and sel != '__all__' else None

    def _fill_items(self):
        store = self.get_store()
        bag_key = self._picked_bag()
        query = self.query.get()
        found = multi.inventory_rows(store, query, None if query.strip() else bag_key)
        self._rows = found
        rows = [(r['name'], r['count'], r['bag']) for r in found]
        out = []
        # temporary items first, in their own section; not in any bag's slots
        temp = tempitems.rows(store, query) if tempitems.shown_with(bag_key, query) else []
        self._temp_rows = temp
        icons = self.icons
        if temp:
            on = self.game_cmds is not None and self.game_cmds.enabled()
            out.append({'head': 'Temporary items · not in your bag slots'})
            for i, r in enumerate(temp):
                image = favorites.row_image(icons, favorites.entry_id(r['entry']), 28) if icons is not None else None
                row = {'key': 't%d' % i, 'icon': image or ('blank' if icons is not None else None), 'name': r['name'],
                       'name_color': tempitems.COLOR, 'right': ('×%s' % r['count']) if r['count'] not in ('', None, 1) else ''}
                if on and tempitems.can_use(r['entry']):
                    row['button'] = ('Use', self._use_temp)
                out.append(row)
            if rows:
                out.append({'head': 'In your bags'})
        for i, (name, count, bag) in enumerate(rows):
            info = gamecmd.item_actions(found[i]['entry'])
            entry = found[i]['entry']
            item_id = favorites.entry_id(entry)
            in_bazaar = found[i]['b'] == 'inventory' and bazaarprice.price_of(entry) > 0
            image = favorites.row_image(icons, item_id, 28, in_bazaar) if icons is not None else None
            if icons is None and (in_bazaar or favorites.is_favorite(item_id)):
                name = ('$ ' if in_bazaar else favorites.STAR + ' ') + name     # no pictures: the mark goes before the name
            out.append({'key': str(i), 'icon': image or ('blank' if icons is not None else None), 'name': name,
                        'name_color': GOLD_LIGHT if info and info[1] else None,
                        'right': ('×%d' % count) if isinstance(count, int) and count > 1 else '', 'right_color': GOLD_LIGHT,
                        'tail': bag})
        if not out:
            out.append({'note': 'No items match.' if query.strip() else 'Nothing here.'})
        self.items.set_rows(out)
        if query.strip():
            total = sum(c for _n, c, _b in rows)
            self.result_label.config(text=('No matches' if not temp else '%d temporary' % len(temp)) if not rows else
                                     '%d found in %d bag%s (%s in all)' % (
                                         len(rows), len({b for _n, _c, b in rows}),
                                         '' if len({b for _n, _c, b in rows}) == 1 else 's', total),
                                     fg=HP_LOW_COLOR if not rows and not temp else MUTED)
        else:
            self.result_label.config(text='', fg=MUTED)

    def _row_at(self, iid):
        if iid and iid.isdigit() and int(iid) < len(self._rows):
            return self._rows[int(iid)]
        if iid and iid[:1] == 't' and iid[1:].isdigit() and int(iid[1:]) < len(self._temp_rows):
            return self._temp_rows[int(iid[1:])]
        return None

    def _use_temp(self, key):
        """One click on Use next to a temporary item uses it (one /item)."""
        row = self._row_at(key)
        if self.game_cmds is None or row is None or not row.get('temp') or not tempitems.can_use(row['entry']):
            return
        if not self.game_cmds.enabled():
            self.lockstyle.result.show('Turn on game commands (Menu > Game commands) to use items.', False)
            return
        name = row['name']
        ok, message = self.game_cmds.request('use', tempitems.BAG, int(row['entry'][2]), char=self.current_char(),
                                             what='use %s' % name, report=self.lockstyle.result.show)
        self.lockstyle.result.show(message, None if ok else False)

    def _item_menu(self, event):
        """Right-click (or double-click) an item: Equip to a slot, or Use."""
        if self.game_cmds is None or event is None:
            return None
        row = self._row_at(self.items.selected())
        if row is None:
            return None
        if not self.game_cmds.enabled():
            self.lockstyle.result.show('Turn on game commands (Menu > Game commands) to equip, use, move or toss '
                                       'items.', False)
            # Favorites and AH prices aren't game commands: they still work.
            menu = favorites.add_menu_item(None, self, row['entry'], self._fill_items)
            menu = ahprice.add_menu_item(menu, self, favorites.entry_id(row['entry']), str(row['entry'][0]))
            if self.item_menu_extra is not None:
                menu = self.item_menu_extra(menu, favorites.entry_id(row['entry']), str(row['entry'][0]),
                                            self.lockstyle.result.show)
            if menu is not None:
                try:
                    popups.popup_at(menu, event.x_root, event.y_root, self)
                finally:
                    menu.grab_release()
            return 'break'
        menu = gamecmd.item_menu(self, self.game_cmds, self.current_char, row['b'], row['entry'],
                                 self.lockstyle.result.show)
        have = {b['b'] for b in multi.inventory_bags(self.get_store()) if b['it'] is not None}
        menu = bagmove.add_menu_items(self, menu, self.game_cmds, self.current_char, row['b'], row['entry'],
                                      self.lockstyle.result.show, have, mhmove.in_mog_house(self.get_store()))
        menu = bazaarprice.add_menu_items(self, menu, self.game_cmds, self.current_char, row['b'], row['entry'],
                                          self.lockstyle.result.show, mhmove.in_mog_house(self.get_store()))
        if self.quick_use is not None:
            menu = quickuse.add_menu_items(self, menu, self.quick_use, self.current_char(), row['entry'],
                                           self.lockstyle.result.show)
        menu = favorites.add_menu_item(menu, self, row['entry'], self._fill_items)
        menu = ahprice.add_menu_item(menu, self, favorites.entry_id(row['entry']), str(row['entry'][0]))
        if self.item_menu_extra is not None:
            menu = self.item_menu_extra(menu, favorites.entry_id(row['entry']), str(row['entry'][0]),
                                        self.lockstyle.result.show)
        if menu is None:
            return 'break'
        try:
            popups.popup_at(menu, event.x_root, event.y_root, self)
        finally:
            menu.grab_release()
        return 'break'


class TimersView(tk.Frame):
    """Your job ability and spell recast timers, counting down."""

    def __init__(self, master):
        super().__init__(master, bg=BG)
        tk.Label(self, text='RECAST TIMERS', bg=BG, fg=MUTED, font=(UI_FONT, 9, 'bold')).pack(
            anchor='w', padx=10, pady=(10, 4))
        self.canvas = tk.Canvas(self, bg=INSET_BG, highlightthickness=1, highlightbackground=INSET_BORDER)
        self.canvas.pack(fill='both', expand=True, padx=10, pady=(0, 10))
        self.recasts = None          # None = addon too old / no data yet
        self.received = time.monotonic()
        self.longest = {}            # name -> longest time seen, for the bar length
        self.clock = SmoothCountdown()
        self._tick()

    def update_payload(self, payload):
        if 'recasts' in payload or 'battle' in payload:
            self.recasts = [r for r in (payload.get('recasts') or []) if isinstance(r, dict)]
            now = self.received = time.monotonic()
            names = set()
            for r in self.recasts:
                n = r.get('n')
                if isinstance(r.get('s'), (int, float)):
                    self.longest[n] = max(self.longest.get(n, 0), r['s'])
                    self.clock.feed(n, r['s'], now, *recast_range(r))
                    names.add(n)
            self.clock.keep(names)

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            self._draw()
            # 25 frames a second while something is counting down.
            self.after(40 if self.clock.ends else 250, self._tick)
        except tk.TclError:
            return  # the app is closing

    def _draw(self):
        self._draw_rows()
        fontsize.grow_canvas(self.canvas)       # drawn at normal-size spacing; spread out for a bigger font

    def _draw_rows(self):
        c = self.canvas
        c.delete('all')
        w = max(c.winfo_width() / fontsize.factor(), 200)
        if self.recasts is None:
            c.create_text(14, 18, anchor='w', fill=MUTED, font=(UI_FONT, 9),
                          text='Recast timers need the updated MogWatch addon (//lua r mogwatch).')
            return
        now = time.monotonic()
        live = []
        for r in self.recasts:
            if isinstance(r.get('s'), (int, float)):
                left = self.clock.left(r.get('n'), now)
                if left is None:
                    left = r['s'] - (now - self.received)
                if isinstance(r.get('m'), int):
                    live.append((r, max(0.0, left)))    # Stratagems: stays until the game says all are back
                elif left > 0:
                    live.append((r, left))
        if not live:
            c.create_text(14, 18, anchor='w', fill=MUTED, font=(UI_FONT, 9),
                          text='Everything is ready. Abilities and spells on cooldown show up here.')
            return
        y = 10
        for r, left in sorted(live, key=lambda x: x[1]):
            kind = 'Ability' if r.get('k') == 'ja' else 'Magic'
            color = TP_COLOR if r.get('k') == 'ja' else MP_COLOR
            name = r.get('n') or '?'
            charges = isinstance(r.get('m'), int)
            if charges:
                # Stratagems: charges ready, and the bar is the time to the next one.
                name = '%s  %d/%d' % (name, r.get('c') or 0, r['m'])
            # Like the phone: name and kind, the time at the right, a
            # full-width bar under them, and a thin line under each.
            name_font, kind_font = (UI_FONT, 12), (UI_FONT, 9)
            c.create_text(14, y + 12, anchor='w', fill=TEXT, font=name_font, text=name)
            if getattr(self, '_name_font', None) is None:
                self._name_font = tkfont.Font(self, family=UI_FONT, size=12)
            nx = 14 + self._name_font.measure(name) / fontsize.factor() + 6
            c.create_text(nx, y + 14, anchor='w', fill=MUTED, font=kind_font, text=kind)
            x0, x1 = 14, w - 14
            if charges and isinstance(r.get('p'), (int, float)) and r['p'] > 0:
                frac = left / r['p']
            else:
                frac = left / max(self.longest.get(r.get('n'), left), 0.1)
            c.create_rectangle(x0, y + 26, x1, y + 33, fill=BG, outline=INSET_BORDER)
            if x1 > x0:
                c.create_rectangle(x0 + 1, y + 27, x0 + 1 + (x1 - x0 - 2) * max(0.0, min(1.0, frac)), y + 33,
                                   fill=color, outline='')
            c.create_text(w - 14, y + 12, anchor='e', fill=GOLD_LIGHT, font=(UI_FONT, 12), text=fmt_secs(left))
            c.create_line(8, y + 42, w - 8, y + 42, fill=INSET_BORDER)
            y += 48


class PhoneDialog(tk.Toplevel):
    """Menu > Phone & tablet: switch the phone/tablet page on or off and
    show how to connect (QR code, address, pairing code)."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title('MogWatch - Phone & tablet')
        self.geometry(fontsize.geometry(self, 460, 700))
        self.minsize(*fontsize.size(self, 420, 400))
        self.configure(bg=BG)

        tk.Label(self, text='PHONE & TABLET', bg=BG, fg=MUTED,
                 font=(UI_FONT, 9, 'bold')).pack(anchor='w', padx=14, pady=(12, 2))
        tk.Label(self, text='See MogWatch on any phone or tablet on your home Wi-Fi, '
                 'in its web browser, or anywhere through Tailscale if you allow it below. '
                 'The page is never open to the internet.',
                 bg=BG, fg=TEXT, font=(UI_FONT, 9), wraplength=fontsize.px(420),
                 justify='left').pack(anchor='w', padx=14)

        self.enabled_var = tk.BooleanVar(value=app.web is not None and app.web.running)
        tk.Checkbutton(self, text='Let phones and tablets connect', variable=self.enabled_var,
                       command=self._toggle, bg=BG, fg=GOLD_LIGHT, selectcolor=PANEL_BG,
                       activebackground=BG, activeforeground=GOLD_LIGHT,
                       font=(UI_FONT, 10)).pack(anchor='w', padx=10, pady=(10, 0))
        # Also answer Tailscale addresses, away from home (mogwatch_tailscale.py; off to start with)
        self.tailscale = tailscale.PhoneSection(self, load_viewer_settings, save_viewer_settings,
                                                {'BG': BG, 'PANEL_BG': PANEL_BG, 'TEXT': TEXT, 'MUTED': MUTED},
                                                UI_FONT)
        self.tailscale.pack(anchor='w', padx=30, pady=(0, 4))

        self.body = tk.Frame(self, bg=PANEL_BG, highlightbackground=PANEL_BORDER, highlightthickness=1)
        self.body.pack(fill='both', expand=True, padx=14, pady=(4, 14))
        self._render()

    def _toggle(self):
        settings = load_viewer_settings()
        if self.enabled_var.get():
            ok, error = self.app._start_web()
            if not ok:
                self.enabled_var.set(False)
                dialogs.show_error(self, 'Phone & tablet', error)
            settings['webEnabled'] = ok
        else:
            self.app._stop_web()
            settings['webEnabled'] = False
        save_viewer_settings(settings)
        self._render()

    def _new_code(self):
        if self.app.web is None:
            return
        if dialogs.ask_yes_no(self, 'New code', 'Make a new code? Every phone and tablet that is '
                              'connected now will have to connect again.'):
            self.app.web.new_code()
            self._render()

    def _render(self):
        for child in self.body.winfo_children():
            child.destroy()
        web = self.app.web
        if not (web is not None and web.running):
            tk.Label(self.body, text='Off. Tick the box above to turn it on.\n\n'
                     'MogWatch will then share what this window shows with devices '
                     'that enter your pairing code.', bg=PANEL_BG, fg=MUTED,
                     font=(UI_FONT, 9), wraplength=fontsize.px(400), justify='left').pack(anchor='w', padx=12, pady=12)
            return
        main_url, urls, ts_note = self.tailscale.urls(web, web.urls())
        self.tailscale.chooser(self.body)
        if ts_note:
            tk.Label(self.body, text=ts_note, bg=PANEL_BG, fg=HP_LOW_COLOR, font=(UI_FONT, 8), wraplength=fontsize.px(400),
                     justify='left').pack(anchor='w', padx=12, pady=(8, 0))
        tk.Label(self.body, text='Scan with your phone\'s camera:', bg=PANEL_BG, fg=MUTED,
                 font=(UI_FONT, 9)).pack(anchor='w', padx=12, pady=(10, 4))
        self._draw_qr(main_url + '#code=' + web.code)
        tk.Label(self.body, text='Or open this in the phone\'s browser:', bg=PANEL_BG, fg=MUTED,
                 font=(UI_FONT, 9)).pack(anchor='w', padx=12, pady=(8, 0))
        for i, url in enumerate(urls[:4]):
            entry = tk.Entry(self.body, bg=PANEL_BG, fg=GOLD_LIGHT if i == 0 else MUTED,
                             relief='flat', readonlybackground=PANEL_BG, highlightthickness=0,
                             font=(UI_FONT, 13 if i == 0 else 9))
            entry.insert(0, url)
            entry.config(state='readonly')
            entry.pack(fill='x', padx=12)
        code_row = tk.Frame(self.body, bg=PANEL_BG)
        code_row.pack(fill='x', padx=12, pady=(10, 4))
        tk.Label(code_row, text='Pairing code', bg=PANEL_BG, fg=MUTED,
                 font=(UI_FONT, 9)).pack(side='left')
        tk.Label(code_row, text='%s %s' % (web.code[:3], web.code[3:]), bg=PANEL_BG, fg=TEXT,
                 font=(UI_FONT, 18)).pack(side='left', padx=(10, 0))
        ttk.Button(code_row, text='New code', command=self._new_code).pack(side='right')
        help_text = (self.tailscale.help_text() or      # the QR code is for Tailscale (mogwatch_tailscale.py)
                     'The phone needs to be on the same Wi-Fi as this PC. If it '
                     'can\'t connect, Windows Firewall may be blocking MogWatch: allow it on '
                     'private networks.')
        tk.Label(self.body, text=help_text + ' On iPhone, Share > Add to Home Screen makes it open '
                 'like an app.', bg=PANEL_BG, fg=MUTED, font=(UI_FONT, 8),
                 wraplength=fontsize.px(400), justify='left').pack(anchor='w', padx=12, pady=(6, 12))

    def _draw_qr(self, text):
        if qrcode is None:
            tk.Label(self.body, text='(QR code needs the qrcode package. Use the address below.)',
                     bg=PANEL_BG, fg=MUTED, font=(UI_FONT, 8)).pack(anchor='w', padx=12)
            return
        qr = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(text)
        qr.make(fit=True)
        matrix = qr.get_matrix()
        n = len(matrix)
        cell = max(3, 200 // n)
        quiet = cell * 4
        size = n * cell + quiet * 2
        canvas = tk.Canvas(self.body, width=size, height=size, bg='white', highlightthickness=0)
        canvas.pack(pady=(0, 4))
        for y, row in enumerate(matrix):
            for x, on in enumerate(row):
                if on:
                    x0, y0 = quiet + x * cell, quiet + y * cell
                    canvas.create_rectangle(x0, y0, x0 + cell, y0 + cell, fill='black', width=0)


class UpdateDialog(tk.Toplevel):
    """'A new version is available. Install now?' -- then downloads,
    verifies, installs (MogWatch.exe and the Windower addon) and restarts.
    Nothing is installed unless you click Install now."""

    def __init__(self, master, app, release):
        super().__init__(master)
        self.app = app
        self.release = release
        self.title('MogWatch - Update')
        self.geometry(fontsize.geometry(self, 500, 500))
        self.minsize(*fontsize.size(self, 420, 320))
        self.configure(bg=BG)
        self.transient(master)
        self._queue = queue.Queue()
        self._busy = False
        self.protocol('WM_DELETE_WINDOW', self._close)

        tk.Label(self, text='UPDATE AVAILABLE', bg=BG, fg=MUTED,
                 font=(UI_FONT, 9, 'bold')).pack(anchor='w', padx=14, pady=(12, 2))
        tk.Label(self, text='MogWatch %s is available. You have %s.' % (release['tag'], MOGWATCH_VERSION),
                 bg=BG, fg=GOLD_LIGHT, font=(UI_FONT, 12)).pack(anchor='w', padx=14)
        tk.Label(self, text='Installing updates MogWatch and its Windower addon, reloads the addon in '
                 'game, and restarts MogWatch. It takes a few seconds. Your maps, settings, watch '
                 'lists and phone pairing stay as they are.', bg=BG, fg=TEXT, font=(UI_FONT, 9),
                 wraplength=fontsize.px(440), justify='left').pack(anchor='w', padx=14, pady=(6, 6))

        notes = tk.Text(self, bg=INSET_BG, fg=TEXT, wrap='word', height=8, relief='flat',
                        font=(UI_FONT, 9), padx=8, pady=6, highlightthickness=1,
                        highlightbackground=INSET_BORDER)
        notes.tag_configure('cat', font=(UI_FONT, 10, 'bold'), foreground=GOLD_LIGHT, spacing1=10, spacing3=2)
        notes.tag_configure('item', lmargin1=6, lmargin2=20, spacing1=2)
        self._fill_notes(notes, release.get('notes') or '')
        notes.config(state='disabled')
        notes.pack(fill='both', expand=True, padx=14)

        self.status = tk.Label(self, text='', bg=BG, fg=MUTED, font=(UI_FONT, 9),
                               wraplength=fontsize.px(440), justify='left')
        self.status.pack(anchor='w', padx=14, pady=(6, 0))
        self.bar = StatBar(self, TP_COLOR, height=14)

        self.buttons = tk.Frame(self, bg=BG)
        self.buttons.pack(fill='x', padx=14, pady=12)
        self.install_btn = ttk.Button(self.buttons, text='Install now', command=self._install)
        self.install_btn.pack(side='right')
        self.install_btn.focus_set()
        self.bind('<Return>', lambda e: self._install() if not self._busy and
                  str(self.install_btn.cget('text')) == 'Install now' else None)
        self.bind('<Escape>', lambda e: self._close())
        self.later_btn = ttk.Button(self.buttons, text='Later', command=self._close)
        self.later_btn.pack(side='right', padx=(0, 6))
        ttk.Button(self.buttons, text='Release page',
                   command=lambda: webbrowser.open(release['url'])).pack(side='left')

    @staticmethod
    def _plain_notes(md):
        """Release notes, minus the Markdown clutter."""
        out = []
        for line in md.replace('\r', '').split('\n'):
            if line.strip().startswith(('![', '<sub>', '|---', '> ')):
                continue
            line = re.sub(r'\*\*|__|`', '', line)
            line = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', line)
            line = re.sub(r'^#+\s*', '', line)
            out.append(line)
        return re.sub(r'\n{3,}', '\n\n', '\n'.join(out)).strip()

    @staticmethod
    def _note_sections(md):
        """The release notes as categories: [(title, [lines])], with the
        bug fixes just before the last category (usually how to update).
        Lines before the first heading get the title None."""
        sections = [(None, [])]
        for line in md.replace('\r', '').split('\n'):
            if line.strip().startswith(('![', '<sub>', '|---', '> ')):
                continue
            line = re.sub(r'\*\*|__|`', '', line)
            line = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', line)
            head = re.match(r'^#+\s*(.+?)\s*$', line)
            if head:
                sections.append((head.group(1), []))
            elif line.strip():
                sections[-1][1].append(line.rstrip())
        lead = [s for s in sections if s[0] is None and s[1]]
        cats = [s for s in sections if s[0] is not None]
        fixes = [s for s in cats if re.search(r'\bfix', s[0], re.IGNORECASE)]
        rest = [s for s in cats if s not in fixes]
        if not rest:
            return lead + fixes
        return lead + rest[:-1] + fixes + rest[-1:]

    def _fill_notes(self, widget, md):
        """Release notes by category: each category's name as a heading,
        its changes as bullets under it."""
        for title, lines in self._note_sections(md):
            if title is not None:
                widget.insert('end', title + '\n', 'cat')
            for line in lines:
                bullet = re.match(r'^\s*[-*+]\s+(.*)$', line)
                text = ('•  ' + bullet.group(1)) if bullet else line.strip()
                widget.insert('end', text + '\n', 'item')
        if widget.get('end-2c') == '\n':
            widget.delete('end-2c')

    def _close(self):
        if not self._busy:
            self.destroy()

    def _install(self):
        self._busy = True
        self.install_btn.config(state='disabled')
        self.later_btn.config(state='disabled')
        self.bar.pack(fill='x', padx=14, pady=(6, 0), before=self.buttons)
        self.status.config(text='Starting...', fg=MUTED)
        payload = self.app._last_payload or {}
        reported = payload.get('addonPath') if isinstance(payload.get('addonPath'), str) else None
        candidates = ([load_viewer_settings().get('addonPath')] + mogwatch_update.windower_addon_dirs()
                      + self.app._addon_dir_candidates())

        def progress(text, fraction):
            self._queue.put(('progress', (text, fraction)))

        def worker():
            try:
                updated, addon_dir = mogwatch_update.download_and_install(
                    self.release, sys.executable, reported, candidates, MOGWATCH_VERSION, progress)
                self._queue.put(('done', (updated, addon_dir)))
            except mogwatch_update.UpdateError as exc:
                self._queue.put(('error', str(exc)))
            except Exception as exc:  # never leave the dialog stuck
                self._queue.put(('error', 'The update failed: %s' % exc))
        threading.Thread(target=worker, daemon=True).start()
        self.after(100, self._poll)

    def _poll(self):
        try:
            while True:
                kind, value = self._queue.get_nowait()
                if kind == 'progress':
                    text, fraction = value
                    self.status.config(text=text)
                    self.bar.set_fraction(fraction, label='%d%%' % round(fraction * 100))
                elif kind == 'done':
                    self._finish(*value)
                    return
                elif kind == 'error':
                    self._busy = False
                    self.bar.pack_forget()
                    self.status.config(text=value, fg=HP_LOW_COLOR)
                    self.later_btn.config(state='normal', text='Close')
                    self.install_btn.config(state='normal', text='Download page',
                                            command=lambda: webbrowser.open(self.release['url']))
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _finish(self, updated, addon_dir):
        # Reload the new addon in game, if the game is connected.
        reloaded = self.app.command_server.send_all('//lua r mogwatch')
        text = 'Updated to %s. Restarting MogWatch...' % self.release['tag']
        if not reloaded:
            text += ('\nThe game isn\'t connected right now, so the addon will use the new '
                     'version the next time it loads (or type //lua r mogwatch).')
        self.status.config(text=text, fg=HP_COLOR)
        self.bar.set_fraction(1.0, label='Done')

        def restart():
            try:
                mogwatch_update.relaunch(sys.executable, sys.argv[1:])
            except OSError as exc:
                dialogs.show_info(self, 'MogWatch', 'MogWatch was updated. Please start it again (%s).' % exc)
            self.app.on_close()
        self.after(2500 if not reloaded else 1500, restart)


class ViewerApp:
    def __init__(self, root, port):
        self.root = root
        self.port = port
        self.queue = queue.Queue()
        self.stop_event = threading.Event()
        self.views = {}          # key -> view docked in the dashboard (None while popped out)
        self.popouts = {}        # key -> PopoutWindow currently holding that view
        # Every character MogWatch hears from (several when multi-boxing),
        # each with its own chat, battle log and damage meter -- kept here
        # so they survive pop-out / dock-back and switching characters.
        self.roster = multi.Roster()
        self.chat_style = ChatStyle()   # chat filters, timestamps and colors (shared by every chat view)
        self.chat_style.listen(self._chat_style_changed)
        self.battle_style = BattleStyle()
        self.time_style = TimeStyle()     # 12- or 24-hour timestamps (chat and battle log)
        self.player_names = combat.NameBook()   # clickable names in chat and the battle log
        self.battle_style.listen(self._battle_style_changed)
        self._last_payload = None

        root.title('MogWatch')
        root.geometry(fontsize.geometry(root, 1180, 800))     # bigger with a bigger font size
        root.minsize(*fontsize.size(root, 900, 600))
        root.configure(bg=BG)
        self._set_window_icon(root)
        self._setup_style()

        # Created before the views: the Counter panel sends commands with it.
        self.command_server = CommandServer(self.port, self.queue)
        self.command_target = CommandTarget(
            self.command_server, lambda: self.roster.current.key if self.roster.chars else None)
        # Chat, equip, use, party invites and lockstyle (mogwatch_gamecmd.py).
        self.game_cmds = gamecmd.GameCommands(
            lambda line, char: self.command_server.send_command(line, char=char or self._current_char_key()),
            load_viewer_settings, save_viewer_settings)
        self.game_cmds_dialog = None
        # Quick use list per character (mogwatch_quickuse.py); the phone adds
        # and removes items through the same PIN-checked requests.
        self.quick_use = quickuse.QuickUse(load_viewer_settings, save_viewer_settings)
        # Currency totals are kept per character in the settings file (mogwatch_currency.py);
        # the Records of Eminence names come from Windower's res folder (mogwatch_roe.py).
        currency.configure(load_viewer_settings, save_viewer_settings)
        currencymenu.install(self)     # every currency on load and when the page opens
        # Synth log, craft skills, bazaar sales and AH listings are kept per
        # character too; prices and recipes come from FFXIAH, on a tap only.
        for mod in (ffxiah, synthlog, craftskills, bazaarlog, ahlistings):
            mod.configure(load_viewer_settings, save_viewer_settings)
        synthlog.install_counter(CounterView)
        # Saved fights by mob on the Damage meter page (mogwatch_fights.py), and
        # RoE's Hide done switch (mogwatch_roehide.py), both kept per character.
        fights.configure(app_dir(), lambda m: next((c.fights for c in self.roster.chars.values() if c.meter is m),
                                                   self.roster.current.fights))
        fights.install_pc(MeterView)
        roehide.configure(load_viewer_settings, save_viewer_settings)
        self.roe_book = roe.ObjectiveBook()
        for action in ('quickadd', 'quickremove'):
            self.game_cmds.local_actions[action] = (
                lambda char, args, a=action: self.quick_use.phone_action(char or self._current_char_key(), a, args))
        # Saved quick use sets, switched from the phone too (mogwatch_quicksets.py).
        self.quick_sets = quicksets.QuickSets(self.quick_use)
        for action in ('quickset', 'quicksave', 'quickdel'):
            self.game_cmds.local_actions[action] = (
                lambda char, args, a=action: self.quick_sets.phone_action(char or self._current_char_key(), a, args))
        # Named lockstyle sets per character (mogwatch_lockstyle.py), named from the phone too.
        self.lockstyle_names = lockstyle.LockstyleNames(load_viewer_settings, save_viewer_settings,
                                                        get_look=self._worn_look)
        for action in ('lslook', 'lsname', 'lsremove'):
            self.game_cmds.local_actions[action] = (
                lambda char, args, a=action: self.lockstyle_names.phone_action(char or self._current_char_key(), a, args))
        # Auto loot / pass and auto toss lists per character, and map pins per
        # zone (1.10.0; mogwatch_autoloot.py, mogwatch_mappins.py).
        self.auto_lists = autoloot.AutoLists(
            load_viewer_settings, save_viewer_settings, self.game_cmds,
            name_for=lambda key: getattr(self.roster.chars.get(key), 'name', None) or 'this character')
        self.game_cmds.local_actions['autoswitch'] = (
            lambda char, args: self.auto_lists.phone_switch(char or self._current_char_key(), args))
        self.map_pins = mappins.Pins(load_viewer_settings, save_viewer_settings)
        # Counter sets: export / import through the addon (mogwatch_countershare.py, 1.10.0)
        self.counter_share = countershare.Share(
            self._counter_addon_dir, lambda cmd, char: self.command_server.send_command(cmd, char=char),
            lambda key: ((getattr(self.roster.chars.get(key), 'payload', None) or {}).get('counter') or {}).get('share'),
            who=lambda key: getattr(self.roster.chars.get(key), 'name', None) or 'character',
            default_char=self._current_char_key)
        CounterView.share_buttons = staticmethod(lambda view: countershare.add_buttons(
            view, view, self.counter_share, self._current_char_key,
            lambda: getattr(self.roster.chars.get(self._current_char_key()), 'name', None) or 'character'))
        # 1.11.0: Trust sets (Party tab), Run value (Counter), Instance timer.
        self.trust_sets = trustsets.TrustSets(load_viewer_settings, save_viewer_settings)
        for action in ('tsave', 'tremove'):
            self.game_cmds.local_actions[action] = (
                lambda char, args, a=action: self.trust_sets.phone_action(char or self._current_char_key(), a, args))
        self.run_value = runvalue.RunValue(load_settings=load_viewer_settings, save_settings=save_viewer_settings)
        CounterView.run_value_row = staticmethod(lambda view: runvalue.add_row(view, self.run_value,
                                                                               self._current_char_key))
        self.inst_timers = instancetimer.Timers()
        self.checklist = checklist.Checklist(load_viewer_settings, save_viewer_settings, app_dir())     # 1.12.0
        self.tellbooks = {}      # character key -> tells.TellBook (Chat > Tells, the Chat tab's unread count)
        # Item icons (mogwatch_icons.py): read from the game's own files once
        # per item and kept as PNGs in the icons folder next to MogWatch.
        self._ffxi_path = None
        self.icon_store = icons.IconStore(os.path.join(app_dir(), 'icons'), lambda: self._ffxi_path,
                                          lambda: load_viewer_settings().get('addonPath'))
        self.tk_icons = icons.TkIcons(self.icon_store)

        # -- Header: title, connection status, stay-on-top ----------------
        header = tk.Frame(root, bg=BG)
        header.pack(fill='x', padx=12, pady=(10, 6))
        tk.Label(header, text='MogWatch', bg=BG, fg=GOLD_LIGHT,
                 font=(UI_FONT, 16)).pack(side='left')
        self.status_var = tk.StringVar(value='Starting...')
        tk.Label(header, textvariable=self.status_var, bg=BG, fg=MUTED,
                 font=(UI_FONT, 9)).pack(side='left', padx=(12, 0), pady=(5, 0))
        self._topmost_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            header, text='Stay on top', variable=self._topmost_var,
            command=lambda: root.attributes('-topmost', self._topmost_var.get()),
            bg=BG, fg=MUTED, selectcolor=PANEL_BG, activebackground=BG,
            activeforeground=TEXT, font=(UI_FONT, 8),
        ).pack(side='right')
        # Saved pop-out layouts (mogwatch_layouts.py) and the front page
        # with four panels (mogwatch_frontpage.py).
        self.layouts = layouts.PopoutLayouts(self, load_viewer_settings, save_viewer_settings)
        self.front = frontpage.FrontPage(self, load_viewer_settings, save_viewer_settings)
        favorites.install(load_viewer_settings, save_viewer_settings)   # no tossing favorites
        self.layouts_dialog = None
        self.app_menu = tk.Menu(root, tearoff=0, bg=PANEL_BG, fg=TEXT, activebackground=GOLD,
                                activeforeground=BG, bd=1, relief='solid', font=(UI_FONT, 9),
                                selectcolor=GOLD_LIGHT)
        self.app_menu.add_command(label='Phone & tablet...', command=self._show_phone_dialog)
        self.app_menu.add_command(label='Game commands...', command=self._show_game_commands)
        ahprice.install_menu(self, self.app_menu)     # AH price server (FFXIAH)
        ffxiconfig.install_menu(self, self.app_menu)  # the game's own config tools (1.12.3)
        runvalue.install_menu(self.app_menu, self.run_value)   # Run value in Counter on/off (1.11.0)
        fontsize.install_menu(self, self.app_menu, load_viewer_settings, save_viewer_settings, dialogs, None)
        self.app_menu.add_checkbutton(label='Front page (Home tab)', variable=self.front.on_var,
                                      command=self.front.toggle)
        self.app_menu.add_command(label='Pop-out layouts...', command=self._show_layouts)
        self.app_menu.add_command(label='Create desktop shortcut', command=self._make_shortcut)
        self.slow_notes = perfnotes.SlowNotes()          # the addon's slow-update notes (1.9.1)
        perfnotes.install_menu(self, self.app_menu, self.slow_notes)
        # Live hits: your hits as bars, and an alert when one heals the enemy (1.10.0).
        self.live_hits = livehits.LiveHits()
        livehits.install_menu(self, self.app_menu, self.live_hits, lambda: getattr(self.roster.current, 'name', ''),
                              load_viewer_settings, save_viewer_settings)
        self.app_menu.add_separator()
        self.app_menu.add_command(label='Report a bug...', command=lambda: self._open_feedback('bug'))
        self.app_menu.add_command(label='Suggest a change...', command=lambda: self._open_feedback('idea'))
        self.app_menu.add_command(label='Ask a question...', command=lambda: self._open_feedback('ask'))
        self.app_menu.add_separator()
        self.app_menu.add_command(label='About and credits', command=self._show_credits)
        self.menu_btn = ttk.Button(header, text='Menu ▾', command=self._show_app_menu)
        self.menu_btn.pack(side='right', padx=(0, 10))
        tk.Frame(root, bg=INSET_BORDER, height=1).pack(fill='x', padx=12)
        self.inst_timer_bar = instancetimer.install(root, header, self.inst_timers, self._current_char_key)  # 1.11.0

        # One tab per character when you play more than one (multi-box);
        # hidden with a single character.
        self.char_bar = tk.Frame(root, bg=BG)
        self.char_var = tk.StringVar(value='')
        self._char_bar_sig = None

        body = tk.Frame(root, bg=BG)
        body.pack(fill='both', expand=True, padx=12, pady=(8, 12))
        self._body = body

        # -- Left sidebar: you and your target (scrolls when it's taller
        # than the window); the party list is the Party tab's first page.
        self.sidebar = ScrollingSidebar(body, width=fontsize.px(330), bg=BG)
        self.sidebar.pack(side='left', fill='y')
        sidebar = self.sidebar.inner
        self.content_area = sidebar   # _panel() and the update notice build into this
        # You and your target: each can pop out into its own window.
        self.player_slot = tk.Frame(sidebar, bg=BG)
        self.player_slot.pack(fill='x', pady=(8, 0))
        self.target_slot = tk.Frame(sidebar, bg=BG)
        self.target_slot.pack(fill='x', pady=(8, 0))
        # Your party under them (show or collapse it), and a party window.
        self.side_party = sideparty.SideParty(self, sidebar, load_viewer_settings, save_viewer_settings,
                                              PartyView, PopoutWindow, {'BG': BG, 'MUTED': MUTED, 'FONT': UI_FONT})

        # -- Main area: Map / Counter / Chat tabs --------------------------
        main = tk.Frame(body, bg=BG)
        main.pack(side='left', fill='both', expand=True, padx=(8, 0))
        # ◀ / ▶ between the left bar and the tabs folds the bar away (mogwatch_sidecollapse.py)
        self.side_collapse = sidecollapse.install(self, load_viewer_settings, save_viewer_settings,
                                                  {'BG': BG, 'BUTTON_BG': BUTTON_BG, 'MUTED': MUTED,
                                                   'GOLD_LIGHT': GOLD_LIGHT, 'FONT': UI_FONT})
        # multi-boxing: each pop-out tied to one character (mogwatch_charpopouts.py)
        charpopouts.install(self, PopoutWindow, ViewerApp)
        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill='both', expand=True)
        # Five groups along the top; a group with more than one page has a
        # row of page buttons under its tab. self.slots holds one frame per
        # page, plus the sidebar's two.
        self.slots = {'player': self.player_slot, 'target': self.target_slot}
        self.group_frames, self.sub_buttons = {}, {}
        saved_pages = load_viewer_settings().get('groupPages')
        self._group_page = {}
        for group, label, pages in self.GROUPS:
            gframe = tk.Frame(self.notebook, bg=BG)
            self.notebook.add(gframe, text='  %s  ' % label)
            self.group_frames[group] = gframe
            if len(pages) > 1:
                bar = tk.Frame(gframe, bg=BG)
                bar.pack(fill='x', pady=(6, 2))
                for key in pages:
                    b = tk.Label(bar, text=self.PAGE_LABELS[key], bg=BUTTON_BG, fg=MUTED, font=(UI_FONT, 10),
                                 padx=12, pady=4, cursor='hand2')
                    b.pack(side='left', padx=(0, 4))
                    b.bind('<Button-1>', lambda e, k=key: self.show_page(k))
                    self.sub_buttons[key] = b
            body = tk.Frame(gframe, bg=BG)
            body.pack(fill='both', expand=True)
            for key in pages:
                self.slots[key] = tk.Frame(body, bg=BG)
            remembered = saved_pages.get(group) if isinstance(saved_pages, dict) else None
            self._show_in_group(group, remembered if remembered in pages else pages[0])
        self.popout_btn = ttk.Button(main, text='⇱ Pop out',
                                     command=lambda: self._toggle_popout(self._current_tab()))
        self.popout_btn.place(in_=self.notebook, relx=1.0, y=0, anchor='ne')
        self.notebook.bind('<<NotebookTabChanged>>', lambda e: self._update_popout_button())
        self.notebook.bind('<<NotebookTabChanged>>', lambda e: self._update_chat_badge(), add='+')
        # Drag a tab left or right to reorder the tabs; the order is saved.
        self._apply_tab_order()
        self._drag_tab = None
        self.notebook.bind('<ButtonPress-1>', self._tab_press, add='+')
        self.notebook.bind('<B1-Motion>', self._tab_drag, add='+')
        self.notebook.bind('<ButtonRelease-1>', self._tab_release, add='+')

        for key in ('player', 'target') + self.TAB_KEYS:
            self._dock(key)
        self.party_slot = self.slots['party']   # older name
        self.front.start()
        self.root.after(300, self.layouts.restore_last)
        self.root.after(350, self.side_party.start)

        self.thread = threading.Thread(
            target=udp_listener, args=(self.port, self.queue, self.stop_event),
            daemon=True)
        self.thread.start()
        self.command_server.start()

        # Phones and tablets (off until switched on in Menu > Phone & tablet).
        self.web = None
        self.phone_dialog = None
        if load_viewer_settings().get('webEnabled'):
            self.root.after(300, self._start_web)

        root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.move_watch = smoothmove.install(self)     # smooth dragging (mogwatch_smoothmove.py)
        self.root.after(50, self.poll_queue)
        # A couple seconds after startup, not blocking initial UI setup --
        # this is a background convenience check, not something that
        # should hold up the app appearing.
        self.root.after(2000, self._start_update_check)
        self.root.after(500, self._start_addon_repair)
        self.root.after(1200, self._offer_shortcut_once)

    # -- App menu: desktop shortcut, credits ------------------------------

    def _open_feedback(self, kind):
        webbrowser.open(feedback_url(kind))

    def _show_app_menu(self):
        btn = self.menu_btn
        popups.popup_under(self.app_menu, btn)

    def _show_layouts(self):
        if self.layouts_dialog is not None and self.layouts_dialog.winfo_exists():
            self.layouts_dialog.lift()
            return
        origin = self._origin()
        self.layouts_dialog = layouts.LayoutsDialog(self.root, self.layouts)
        dialogs.place_over(self.layouts_dialog, origin)

    def _make_shortcut(self):
        ok, message = create_desktop_shortcut()
        (dialogs.show_info if ok else dialogs.show_error)(self._origin(), 'Desktop shortcut', message)

    def _show_credits(self):
        dialogs.show_info(self._origin(), 'About MogWatch',
                          'MogWatch %s\n\n%s' % (MOGWATCH_VERSION, CREDITS_TEXT))

    # -- Phones and tablets ------------------------------------------------

    def _web_save_settings(self, web_settings):
        settings = load_viewer_settings()   # merge: other settings live in the same file
        for k in ('webCode', 'webKey'):
            if k in web_settings:
                settings[k] = web_settings[k]
            else:
                settings.pop(k, None)
        save_viewer_settings(settings)

    def _start_web(self):
        """Starts the phone/tablet server. Returns (ok, error message)."""
        if mogwatch_web is None:
            return False, 'mogwatch_web.py is missing next to MogWatch.'
        if self.web is None:
            settings = load_viewer_settings()
            try:
                port = int(settings.get('webPort') or mogwatch_web.DEFAULT_WEB_PORT)
            except (TypeError, ValueError):
                port = mogwatch_web.DEFAULT_WEB_PORT
            self.web = mogwatch_web.WebServer(
                types.SimpleNamespace(**globals()), port,
                {k: settings[k] for k in ('webCode', 'webKey') if k in settings},
                self._web_save_settings, self._web_send_command,
                lambda names: self.queue.put(('watch_names', names)))
        self.web.tailscale = tailscale.enabled(load_viewer_settings())     # off to start with (mogwatch_tailscale.py)
        self.web.chat_colors = dict(self.chat_style.colors)
        self.web.battle_colors = dict(self.battle_style.colors)
        self.web.on_meter_reset = lambda char: self.queue.put(('meter_reset', char))
        self.web.on_exp_reset = lambda char: self.queue.put(('exp_reset', char))
        self.web.on_currency_refresh = lambda char: currencymenu.ask(self.command_server.send_command, char)
        # Craft pages and AH price on phones (mogwatch_webmarket.py); runs on the server's threads.
        self.web.market = webmarket.Market(
            lambda line, char: self.command_server.send_command(line, char=char or self._current_char_key()),
            lambda key: self.roster.chars.get(key) or self.roster.current,
            lambda key: (self.roster.chars.get(key) or self.roster.current).name)
        self.web.roe_book = self.roe_book
        char_for = lambda key: self.roster.chars.get(key) or self.roster.current     # noqa: E731
        fight_phone = fights.Phone(char_for, self.web.meter_summary)
        roe_phone = roehide.Phone(lambda key: char_for(key).name)
        self.web.handlers.extend([fight_phone, roe_phone, self.auto_lists, self.map_pins,
                                  autoshare.Phone(self.auto_lists), self.counter_share])
        # 1.10.0: auto lists, map pins, aggro on the map, target weaknesses
        self.web.extras.extend([
            lambda key: self.auto_lists.extra_for(key),
            lambda key: livehits.Phone(self.live_hits, lambda k: char_for(k).name).extra_for(key),
            lambda key: self.map_pins.extra_for(char_for(key).payload),
            lambda key: {'mobAggro': mapaggro.phone_extra(char_for(key).payload),
                         'targetMob': targetinfo.for_phone((char_for(key).payload or {}).get('target'))},
        ])
        # 1.11.0: Trust sets, Run value, Instance timer
        self.web.handlers.append(checklist.Phone(self.checklist, lambda key: char_for(key).name))     # 1.12.0
        self.web.extras.append(lambda key: {'chkRev': self.checklist.rev})
        self.web.handlers.append(self.run_value.phone(
            lambda key: ((char_for(key).payload or {}).get('counter') or {}), self._current_char_key))
        self.web.extras.extend([
            lambda key: self.trust_sets.extra_for(key, self.game_cmds.enabled()),
            lambda key: self.run_value.extra_for(key),
            lambda key: self.inst_timers.extra_for(key),
        ])
        self.web.extras.extend([lambda key: fight_phone.extra_for(char_for(key)),
                                lambda key: roe_phone.extra_for(char_for(key).name)])
        self.web.icon_png = self.icon_store.png
        self.web.get_inventory = self._web_inventory
        self.web.game_commands = self.game_cmds
        if not self.web.start():
            return False, self.web.error
        # Seed devices with what's already on screen, chat history included.
        for char in self.roster.ordered():
            if char.payload is not None:
                self._web_publish(char, chat=char.chat_history[-300:], battle=char.battle_history[-500:])
        return True, None

    def _web_send_command(self, command_text, char=None):
        return self.command_server.send_command(
            command_text, char=char or (self.roster.current.key if self.roster.chars else None))

    def _web_publish(self, char, chat=(), battle=()):
        """Hands devices `char`'s latest frame as its map shows it, plus
        any new chat and battle lines."""
        if self.web is None or char.payload is None:
            return
        payload = dict(self.roster.map_payload(char), chat=list(chat), battle=list(battle))
        on = self.game_cmds.enabled()
        quick = self.quick_use.rows(char.key, char.inventory) if on else []
        quick_sets = self.quick_sets.for_phone(char.key) if on else None
        styles = self.lockstyle_names.sets(char.key) if on else []
        self.web.publish(payload, char=char.key, meter=char.meter, chars=self.roster.summary(),
                         default_char=self.roster.current.key, inv_rev=char.inventory['rev'], quick=quick,
                         lockstyles=styles, exp=char.exp, currency=char.currency, quick_sets=quick_sets,
                         craft=webmarket.extra_for(char))

    def _table_icons(self):
        """Item icons for the Bazaar sales and AH listings tables, or None."""
        store = getattr(self, 'icon_store', None)
        return self.tk_icons if store is not None and store.available() else None

    def _web_inventory(self, char_key):
        """A character's bags for a device (called from a server thread)."""
        char = self.roster.chars.get(char_key)
        if char is None:
            return None
        store = char.inventory
        return {'rev': store['rev'], 'gil': store['gil'], 'bags': multi.inventory_bags(store),
                'temp': tempitems.items(store), 'mh': bool(store.get('mh'))}

    def _stop_web(self):
        if self.web is not None:
            self.web.stop()

    def _maps_folder_changed(self):
        if self.web is not None:
            self.web.maps_folder_changed()

    def _battle_style_changed(self):
        if self.web is not None:
            self.web.battle_colors = dict(self.battle_style.colors)

    def _chat_style_changed(self):
        if self.web is not None:
            self.web.chat_colors = dict(self.chat_style.colors)

    def _watch_changed_on_pc(self):
        if self.web is not None:
            self.web.state.bump_watch()

    def _current_char_key(self):
        return self.roster.current.key if self.roster.chars else None

    def _auto_sources(self, char_key):
        """Items to add to the auto lists: inventory, Counter, Treasure pool."""
        char = self.roster.chars.get(char_key) or self.roster.current
        items = []
        try:
            for bag in multi.inventory_bags(char.inventory):
                items.extend(bag['it'] or [])
        except Exception:
            pass
        return autoloot.item_sources(char.payload or {}, items)

    def _open_auto_lists(self, group):
        autoloot.open_window(self.root, self.auto_lists, group, self._current_char_key, self._auto_sources,
                             self.tk_icons if self.icon_store.available() else None, self._show_game_commands)

    def _worn_look(self, char_key=None):
        """What a character is wearing on head, body, hands, legs and feet
        (the addon's 'look'), or None."""
        char = self.roster.chars.get(char_key or self._current_char_key()) if self.roster.chars else None
        payload = char.payload if char is not None else None
        return payload.get('look') if isinstance(payload, dict) else None

    def _tellbook(self, char_key=None):
        """A character's tells (the character on screen by default)."""
        key = char_key or self._current_char_key() or 'solo'
        book = self.tellbooks.get(key)
        if book is None:
            book = self.tellbooks[key] = tells.TellBook()
        return book

    def _update_chat_badge(self):
        """The Chat tab shows how many tells came in that you haven't seen;
        opening the Chat tab counts as seeing them."""
        if not hasattr(self, 'group_frames'):
            return
        book = self._tellbook()
        if self._tab_key(self.notebook.select()) == 'chat' and book.unread:
            book.mark_read()
        label = next(l for g, l, _p in self.GROUPS if g == 'chat')
        n = book.unread
        text = '  %s (%d)  ' % (label, n) if n else '  %s  ' % label
        if self.notebook.tab(self.group_frames['chat'], 'text') != text:
            self.notebook.tab(self.group_frames['chat'], text=text)

    def _show_game_commands(self):
        if self.game_cmds_dialog is not None and self.game_cmds_dialog.winfo_exists():
            self.game_cmds_dialog.lift()
            return
        origin = self._origin()
        self.game_cmds_dialog = gamecmd.GameCommandsDialog(self.root, self.game_cmds)
        dialogs.place_over(self.game_cmds_dialog, origin)

    def _origin(self):
        """The window the player is using now (where a click came from): a
        pop-out or the main window. Dialogs open centred over it."""
        try:
            w = self.root.focus_get()
            return w.winfo_toplevel() if w is not None else self.root
        except (tk.TclError, KeyError):
            return self.root

    def _show_phone_dialog(self):
        if self.phone_dialog is not None and self.phone_dialog.winfo_exists():
            self.phone_dialog.lift()
            return
        origin = self._origin()
        self.phone_dialog = PhoneDialog(self.root, self)
        dialogs.place_over(self.phone_dialog, origin)

    def _offer_shortcut_once(self):
        """First launch of the .exe on a PC: offer a desktop shortcut, once.
        Running the .py (i.e. you, developing) never asks."""
        if not getattr(sys, 'frozen', False) or sys.platform != 'win32':
            return
        settings = load_viewer_settings()
        if settings.get('shortcutOffered'):
            return
        settings['shortcutOffered'] = True
        save_viewer_settings(settings)
        if os.path.exists(desktop_shortcut_path()):
            return
        if dialogs.ask_yes_no(self.root, 'Desktop shortcut',
                              'Add a MogWatch shortcut to your desktop?\n\n'
                              '(You can also do this later from Menu at the top right.)'):
            self._make_shortcut()

    def _start_update_check(self):
        def worker():
            release = None
            if mogwatch_update is not None and '/' in GITHUB_REPO:
                release = mogwatch_update.fetch_latest(GITHUB_REPO)
            if release is not None:
                if mogwatch_update.parse_version(release['tag']) > mogwatch_update.parse_version(MOGWATCH_VERSION):
                    self.queue.put(('update_available', release))
                return
            # Couldn't use the updater: fall back to the plain check.
            is_newer, latest_version, release_url = check_for_updates()
            if is_newer:
                self.queue.put(('update_available', {'tag': latest_version, 'url': release_url,
                                                     'notes': '', 'assets': {}}))
        threading.Thread(target=worker, daemon=True).start()

    def _addon_modules_source(self):
        """Where this MogWatch's copy of the addon's module files is: inside
        MogWatch.exe, or next to the script (the addon folder, or the repo's
        addons folder)."""
        if getattr(sys, 'frozen', False):
            return os.path.join(bundled_asset_dir(), 'addon_modules')
        here = app_dir()
        for folder in (os.path.join(here, 'modules'), os.path.join(here, os.pardir, 'addons', 'mogwatch', 'modules')):
            if os.path.isdir(folder):
                return os.path.normpath(folder)
        return None

    def _start_addon_repair(self):
        """Finishes an update from MogWatch 1.3.0, whose updater only
        replaced mogwatch.lua: the new mogwatch.lua waits in game until its
        module files are there. This MogWatch carries them and adds them to
        any addon folder whose mogwatch.lua is this version (the addon then
        reloads by itself). The folder comes from the waiting addon itself,
        a search of the drives, or the places MogWatch already knows
        (mogwatch_addonfix.py). Keeps checking for as long as MogWatch is
        open, and says so if a file can't be written."""
        if mogwatch_update is None:
            return
        source = self._addon_modules_source()
        modules = mogwatch_update.bundled_modules(source) if source else {}
        if not modules:
            return

        def worker():
            searched, next_search, told = [], 0.0, set()
            while not self.stop_event.is_set():
                known = ([load_viewer_settings().get('addonPath')] + mogwatch_update.windower_addon_dirs()
                         + self._addon_dir_candidates())
                if time.monotonic() >= next_search:
                    # only while no addon folder MogWatch knows is whole and
                    # up to date (then there's nothing to look for)
                    whole = any(f and not addonfix.check(f, MOGWATCH_VERSION) for f in known)
                    if not whole and not addonfix.waiting_folders():
                        try:
                            searched = addonfix.search_drives()
                        except Exception:
                            pass
                    next_search = time.monotonic() + ADDON_SEARCH_EVERY
                folders = addonfix.waiting_folders() + known + searched
                failed = []
                try:
                    fixed = mogwatch_update.repair_addon(folders, MOGWATCH_VERSION, modules, failed)
                except Exception:
                    fixed = []
                for folder, names in fixed:
                    self.queue.put(('status_text', 'Added the MogWatch addon\'s new files (%d) to %s. '
                                    'The addon starts by itself in a few seconds.' % (len(names), folder)))
                by_folder = {}
                for folder, name, why in failed:
                    by_folder.setdefault(folder, []).append((name, why))
                for folder, items in by_folder.items():
                    key = (folder, tuple(items))
                    if key not in told:      # once per problem, not every few seconds
                        told.add(key)
                        self.queue.put(('addon_repair_failed', (folder, items)))
                self.stop_event.wait(ADDON_REPAIR_EVERY)
        threading.Thread(target=worker, daemon=True).start()

    def _addon_repair_failed(self, value):
        """A file the waiting addon needs couldn't be written: say which, and
        what to do."""
        folder, items = value
        names = ', '.join('modules/%s (%s)' % (n, why) for n, why in items[:6])
        dialogs.show_error(self.root, 'MogWatch addon update',
                           'MogWatch couldn\'t add the addon\'s new files to\n%s\n\n%s\n\n'
                           'Close MogWatch and start it once with "Run as administrator", or unzip '
                           'MogWatch-Addon.zip from the MogWatch download page into Windower\'s addons '
                           'folder.' % (folder, names))

    def _counter_addon_dir(self, key):
        """The addon folder of `key`'s game (what it reports), or the saved one."""
        payload = getattr(self.roster.chars.get(key), 'payload', None) or {}
        path = payload.get('addonPath') if isinstance(payload.get('addonPath'), str) else None
        path = path or load_viewer_settings().get('addonPath')
        return path if path and os.path.isdir(path) else None

    def _remember_addon_path(self, payload):
        """Saves where the addon is, so a later update can find it even
        when it's not in one of the usual Windower folders."""
        path = payload.get('addonPath')
        if not isinstance(path, str) or not path or path == getattr(self, '_saved_addon_path', None):
            return
        self._saved_addon_path = path
        settings = load_viewer_settings()
        if settings.get('addonPath') != path:
            settings['addonPath'] = path
            save_viewer_settings(settings)

    def _can_self_update(self, release):
        """Only the packaged .exe updates itself (running the .py, you'd
        update the files yourself), and only when the release has both
        files with checksums."""
        return (getattr(sys, 'frozen', False) and sys.platform == 'win32'
                and mogwatch_update is not None and mogwatch_update.can_auto_install(release))

    def _on_update_available(self, release):
        self._release = release
        self._show_update_notice(release)
        if self._can_self_update(release):
            self._offer_update()

    def _offer_update(self):
        release = self._release
        if not self._can_self_update(release):
            webbrowser.open(release['url'])
            return
        if getattr(self, 'update_dialog', None) is not None and self.update_dialog.winfo_exists():
            self.update_dialog.lift()
            return
        origin = self._origin()
        self.update_dialog = UpdateDialog(self.root, self, release)
        dialogs.place_over(self.update_dialog, origin)

    def _show_update_notice(self, release):
        if getattr(self, '_update_notice', None) is not None:
            return
        notice = tk.Frame(self.content_area, bg=ACCENT)
        self._update_notice = notice
        existing_children = self.content_area.winfo_children()
        if existing_children:
            notice.pack(fill='x', pady=(0, 8), before=existing_children[0])
        else:
            notice.pack(fill='x', pady=(0, 8))
        action = 'click to install' if self._can_self_update(release) else 'click to download'
        label = tk.Label(
            notice, bg=ACCENT, fg=BG, font=(UI_FONT, 9, 'bold'),
            text='MogWatch %s is available (you have %s) -- %s' % (
                release['tag'], MOGWATCH_VERSION, action),
            cursor='hand2', wraplength=fontsize.px(300), justify='left')
        label.pack(fill='x', padx=8, pady=6)
        label.bind('<Button-1>', lambda e: self._offer_update())

    def _addon_dir_candidates(self):
        """Where Windower's addons\\mogwatch folder usually is."""
        found = []
        for drive in [d + ':\\' for d in 'CDEFGH' if os.path.isdir(d + ':\\')]:
            for program_files in ('Program Files (x86)', 'Program Files', 'Games', ''):
                for windower in ('Windower', 'Windower4', 'Windower 4'):
                    found.append(os.path.join(drive, program_files, windower, 'addons', 'mogwatch'))
        # MogWatch.exe living inside addons\mogwatch\dist, as when built there
        found.append(os.path.dirname(app_dir()))
        return found

    def _set_window_icon(self, root):
        # mogwatch.ico either sits next to the plain script, or (once
        # packaged) is bundled INTO the .exe via --add-data and extracted
        # to a temp folder at runtime -- bundled_asset_dir() resolves
        # correctly for both. iconbitmap with a .ico is Windows-specific;
        # harmless no-op (caught) on any other platform or if missing.
        icon_path = os.path.join(bundled_asset_dir(), 'mogwatch.ico')
        try:
            root.iconbitmap(icon_path)
        except tk.TclError:
            pass

    def _setup_style(self):
        apply_theme(self.root)
        popups.install(self.root)      # lists and menus open by their box (mogwatch_popups.py)

    def _panel(self, title):
        outer = tk.Frame(self.content_area, bg=BG)
        outer.pack(fill='x', pady=8)
        card = tk.Frame(outer, bg=PANEL_BG, highlightbackground=PANEL_BORDER,
                         highlightthickness=1)
        card.pack(fill='both', expand=True)
        ttk.Label(card, text=title, style='Muted.TLabel',
                  font=(UI_FONT, 9, 'bold')).pack(anchor='w', padx=10, pady=(8, 0))
        return card

    def _reset_exp(self, char_key=None):
        char = self.roster.chars.get(char_key) or self.roster.current
        if char.exp is not None:
            char.exp.reset()
        view = self._target('exp')
        if view is not None and char is self.roster.current:
            view.refresh(force=True)
        if self.web is not None and char.payload is not None:
            self._web_publish(char)

    def _reset_meter(self, char_key=None):
        char = self.roster.chars.get(char_key) or self.roster.current
        char.meter.reset()
        view = self._target('meter')
        if view is not None and char is self.roster.current:
            view.refresh(force=True)

    # -- Docking and popping out ------------------------------------------
    #
    # Tk can't move a widget between windows, so popping out builds a fresh
    # view in a new window and docking back builds a fresh one in the
    # dashboard. Nothing is lost: the map reloads its saved state from
    # disk, the chat gets the app's history, and every view is immediately
    # fed the latest status payload.

    VIEW_TITLES = {
        'map': ('Map', '640x760'),
        'counter': ('Counter', '480x620'),
        'chat': ('Chat Log', '520x440'),
        'battle': ('Battle Log', '620x520'),
        'meter': ('Damage Meter', '800x360'),
        'exp': ('EXP Tracker', '520x370'),
        'roe': ('Records of Eminence', '640x680'),
        'checklist': ('Checklist', '640x700'),
        'currency': ('Currency', '540x560'),
        'timers': ('Timers', '480x360'),
        'party': ('Party', '560x240'),
        'player': ('Player', '400x640'),
        'target': ('Target', '380x300'),
        'healer': ('Healer', '720x420'),
        'treasure': ('Treasure Pool', '460x520'),
        'inventory': ('Inventory', '700x560'),
        'tells': ('Tells', '600x460'),
        'quickuse': ('Quick Use', '440x420'),
        'synthlog': ('Synth Log', '700x480'),
        'craftskills': ('Craft Skills', '560x400'),
        'recipes': ('Recipes', '660x620'),
        'bazaar': ('Bazaar Sales', '700x460'),
        'ahlist': ('AH Listings', '720x460'),
    }

    def _build_view(self, key, parent, docked):
        if key == 'map':
            view = MapView(parent)
            view.on_watch_change = self._watch_changed_on_pc
            view.on_maps_folder_change = self._maps_folder_changed
            widescan.attach(view, self.game_cmds, self._current_char_key, self._show_game_commands)
            partymap.attach(view, self.game_cmds, self._current_char_key, self._show_game_commands)
            mapaggro.install(view, load_viewer_settings, save_viewer_settings)
            mappins.install(view, self.map_pins)
            mapkey.install(view, load_viewer_settings, save_viewer_settings)     # last: folds every key line
            return view
        if key == 'counter':
            view = CounterView(parent, self.command_target)
            view.icon_for = lambda item_id: self.tk_icons.get(item_id, countericons.SIZE)
            view.synth_book_for = lambda: self.roster.current.synth      # Lost in Synths (mogwatch_synthlog.py)
            view.item_menu_extra = lambda menu, i, n, report=None: self._auto_menu(view, menu, i, n, report)
            return view
        if key == 'synthlog':
            return synthlog.SynthLogView(parent, lambda: self.roster.current.synth, self._table_icons())
        if key == 'craftskills':
            return craftskills.CraftSkillsView(parent, lambda: self.roster.current.crafts)
        if key == 'recipes':
            return recipes.RecipeView(parent, self.game_cmds, self._current_char_key, self._show_game_commands,
                                      lambda line, char: self.command_server.send_command(line, char=char),
                                      lambda: self.roster.current.payload, self._table_icons())
        if key == 'bazaar':
            return bazaarlog.BazaarView(parent, lambda: self.roster.current.bazaar, self._table_icons(),
                                        lambda: self.roster.current.inventory,
                                        bazaarprice.Actions(self.game_cmds, self._current_char_key))
        if key == 'ahlist':
            return ahlistings.AhListingsView(parent, lambda: self.roster.current.ah, lambda: self.roster.current.name,
                                             self._table_icons())
        if key == 'chat':
            view = ChatView(parent, history=self.chat_history, style=self.chat_style, time_style=self.time_style,
                            names=self.player_names)
            bar = gamecmd.ChatSendBar(view, self.game_cmds, self._current_char_key, self._show_game_commands)
            bar.pack(side='bottom', fill='x', padx=10, pady=(0, 8), before=view.pack_slaves()[0])
            tells.add_reply(bar, self._tellbook)
            tells.tell_on_name_click(view, bar)
            return view
        if key == 'tells':
            return tells.TellsView(parent, self._tellbook, self.game_cmds, self._current_char_key,
                                   self._show_game_commands, on_read=self._update_chat_badge)
        if key == 'quickuse':
            return quickuse.QuickUseView(parent, self.quick_use, self.game_cmds, self._current_char_key,
                                         lambda: self.roster.current.inventory, self._show_game_commands,
                                         self._table_icons())
        if key == 'party':
            view = PartyView(parent, auto_size=not docked, title=None if docked else 'PARTY',
                             stretch=not docked)
            gamecmd.attach_invite_banner(view, self.game_cmds, self._current_char_key, self._show_game_commands)
            partytarget.attach_party_target(view, self.game_cmds, self._current_char_key)
            # Trust sets (1.11.0): in the Party tab's own row of page buttons (no
            # taller page); a popped-out party window has them above the list.
            row = self.sub_buttons['party'].master if docked and 'party' in self.sub_buttons else None
            if row is None:
                trustsets.attach(view, self.game_cmds, self.trust_sets, self._current_char_key,
                                 self._show_game_commands)
            elif getattr(self, '_trust_bar', None) is None or not self._trust_bar.winfo_exists():
                self._trust_bar = trustsets.attach_row(row, self.game_cmds, self.trust_sets, self._current_char_key,
                                                       self._show_game_commands)
            return view
        if key == 'player':
            return PlayerView(parent, on_popout=(lambda: self._toggle_popout('player')) if docked else None)
        if key == 'target':
            view = TargetView(parent, on_popout=(lambda: self._toggle_popout('target')) if docked else None)
            targetinfo.attach(view, {'PANEL_BG': PANEL_BG, 'MUTED': MUTED, 'TEXT': TEXT})
            return view
        if key == 'battle':
            return BattleView(parent, self.battle_history, self.battle_style, self.time_style, self.player_names)
        if key == 'meter':
            return MeterView(parent, self.meter, self._reset_meter)
        if key == 'timers':
            return TimersView(parent)
        if key == 'exp':
            return exp_page.ExpView(parent, lambda: self.roster.current.exp, self._reset_exp)
        if key == 'currency':
            return currency.CurrencyView(parent, lambda: self.roster.current.currency)
        if key == 'checklist':      # 1.12.0 (mogwatch_checklist.py)
            return checklist.ChecklistView(parent, self.checklist,
                                           lambda: self.roster.current.name if self.roster.chars else None)
        if key == 'roe':
            return roe.RoeView(parent, self.game_cmds, self._current_char_key, self._show_game_commands,
                               lambda: self.roster.current.payload, self.roe_book)
        if key == 'healer':
            return HealerView(parent)
        if key == 'treasure':
            view = TreasureView(parent)
            view.icon_for = lambda item_id: self.tk_icons.get(item_id, 32)
            lotpass.attach(view, self.game_cmds, self._current_char_key, self._show_game_commands,
                           lambda: self.roster.current.name)
            ahprice.attach_treasure(view, self.game_cmds)      # AH Price next to Lot and Pass
            autoloot.add_button(view, self.auto_lists, 'loot', lambda: self._open_auto_lists('loot'),
                                self._current_char_key).pack(fill='x', padx=10, pady=(0, 6), before=view.canvas)
            view.item_menu_extra = lambda menu, i, n, report=None: self._auto_menu(view, menu, i, n, report)
            return view
        if key == 'inventory':
            view = InventoryView(parent, lambda: self.roster.current.inventory, game_cmds=self.game_cmds,
                                 current_char=self._current_char_key, open_settings=self._show_game_commands,
                                 quick_use=self.quick_use, lockstyle_names=self.lockstyle_names,
                                 icons=self.tk_icons if self.icon_store.available() else None)
            head = view.gil_label.master
            autoloot.add_button(view, self.auto_lists, 'toss', lambda: self._open_auto_lists('toss'),
                                self._current_char_key).pack(fill='x', padx=10, pady=(0, 6), after=head)
            view.item_menu_extra = lambda menu, i, n, report=None: self._auto_menu(view, menu, i, n, report)
            return view
        raise KeyError(key)

    def _auto_menu(self, view, menu, item_id, name, report=None):
        """Add to / take off the auto loot, pass and toss lists, on an item's
        click menu in the Counter, Treasure pool and Inventory (1.10.0)."""
        return autoloot.add_menu_items(menu, view, self.auto_lists, self._current_char_key(), item_id, name, report)

    def _clear_slot(self, key):
        for child in self.slots[key].winfo_children():
            child.destroy()

    def _dock(self, key):
        popout = self.popouts.pop(key, None)
        if popout is not None and popout.winfo_exists():
            popout.destroy()
        self._clear_slot(key)
        view = self._build_view(key, self.slots[key], docked=True)
        view.pack(fill='both', expand=True)
        self.views[key] = view
        self._feed_latest(key)
        self._update_popout_button()
        self.layouts.changed()

    def _pop_out(self, key):
        self._clear_slot(key)
        self.views[key] = None
        name, geometry = self.VIEW_TITLES[key]
        placeholder = tk.Frame(self.slots[key], bg=BG)
        placeholder.pack(fill='both', expand=True, pady=12)
        tk.Label(placeholder, text='%s is in its own window.' % name, bg=BG, fg=MUTED,
                 font=(UI_FONT, 10)).pack(pady=(8 if key in ('player', 'target') else 60, 6))
        ttk.Button(placeholder, text='Bring it back here',
                   command=lambda: self._dock(key)).pack()
        self.popouts[key] = PopoutWindow(
            self.root, 'MogWatch - %s' % name, geometry,
            lambda parent: self._build_view(key, parent, docked=False),
            on_close=lambda: self._dock(key), scroll=key in ('player', 'target'))
        self._feed_latest(key)
        self._update_popout_button()
        self.layouts.watch(self.popouts[key])

    def _toggle_popout(self, key):
        popout = self.popouts.get(key)
        if popout is not None and popout.winfo_exists():
            self._dock(key)
        else:
            self._pop_out(key)

    # The same five groups as the phone and tablet page. Stats is in the
    # Player panel on the PC, so Party has the party list and healer view.
    GROUPS = (('map', 'Map', ('map',)),
              ('party', 'Party', ('party', 'healer')),
              ('battle', 'Battle', ('battle', 'meter', 'exp', 'timers')),
              ('loot', 'Loot', ('treasure', 'counter', 'inventory', 'quickuse')),
              ('roe', 'RoE', ('roe', 'currency', 'checklist')),
              ('chat', 'Chat', ('chat', 'tells')),
              ('craft', 'Craft', ('synthlog', 'craftskills', 'recipes')),
              ('market', 'Market', ('bazaar', 'ahlist')))
    PAGE_LABELS = {'map': 'Map', 'party': 'Party list', 'healer': 'Healer view', 'battle': 'Battle log', 'meter': 'Damage meter',
                   'timers': 'Recast timers', 'treasure': 'Treasure pool', 'counter': 'Counter',
                   'inventory': 'Inventory', 'quickuse': 'Quick use', 'chat': 'Chat', 'tells': 'Tells',
                   'exp': 'EXP', 'roe': 'Records of Eminence', 'currency': 'Currency', 'checklist': 'Checklist',
                   'synthlog': 'Synth log', 'craftskills': 'Craft skills', 'recipes': 'Recipes',
                   'bazaar': 'Bazaar sales', 'ahlist': 'AH listings'}
    TAB_KEYS = tuple(k for _g, _l, pages in GROUPS for k in pages)
    TAB_LABELS = tuple(zip(TAB_KEYS, map(PAGE_LABELS.get, TAB_KEYS)))
    GROUP_KEYS = tuple(g for g, _l, _p in GROUPS)

    @classmethod
    def group_of(cls, key):
        for group, _label, pages in cls.GROUPS:
            if key in pages:
                return group
        return None

    def _show_in_group(self, group, key):
        """Makes `key` the page showing in its group (without switching group)."""
        pages = [p for g, _l, ps in self.GROUPS if g == group for p in ps]
        for p in pages:
            if p == key:
                self.slots[p].pack(fill='both', expand=True)
            else:
                self.slots[p].pack_forget()
            b = self.sub_buttons.get(p)
            if b is not None:
                b.config(bg=GOLD if p == key else BUTTON_BG, fg=BG if p == key else MUTED)
        self._group_page[group] = key

    def show_page(self, key):
        """Opens a page: its group's tab, then the page within it. Each
        group remembers its page, here and next time MogWatch starts."""
        group = self.group_of(key)
        if group is None:
            return
        self._show_in_group(group, key)
        self.notebook.select(self.group_frames[group])
        settings = load_viewer_settings()
        if settings.get('groupPages', {}).get(group) != key:
            pages = dict(settings.get('groupPages') or {})
            pages[group] = key
            settings['groupPages'] = pages
            save_viewer_settings(settings)
        self._update_popout_button()

    def _tab_key(self, tab_id):
        """The group whose tab this is."""
        for group, frame in self.group_frames.items():
            if str(frame) == str(tab_id):
                return group
        return None

    def _apply_tab_order(self):
        order = load_viewer_settings().get('groupOrder')
        if not isinstance(order, list):
            return
        keys = [k for k in order if k in self.GROUP_KEYS]
        keys += [k for k in self.GROUP_KEYS if k not in keys]
        for position, key in enumerate(keys):
            self.notebook.insert(position, self.group_frames[key])

    def _tab_under(self, x, y):
        if 'label' not in str(self.notebook.identify(x, y)) and 'tab' not in str(self.notebook.identify(x, y)):
            return None
        try:
            return self.notebook.index('@%d,%d' % (x, y))
        except tk.TclError:
            return None

    def _tab_press(self, event):
        index = self._tab_under(event.x, event.y)
        self._drag_tab = self.notebook.tabs()[index] if index is not None else None
        self._drag_moved = False

    def _tab_drag(self, event):
        if self._drag_tab is None or self._tab_key(self._drag_tab) is None:
            return   # the Home tab stays where it is
        target = self._tab_under(event.x, event.y)
        if target is None or self._tab_key(self.notebook.tabs()[target]) is None:
            return   # and nothing goes in front of it
        if target != self.notebook.index(self._drag_tab):
            self.notebook.insert(target, self._drag_tab)
            self.notebook.config(cursor='fleur')
            self._drag_moved = True

    def _tab_release(self, event):
        if self._drag_tab is not None and self._drag_moved:
            settings = load_viewer_settings()
            settings['groupOrder'] = [self._tab_key(t) for t in self.notebook.tabs() if self._tab_key(t)]
            save_viewer_settings(settings)
        self._drag_tab = None
        self.notebook.config(cursor='')

    def _current_tab(self):
        """The page on screen: the selected group's page."""
        group = self._tab_key(self.notebook.select())
        return self._group_page.get(group, 'map') if group else 'map'

    def _update_popout_button(self):
        if not hasattr(self, 'popout_btn'):
            return
        out = self.popouts.get(self._current_tab()) is not None
        self.popout_btn.config(text='⇲ Dock' if out else '⇱ Pop out')

    def _target(self, key):
        """Whichever copy of a view is live: docked, or in its pop-out."""
        popout = self.popouts.get(key)
        if popout is not None and popout.winfo_exists():
            return popout.view
        return self.views.get(key)

    def _feed(self, key, payload):
        view = self._target(key)
        if view is None:
            return
        if key == 'counter':
            if 'counter' in payload:
                view.update_payload(payload.get('counter') or {})
        else:
            view.update_payload(payload)

    def _feed_latest(self, key):
        if self._last_payload is not None:
            # chat lines in the last payload are already in the history the
            # new view was built with -- don't add them twice.
            payload = self._last_payload
            if key == 'map':
                payload = self.roster.map_payload() or payload
            self._feed(key, dict(payload, chat=[], battle=[]))

    # Older names, kept so the rest of the code (and tests) can still ask
    # for "the map window" etc. -- they return whichever copy is live.
    map_window = property(lambda self: self._target('map'))
    name_var = property(lambda self: self._target('player').name_var)
    chat_window = property(lambda self: self._target('chat'))
    party_window = property(lambda self: self._target('party'))
    counter_window = property(lambda self: self._target('counter'))

    def open_map(self):
        self._pop_out('map') if 'map' not in self.popouts else self.popouts['map'].lift()

    def open_chat(self):
        self._pop_out('chat') if 'chat' not in self.popouts else self.popouts['chat'].lift()

    def open_party(self):
        self._pop_out('party') if 'party' not in self.popouts else self.popouts['party'].lift()

    def open_counter(self):
        self._pop_out('counter') if 'counter' not in self.popouts else self.popouts['counter'].lift()

    def poll_queue(self):
        # A backlog (after a window was dragged) is drawn a slice at a time,
        # so the window answers between slices.
        stop = time.monotonic() + 0.04
        try:
            while time.monotonic() < stop:
                kind, value = self.queue.get_nowait()
                try:
                    if kind == 'status_text':
                        self.status_var.set(value)
                    elif kind == 'payload':
                        self.apply_payload(value)
                    elif kind == 'update_available':
                        self._on_update_available(value)
                    elif kind == 'addon_repair_failed':
                        self._addon_repair_failed(value)
                    elif kind == 'meter_reset':
                        self._reset_meter(value)
                    elif kind == 'exp_reset':
                        self._reset_exp(value)
                    elif kind == 'watch_names':
                        view = self._target('map')
                        if view is not None:
                            view._set_watch_names(value)
                except Exception:
                    # Whatever this was, don't let it kill the polling loop
                    # permanently -- that used to happen silently (the
                    # `self.root.after(...)` reschedule below would simply
                    # never run again), which looked exactly like "nothing
                    # is updating anymore" with no error visible anywhere.
                    import traceback
                    traceback.print_exc()
                    self.status_var.set(
                        'Error applying an update (see console) -- still listening.')
        except queue.Empty:
            self.root.after(50, self.poll_queue)
            return
        self.root.after(1, self.poll_queue)

    # Older names for the character on screen's data, used by the views.
    chat_history = property(lambda self: self.roster.current.chat_history)
    battle_history = property(lambda self: self.roster.current.battle_history)
    meter = property(lambda self: self.roster.current.meter)

    def apply_payload(self, payload):
        """Files a status frame under its character. The screen shows one
        character at a time; the others keep collecting in the background."""
        char, new = self.roster.add(payload)
        self._remember_addon_path(payload)
        if isinstance(payload.get('ffxiPath'), str) and payload['ffxiPath']:
            self._ffxi_path = payload['ffxiPath']
        self.game_cmds.feed(char.key, payload.get('gameCmd'))
        self.auto_lists.feed(char.key, payload.get('autoLoot'))
        self.trust_sets.feed(char.key, payload.get('tru'))          # the trusts you know (1.11.0)
        self.trust_sets.feed_out(char.key, payload.get('tro'))      # and the ones out now
        self.inst_timers.feed(char.key, payload.get('itm'))         # time left in an instance (1.11.0)
        if payload.get('chk'):      # quest/mission log, key items, spells for the Checklist (1.12.0)
            self.checklist.feed(payload.get('charName') or getattr(char, 'name', ''), payload.get('chk'))
        if payload.get('lh') and getattr(self, 'live_hits', None) is not None:     # Live hits (1.10.0)
            self.live_hits.feed(payload.get('charName') or getattr(char, 'name', ''), payload.get('lh'))
        if payload.get('perf'):         # slow updates: Menu > Slow updates, not the game's chat log
            self.slow_notes.feed(payload.get('charName') or getattr(char, 'name', ''), payload.get('perf'))
        if self._tellbook(char.key).feed(payload.get('chat'), count_unread=True):
            self._update_chat_badge()
        gone = self.roster.prune()
        if gone and self.web is not None:
            self.web.forget(gone)
        current = self.roster.current
        if new or gone:
            self._refresh_char_bar()
            if gone and current.payload is not None and char is not current:
                self._show_character()
        if char is current:
            self._show_payload(payload)
        elif current.payload is not None and char.zone_id is not None and char.zone_id == current.zone_id:
            # another of your characters moved in the same zone: redraw the shared map
            self._feed('map', dict(self.roster.map_payload(), chat=[], battle=[]))
        if self.web is not None:
            self._web_publish(char, chat=payload.get('chat') or [], battle=payload.get('battle') or [])
            for other in self.roster.others_in_zone(char):
                self._web_publish(other)
        self.status_var.set('Receiving status updates on UDP %d' % self.port
                            + ('  ·  %d characters' % len(self.roster.chars) if self.roster.multi else ''))

    # -- Characters (multi-box) ----------------------------------------------

    def _refresh_char_bar(self):
        chars = self.roster.ordered()
        sig = tuple((c.key, c.name) for c in chars)
        if sig == self._char_bar_sig:
            self.char_var.set(self.roster.selected or '')
            return
        self._char_bar_sig = sig
        for child in self.char_bar.winfo_children():
            child.destroy()
        if len(chars) < 2:
            self.char_bar.pack_forget()
            return
        tk.Label(self.char_bar, text='CHARACTERS', bg=BG, fg=MUTED,
                 font=(UI_FONT, 9, 'bold')).pack(side='left', padx=(0, 8))
        for c in chars:
            tk.Radiobutton(
                self.char_bar, text='  %s  ' % (c.name or '?'), value=c.key, variable=self.char_var,
                indicatoron=False, command=lambda k=c.key: self.select_character(k),
                bg=PANEL_BG, fg=TEXT, selectcolor=GOLD, activebackground=PANEL_BG, activeforeground=GOLD_LIGHT,
                font=(UI_FONT, 10), relief='flat', bd=0, padx=6, pady=3, cursor='hand2',
                highlightthickness=0).pack(side='left', padx=(0, 4))
        self.char_var.set(self.roster.selected or '')
        if not self.char_bar.winfo_ismapped():
            self.char_bar.pack(fill='x', padx=12, pady=(8, 0), before=self._body)

    def select_character(self, key):
        """Shows another of your characters: its own party, target, chat,
        battle log, meter, timers and counter, and the map from where it is."""
        if not self.roster.select(key):
            return
        self.char_var.set(key)
        self._show_character()
        if self.web is not None:
            self.web.default_char = key

    def _show_character(self):
        current = self.roster.current
        self.char_var.set(self.roster.selected or '')
        for key in ('chat', 'battle', 'meter', 'counter', 'party', 'timers', 'healer', 'treasure', 'inventory',
                    'tells', 'quickuse', 'exp', 'roe', 'currency', 'checklist', 'synthlog', 'craftskills', 'recipes',
                    'bazaar', 'ahlist'):
            self._rebuild_view(key)
        self._update_chat_badge()
        self.front.rebuild()
        if current.payload is not None:
            self._show_payload(dict(current.payload, chat=[], battle=[]))

    def _rebuild_view(self, key):
        """Builds a view again for the character now on screen, docked or
        in its pop-out window."""
        popout = self.popouts.get(key)
        if popout is not None and popout.winfo_exists():
            popout.view.destroy()
            popout.view = self._build_view(key, popout, docked=False)
            popout.view.pack(fill='both', expand=True)
        elif self.views.get(key) is not None:
            self._clear_slot(key)
            view = self._build_view(key, self.slots[key], docked=True)
            view.pack(fill='both', expand=True)
            self.views[key] = view

    def _show_payload(self, payload):
        """Puts the character on screen's frame everywhere: the sidebar,
        target, and every view (the map gets your other characters too)."""

        # (chat and battle lines were filed under the character by the roster)
        self._last_payload = payload
        itemnames.note_payload(payload)     # where Windower's item list is (recipes, AH price)
        # Counter is merged into mogwatch.lua, so its state rides this same
        # payload; _feed routes each part to whichever copy of each view
        # (docked or popped out) is live.
        for key in ('player', 'target', 'party', 'counter', 'chat', 'battle', 'meter', 'timers', 'healer', 'treasure',
                    'exp', 'roe', 'currency', 'checklist', 'synthlog', 'craftskills', 'recipes', 'bazaar', 'ahlist'):
            self._feed(key, payload)
        map_payload = self.roster.map_payload()
        self._feed('map', dict(map_payload, chat=[], battle=[]) if map_payload is not None else payload)
        self.front.feed(payload, map_payload)
        self.side_party.feed(payload)

    def on_close(self):
        self.side_party.app_closing()
        self.checklist.flush()
        self.stop_event.set()
        self.command_server.stop()
        self._stop_web()
        self.root.destroy()


def main():
    if sys.argv[1:2] == [padhelper.FLAG]:     # Menu > FFXI config's helper: no window
        sys.exit(padhelper.run(sys.argv[2] if len(sys.argv) > 2 else ''))
    parser = argparse.ArgumentParser(description='MogWatch Windows Viewer')
    parser.add_argument('--port', type=int, default=8099,
                         help='UDP port to listen on (must match //mogwatch '
                              'port on the addon side). Default 8099.')
    parser.add_argument('--after-update', type=int, default=None, help=argparse.SUPPRESS)
    parser.add_argument('--after-restart', type=int, default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.after_update and mogwatch_update is not None:
        # Started by the updater: let the old copy close (and free its
        # ports) first, then tidy up its renamed .exe.
        mogwatch_update.wait_for_exit(args.after_update)
    if args.after_restart and mogwatch_update is not None:
        mogwatch_update.wait_for_exit(args.after_restart)   # restarted for a new font size: let the old one close
    if getattr(sys, 'frozen', False) and mogwatch_update is not None:
        threading.Thread(target=mogwatch_update.cleanup_old, args=(sys.executable,), daemon=True).start()

    root = tk.Tk()
    fontsize.apply(root, load_viewer_settings)   # Menu > Font size: before any window or font is made
    app = ViewerApp(root, args.port)
    if args.after_update:
        app.status_var.set('Updated to MogWatch %s.' % MOGWATCH_VERSION)
    root.mainloop()


if __name__ == '__main__':
    main()
