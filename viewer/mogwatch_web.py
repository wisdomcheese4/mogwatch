"""
MogWatch for phones and tablets
-------------------------------
A small web server inside the MogWatch viewer. When it's switched on
(Menu > Phone & tablet), any phone, tablet or browser on the same home
network can open http://<this PC>:<port>/ and get the MogWatch dashboard
-- player, target, party, map with pinch-to-zoom, counter and chat.

Nothing here talks to the internet. The page is mogwatch_web.html plus its
game commands script mogwatch_web_cmds.js, bundled next to the viewer (or
inside the .exe).

Security, briefly:
  * A device has to pair once with the 6-digit code shown on the PC (or by
    scanning the QR code, which carries that code). Pairing hands the
    device a long random key; every other request must carry that key.
  * Wrong codes are rate-limited, and "New code" on the PC changes both
    the code and the key, which signs every paired device out.
  * Devices can only do what the PC window can: counter buttons and the
    map watch list. Commands are built here from a fixed list -- a device
    can never send arbitrary text into the game.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import mogwatch_favorites as favorites
try:
    import mogwatch_roecatalog as roecatalog     # RoE catalog by category (1.6.0)
    import mogwatch_roefiling  # noqa: F401     # ...tidied: limited-time first, Vanabout, the rest filed
except ImportError:  # pragma: no cover
    roecatalog = None

import mogwatch_tailscale as tailscale           # 1.12.0: home network only, plus Tailscale if allowed
import mogwatch_mapparts as mapparts               # 1.12.0: Riverne #B01's picture in two parts
try:
    import mogwatch_healer as healer
except ImportError:  # pragma: no cover
    healer = None

DEFAULT_WEB_PORT = 8100
CHAT_KEEP = 300                 # chat lines kept for devices that join late
BATTLE_KEEP = 500               # battle log lines kept for devices
PAIR_FAILS_PER_MINUTE = 5       # wrong pairing codes allowed per minute, total
LONG_POLL_SECONDS = 15
LIVE_TIMEOUT = 5.0              # no game data for this long = "waiting for game"

# Counter commands a device may trigger. Names typed on the device are
# checked against SAFE_NAME before they go anywhere near the game.
SAFE_NAME = re.compile(r"^[A-Za-z0-9 '\-.:,()&+#!?]{1,60}$")
AUTO_KEYS = ('drop', 'personal', 'gil')


def lan_addresses():
    """This PC's addresses on the home network, best guess first."""
    found = []
    try:
        # Picks the interface the PC would use to reach the internet. A UDP
        # "connect" sends nothing; it only asks Windows for a route.
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('10.255.255.255', 1))
            found.append(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        for addr in socket.gethostbyname_ex(socket.gethostname())[2]:
            if addr not in found:
                found.append(addr)
    except OSError:
        pass
    private = [a for a in found if a.startswith(('192.168.', '10.')) or
               re.match(r'^172\.(1[6-9]|2\d|3[01])\.', a)]
    return private or [a for a in found if not a.startswith('127.')] or ['127.0.0.1']


class WebState:
    """What devices see: the latest game data plus recent chat. Written by
    the viewer's Tk thread, read by the server's request threads."""

    def __init__(self):
        self.cond = threading.Condition()
        self.seq = 0
        self.payload = None
        self.counter = None
        self.received_at = 0.0
        self.chat = []          # [{'id': n, ...line}]
        self.chat_id = 0
        self.battle = []        # [{'id': n, ...line}]
        self.battle_id = 0
        self.watch_rev = 0
        self.extra = {}         # derived values (auto-selected map, per-dot floor)

    def publish(self, payload, extra):
        with self.cond:
            body = {k: v for k, v in payload.items() if k not in ('chat', 'counter', 'battle')}
            self.payload = body
            if isinstance(payload.get('counter'), dict):
                self.counter = payload['counter']
            for line in payload.get('chat') or []:
                if isinstance(line, dict):
                    self.chat_id += 1
                    self.chat.append(dict(line, id=self.chat_id))
            del self.chat[:-CHAT_KEEP]
            for line in payload.get('battle') or []:
                if isinstance(line, dict):
                    self.battle_id += 1
                    self.battle.append(dict(line, id=self.battle_id))
            del self.battle[:-BATTLE_KEEP]
            self.extra = extra
            self.received_at = time.time()
            self.seq += 1
            self.cond.notify_all()

    def bump_watch(self):
        with self.cond:
            self.watch_rev += 1
            self.seq += 1
            self.cond.notify_all()

    def snapshot(self, since_seq, since_chat, wait, since_battle=0):
        with self.cond:
            if wait and self.seq <= since_seq:
                self.cond.wait(LONG_POLL_SECONDS)
            chat = [c for c in self.chat if c['id'] > since_chat]
            # A device that's been away longer than the kept history starts over.
            reset = bool(self.chat) and since_chat > 0 and self.chat[0]['id'] > since_chat + 1
            battle = [b for b in self.battle if b['id'] > since_battle]
            battle_reset = bool(self.battle) and since_battle > 0 and self.battle[0]['id'] > since_battle + 1
            return {
                'seq': self.seq,
                'live': self.payload is not None and time.time() - self.received_at < LIVE_TIMEOUT,
                'payload': self.payload,
                'counter': self.counter,
                'chat': chat,
                'chatReset': reset,
                'chatId': self.chat_id,
                'battle': battle,
                'battleReset': battle_reset,
                'battleId': self.battle_id,
                'watchRev': self.watch_rev,
                'extra': self.extra,
            }


class WebServer:
    """Owns the HTTP server thread. `viewer` is the mogwatch_viewer module
    (for its map, calibration and watch-list helpers); `send_command` sends
    a line into the game; `on_watch_change(names)` is called (from a server
    thread) after a device edits the watch list."""

    def __init__(self, viewer, port, settings, save_settings, send_command, on_watch_change):
        self.viewer = viewer
        self.port = port
        self.settings = settings
        self.save_settings = save_settings
        self.send_command = send_command
        self.on_watch_change = on_watch_change
        self.states = {}            # character key -> WebState (one per character when multi-boxing)
        self.default_char = None    # the character the PC is showing: what a device gets by default
        self.chars = []             # [{key, name, job, zone}] for the device's character switcher
        self._blank = WebState()
        self.httpd = None
        self.thread = None
        self.error = None
        self._fail_times = []
        self._lock = threading.Lock()
        self._maps_cache = None     # (zone_key, zone_id, result)
        self.chat_colors = {}       # the PC's chat colors, passed on to devices
        self.battle_colors = {}     # the PC's battle log colors
        self.on_meter_reset = None  # called (from a server thread) with a character key when a device resets its meter
        self.on_exp_reset = None    # the same for the EXP tracker's Reset (mogwatch_exp.py)
        self.on_currency_refresh = None     # a Currency page opened: ask for the lists (mogwatch_currencymenu.py)
        self.market = None                  # AH price, recipes, bag counts, AH listings (mogwatch_webmarket.py)
        self.handlers = []                  # more pages' requests: objects with get(path, q) / post(path, body)
        self.extras = []                    # more per-frame data: fn(char key) -> dict (1.8.0)
        self.roe_book = None        # Records of Eminence objective names (mogwatch_roe.ObjectiveBook)
        self.icon_png = None        # fn(item id) -> PNG bytes or None: item icons (mogwatch_icons.py)
        self.get_inventory = None   # character key -> {'rev', 'gil', 'bags': [...]} (or None)
        self.tailscale = False      # also answer Tailscale addresses (Menu > Phone & tablet..., mogwatch_tailscale.py)
        self.game_commands = None   # mogwatch_gamecmd.GameCommands: chat, equip, use, invites, lockstyle, target, quick use
        self._map_paths = {}        # map id -> image path (only files from the Maps folder)
        self._ensure_secrets()

    # -- Pairing secrets ---------------------------------------------------

    def _ensure_secrets(self):
        changed = False
        if not re.match(r'^\d{6}$', str(self.settings.get('webCode', ''))):
            self.settings['webCode'] = '%06d' % secrets.randbelow(1000000)
            changed = True
        if len(str(self.settings.get('webKey', ''))) < 32:
            self.settings['webKey'] = secrets.token_hex(24)
            changed = True
        if changed:
            self.save_settings(self.settings)

    @property
    def state(self):
        """The state of the character the PC is showing."""
        return self.states.get(self.default_char) or next(iter(self.states.values()), self._blank)

    def state_for(self, char):
        return self.states.get(char) if char in self.states else self.state

    def all_states(self):
        return list(self.states.values()) or [self._blank]

    def forget(self, keys):
        """Characters that went away (logged out, window closed)."""
        for k in keys:
            st = self.states.pop(k, None)
            if st is not None:
                with st.cond:
                    st.cond.notify_all()

    def snapshot(self, char, since_seq, since_chat, wait, since_battle=0):
        st = self.state_for(char)
        snap = st.snapshot(since_seq, since_chat, wait, since_battle)
        served = next((k for k, v in self.states.items() if v is st), None)
        snap['char'] = served
        snap['chars'] = self.chars
        return snap

    @property
    def code(self):
        return self.settings['webCode']

    def new_code(self):
        """New code and key: every paired device has to pair again."""
        self.settings.pop('webCode', None)
        self.settings.pop('webKey', None)
        self._ensure_secrets()

    def urls(self):
        return ['http://%s:%d/' % (a, self.port) for a in lan_addresses()]

    # -- Lifecycle ---------------------------------------------------------

    def start(self):
        if self.httpd is not None:
            return True
        server = self

        class Handler(RequestHandler):
            owner = server

        try:
            self.httpd = ThreadingHTTPServer(('0.0.0.0', self.port), Handler)
        except OSError as exc:
            self.error = 'Could not use port %d (%s). Is another copy of MogWatch running?' % (
                self.port, exc.strerror or exc)
            self.httpd = None
            return False
        self.httpd.daemon_threads = True
        self.error = None
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return True

    def stop(self):
        httpd, self.httpd = self.httpd, None
        if httpd is not None:
            for st in self.all_states():
                with st.cond:
                    st.cond.notify_all()
            threading.Thread(target=lambda: (httpd.shutdown(), httpd.server_close()),
                             daemon=True).start()

    @property
    def running(self):
        return self.httpd is not None

    # -- Data from the viewer ------------------------------------------------

    def publish(self, payload, char='solo', meter=None, chars=None, default_char=None, inv_rev=None, quick=None,
                lockstyles=None, exp=None, currency=None, quick_sets=None, craft=None):
        """Called on the Tk thread with every status frame: `payload` is
        `char`'s frame as its map shows it (your other characters in the
        zone merged in), `meter` its damage meter."""
        if not self.running:
            return
        if chars is not None:
            self.chars = chars
        if default_char is not None:
            self.default_char = default_char
        v = self.viewer
        extra = {}
        # Whether game commands are on (the PIN never leaves the PC).
        extra['cmdOn'] = bool(self.game_commands is not None and self.game_commands.enabled())
        # The quick use list with what's left (mogwatch_quickuse.py), only while commands are on.
        extra['quick'] = list(quick or []) if extra['cmdOn'] else []
        # Saved quick use sets and the one picked (mogwatch_quicksets.py).
        extra['quickSets'] = quick_sets if extra['cmdOn'] and quick_sets else {'sets': [], 'active': None}
        # Named lockstyle sets (mogwatch_lockstyle.py), also only while commands are on.
        extra['lockstyles'] = list(lockstyles or []) if extra['cmdOn'] else []
        player = payload.get('player') or {}
        zone_id = player.get('zoneId')
        zone_id = int(zone_id) if isinstance(zone_id, (int, float)) else None
        ini = self._ini()
        if zone_id is not None and ini:
            x, y = player.get('locationX'), player.get('locationY')
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                extra['autoMap'] = v.map_index_for_position(ini, zone_id, x, y, player.get('elevation'))
            floors, mark_floors = {}, []
            if sum(1 for (zid, _i) in ini if zid == zone_id) > 1:
                for d in payload.get('mapDots') or []:
                    if isinstance(d, dict) and (d.get('i') is not None or d.get('id') is not None):
                        f = v.map_index_for_position(ini, zone_id, d.get('x'), d.get('y'), d.get('z'))
                        if f is not None:
                            # the same key the page uses: index, or entity ID when there's no index
                            floors[str(d['i']) if d.get('i') is not None else 'id%s' % d['id']] = f
                for m in payload.get('partyMarks') or []:
                    mark_floors.append(v.map_index_for_position(ini, zone_id, m.get('x'), m.get('y'), m.get('z'))
                                       if isinstance(m, dict) else None)
            extra['floors'] = floors
            extra['markFloors'] = mark_floors
            extra['myCharFloors'] = [v.map_index_for_position(ini, zone_id, c.get('x'), c.get('y'), c.get('z'))
                                     if isinstance(c, dict) else None for c in payload.get('myChars') or []]
        extra['chatColors'] = self.chat_colors
        extra['battleColors'] = self.battle_colors
        extra['meter'] = self.meter_summary(meter)
        extra['invRev'] = inv_rev
        # EXP tracker and currencies (mogwatch_exp.py, mogwatch_currency.py), kept on the PC.
        extra['exp'] = exp.summary() if exp is not None else None
        extra['currency'] = currency.rows() if currency is not None else None
        # Synth log, craft skills, bazaar sales, AH listings (1.7.0, mogwatch_webmarket.py).
        extra['craft'] = craft
        for fn in self.extras:      # saved fights, RoE Hide done (1.8.0)
            try:
                extra.update(fn(char) or {})
            except Exception:
                pass
        try:
            import mogwatch_stats
            stats = payload.get('stats') or player.get('stats')
            game, gear = mogwatch_stats.stats_rows(stats)
            extra['stats'] = {'game': game, 'gear': gear, 'has': isinstance(stats, dict)}
        except Exception:
            extra['stats'] = None
        if healer is not None:
            try:
                rows = healer.healer_rows(payload)
                extra['healer'] = {'rows': rows, 'esuna': healer.esuna_hint(rows)}
            except Exception:
                extra['healer'] = None
        st = self.states.get(char)
        if st is None:
            st = self.states[char] = WebState()
            st.watch_rev = self._watch_rev
        st.publish(payload, extra)

    def maps_folder_changed(self):
        """The PC switched to another Maps folder: forget what was read."""
        with self._lock:
            self._maps_cache = None
            self._map_paths = {}
        self.__dict__.pop('_ini_table', None)

    def meter_summary(self, meter):
        """A damage meter as plain rows, biggest first."""
        if meter is None:
            return None
        rows = []
        for a, share in meter.rows():
            rows.append({'n': a.name, 'total': a.total, 'share': round(share, 4), 'acc': a.accuracy,
                         'crit': a.crit_rate, 'ws': a.ws_count, 'wstotal': a.ws_total, 'wsavg': a.ws_average, 'wsbest': a.ws_best,
                         'wsacc': a.ws_accuracy, 'sc': a.sc_total, 'magic': a.magic_total,
                         'est': getattr(a, 'est_total', 0),     # estimated Helix / Kaustra (mogwatch_dotest.py)
                         'byws': [[w, n, int(total / n) if n else 0] for w, (n, total)
                                  in sorted(a.by_ws.items(), key=lambda kv: -kv[1][1])]})
        return {'since': meter.started, 'rows': rows}

    def _ini(self):
        if not hasattr(self, '_ini_table'):
            self._ini_table = self.viewer.load_map_ini()
        return self._ini_table

    # -- Maps ----------------------------------------------------------------

    def maps_for_zone(self, zone_name, zone_id):
        v = self.viewer
        key = v.normalize_zone_name(zone_name)
        with self._lock:
            cached = self._maps_cache
        if cached and cached[0] == key and cached[1] == zone_id and time.time() - cached[3] < 10:
            return cached[2]
        entries = v.maps_for_zone(v.scan_maps_folder(), key)
        ini = self._ini()
        maps = []
        for e in entries:
            # Stable per file, so the browser can cache each image.
            map_id = hashlib.sha1(e['path'].encode('utf-8', 'replace')).hexdigest()[:16]
            with self._lock:
                self._map_paths[map_id] = e['path']
            size = self._image_size(e['path'])
            transform, source = self._transform(e, zone_id, size, ini)
            maps.append({'id': map_id, 'label': e['label'], 'num': e['num'],
                         'version': e['version'], 'size': size,
                         'transform': transform, 'source': source,
                         'ext': os.path.splitext(e['path'])[1].lower()})
            if source == 'ini':     # one picture drawn in parts (mogwatch_mapparts.py): the phone picks by your y
                dx, dy = v.load_ini_offset(e['path'])
                parts = mapparts.phone_parts(ini, zone_id, e['num'], size[0] / 256.0, dx, dy)
                if parts:
                    maps[-1]['parts'] = parts
        result = {'zone': zone_name, 'zoneKey': key, 'maps': maps,
                  'floorAware': zone_id is not None and
                  sum(1 for (zid, _i) in ini if zid == zone_id) > 1}
        with self._lock:
            self._maps_cache = (key, zone_id, result, time.time())
        return result

    def _image_size(self, path):
        try:
            from PIL import Image
            with Image.open(path) as im:
                return list(im.size)
        except Exception:
            return None

    def _transform(self, entry, zone_id, size, ini):
        """Same rules as the PC map: your own calibration clicks win,
        otherwise map.ini (plus any Fine-tune offset)."""
        v = self.viewer
        manual, _reason = v.solve_calibration(v.load_calibration(entry['path']))
        if manual is not None:
            (ax, bx), (ay, by) = manual
            return [ax, bx, ay, by], 'manual'
        row = ini.get((zone_id, entry['num'] - 1)) if zone_id is not None else None
        if row is None or not size or size[0] != size[1]:
            return None, None
        f = size[0] / 256.0
        a, b, c, d = row['coef']
        dx, dy = v.load_ini_offset(entry['path'])
        return [a * f, b * f + dx, c * f, d * f + dy], 'ini'

    def map_path(self, map_id):
        with self._lock:
            return self._map_paths.get(map_id)

    # -- Pairing ---------------------------------------------------------------

    def try_pair(self, code):
        now = time.time()
        with self._lock:
            self._fail_times = [t for t in self._fail_times if now - t < 60]
            if len(self._fail_times) >= PAIR_FAILS_PER_MINUTE:
                return None, 'Too many wrong codes. Wait a minute and try again.'
            if hmac.compare_digest(str(code).strip(), self.code):
                return self.settings['webKey'], None
            self._fail_times.append(now)
        return None, 'That code doesn\'t match the one on the PC.'

    def key_ok(self, key):
        return bool(key) and hmac.compare_digest(str(key), self.settings['webKey'])

    # -- Actions from devices ----------------------------------------------------

    def counter_action(self, body):
        """Builds a //counter command from a fixed list. Returns (ok, message)."""
        action = body.get('action')
        name = str(body.get('name') or '').strip()
        needs_name = {'add', 'remove', 'resetitem', 'set', 'addset', 'deleteset'}
        if action in needs_name and not SAFE_NAME.match(name):
            return False, 'Names can use letters, numbers, spaces and basic punctuation only.'
        if action in ('resetitem', 'remove'):
            # the exact name the Counter lists, in quotes so an apostrophe can't split it
            command = 'counter %s "%s"' % (action, name)
        elif action in needs_name:
            command = 'counter %s %s' % (action, name)
        elif action == 'auto':
            key, on = body.get('key'), body.get('on')
            if key not in AUTO_KEYS or not isinstance(on, bool):
                return False, 'Unknown setting.'
            command = 'counter auto %s %s' % (key, 'on' if on else 'off')
        elif action in ('unfocus', 'clear'):
            command = 'counter %s' % action
        else:
            return False, 'Unknown action.'
        char = body.get('char') if isinstance(body.get('char'), str) else None
        if not self.send_command('//' + command, char):
            return False, 'The game isn\'t connected to MogWatch right now (reload the addon?).'
        return True, ''

    def watch_get(self):
        v = self.viewer
        return {'names': v.load_current_watch(),
                'lists': {k: sorted(n, key=str.lower) for k, n in v.load_watch_lists().items()},
                'rev': self._watch_rev}

    def watch_set(self, names):
        clean = []
        for n in names if isinstance(names, list) else []:
            n = str(n).strip()[:60]
            if n and n.lower() not in {c.lower() for c in clean}:
                clean.append(n)
        clean = clean[:200]
        self.viewer.save_current_watch(clean)
        self.on_watch_change(clean)
        self.bump_watch()
        return clean

    def watch_lists_edit(self, body):
        v = self.viewer
        name = str(body.get('name') or '').strip()[:60]
        if not name:
            return False, 'Give the list a name.'
        lists = v.load_watch_lists()
        if body.get('action') == 'save':
            names = [str(n).strip()[:60] for n in (body.get('names') or []) if str(n).strip()]
            lists[name] = sorted(names, key=str.lower)[:200]
        elif body.get('action') == 'delete':
            lists.pop(name, None)
        else:
            return False, 'Unknown action.'
        if not v.save_watch_lists(lists):
            return False, 'Could not save the list on the PC.'
        self.bump_watch()
        return True, ''

    _watch_rev = 0

    def bump_watch(self):
        """The watch list changed: every device reloads it."""
        self._watch_rev += 1
        for st in self.all_states():
            st.watch_rev = self._watch_rev - 1
            st.bump_watch()


SCRIPTS = {'/cmds.js': 'mogwatch_web_cmds.js', '/loot.js': 'mogwatch_web_loot.js',
           '/scan.js': 'mogwatch_web_scan.js', '/partymap.js': 'mogwatch_web_partymap.js', '/roefiling.js': 'mogwatch_web_roefiling.js', '/burst.js': 'mogwatch_web_burst.js', '/home.js': 'mogwatch_web_home.js', '/count.js': 'mogwatch_web_count.js', '/countericons.js': 'mogwatch_web_countericons.js',
           '/favorites.js': 'mogwatch_web_favorites.js',
           '/exp.js': 'mogwatch_web_exp.js', '/currency.js': 'mogwatch_web_currency.js', '/roe.js': 'mogwatch_web_roe.js',
           '/sort.js': 'mogwatch_web_sort.js', '/temp.js': 'mogwatch_web_temp.js', '/mhmove.js': 'mogwatch_web_mhmove.js',
           '/quicksets.js': 'mogwatch_web_quicksets.js', '/roecat.js': 'mogwatch_web_roecat.js',
           '/market.js': 'mogwatch_web_market.js', '/bazaar.js': 'mogwatch_web_bazaar.js',
           '/roehide.js': 'mogwatch_web_roehide.js', '/fights.js': 'mogwatch_web_fights.js',
           '/fontsize.js': 'mogwatch_web_fontsize.js',
           '/mobs.js': 'mogwatch_web_mobs.js', '/pins.js': 'mogwatch_web_pins.js',
           '/autoloot.js': 'mogwatch_web_autoloot.js', '/autoshare.js': 'mogwatch_web_autoshare.js',
           '/countershare.js': 'mogwatch_web_countershare.js', '/livehits.js': 'mogwatch_web_livehits.js',
           '/trustsets.js': 'mogwatch_web_trustsets.js', '/runvalue.js': 'mogwatch_web_runvalue.js',
           '/instancetimer.js': 'mogwatch_web_instancetimer.js', '/checklist.js': 'mogwatch_web_checklist.js'}
ICON_PATH = re.compile(r'^/icon/(\d{1,5})\.png$')


class RequestHandler(BaseHTTPRequestHandler):
    owner = None                 # set on a per-server subclass
    server_version = 'MogWatch'
    sys_version = ''

    def log_message(self, fmt, *args):
        pass  # keep the windowed .exe quiet

    # -- helpers --

    def _send(self, status, body, ctype='application/json; charset=utf-8', cache=False):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, separators=(',', ':')).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'private, max-age=86400' if cache else 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def _allowed(self):
        """This PC and the home network only, plus Tailscale while it's allowed (mogwatch_tailscale.py)."""
        if tailscale.allowed(self.client_address[0], self.owner.tailscale):
            return True
        self._send(403, {'error': tailscale.REFUSED}) if self.path.startswith('/api/') else \
            self._send(403, tailscale.REFUSED, 'text/plain; charset=utf-8')
        return False

    def _authed(self):
        if self.owner.key_ok(self.headers.get('X-MogWatch-Key')):
            return True
        self._send(401, {'error': 'pair'})
        return False

    def _body(self):
        try:
            length = min(int(self.headers.get('Content-Length') or 0), 64 * 1024)
            data = json.loads(self.rfile.read(length) or b'{}')
            return data if isinstance(data, dict) else {}
        except (ValueError, OSError):
            return {}

    # -- routes --

    def do_GET(self):
        if not self._allowed():
            return
        url = urlparse(self.path)
        q = parse_qs(url.query)
        owner = self.owner
        if url.path in ('/', '/index.html'):
            page = os.path.join(owner.viewer.bundled_asset_dir(), 'mogwatch_web.html')
            try:
                with open(page, 'rb') as f:
                    self._send(200, f.read(), 'text/html; charset=utf-8')
            except OSError:
                self._send(500, 'mogwatch_web.html is missing next to MogWatch.', 'text/plain')
            return
        if url.path in SCRIPTS:
            # The page's other scripts: game commands (mogwatch_web_cmds.js; it
            # does nothing without the PIN), icons / Lot / Pass / Move / Toss,
            # widescan, and the tablet front page.
            script = os.path.join(owner.viewer.bundled_asset_dir(), SCRIPTS[url.path])
            try:
                with open(script, 'rb') as f:
                    self._send(200, f.read(), 'text/javascript; charset=utf-8')
            except OSError:
                self._send(404, b'', 'text/plain')
            return
        m = ICON_PATH.match(url.path)
        if m:
            # Item icons, read from the game files on this PC (mogwatch_icons.py).
            # Not secret, so no key: the page shows them with plain <img> tags.
            png = owner.icon_png(int(m.group(1))) if owner.icon_png else None
            if png:
                self._send(200, png, 'image/png', cache=True)
            else:
                self._send(404, b'', 'text/plain')
            return
        if url.path == '/icon.png':
            icon = os.path.join(owner.viewer.bundled_asset_dir(), 'mogwatch_icon.png')
            try:
                with open(icon, 'rb') as f:
                    self._send(200, f.read(), 'image/png', cache=True)
            except OSError:
                self._send(404, b'', 'text/plain')
            return
        if url.path == '/manifest.webmanifest':
            self._send(200, {'name': 'MogWatch', 'short_name': 'MogWatch', 'display': 'standalone',
                             'background_color': '#0b1530', 'theme_color': '#0b1530',
                             'start_url': '/', 'icons': [{'src': '/icon.png', 'sizes': '256x256',
                                                          'type': 'image/png'}]},
                       'application/manifest+json')
            return
        if not self._authed():
            return
        if url.path == '/api/state':
            def num(name):
                try:
                    return int(q.get(name, ['0'])[0])
                except ValueError:
                    return 0
            self._send(200, owner.snapshot(q.get('char', [None])[0], num('seq'), num('chat'),
                                           q.get('wait') == ['1'], num('battle')))
        elif url.path == '/api/maps':
            zone = q.get('zone', [''])[0]
            try:
                zone_id = int(q.get('zoneId', [''])[0])
            except ValueError:
                zone_id = None
            self._send(200, owner.maps_for_zone(zone, zone_id))
        elif url.path.startswith('/api/mapimg/'):
            path = owner.map_path(url.path.rsplit('/', 1)[-1])
            if not path:
                self._send(404, {'error': 'unknown map'})
                return
            ext = os.path.splitext(path)[1].lower()
            ctype = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png',
                     '.gif': 'image/gif', '.webp': 'image/webp', '.bmp': 'image/bmp'}.get(ext)
            try:
                if ctype is None:   # tiff/ppm etc.: convert for the browser
                    from PIL import Image
                    import io
                    buf = io.BytesIO()
                    with Image.open(path) as im:
                        im.convert('RGB').save(buf, 'PNG')
                    data, ctype = buf.getvalue(), 'image/png'
                else:
                    with open(path, 'rb') as f:
                        data = f.read()
                self._send(200, data, ctype, cache=True)
            except Exception:
                self._send(500, {'error': 'could not read map'})
        elif url.path == '/api/watch':
            self._send(200, owner.watch_get())
        elif url.path == '/api/roe/list':
            # Records of Eminence objectives (names, goals, rewards) from Windower's res folder
            # (mogwatch_roe.py); the page asks once.
            book = owner.roe_book
            if book is not None and book.loaded:
                book.fresh()        # a newer list from Windower after a game update
            if book is not None and not book.loaded:
                st = owner.states.get(owner.default_char) if owner.default_char else None
                book.load_for(st.payload if st is not None and isinstance(getattr(st, 'payload', None), dict) else None)
            loaded = book is not None and book.loaded
            # the game's categories for the catalog (mogwatch_roecatalog.py)
            self._send(200, {'list': book.for_phone() if loaded else [],
                             'cats': roecatalog.for_phone(book) if loaded and roecatalog is not None else []})
        elif url.path == '/api/inventory':
            char = q.get('char', [None])[0]
            if char not in owner.states:
                char = owner.default_char if owner.default_char in owner.states else next(iter(owner.states), None)
            inv = owner.get_inventory(char) if owner.get_inventory and char else None
            self._send(200, dict(inv or {'rev': 0, 'gil': None, 'bags': []}, fav=favorites.ids()))
        else:
            got = owner.market.get(url.path, q) if owner.market is not None else None
            for h in owner.handlers if got is None else ():
                got = h.get(url.path, q) if hasattr(h, 'get') else None
                if got is not None:
                    break
            if got is not None:
                self._send(*got)
            else:
                self._send(404, {'error': 'not found'})

    def do_POST(self):
        if not self._allowed():
            return
        owner = self.owner
        url = urlparse(self.path)
        body = self._body()
        if url.path == '/api/pair':
            key, error = owner.try_pair(body.get('code', ''))
            self._send(200 if key else 403, {'key': key} if key else {'error': error})
            return
        if not self._authed():
            return
        if url.path == '/api/counter':
            ok, message = owner.counter_action(body)
            self._send(200 if ok else 400, {'ok': ok, 'error': message})
        elif url.path == '/api/watch':
            self._send(200, {'names': owner.watch_set(body.get('names'))})
        elif url.path == '/api/watchlists':
            ok, message = owner.watch_lists_edit(body)
            self._send(200 if ok else 400, dict(owner.watch_get(), ok=ok, error=message))
        elif url.path == '/api/gamecmd':
            # Checked in mogwatch_gamecmd.py: local network only, the PIN, and
            # what each command may be; the addon checks it all again.
            if owner.game_commands is None:
                self._send(403, {'ok': False, 'error': 'Game commands are off on the PC.'})
            else:
                status, reply = owner.game_commands.phone_request(
                    body, self.client_address[0],
                    trusted=owner.tailscale and tailscale.is_tailscale(self.client_address[0]))
                self._send(status, reply)
        elif url.path == '/api/favorite':
            # Favorites (mogwatch_favorites.py): not a game command, so no PIN;
            # it only marks which items can't be tossed.
            item, on = body.get('id'), body.get('on')
            if not isinstance(item, int) or isinstance(item, bool) or not isinstance(on, bool):
                self._send(400, {'ok': False, 'error': 'bad favorite'})
            else:
                self._send(200, {'ok': True, 'fav': favorites.set_favorite(item, on)})
        elif url.path == '/api/exp/reset':
            if owner.on_exp_reset is not None:
                owner.on_exp_reset(body.get('char') if isinstance(body.get('char'), str) else None)
            self._send(200, {'ok': True})
        elif url.path == '/api/currency/refresh':
            if owner.on_currency_refresh is not None:
                owner.on_currency_refresh(body.get('char') if isinstance(body.get('char'), str) else None)
            self._send(200, {'ok': True})
        elif url.path == '/api/meter/reset':
            if owner.on_meter_reset is not None:
                owner.on_meter_reset(body.get('char') if isinstance(body.get('char'), str) else None)
            self._send(200, {'ok': True})
        else:
            got = owner.market.post(url.path, body) if owner.market is not None else None
            for h in owner.handlers if got is None else ():
                got = h.post(url.path, body) if hasattr(h, 'post') else None
                if got is not None:
                    break
            if got is not None:
                self._send(*got)
            else:
                self._send(404, {'error': 'not found'})
