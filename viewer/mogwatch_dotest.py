"""MogWatch viewer: Helix and Kaustra estimates for the damage meter (1.8.0).

The game prints the first hit of a Helix or Kaustra but none of the damage
it does over time, so the meter would leave it out. This estimates the
ticks and credits them to the caster, marked as estimated (the meter's
"DoT est." and its own column in the CSV), using what BG-Wiki gives:

    Helix    each tick repeats the first hit's damage, every 10 seconds,
             at most 9,999 a tick. A Tier I replaces a Tier I; a Tier II
             replaces either. Modus Veritas doubles each tick (and halves
             the time left).
    Kaustra  each tick is about 1/4 of the first hit, every 3 seconds, at
             most 24,999 a tick. It ends if the enemy goes passive.

A DoT starts from the first hit MogWatch sees; casting it again restarts
it from the new hit. It stops when it wears off or is dispelled (the
addon's fights.lua says so), is overwritten, or the enemy is defeated or
despawns. If none of that is seen, it stops after the longest it can last.

Never more than the enemy lost: the ticks wait as "pending" and are
credited only as the enemy's HP falls further than the damage the game did
print explains. How much HP one percent is comes from the fight itself:
the printed damage, plus what's been credited, per percent lost, read
once the enemy is down at least 5% and its HP has settled. The game
rounds an enemy's HP percent down (it can show 0% and still be alive), so
that reading is never above the truth, and the HP it has surely lost is
one percent less than it shows (all of it once it's defeated). So an
estimate errs low rather than high, and catches up as the HP falls.
Damage from people outside your party and alliance isn't seen, which can
let a little more through; HP the enemy regains makes it credit less.

    DotEstimator()
        .feed(lines, fgt, now) -> [meter lines]    each frame's battle lines and fights part
"""
HELIX_EVERY, HELIX_CAP = 10.0, 9999
KAUSTRA_EVERY, KAUSTRA_CAP = 3.0, 24999
HELIX_LONGEST = 230.0       # the spell's duration in Windower's res files
KAUSTRA_LONGEST = 180.0
MIN_LOST = 0.05             # HP per percent is only read once the enemy is down this much
HELIX_BUFF, KAUSTRA_BUFF = 186, 23

_ELEMENTS = ('Geo', 'Hydro', 'Anemo', 'Pyro', 'Cryo', 'Iono', 'Nocto', 'Lumino')
HELIX_TIER = {}
for _e in _ELEMENTS:
    HELIX_TIER[_e + 'helix'] = 1
    HELIX_TIER[_e + 'helix II'] = 2


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class Dot:
    __slots__ = ('kind', 'caster', 'tick', 'tier', 'start', 'next_t', 'every', 'end_by', 'mv', 'engaged')

    def __init__(self, kind, caster, first_hit, tier, t):
        self.kind, self.caster, self.tier, self.start = kind, caster, tier, t
        if kind == 'helix':
            self.tick, self.every, self.end_by = min(first_hit, HELIX_CAP), HELIX_EVERY, t + HELIX_LONGEST
        else:
            self.tick, self.every, self.end_by = min(first_hit // 4, KAUSTRA_CAP), KAUSTRA_EVERY, t + KAUSTRA_LONGEST
        self.next_t = t + self.every
        self.mv = False
        self.engaged = False

    def amount(self):
        return min(self.tick * 2, HELIX_CAP) if self.mv else self.tick


class Mob:
    __slots__ = ('name', 'known', 'credited', 'per_pct', 'dots', 'pending', 'hpp', 'last_t', 'sig')

    def __init__(self, name):
        self.name = name
        self.known = 0          # damage the game printed
        self.credited = 0       # estimates credited
        self.per_pct = None     # HP per 1% lost: the best reading (none reads above the truth)
        self.dots = {}          # 'helix' / 'kaustra' -> Dot
        self.pending = {}       # (caster, kind) -> damage estimated but not credited yet
        self.hpp = None
        self.last_t = 0.0
        self.sig = None


class DotEstimator:
    def __init__(self):
        self.mobs = {}
        self.seen = None        # [addon session, last event number]

    def _mob(self, mob, name=None):
        m = self.mobs.get(mob)
        if m is None:
            m = self.mobs[mob] = Mob(name or '?')
            if len(self.mobs) > 64:         # forget the oldest quiet ones
                for k in sorted(self.mobs, key=lambda k: self.mobs[k].last_t)[:16]:
                    if k != mob and not self.mobs[k].dots and not self.mobs[k].pending:
                        del self.mobs[k]
        if name and m.name == '?':
            m.name = name
        return m

    def _events(self, fgt):
        if not isinstance(fgt, dict) or not isinstance(fgt.get('e'), list):
            return []
        session = fgt.get('s')
        last = self.seen[1] if self.seen and self.seen[0] == session else 0
        out = [e for e in fgt['e'] if isinstance(e, dict) and _num(e.get('n')) and e['n'] > last]
        if out or not self.seen or self.seen[0] != session:
            self.seen = [session, max([last] + [e['n'] for e in out])]
        return sorted(out, key=lambda e: e['n'])

    @staticmethod
    def _hp(fgt):
        out = {}
        if isinstance(fgt, dict) and isinstance(fgt.get('hp'), str):
            for part in fgt['hp'].split():
                bits = part.split(':')
                try:
                    out[int(bits[0])] = (int(bits[1]), int(bits[2]) if len(bits) > 2 else 0)
                except (ValueError, IndexError):
                    pass
        return out

    def feed(self, lines, fgt=None, now=0.0):
        """Reads a frame; returns the estimated meter lines to add (to the
        meter and saved fights, not the battle log)."""
        out = []
        for line in lines or ():
            if not isinstance(line, dict) or not _num(line.get('ti')) or not line.get('a'):
                continue
            mob = self._mob(int(line['ti']), line.get('tn'))
            t = line.get('t') if _num(line.get('t')) else now
            mob.last_t = max(mob.last_t, t)
            if line.get('m') == 'dot':
                continue
            d = line.get('d') if _num(line.get('d')) else 0
            mob.known += d
            sp = line.get('sp') or ''
            if sp in HELIX_TIER and d > 0:
                tier, old = HELIX_TIER[sp], mob.dots.get('helix')
                if old is None or tier == 2 or old.tier == 1:      # a Tier I doesn't replace a Tier II
                    mob.dots['helix'] = Dot('helix', line['a'], int(d), tier, t)
            elif sp == 'Kaustra' and d > 0:
                mob.dots['kaustra'] = Dot('kaustra', line['a'], int(d), 0, t)
            elif sp == 'Modus Veritas' and mob.dots.get('helix'):
                h = mob.dots['helix']
                h.mv = True
                h.end_by = t + max(0.0, h.end_by - t) / 2
        for e in self._events(fgt):
            if not _num(e.get('id')):
                continue
            mob = self.mobs.get(int(e['id']))
            if mob is None:
                continue
            if e.get('k') == 'o':
                mob.last_t = max(mob.last_t, now)
                mob.dots.pop('helix' if e.get('b') == HELIX_BUFF else 'kaustra' if e.get('b') == KAUSTRA_BUFF else None, None)
            elif e.get('k') in ('d', 'x'):
                self._tick(mob, now)
                if e.get('k') == 'd':
                    mob.hpp = 0
                out += self._credit(int(e['id']), mob, now, final=True)
                del self.mobs[int(e['id'])]
        for mid, (hpp, status) in self._hp(fgt).items():
            mob = self.mobs.get(mid)
            if mob is None:
                continue
            if hpp != mob.hpp:
                mob.last_t = max(mob.last_t, now)
            mob.hpp = hpp
            k = mob.dots.get('kaustra')
            if k is not None:
                if status == 1:
                    k.engaged = True
                elif status == 0 and k.engaged:          # gone passive: Kaustra ends
                    self._tick(mob, now, only='kaustra')
                    del mob.dots['kaustra']
        for mob in self.mobs.values():
            # HP per percent is read only once the HP has settled (the same HP and damage as the
            # frame before), so damage the HP hasn't caught up with yet can't make it read high
            sig = (mob.hpp, mob.known, mob.credited)
            if sig == mob.sig:
                self._read(mob)
            mob.sig = sig
        for mid, mob in list(self.mobs.items()):
            self._tick(mob, now)
            if mob.pending:
                out += self._credit(mid, mob, now)
        return out

    def _tick(self, mob, now, only=None):
        for kind, dot in list(mob.dots.items()):
            if only and kind != only:
                continue
            while dot.next_t <= min(now, dot.end_by):
                key = (dot.caster, kind)
                mob.pending[key] = mob.pending.get(key, 0) + dot.amount()
                dot.next_t += dot.every
            if now >= dot.end_by:
                del mob.dots[kind]
                mob.last_t = max(mob.last_t, now)

    @staticmethod
    def _read(mob):
        # the game rounds an enemy's HP percent down (it can sit at 0% alive), so the percent lost
        # it shows is at least what it really lost: printed damage over it is never above the truth
        lost = None if mob.hpp is None else 100 - mob.hpp
        if lost is not None and lost >= MIN_LOST * 100 and mob.known + mob.credited > 0:
            reading = (mob.known + mob.credited) / float(lost)
            mob.per_pct = reading if mob.per_pct is None else max(mob.per_pct, reading)

    def _credit(self, mid, mob, now, final=False):
        # ...and it has surely lost one percent less than it shows (all of it once defeated)
        lost = None if mob.hpp is None else (100 if mob.hpp == 0 and final else max(0, 100 - mob.hpp - 1))
        out = []
        if lost is not None and mob.per_pct is not None:
            room = int(lost * mob.per_pct - mob.known - mob.credited)
            for (caster, kind), amount in list(mob.pending.items()):
                if room <= 0:
                    break
                give = min(amount, room)
                room -= give
                mob.credited += give
                if give >= amount:
                    del mob.pending[(caster, kind)]
                else:
                    mob.pending[(caster, kind)] = amount - give
                out.append({'a': caster, 'm': 'dot', 'd': give, 'est': 1, 'w': kind.title(), 'ti': mid,
                            'tn': mob.name, 't': now})
        if final:
            mob.pending.clear()
        if not mob.dots and mob.pending and now - mob.last_t > 60:
            mob.pending.clear()             # its DoTs are over and its HP hasn't moved for a minute
        return out
