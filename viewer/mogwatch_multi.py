"""
MogWatch multi-box
------------------
When you play several characters at once, each game window runs the
MogWatch addon and every status frame says whose it is (charId and
charName). This keeps each character's data apart -- its latest frame,
chat, battle log and damage meter -- and builds the shared map: your other
characters in the same zone are drawn on the map of the one you're
looking at, and what they can see is added to it, merged by entity ID so
nothing shows twice.

With one character nothing changes: there is one entry and the map is
that character's own.

No tkinter here, so it can be tested on its own.
"""

import time

try:
    import mogwatch_combat as combat
except ImportError:  # pragma: no cover - only when run from elsewhere
    combat = None
try:
    import mogwatch_exp as exp_tracker          # EXP tracker (1.6.0)
except ImportError:  # pragma: no cover
    exp_tracker = None
try:
    import mogwatch_exemplar  # noqa: F401      # exemplar points in the EXP tracker (1.6.0)
except ImportError:  # pragma: no cover
    pass
try:
    import mogwatch_currency as currency        # Currency page (1.6.0)
except ImportError:  # pragma: no cover
    currency = None
try:
    import mogwatch_currencymenu  # noqa: F401  # every currency from the game's lists (1.6.0)
except ImportError:  # pragma: no cover
    pass
try:                                            # crafting and the market (1.7.0)
    import mogwatch_synthlog as synthlog
    import mogwatch_craftskills as craftskills
    import mogwatch_bazaarlog as bazaarlog
    import mogwatch_ahlistings as ahlistings
except ImportError:  # pragma: no cover
    synthlog = craftskills = bazaarlog = ahlistings = None
try:
    import mogwatch_fights as fights            # saved fights for the damage meter (1.8.0)
    import mogwatch_dotest as dotest            # Helix and Kaustra estimates (1.8.0)
except ImportError:  # pragma: no cover
    fights = dotest = None
try:
    import mogwatch_curmob as curmob            # "Current mob" on the damage meter (1.12.1)
    if fights is not None:
        curmob.install(fights)
except ImportError:  # pragma: no cover
    curmob = None
try:
    import mogwatch_tempitems as tempitems      # temporary items (1.6.0)
except ImportError:  # pragma: no cover
    tempitems = None

STALE_SECONDS = 120        # a character not heard from for this long is dropped
MAP_FRESH_SECONDS = 10     # another character's map data older than this isn't merged


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def char_key(char_id=None, name=None):
    """The key a character is filed under: its ID when the addon sends
    one, otherwise its name (older addons)."""
    if _num(char_id) and char_id:
        return 'id:%d' % int(char_id)
    if isinstance(name, str) and name.strip():
        return 'name:%s' % name.strip()
    return 'solo'


def payload_key(payload):
    player = payload.get('player') if isinstance(payload.get('player'), dict) else {}
    return char_key(payload.get('charId'), payload.get('charName') or player.get('name'))


def zone_of(payload):
    player = (payload or {}).get('player') or {}
    z = player.get('zoneId')
    return int(z) if _num(z) else None


class Character:
    """One character's data, kept whether or not it's the one on screen."""

    def __init__(self, key, name=''):
        self.key = key
        self.name = name
        self.char_id = None
        self.payload = None
        self.last_seen = 0.0
        self.chat_history = []
        self.battle_history = []
        self.meter = combat.DamageMeter() if combat else None
        self.fights = fights.FightBook() if fights else None
        self.dots = dotest.DotEstimator() if dotest else None
        self.exp = exp_tracker.ExpTracker() if exp_tracker else None
        self.currency = currency.CurrencyBook() if currency else None
        self.synth = synthlog.SynthBook() if synthlog else None
        self.crafts = craftskills.CraftBook() if craftskills else None
        self.bazaar = bazaarlog.BazaarBook() if bazaarlog else None
        self.ah = ahlistings.AhBook() if ahlistings else None
        self.have = {}                  # item id (text) -> {'inv', 'all'}: the last bag counts asked for
        # bags arrive one per frame; put back together here
        self.inventory = {'bags': {}, 'order': [], 'gil': None, 'rev': 0}

    @property
    def zone_id(self):
        return zone_of(self.payload)

    @property
    def zone_name(self):
        return ((self.payload or {}).get('player') or {}).get('location') or ''

    def ingest(self, payload, now_wall=None):
        """Keeps the frame and adds its new chat and battle lines."""
        now_wall = time.time() if now_wall is None else now_wall
        self.payload = payload
        player = payload.get('player') or {}
        self.name = payload.get('charName') or player.get('name') or self.name
        if _num(payload.get('charId')):
            self.char_id = int(payload['charId'])
        battle = [l for l in (payload.get('battle') or []) if isinstance(l, dict)]
        for line in battle:
            line.setdefault('rt', now_wall)
        # Helix and Kaustra ticks the game doesn't print, estimated (mogwatch_dotest.py):
        # for the meter and saved fights only, not the battle log.
        estimated = self.dots.feed(battle, payload.get('fgt'), now_wall) if self.dots is not None else []
        if self.meter is not None:
            for line in battle + estimated:
                self.meter.add(line)
        if self.fights is not None:      # each fight saved by mob (mogwatch_fights.py)
            self.fights.set_name(self.name)
            self.fights.feed(battle + estimated, self.zone_id, self.zone_name, payload.get('fgt'), now_wall)
            if curmob is not None:
                curmob.track(self.fights, payload.get('target'), self.zone_id, now_wall)
        if battle:
            self.battle_history.extend(battle)
            del self.battle_history[:-3000]
        inv = payload.get('inv')
        if isinstance(inv, dict):
            merge_inventory(self.inventory, inv)
        if tempitems is not None:
            tempitems.merge(self.inventory, payload.get('tmp'))
        # in your Mog House: Mog Safe, Storage and Locker moves (mogwatch_mhmove.py)
        mh = payload.get('mh') is True
        if self.inventory.get('mh', False) != mh:
            self.inventory['mh'] = mh
            self.inventory['rev'] += 1
        if self.exp is not None:
            self.exp.feed(payload.get('xp'))
        if self.currency is not None:
            self.currency.set_name(self.name)
            self.currency.feed(payload.get('cur'))
            if hasattr(self.currency, 'feed_menu'):     # every currency, from the game's lists (mogwatch_currencymenu.py)
                self.currency.feed_menu(payload.get('curm'))
        if self.synth is not None:      # synth log, craft skills, bazaar sales, AH listings (1.7.0)
            for book in (self.synth, self.crafts, self.bazaar, self.ah):
                book.set_name(self.name)
            new = self.synth.feed(payload.get('syn'))
            self.crafts.feed(payload.get('csk'))
            if new:
                self.crafts.add_results(new)
            self.bazaar.feed(payload.get('baz'))
            self.ah.feed(payload.get('ahl'))
            have = payload.get('have')      # bag counts the recipe lookup asked for (bagcount.lua)
            if isinstance(have, dict) and isinstance(have.get('c'), dict):
                self.have = dict(getattr(self, 'have', None) or {}, **{str(k): v for k, v in have['c'].items()
                                                                     if isinstance(v, dict)})
        chat = [l for l in (payload.get('chat') or []) if isinstance(l, dict)]
        for line in chat:
            line.setdefault('rt', now_wall)   # older addons send no time: record when it arrived
        if chat:
            self.chat_history.extend(chat)
            del self.chat_history[:-1000]


class Roster:
    """Every character MogWatch is hearing from, and which one is shown."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.chars = {}            # key -> Character, in the order first heard
        self.selected = None       # key of the character on screen
        # Views are built before any game data arrives; they use this one,
        # which becomes the first character heard from.
        self._placeholder = Character('solo')

    @property
    def current(self):
        if self.selected in self.chars:
            return self.chars[self.selected]
        return self._placeholder

    def ordered(self):
        return list(self.chars.values())

    @property
    def multi(self):
        return len(self.chars) > 1

    def add(self, payload, now_wall=None):
        """Files a status frame. Returns (character, is_new)."""
        key = payload_key(payload)
        if key == 'solo' and self.chars:
            key = self.current.key      # a frame that doesn't say whose: the one on screen
        char = self.chars.get(key)
        new = char is None
        if new:
            if not self.chars and self._placeholder is not None:
                # The first character keeps what the views were built with.
                char = self._placeholder
                char.key = key
                self._placeholder = None
            else:
                char = Character(key)
            self.chars[key] = char
            if self.selected not in self.chars:
                self.selected = key
        char.last_seen = self.clock()
        char.ingest(payload, now_wall)
        return char, new

    def select(self, key):
        if key in self.chars and key != self.selected:
            self.selected = key
            return True
        return False

    def prune(self):
        """Drops characters not heard from for a while (logged out, closed).
        The last one left is always kept. Returns the keys dropped."""
        now = self.clock()
        gone = [k for k, c in self.chars.items() if now - c.last_seen > STALE_SECONDS]
        if self.chars and len(gone) == len(self.chars):
            # keep the most recently heard one
            newest = max(self.chars.values(), key=lambda c: c.last_seen).key
            gone = [k for k in gone if k != newest]
        for k in gone:
            del self.chars[k]
        if gone and self.selected not in self.chars and self.chars:
            self.selected = next(iter(self.chars))
        return gone

    def others_in_zone(self, char):
        """Your other characters in the same zone as `char`, with fresh data."""
        if char is None or char.payload is None or char.zone_id is None:
            return []
        now = self.clock()
        return [c for c in self.chars.values()
                if c is not char and c.payload is not None and c.zone_id == char.zone_id
                and now - c.last_seen <= MAP_FRESH_SECONDS]

    def map_payload(self, char=None):
        """The frame the map draws for `char` (default: the one on screen):
        its own, plus your other characters in the zone and what they see."""
        char = char or self.current
        if char.payload is None:
            return None
        return merge_map(char.payload, [c.payload for c in self.others_in_zone(char)])

    def summary(self):
        """Characters for a switcher: key, name, job and zone."""
        out = []
        for c in self.chars.values():
            p = (c.payload or {}).get('player') or {}
            job = (p.get('job') or '') + ('/' + p['subjob'] if p.get('subjob') else '')
            out.append({'key': c.key, 'name': c.name or '?', 'job': job, 'zone': c.zone_name,
                        'zoneId': c.zone_id})
        return out


def _dot_key(d):
    if _num(d.get('id')):
        return ('id', int(d['id']))
    return ('i', d.get('i'), d.get('n'))


def merge_map(base, others):
    """The map frame for `base` with `others` (your characters in the same
    zone) merged in:
      mapDots   base's dots, then anything only the others can see, merged
                by entity ID so a mob seen by two characters shows once;
                your own characters are left out of the dots...
      myChars   ...and listed here instead, drawn like you: name, spot,
                facing.
      partyMarks  base's markers plus the others', one per name.
    Players' entity indexes differ from one game window to the next, so a
    player seen only by another character gets no index (it can't be your
    target anyway). Mobs and NPCs share indexes, so those stay."""
    if not others:
        return base
    my_ids, my_names = set(), set()
    for p in [base] + list(others):
        if _num(p.get('charId')):
            my_ids.add(int(p['charId']))
        name = p.get('charName') or ((p.get('player') or {}).get('name'))
        if name:
            my_names.add(name)

    def mine(d):
        return (_num(d.get('id')) and int(d['id']) in my_ids) or (d.get('t') in ('pc', 'party')
                                                                     and d.get('n') in my_names)

    dots, seen = [], set()
    for d in base.get('mapDots') or []:
        if not isinstance(d, dict) or mine(d):
            continue
        seen.add(_dot_key(d))
        dots.append(d)
    for p in others:
        for d in p.get('mapDots') or []:
            if not isinstance(d, dict) or mine(d):
                continue
            k = _dot_key(d)
            if k in seen:
                continue
            seen.add(k)
            d = dict(d)
            if d.get('t') in ('pc', 'party'):
                d['i'] = None
            # "claimed by us" was worked out against the other character's
            # party; claimed by any of your characters still means yours.
            dots.append(d)

    my_chars = []
    for p in others:
        pl = p.get('player') or {}
        if _num(pl.get('locationX')) and _num(pl.get('locationY')):
            my_chars.append({'n': pl.get('name') or p.get('charName') or '?',
                             'id': p.get('charId'),
                             'x': pl['locationX'], 'y': pl['locationY'],
                             'z': pl.get('elevation') if _num(pl.get('elevation')) else None,
                             'h': pl.get('heading') if _num(pl.get('heading')) else None,
                             'job': pl.get('job') or '', 'hpp': pl.get('hpp')})

    marks, mark_names = [], set()
    for p in [base] + list(others):
        for m in p.get('partyMarks') or []:
            if not isinstance(m, dict):
                continue
            n = m.get('n')
            if n in my_names or (n and n in mark_names):
                continue
            mark_names.add(n)
            marks.append(m)

    merged = dict(base)
    merged['mapDots'] = dots
    merged['myChars'] = my_chars
    merged['partyMarks'] = marks
    return merged


# ---------------------------------------------------------------- inventory

def merge_inventory(store, part):
    """Adds one bag from a status frame to a character's inventory.
    `store` is {'bags': {key: bag}, 'order': [keys], 'gil', 'rev'}; rev
    goes up whenever something changed."""
    changed = False
    order = [k for k in (part.get('bags') or []) if isinstance(k, str)]
    if order and order != store['order']:
        store['order'] = order
        for k in list(store['bags']):
            if k not in order:
                del store['bags'][k]
        changed = True
    bag = part.get('bag')
    if isinstance(bag, dict) and isinstance(bag.get('b'), str):
        if store['bags'].get(bag['b']) != bag:
            store['bags'][bag['b']] = bag
            changed = True
    if isinstance(part.get('gil'), (int, float)) and part['gil'] != store['gil']:
        store['gil'] = part['gil']
        changed = True
    if changed:
        store['rev'] += 1
    return changed


def inventory_bags(store):
    """The bags in game order: [{'b', 'n', 'max', 'used', 'free', 'it'}];
    bags not received yet have it=None."""
    out = []
    for k in store['order']:
        bag = store['bags'].get(k)
        if bag is None:
            out.append({'b': k, 'n': k, 'max': None, 'used': None, 'free': None, 'it': None})
        else:
            mx, used = bag.get('max') or 0, bag.get('used') or 0
            out.append({'b': k, 'n': bag.get('n') or k, 'max': mx, 'used': used, 'free': max(0, mx - used),
                        'it': [i for i in (bag.get('it') or []) if isinstance(i, list) and len(i) >= 2]})
    return out


def inventory_search(store, query, bag_key=None):
    """Items whose name contains `query` (any case), across every bag or
    just `bag_key`: [(name, count, bag name)], sorted by name. An empty
    query lists everything."""
    q = (query or '').strip().lower()
    rows = []
    for bag in inventory_bags(store):
        if bag['it'] is None or (bag_key and bag['b'] != bag_key):
            continue
        for name, count in ((i[0], i[1]) for i in bag['it']):
            if not q or q in str(name).lower():
                rows.append((str(name), count, bag['n']))
    rows.sort(key=lambda r: (r[0].lower(), r[2]))
    return rows


def inventory_rows(store, query, bag_key=None):
    """Like inventory_search, with each item's bag key and its entry
    ([name, count, id, actions, slots] from a 1.4.0 addon) for equipping and
    using: [{'name', 'count', 'bag', 'b', 'entry'}]. A search is sorted by
    name; browsing keeps each bag in the order the addon sent it (the game's
    own sort), bag by bag. An older addon's bags (no item numbers) go by name."""
    q = (query or '').strip().lower()
    rows = []
    for bag in inventory_bags(store):
        if bag['it'] is None or (bag_key and bag['b'] != bag_key):
            continue
        items = bag['it']
        if not q and not all(len(i) >= 3 for i in items):
            items = sorted(items, key=lambda i: str(i[0]).lower())
        for i in items:
            if not q or q in str(i[0]).lower():
                rows.append({'name': str(i[0]), 'count': i[1], 'bag': bag['n'], 'b': bag['b'], 'entry': i})
    if q:
        rows.sort(key=lambda r: (r['name'].lower(), r['bag']))
    return rows
