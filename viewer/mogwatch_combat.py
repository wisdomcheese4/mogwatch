"""
MogWatch combat data
--------------------
Battle log categories and colors, and the damage meter. The addon sends
each battle line with:

    text  the line, as the game words it
    k     what it is: phys, mag, ws, sc, mb, heal, buff, miss, defeat, other
    s     whose it is: you, party, alliance, enemy (an enemy acting on you)
    col   which color: you, party, alliance, taken, heal, buff, miss, sc,
          mb, defeat, cast
    t     when (seconds since 1970)
and, for damage one of you did to an enemy (what the meter counts):
    a     who did it
    m     how: melee, ranged, ws, spell, ja, pet, sc, add, other
    d     damage
    h     1 = hit, 0 = miss (melee, ranged and weapon skills)
    cr    1 = critical hit
    w     weapon skill name
    sp    the spell or ability (1.8.0)
and MogWatch's own estimates of Helix and Kaustra ticks, which the game
doesn't print (mogwatch_dotest.py): m 'dot', est 1, w 'Helix' / 'Kaustra'.

No tkinter here, so it can be tested on its own.
"""

import re
import time

# Filters: what kind of line, and whose.
BATTLE_KINDS = [
    ('phys', 'Physical'), ('mag', 'Magical'), ('ws', 'Weapon skills'), ('sc', 'Skillchains'),
    ('mb', 'Magic bursts'), ('heal', 'Healing'), ('buff', 'Buffs & debuffs'),
    ('miss', 'Misses & evades'), ('defeat', 'Defeats & rewards'), ('other', 'Other'),
]
BATTLE_SOURCES = [
    ('you', 'You'), ('party', 'Party'), ('alliance', 'Alliance'), ('enemy', 'Enemies hitting you'),
]
BATTLE_FILTER_KEYS = [k for k, _l in BATTLE_KINDS] + [k for k, _l in BATTLE_SOURCES]

# Colors, by the game's own battle-text color groups (approximate
# defaults, adjustable in the viewer).
BATTLE_COLORS = [
    ('you', 'Your actions', '#ffffff'),
    ('party', 'Party actions', '#a9d8ff'),
    ('alliance', 'Alliance actions', '#c9b8ff'),
    ('taken', 'Damage taken', '#ff8a80'),
    ('heal', 'Healing', '#86e08f'),
    ('buff', 'Buffs & debuffs', '#80e5ff'),
    ('miss', 'Misses, evades & resists', '#a6a6a6'),
    ('sc', 'Skillchains', '#ffd65c'),
    ('mb', 'Magic bursts', '#ff9ee6'),
    ('defeat', 'Defeats & rewards', '#ffe58a'),
    ('cast', 'Casting & readying', '#d9c2ff'),
    ('enemy', 'Enemy actions', '#ff8a80'),
]
BATTLE_DEFAULT_COLORS = {k: c for k, _l, c in BATTLE_COLORS}


# Which elements can magic burst each skillchain (the game's rules).
SC_BURST_ELEMENTS = {
    'Transfixion': ('Light',), 'Compression': ('Dark',), 'Liquefaction': ('Fire',), 'Scission': ('Earth',),
    'Reverberation': ('Water',), 'Detonation': ('Wind',), 'Induration': ('Ice',), 'Impaction': ('Lightning',),
    'Gravitation': ('Earth', 'Dark'), 'Distortion': ('Water', 'Ice'), 'Fusion': ('Fire', 'Light'),
    'Fragmentation': ('Wind', 'Lightning'),
    'Light': ('Fire', 'Wind', 'Lightning', 'Light'), 'Darkness': ('Earth', 'Water', 'Ice', 'Dark'),
    'Radiance': ('Fire', 'Wind', 'Lightning', 'Light'), 'Umbra': ('Earth', 'Water', 'Ice', 'Dark'),
}


def burst_elements(skillchain):
    """Elements that magic burst a skillchain, e.g. 'Fragmentation' ->
    ('Wind', 'Lightning'); () if unknown."""
    return SC_BURST_ELEMENTS.get(str(skillchain or '').strip().title(), ())


# ---------------------------------------------------------------- search
# Search in the chat and the battle log: matches ignore upper/lower case,
# and player names in a line can be clicked to search for them.

def find_matches(text, query):
    """Where `query` appears in `text` (ignoring case), as (start, end)
    pairs, without overlaps. Nothing for an empty query."""
    query = (query or '').strip()
    if not query or not text:
        return []
    return [m.span() for m in re.finditer(re.escape(query), text, re.IGNORECASE)]


# FFXI character names: one capital, then lowercase letters, 3 to 15 long.
_PC_NAME = r'[A-Z][a-z]{2,14}'
# Who said a chat line, from the way the game writes it:
#   (Name) party   <Name> linkshell   [2]<Name> linkshell 2   {Name} unity
#   Name>> tell to you   >>Name : your tell   Name : say/shout   Name[Area]: yell
_SPEAKER = re.compile(
    r'^(?:\[[^\]\s]{1,8}\]\s?)?(?:'
    r'[(<{](' + _PC_NAME + r')[)>}]'
    r'|>>\s?(' + _PC_NAME + r')\s?:'
    r'|(' + _PC_NAME + r')(?:\s?>>|\[[^\]]*\]\s?:|\s?:)'
    r')')
# What can be a name worth clicking: party members, trusts ("Shantotto II"),
# pets ("Carbuncle"), alliance members.
_NAME_OK = re.compile(r"[A-Za-z][A-Za-z0-9' .\-]{1,23}$")


def chat_speaker(text):
    """The player who said a chat line, or None."""
    m = _SPEAKER.match(text or '')
    if not m:
        return None
    return next(g for g in m.groups() if g)


class NameBook:
    """Names of players seen in chat, the party and the battle log, so they
    can be found (and clicked) in any line."""

    def __init__(self):
        self.names = set()
        self._rx = None

    def add(self, name):
        if not isinstance(name, str):
            return False
        name = name.strip()
        if not _NAME_OK.match(name) or name in self.names:
            return False
        self.names.add(name)
        self._rx = None
        return True

    def learn_payload(self, payload):
        """Your name and your party's, from a status frame."""
        if not isinstance(payload, dict):
            return
        player = payload.get('player')
        if isinstance(player, dict):
            self.add(player.get('name'))
        for m in payload.get('partyMembers') or []:
            if isinstance(m, dict):
                self.add(m.get('name'))

    def spans(self, text):
        """Where known names appear in `text`, as (start, end) pairs."""
        if not self.names or not text:
            return []
        if self._rx is None:
            alts = '|'.join(re.escape(n) for n in sorted(self.names, key=len, reverse=True))
            self._rx = re.compile(r"(?<![A-Za-z0-9'])(?:" + alts + r")(?![A-Za-z0-9])")
        return [m.span() for m in self._rx.finditer(text)]


def battle_line_shown(line, shown):
    """A line shows when both its kind and its source are switched on."""
    kind = line.get('k') if line.get('k') in dict(BATTLE_KINDS) else 'other'
    src = line.get('s') if line.get('s') in dict(BATTLE_SOURCES) else 'you'
    return shown.get(kind, True) and shown.get(src, True)


def battle_color_key(line):
    col = line.get('col')
    return col if col in BATTLE_DEFAULT_COLORS else 'you'


class ActorStats:
    __slots__ = ('name', 'total', 'melee_hits', 'melee_misses', 'ranged_hits', 'ranged_misses', 'crits',
                 'ws_count', 'ws_total', 'ws_misses', 'ws_best', 'sc_total', 'magic_total', 'other_total',
                 'by_ws', 'est_total')

    def __init__(self, name):
        self.name = name
        self.total = 0
        self.melee_hits = self.melee_misses = self.ranged_hits = self.ranged_misses = self.crits = 0
        self.ws_count = self.ws_total = self.ws_misses = self.ws_best = 0
        self.sc_total = self.magic_total = self.other_total = 0
        self.by_ws = {}          # weapon skill -> [count, total]
        self.est_total = 0       # estimated Helix / Kaustra ticks (in total too)

    @property
    def accuracy(self):
        swings = self.melee_hits + self.melee_misses + self.ranged_hits + self.ranged_misses
        return None if not swings else (self.melee_hits + self.ranged_hits) / swings

    @property
    def crit_rate(self):
        hits = self.melee_hits + self.ranged_hits
        return None if not hits else self.crits / hits

    @property
    def ws_average(self):
        return None if not self.ws_count else self.ws_total / self.ws_count

    @property
    def ws_accuracy(self):
        tries = self.ws_count + self.ws_misses
        return None if not tries else self.ws_count / tries


class DamageMeter:
    """Adds up the damage you, your party and alliance deal, from battle lines."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.actors = {}
        self.started = time.time()

    def add(self, line):
        name = line.get('a')
        if not name or not isinstance(line, dict):
            return
        st = self.actors.get(name)
        if st is None:
            st = self.actors[name] = ActorStats(name)
        how = line.get('m')
        dmg = line.get('d') if isinstance(line.get('d'), (int, float)) else 0
        hit = line.get('h')
        st.total += dmg
        if how == 'melee':
            if hit == 0:
                st.melee_misses += 1
            elif dmg or hit == 1:
                st.melee_hits += 1
        elif how == 'ranged':
            if hit == 0:
                st.ranged_misses += 1
            else:
                st.ranged_hits += 1
        elif how == 'ws':
            if hit == 0:
                st.ws_misses += 1
            else:
                st.ws_count += 1
                st.ws_total += dmg
                st.ws_best = max(st.ws_best, dmg)
                name_ws = line.get('w') or '?'
                rec = st.by_ws.setdefault(name_ws, [0, 0])
                rec[0] += 1
                rec[1] += dmg
        elif how == 'sc':
            st.sc_total += dmg
        elif how == 'spell':
            st.magic_total += dmg
        elif how == 'dot':
            st.est_total += dmg
        else:
            st.other_total += dmg
        if line.get('cr') == 1 and how in ('melee', 'ranged'):
            st.crits += 1

    def rows(self):
        """Everyone with any damage, biggest first, with their share."""
        grand = sum(a.total for a in self.actors.values()) or 0
        rows = sorted(self.actors.values(), key=lambda a: (-a.total, a.name))
        return [(a, (a.total / grand) if grand else 0.0) for a in rows]
