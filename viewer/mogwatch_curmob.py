"""MogWatch viewer: "Current mob" on the Damage meter's Show list (1.12.1, PC and phone).

Shows only the fight against the mob you're on, and moves to the next mob by
itself, so each mob starts from fresh numbers (the saved fights in
mogwatch_fights.py, which keep everything, are untouched).

Which mob is "current":
  1. the mob you're targeting, once the party has hit it (its fight is going,
     or it was defeated less than RECENT seconds ago);
  2. otherwise the mob shown stays as it is while its fight is going, so
     dropping your target mid-fight doesn't lose it;
  3. once that fight is over, a fight the party is still in, or one that
     started since (a pull without you targeting it); the latest hit wins.
After a fight ends it stays on screen until the next one starts, so you can
read the result.

    install(fights)                         once, patches mogwatch_fights.FightBook
    track(book, target, zone_id, now)       every frame (mogwatch_multi.Character.feed)
"""
import time

KEY = 'cur'
RECENT = 120       # targeting a mob defeated this long ago still shows that fight

_installed = {}


def current(book):
    """The fight "Current mob" shows, or None."""
    f = getattr(book, '_cur_fight', None)
    return f if f is not None and f in book.fights[-200:] else None


def _set(book, f):
    if f is not current(book):
        book._cur_fight = f
        book.rev += 1
        book._cache = {}
        return True
    return False


def track(book, target, zone_id, now=None):
    """Follows your target (see above). True when the mob shown changed."""
    if book is None:
        return False
    now = time.time() if now is None else now
    tid = target.get('id') if isinstance(target, dict) else None
    if isinstance(tid, (int, float)) and not isinstance(tid, bool):
        tid = int(tid)
        f = book.open.get((tid, zone_id))
        if f is None:
            last = book._last_fight(tid, zone_id)
            if last is not None and last.why is not None and now - max(last.end, last.ended_at or 0) <= RECENT:
                f = last
        if f is not None:
            return _set(book, f)
    cur = current(book)
    if cur is not None and cur.why is None and cur in book.open.values():
        return False                    # still going: keep it
    # over (or nothing shown yet): a fight still going, or one that started since
    since = (cur.ended_at or cur.end) if cur is not None else None
    cands = [f for f in book.open.values() if f is not cur]
    cands += [f for f in book.fights[-50:] if f is not cur and (since is None or f.start >= since)]
    if cands:
        return _set(book, max(cands, key=lambda f: f.end))
    return False


def install(fights):
    """Adds "Current mob" to FightBook's Show list (PC and phone use the same list)."""
    if _installed.get('done'):
        return
    _installed['done'] = True
    Book = fights.FightBook
    plain_options, plain_fights_for = Book.options, Book.fights_for
    plain_meter_for, plain_describe = Book.meter_for, Book.describe
    plain_file_name = fights.file_name

    def options(self):
        out = plain_options(self)
        f = current(self)
        label = 'Current mob: %s' % f.name if f is not None else 'Current mob (starts with your next fight)'
        out.insert(1, (KEY, label))
        return out

    def fights_for(self, key):
        if key == KEY:
            f = current(self)
            return [f] if f is not None else []
        return plain_fights_for(self, key)

    def meter_for(self, key):
        if key == KEY:
            f = current(self)
            if f is not None:
                return plain_meter_for(self, f.key)
            m = fights.combat.DamageMeter()
            m.started = self.clock()
            m.fights = []
            return m
        return plain_meter_for(self, key)

    def describe(self, key):
        if key == KEY:
            f = current(self)
            if f is None:
                return 'no fight yet'
            # the mob's name is in the Show list already; keep this short (it sits beside the list)
            return ('Lv.%d · ' % f.level if f.level else '') + plain_describe(self, f.key)
        return plain_describe(self, key)

    def file_name(char_name, key, book):
        if key == KEY:
            f = current(book)
            return plain_file_name(char_name, f.key if f is not None else fights.ALL, book)
        return plain_file_name(char_name, key, book)

    Book.options, Book.fights_for, Book.meter_for, Book.describe = options, fights_for, meter_for, describe
    fights.file_name = file_name
