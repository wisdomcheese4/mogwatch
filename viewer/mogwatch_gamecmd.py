"""
MogWatch: game commands from the app (PC window and phone).

Chat (say, party, linkshell, tells), equip a piece of gear, use an item,
answer a party invite and set a lockstyle. Each request goes to the addon,
which checks it again and runs the normal slash command a player would type
(/p, /equip, /item, /join, /lockstyleset). One tap is one command: nothing
here repeats, loops or runs on a timer.

Safety:
  - Off until turned on in Menu > Game commands, with a PIN.
  - The PIN is set in game (//mogwatch commands on <PIN>) and typed here and
    on each phone; the addon runs nothing without it.
  - The phone page only takes commands from this PC or the local network,
    and 5 wrong PINs lock that device out for a minute.

Requests travel as one line: MOGCMD1, a number, the PIN, the action and its
values, separated by the 0x1F character (which can't be typed in chat).
"""

import hmac
import ipaddress
import itertools
import re
import threading
import time
import tkinter as tk
from tkinter import ttk

import mogwatch_fade as fade
import mogwatch_fontsize as fontsize

TAG = 'MOGCMD1'
SEP = '\x1f'
MAX_ARGS = 4    # the most a command takes from a phone (move: from bag, to bag, item, how many)
CHANNELS = [('say', 'Say'), ('party', 'Party'), ('linkshell', 'Linkshell'), ('linkshell2', 'Linkshell 2'),
            ('tell', 'Tell'), ('shout', 'Shout'), ('yell', 'Yell'), ('unity', 'Unity'), ('emote', 'Emote'),
            ('assistj', 'Assist (J)'), ('assiste', 'Assist (E)')]
CHANNEL_KEYS = [k for k, _l in CHANNELS]
SLOT_LABELS = {
    'main': 'Main', 'sub': 'Sub', 'range': 'Ranged', 'ammo': 'Ammo', 'head': 'Head', 'neck': 'Neck',
    'ear1': 'Left ear', 'ear2': 'Right ear', 'body': 'Body', 'hands': 'Hands', 'ring1': 'Left ring',
    'ring2': 'Right ring', 'back': 'Back', 'waist': 'Waist', 'legs': 'Legs', 'feet': 'Feet',
}
EQUIP_BAGS = {'inventory', 'wardrobe', 'wardrobe2', 'wardrobe3', 'wardrobe4', 'wardrobe5', 'wardrobe6',
              'wardrobe7', 'wardrobe8'}
USE_BAGS = {'inventory', 'temporary'}
PIN_RE = re.compile(r'^\d{4,8}$')
NAME_RE = re.compile(r'^[A-Za-z]{3,15}$')
PARTY_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9' .\-]{1,23}$")     # players, trusts and pets
MAX_TEXT = 200
PHONE_TRIES, PHONE_LOCK = 5, 60

# Colors and font, set by the viewer (set_theme) so these widgets match it.
THEME = {'BG': '#0b1530', 'PANEL_BG': '#13204a', 'TEXT': '#e8e8f0', 'MUTED': '#8a93b0', 'GOLD': '#c9a227',
         'GOLD_LIGHT': '#f0d27a', 'BAD': '#ff6b6b', 'GOOD': '#7bd88f', 'FONT': 'Segoe UI'}


def set_theme(**colors):
    THEME.update({k: v for k, v in colors.items() if v})


def is_local_address(address):
    """This PC or the local network (private, link-local or loopback)."""
    try:
        ip = ipaddress.ip_address(str(address).split('%')[0])
    except ValueError:
        return False
    if getattr(ip, 'ipv4_mapped', None):
        ip = ip.ipv4_mapped
    if ip.is_loopback or ip.is_link_local:
        return True
    if ip.version == 4:
        return any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
    return ip in ipaddress.ip_network('fc00::/7')


def clean(value):
    """A value as it goes on the line: no separators, no line breaks."""
    return re.sub(r'[\x00-\x1f\x7f]', ' ', str(value if value is not None else '')).strip()


def item_actions(entry):
    """For an inventory entry [name, count, id, acts, slots, bag slot]: (id, acts,
    [slot names]), or None for an older addon's entry (no actions)."""
    if not isinstance(entry, (list, tuple)) or len(entry) < 4 or not isinstance(entry[2], (int, float)):
        return None
    acts = entry[3] if isinstance(entry[3], str) else ''
    slots = entry[4].split() if len(entry) > 4 and isinstance(entry[4], str) else []
    return int(entry[2]), acts, [s for s in slots if s in SLOT_LABELS]


# Checks for the actions other files add (mogwatch_lotpass.py,
# mogwatch_bagmove.py, mogwatch_widescan.py): action -> fn(args) -> None or
# what's wrong.
EXTRA_CHECKS = {}


def check_request(action, args):
    """Checks a request's values before it's sent (the addon checks them
    again). Returns None if fine, or what's wrong."""
    args = [clean(a) for a in args]
    if action == 'chat':
        if not args or args[0] not in CHANNEL_KEYS:
            return 'Pick a chat channel.'
        text = args[2] if args[0] == 'tell' else (args[1] if len(args) > 1 else '')
        if args[0] == 'tell' and not NAME_RE.match(args[1] if len(args) > 1 else ''):
            return 'Type the name of who the tell is for (letters only).'
        if not text:
            return 'Type a message first.'
        if len(text) > MAX_TEXT:
            return 'That message is too long (%d characters at most).' % MAX_TEXT
        return None
    if action == 'equip':
        if len(args) < 3 or args[0] not in EQUIP_BAGS or not args[1].isdigit() or args[2] not in SLOT_LABELS:
            return 'Gear can only be equipped from your inventory or a wardrobe.'
        return None
    if action == 'use':
        if len(args) < 2 or not args[1].isdigit() or args[0] not in (USE_BAGS | EQUIP_BAGS):
            return 'Items are used from your inventory.'
        return None
    if action == 'invite':
        return None if args[:1] in (['accept'], ['decline']) else 'Unknown answer.'
    if action == 'lockstyle':
        a = args[0] if args else ''
        if a in ('off', 'on') or (a.isdigit() and 1 <= int(a) <= 200):
            return None
        return 'Lockstyle sets are 1 to 200.'
    if action == 'look':
        ids = args[0].split() if args else []
        if len(ids) == 5 and all(i.isdigit() for i in ids) and any(int(i) for i in ids):
            return None
        return 'That saved look is not readable.'
    if action == 'target':
        return None if args and PARTY_NAME_RE.match(args[0]) else 'Pick a party member.'
    if action in EXTRA_CHECKS:
        return EXTRA_CHECKS[action](args)
    return 'Unknown game command.'


class GameCommands:
    """Sends game commands and hears how they went.

    send_line(line, char) sends a line to a character's game window (False
    when it isn't connected); load_settings()/save_settings(dict) read and
    write the app's settings file."""

    def __init__(self, send_line, load_settings, save_settings):
        self.send_line = send_line
        self.load_settings = load_settings
        self.save_settings = save_settings
        self._seq = itertools.count(int(time.time()) % 100000 * 10 + 1)
        self._lock = threading.Lock()
        self._pending = {}          # seq -> (sent at, char, what it was)
        self._answered = {}         # seq -> (answered at, report): for what a later step comes to
        self._late_seen = {}        # char -> the addon's last late report shown
        self._status = {}           # char key -> the addon's last gameCmd status
        self._listeners = []
        self._phone_fails = {}      # device address -> [times of wrong PINs]
        self._phone_locked = {}     # device address -> locked until
        # Phone actions handled here in the app (quick use list): name ->
        # fn(char, args) -> (ok, message). Same PIN check as everything else.
        self.local_actions = {}

    # -- settings -----------------------------------------------------------

    def enabled(self):
        s = self.load_settings()
        return bool(s.get('gameCommands')) and bool(PIN_RE.match(str(s.get('gameCommandsPin') or '')))

    def pin(self):
        return str(self.load_settings().get('gameCommandsPin') or '')

    def configure(self, enabled, pin):
        pin = str(pin or '').strip()
        if enabled and not PIN_RE.match(pin):
            return False, 'The PIN is 4 to 8 digits.'
        s = self.load_settings()
        s['gameCommands'] = bool(enabled)
        if pin:
            s['gameCommandsPin'] = pin
        elif not enabled:
            s.pop('gameCommandsPin', None)
        self.save_settings(s)
        self._notify(None, None)
        return True, ''

    # -- results ------------------------------------------------------------

    def listen(self, fn):
        """fn(text, ok) for every result (ok None: just a settings change)."""
        self._listeners.append(fn)

    def unlisten(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _notify(self, text, ok):
        for fn in list(self._listeners):
            try:
                fn(text, ok)
            except tk.TclError:
                self.unlisten(fn)

    def feed(self, char, status):
        """The addon's gameCmd status from a character's frame (Tk thread)."""
        if not isinstance(status, dict):
            return
        self._status[char] = status
        n = status.get('n')
        with self._lock:
            sent = self._pending.pop(n, None) if isinstance(n, int) else None   # (at, char, what, report)
            now = time.monotonic()
            for k in [k for k, v in self._pending.items() if now - v[0] > 30]:
                del self._pending[k]
        if sent is not None:
            with self._lock:
                self._answered[n] = (now, sent[3])
                for k in [k for k, v in self._answered.items() if now - v[0] > 60]:
                    del self._answered[k]
            if status.get('ok'):
                text, ok = 'Done: %s' % (status.get('m') or sent[2]), True
            else:
                text, ok = 'Not done: %s' % (status.get('m') or 'the game refused it'), False
            self._notify(text, ok)
            report = sent[3]
            if report is not None:      # only where the player pressed the button
                try:
                    report(text, ok)
                except tk.TclError:
                    pass

        self._feed_late(char, status)

    def _feed_late(self, char, status):
        """A later step of a request we already answered (an item put back
        because the other bag filled up, say): its outcome, shown where the
        player pressed the button (the addon's gameCmd.late)."""
        late = status.get('late')
        if not isinstance(late, dict) or late.get('i') is None:
            return
        if self._late_seen.get(char) == late.get('i'):
            return
        first = char not in self._late_seen
        self._late_seen[char] = late.get('i')
        with self._lock:
            answered = self._answered.get(late.get('k'))
        if first and answered is None:
            return          # from before MogWatch was watching
        text = str(late.get('m') or '')
        ok = bool(late.get('ok'))
        text = ('Done: ' if ok else 'Not done: ') + text
        self._notify(text, ok)
        if answered is not None and answered[1] is not None:
            try:
                answered[1](text, ok)
            except tk.TclError:
                pass

    def status_for(self, char):
        """The addon's last status for a character: {'on', 'invite', ...} or {}."""
        return self._status.get(char) or {}

    # -- sending ------------------------------------------------------------

    def request(self, action, *args, char=None, pin=None, what=None, report=None):
        """Sends one request. Returns (ok, message): ok means it was sent.
        The game's answer goes to report(text, ok) -- the result line next to
        the button that sent it -- and to listen()."""
        if not self.enabled():
            return False, 'Game commands are off. Turn them on in Menu > Game commands.'
        problem = check_request(action, args)
        if problem:
            return False, problem
        seq = next(self._seq)
        line = SEP.join([TAG, str(seq), clean(pin if pin is not None else self.pin()), action]
                        + [clean(a) for a in args])
        with self._lock:
            self._pending[seq] = (time.monotonic(), char, what or action, report)
        if not self.send_line(line, char):
            with self._lock:
                self._pending.pop(seq, None)
            return False, 'The game isn\'t connected to MogWatch right now (reload the addon?).'
        return True, 'Sent...'

    def phone_request(self, body, address, trusted=False):
        """A request from the phone page (a server thread). Returns
        (http status, {'ok', 'error'}). `trusted`: a Tailscale address while
        Tailscale is allowed (mogwatch_tailscale.py); the PIN is still needed."""
        if not trusted and not is_local_address(address):
            return 403, {'ok': False, 'error': 'Game commands only work on your local network.'}
        if not self.enabled():
            return 403, {'ok': False, 'error': 'Game commands are off. Turn them on on the PC: Menu > Game commands.'}
        now = time.monotonic()
        with self._lock:
            if self._phone_locked.get(address, 0) > now:
                left = int(self._phone_locked[address] - now) + 1
                return 429, {'ok': False, 'error': 'Too many wrong PINs. Try again in %d s.' % left}
        pin = str(body.get('pin') or '')
        if not hmac.compare_digest(pin.encode('utf-8'), self.pin().encode('utf-8')):
            with self._lock:
                fails = [t for t in self._phone_fails.get(address, []) if now - t < PHONE_LOCK] + [now]
                self._phone_fails[address] = fails
                if len(fails) >= PHONE_TRIES:
                    self._phone_fails[address] = []
                    self._phone_locked[address] = now + PHONE_LOCK
                    return 429, {'ok': False, 'error': 'Wrong PIN. Locked for a minute.', 'pin': True}
            return 403, {'ok': False, 'error': 'Wrong PIN.', 'pin': True}
        with self._lock:
            self._phone_fails.pop(address, None)
        action = body.get('action')
        args = body.get('args') if isinstance(body.get('args'), list) else []
        char = body.get('char') if isinstance(body.get('char'), str) else None
        local = self.local_actions.get(action) if isinstance(action, str) else None
        if local is not None:
            ok, message = local(char, [str(a) for a in args[:3]])
            return (200 if ok else 400), {'ok': ok, 'error': '' if ok else message, 'msg': message}
        ok, message = self.request(str(action or ''), *[str(a) for a in args[:MAX_ARGS]], char=char)
        return (200 if ok else 400), {'ok': ok, 'error': '' if ok else message}


# ---------------------------------------------------------------- Tk pieces

def _label(parent, text='', fg=None, size=9, **kw):
    return tk.Label(parent, text=text, bg=kw.pop('bg', THEME['BG']), fg=fg or THEME['TEXT'],
                    font=(THEME['FONT'], size), **kw)


class ResultLabel(tk.Label):
    """Shows how the last game command sent from here went (pass its show
    as request(report=...)), not commands sent from other pages."""

    def __init__(self, parent, cmds, **kw):
        super().__init__(parent, text='', bg=kw.pop('bg', THEME['BG']), fg=THEME['MUTED'],
                         font=(THEME['FONT'], 8), anchor='w', justify='left', **kw)
        self.cmds = cmds

    def show(self, text, ok):
        if text is None:
            return
        fade.show(self, text, THEME['GOOD'] if ok else THEME['BAD'] if ok is False else THEME['MUTED'],
                  fade.WAIT_MS if ok is None else fade.SHOW_MS)


class OffNote(tk.Frame):
    """'Game commands are off' with a button to the settings, shown in
    place of the controls while the feature is off."""

    def __init__(self, parent, open_settings, what='send commands to the game from here'):
        super().__init__(parent, bg=THEME['BG'])
        _label(self, 'Turn on game commands to %s.' % what, fg=THEME['MUTED'], size=8).pack(side='left')
        ttk.Button(self, text='Game commands...', command=open_settings).pack(side='left', padx=(8, 0))


class GameCommandsDialog(tk.Toplevel):
    """Menu > Game commands: on or off, and the PIN."""

    def __init__(self, master, cmds, on_change=None):
        super().__init__(master)
        self.cmds = cmds
        self.on_change = on_change
        self.title('MogWatch - Game commands')
        self.geometry(fontsize.geometry(self, 480, 520))
        self.minsize(*fontsize.size(self, 420, 420))
        self.configure(bg=THEME['BG'])
        _label(self, 'GAME COMMANDS', fg=THEME['MUTED'], size=9).pack(anchor='w', padx=14, pady=(12, 2))
        _label(self, 'Chat, equip gear, use items, answer party invites and set a lockstyle from this '
               'window and your phone. Each tap runs the normal slash command once, as if you typed it: '
               'nothing repeats or runs by itself.', wraplength=fontsize.px(440), justify='left').pack(anchor='w', padx=14)
        self.on_var = tk.BooleanVar(value=cmds.enabled())
        tk.Checkbutton(self, text='Let MogWatch send commands to the game', variable=self.on_var,
                       bg=THEME['BG'], fg=THEME['GOLD_LIGHT'], selectcolor=THEME['PANEL_BG'],
                       activebackground=THEME['BG'], activeforeground=THEME['GOLD_LIGHT'],
                       font=(THEME['FONT'], 10)).pack(anchor='w', padx=10, pady=(12, 4))
        box = tk.Frame(self, bg=THEME['PANEL_BG'])
        box.pack(fill='x', padx=14, pady=(4, 8))
        steps = ('1.  In the game, pick a PIN (4 to 8 digits) and type:\n'
                 '      //mogwatch commands on <PIN>\n'
                 '2.  Type the same PIN here and press Save.\n'
                 '3.  On your phone, the page asks for the PIN the first time you send something.')
        _label(box, steps, bg=THEME['PANEL_BG'], justify='left', size=9).pack(anchor='w', padx=10, pady=(8, 6))
        row = tk.Frame(box, bg=THEME['PANEL_BG'])
        row.pack(anchor='w', padx=10, pady=(0, 10))
        _label(row, 'PIN:', bg=THEME['PANEL_BG']).pack(side='left')
        self.pin_var = tk.StringVar(value=cmds.pin())
        self.pin_entry = ttk.Entry(row, textvariable=self.pin_var, width=12, show='•')
        self.pin_entry.pack(side='left', padx=(6, 6))
        self.show_var = tk.BooleanVar(value=False)
        tk.Checkbutton(row, text='Show', variable=self.show_var, bg=THEME['PANEL_BG'], fg=THEME['MUTED'],
                       selectcolor=THEME['BG'], activebackground=THEME['PANEL_BG'],
                       command=lambda: self.pin_entry.config(show='' if self.show_var.get() else '•'),
                       font=(THEME['FONT'], 8)).pack(side='left')
        _label(self, 'Safety: commands only come from this PC or your home network, and the game runs '
               'nothing without the PIN. To turn it off in the game: //mogwatch commands off',
               fg=THEME['MUTED'], size=8, wraplength=fontsize.px(440), justify='left').pack(anchor='w', padx=14)
        self.msg = _label(self, '', size=9)
        self.msg.pack(anchor='w', padx=14, pady=(8, 0))
        btns = tk.Frame(self, bg=THEME['BG'])
        btns.pack(fill='x', padx=14, pady=12, side='bottom')
        ttk.Button(btns, text='Close', command=self.destroy).pack(side='right')
        ttk.Button(btns, text='Save', command=self._save).pack(side='right', padx=(0, 8))

    def _save(self):
        ok, message = self.cmds.configure(self.on_var.get(), self.pin_var.get())
        if not ok:
            fade.show(self.msg, message, THEME['BAD'])
            return
        fade.show(self.msg, 'Saved. Game commands are %s.' % ('ON' if self.cmds.enabled() else 'OFF'),
                  THEME['GOOD'])
        if self.on_change:
            self.on_change()


class ChatSendBar(tk.Frame):
    """Under the chat log: channel, (tell) name, message, Send."""

    def __init__(self, parent, cmds, current_char, open_settings):
        super().__init__(parent, bg=THEME['BG'])
        self.cmds = cmds
        self.current_char = current_char
        self.open_settings = open_settings
        self.off = OffNote(self, open_settings, 'chat from here')
        self.on = tk.Frame(self, bg=THEME['BG'])
        labels = [l for _k, l in CHANNELS]
        self.channel = ttk.Combobox(self.on, values=labels, state='readonly', width=11, height=len(labels))
        self.channel.set('Party')
        self.channel.pack(side='left')
        self.channel.bind('<<ComboboxSelected>>', lambda e: self._channel_changed())
        self.name_var = tk.StringVar()
        self.name = ttk.Entry(self.on, textvariable=self.name_var, width=12)
        self.text_var = tk.StringVar()
        self.text = ttk.Entry(self.on, textvariable=self.text_var)
        self.text.pack(side='left', fill='x', expand=True, padx=(6, 6))
        self.text.bind('<Return>', lambda e: self.send())
        self.name.bind('<Return>', lambda e: self.text.focus_set())
        ttk.Button(self.on, text='Send', command=self.send).pack(side='left')
        self.result = ResultLabel(self, cmds)
        cmds.listen(self._settings_changed)
        self.bind('<Destroy>', lambda e: cmds.unlisten(self._settings_changed) if e.widget is self else None)
        self.refresh()

    def _channel_key(self):
        label = self.channel.get()
        return next((k for k, l in CHANNELS if l == label), 'party')

    def _channel_changed(self):
        if self._channel_key() == 'tell':
            self.name.pack(side='left', padx=(6, 0), before=self.text)
            self.name.focus_set()
        else:
            self.name.pack_forget()
            self.text.focus_set()

    def _settings_changed(self, text, ok):
        if ok is None:
            self.refresh()

    def refresh(self):
        on = self.cmds.enabled()
        self.off.pack_forget()
        self.on.pack_forget()
        self.result.pack_forget()
        (self.on if on else self.off).pack(fill='x')
        if on:
            self.result.pack(fill='x', pady=(2, 0))

    def start_tell(self, name):
        """Switches to Tell with `name` filled in, ready to type."""
        if not self.cmds.enabled():
            return False
        self.channel.set('Tell')
        self.name_var.set(name)
        self._channel_changed()
        self.text.focus_set()
        return True

    def send(self):
        channel = self._channel_key()
        text = self.text_var.get()
        args = (channel, self.name_var.get(), text) if channel == 'tell' else (channel, text)
        ok, message = self.cmds.request('chat', *args, char=self.current_char(), report=self.result.show)
        self.result.show(message, None if ok else False)
        if ok:
            self.text_var.set('')
        return 'break'


class InviteBanner(tk.Frame):
    """'<name> invited you to a party: Accept / Decline' at the top of the
    party list while an invite waits (packed by the owner)."""

    def __init__(self, parent, cmds, current_char, open_settings):
        super().__init__(parent, bg=THEME['PANEL_BG'], highlightbackground=THEME['GOLD'], highlightthickness=1)
        self.cmds = cmds
        self.current_char = current_char
        self.open_settings = open_settings
        self.text = _label(self, '', bg=THEME['PANEL_BG'], fg=THEME['GOLD_LIGHT'], size=10)
        self.text.pack(side='left', padx=8, pady=6)
        self.accept = ttk.Button(self, text='Accept', command=lambda: self._answer('accept'))
        self.decline = ttk.Button(self, text='Decline', command=lambda: self._answer('decline'))
        self.settings_btn = ttk.Button(self, text='Game commands...', command=open_settings)
        self.result = _label(self, '', bg=THEME['PANEL_BG'], fg=THEME['MUTED'], size=8)
        self.inviter = None

    def show(self, inviter):
        """Updates the banner; returns whether it should be visible."""
        if not inviter:
            self.inviter = None
            return False
        if inviter != self.inviter:
            self.inviter = inviter
            self.result.config(text='')
        on = self.cmds.enabled()
        self.text.config(text='%s invited you to a party.' % inviter)
        for w in (self.accept, self.decline, self.settings_btn, self.result):
            w.pack_forget()
        if on:
            self.decline.pack(side='right', padx=(4, 8))
            self.accept.pack(side='right')
        else:
            self.settings_btn.pack(side='right', padx=8)
        self.result.pack(side='right', padx=4)
        return True

    def _answer(self, answer):
        ok, message = self.cmds.request('invite', answer, char=self.current_char(), report=lambda text, ok: (
            fade.show(self.result, text, THEME['GOOD'] if ok else THEME['BAD'])))
        fade.show(self.result, message, THEME['MUTED'] if ok else THEME['BAD'], fade.WAIT_MS if ok else fade.SHOW_MS)


def item_menu(parent, cmds, current_char, bag_key, entry, show_result):
    """The right-click menu for an inventory item: Equip (one entry per slot
    it fits) and Use. Returns a tk.Menu, or None when there's nothing to do."""
    info = item_actions(entry)
    if info is None:
        return None
    item_id, acts, slots = info
    menu = tk.Menu(parent, tearoff=0, bg=THEME['PANEL_BG'], fg=THEME['TEXT'], activebackground=THEME['GOLD'],
                   activeforeground=THEME['BG'], font=(THEME['FONT'], 9))
    name = str(entry[0])

    def send(action, *args, what):
        ok, message = cmds.request(action, *args, char=current_char(), what=what, report=show_result)
        show_result(message, None if ok else False)

    if 'e' in acts and bag_key in EQUIP_BAGS:
        for slot in slots:
            menu.add_command(label='Equip: %s' % SLOT_LABELS[slot],
                             command=lambda s=slot: send('equip', bag_key, item_id, s,
                                                         what='equip %s' % name))
    if 'u' in acts and (bag_key in USE_BAGS or ('e' in acts and bag_key in EQUIP_BAGS)):
        menu.add_command(label='Use' + (' (equip it first)' if 'e' in acts else ''),
                         command=lambda: send('use', bag_key, item_id, what='use %s' % name))
    if menu.index('end') is None:
        menu.destroy()
        return None
    return menu


def attach_invite_banner(party_view, cmds, current_char, open_settings):
    """Adds the invite banner to a party list: shown above the members
    while a party invite waits (the frame's gameCmd.invite)."""
    banner = InviteBanner(party_view, cmds, current_char, open_settings)
    feed = party_view.update_payload

    def update_payload(payload):
        feed(payload)
        status = payload.get('gameCmd') if isinstance(payload, dict) else None
        if 'gameCmd' not in (payload or {}):
            return
        visible = banner.show((status or {}).get('invite'))
        if visible and not banner.winfo_ismapped():
            banner.pack(fill='x', padx=10, pady=(6, 0), before=party_view.body)
        elif not visible and banner.winfo_ismapped():
            banner.pack_forget()

    party_view.update_payload = update_payload
    return banner
