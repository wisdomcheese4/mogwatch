"""MogWatch: Run value in the Counter (1.11.0), PC and phone.

What this run's drops are worth at Auction House prices, from FFXIAH, worked
out when you tap Run value (prices are read only then, through
mogwatch_ffxiah.py: one page at a time, kept for 15 minutes).

The price of an item (single, or stack):
  * its last 10 sales on your server;
  * the median of those 10;
  * sales over 3x or under 1/3 of that median are left out (a 10x typo buy
    doesn't skew it);
  * the average of the rest.

Each full stack is priced at the stack price and what's left over at the
single price: 25 of a 12-stack item = 2 stacks + 1 single. When there's no
stack price, the stacks are priced as singles (and the other way round), and
it says so. Items with no sales (Rare/Ex and the like) count as nothing.

It can be turned off in Menu > Run value in Counter (AH prices): then it's
hidden in the Counter on the PC and the phone, and no prices are read for it.

The counts are the Counter's "this run" numbers (the first number on each
row). Gil isn't added: it's already gil.

    rv = RunValue()
    rv.start(char_key, counter_payload, done=None)   # on a thread
    rv.state(char_key) -> {'busy', 'done', 'of', 'total', 'rows', 'error', 'at'}
"""
import threading
import time

import mogwatch_ffxiah as ffxiah
import mogwatch_itemnames as itemnames

LAST_SALES = 10
SETTING = 'runValue'        # False: turned off in the menu (on unless turned off)
MENU_LABEL = 'Run value in Counter (AH prices)'
OUTLIER = 3.0


def median(values):
    v = sorted(values)
    if not v:
        return None
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2.0


def fair_price(sales):
    """Average of the last 10 sales without outliers (over 3x or under 1/3 of
    their median), or None with no sales. `sales` are FFXIAH's: [{'price',
    'at'}, ...] in any order."""
    good = [s for s in sales or [] if isinstance(s, dict) and isinstance(s.get('price'), int) and s['price'] > 0]
    good.sort(key=lambda s: s.get('at') or 0, reverse=True)
    prices = [s['price'] for s in good[:LAST_SALES]]
    med = median(prices)
    if not med:
        return None
    kept = [p for p in prices if med / OUTLIER <= p <= med * OUTLIER]
    return int(round(sum(kept) / float(len(kept)))) if kept else None


def item_value(count, stack_size, single, stack):
    """(gil, note) for `count` of an item: full stacks at the stack price,
    leftovers at the single price. None for gil when there are no prices."""
    count = int(count or 0)
    size = int(stack_size or 1)
    if count <= 0:
        return 0, ''
    if size <= 1:
        return (count * single, '') if single else (None, 'no sales')
    stacks, left = divmod(count, size)
    note = []
    if stacks and not stack:
        if not single:
            return None, 'no sales'
        stack = single * size
        note.append('stacks priced as singles')
    if left and not single:
        if not stack:
            return None, 'no sales'
        single = stack / float(size)
        note.append('singles priced from the stack price')
    return int(round(stacks * (stack or 0) + left * (single or 0))), ', '.join(note)


def run_items(counter):
    """[(item id, name, count this run)] from the Counter's frame: drops and
    personal drops with something this run."""
    out, seen = [], {}
    for key in ('dropItems', 'personalItems'):
        for it in (counter or {}).get(key) or []:
            if not isinstance(it, dict):
                continue
            iid, n = it.get('id'), it.get('sessionCount')
            if not isinstance(iid, (int, float)) or iid <= 0 or not isinstance(n, (int, float)) or n <= 0:
                continue
            iid = int(iid)
            if iid in seen:
                out[seen[iid]][2] += int(n)
                continue
            seen[iid] = len(out)
            out.append([iid, str(it.get('displayName') or it.get('name') or '#%d' % iid), int(n)])
    return [tuple(x) for x in out]


def gil(n):
    return '{:,}'.format(int(n)) if n is not None else '—'


class RunValue:
    def __init__(self, fetch=None, stack_of=None, load_settings=None, save_settings=None):
        self.load_settings = load_settings
        self.save_settings = save_settings
        self._fetch = fetch or ffxiah.fetch
        self._stack_of = stack_of
        self._states = {}
        self._lock = threading.Lock()

    def enabled(self):
        try:
            return (self.load_settings() if self.load_settings else {}).get(SETTING) is not False
        except Exception:
            return True

    def set_enabled(self, on):
        if self.load_settings is None or self.save_settings is None:
            return
        s = self.load_settings()
        s[SETTING] = bool(on)
        self.save_settings(s)

    def state(self, char):
        with self._lock:
            st = self._states.get(char or 'solo')
            return dict(st, rows=list(st['rows'])) if st else None

    def _set(self, char, **kw):
        with self._lock:
            st = self._states.setdefault(char or 'solo', {'busy': False, 'done': 0, 'of': 0, 'total': None,
                                                          'rows': [], 'error': '', 'at': 0})
            st.update(kw)

    def _stack(self, iid):
        if self._stack_of is not None:
            return self._stack_of(iid)
        if not itemnames.ready():
            itemnames.ensure()
            end = time.time() + 15
            while not itemnames.ready() and time.time() < end:
                time.sleep(0.2)
        return itemnames.stack(iid) or 1

    def start(self, char, counter, done=None, sid=None):
        """Works out the run's value on a thread. Returns (ok, message)."""
        if not self.enabled():
            return False, 'Run value is turned off (Menu > %s).' % MENU_LABEL
        sid = sid if sid is not None else ffxiah.server()
        if sid is None:
            return False, 'Pick your server first: Menu > AH price server.'
        items = run_items(counter)
        if not items:
            return False, 'Nothing has dropped this run yet.'
        st = self.state(char)
        if st and st['busy']:
            return False, 'Still working out the run value...'
        self._set(char, busy=True, done=0, of=len(items), total=None, rows=[], error='', at=time.time())

        def work():
            rows, total, failed = [], 0, 0
            for n, (iid, name, count) in enumerate(items):
                size = self._stack(iid)
                single = stack = None
                try:
                    single = fair_price(self._fetch(iid, False, sid=sid).get('sales'))
                    if size > 1 and count >= size:
                        stack = fair_price(self._fetch(iid, True, sid=sid).get('sales'))
                except ffxiah.FfxiahError as e:
                    failed += 1
                    self._set(char, error=str(e))
                except Exception as e:      # a page FFXIAH changed: that item only
                    failed += 1
                    self._set(char, error='could not read FFXIAH (%s)' % e)
                value, note = item_value(count, size, single, stack)
                rows.append({'id': iid, 'name': name, 'n': count, 'size': size, 'single': single, 'stack': stack,
                             'value': value, 'note': note})
                total += value or 0
                self._set(char, done=n + 1, rows=list(rows), total=total)
            rows.sort(key=lambda r: -(r['value'] or 0))
            self._set(char, busy=False, rows=rows, total=total, at=time.time(),
                      error=('%d item%s couldn\'t be priced: ' % (failed, '' if failed == 1 else 's')
                             + self.state(char)['error']) if failed else '')
            if done is not None:
                done()

        def safe():
            try:
                work()
            except Exception as e:      # never leave it stuck on "Reading prices"
                self._set(char, busy=False, error='could not work out the run value (%s)' % e)

        threading.Thread(target=safe, daemon=True).start()
        return True, 'Reading prices from FFXIAH...'

    # -- phones --

    def phone(self, counter_for, default_char):
        rv = self

        class Phone:
            def post(self, path, body):
                """POST /api/counter/runvalue {char}: start working it out."""
                if path != '/api/counter/runvalue':
                    return None
                char = body.get('char') if isinstance(body.get('char'), str) else None
                char = char or default_char()
                ok, msg = rv.start(char, counter_for(char))
                return (200 if ok else 400), {'ok': ok, 'msg': msg, 'error': '' if ok else msg}

        return Phone()

    def extra_for(self, char):
        if not self.enabled():
            return {'runValue': {'off': True}}
        st = self.state(char)
        if not st:
            return {'runValue': None}
        return {'runValue': {'busy': st['busy'], 'done': st['done'], 'of': st['of'], 'total': st['total'],
                             'error': st['error'], 'rows': [dict(r, text=row_text(r)) for r in st['rows']]}}


def row_text(r):
    """'25 × 1,200 = 30,000' with the stack split, for one row."""
    if r['value'] is None:
        return 'no sales on FFXIAH'
    size, n = r['size'], r['n']
    if size > 1 and n >= size:
        stacks, left = divmod(n, size)
        parts = ['%d stack%s × %s' % (stacks, '' if stacks == 1 else 's', gil(r['stack'] or (r['single'] or 0) * size))]
        if left:
            parts.append('%d × %s' % (left, gil(r['single'] or (r['stack'] or 0) / float(size))))
        text = ' + '.join(parts)
    else:
        text = '%d × %s' % (n, gil(r['single']))
    return text + (' (%s)' % r['note'] if r['note'] else '')


# ------------------------------------------------------------------ PC (the Counter tab)

def add_row(view, rv, char, before=None):
    """Run value: [Run value] ≈ 123,456 gil   Details... in the Counter tab."""
    import tkinter as tk
    from tkinter import ttk
    import mogwatch_gamecmd as gamecmd
    th = gamecmd.THEME
    row = tk.Frame(view, bg=th['BG'])
    row.pack(fill='x', padx=10, pady=(0, 4), **({'before': before} if before is not None else {}))
    tk.Label(row, text='Run value:', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8)).pack(side='left')
    total = tk.Label(row, text='', bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 10, 'bold'), anchor='w')
    msg = tk.Label(row, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w')

    def show():
        st = rv.state(char())
        if not st:
            total.config(text='')
            msg.config(text='AH prices from FFXIAH, when you tap')
            return
        if st['busy']:
            total.config(text='%s gil so far' % gil(st['total'] or 0))
            msg.config(text='Reading prices... %d of %d items' % (st['done'], st['of']))
        else:
            total.config(text='≈ %s gil' % gil(st['total'] or 0))
            msg.config(text=(st['error'] or '%d item%s, %s' % (len(st['rows']), '' if len(st['rows']) == 1 else 's',
                                                               ffxiah.CREDIT)),
                       fg=th['BAD'] if st['error'] else th['MUTED'])

    nxt = [None]

    def tick():
        try:
            if not row.winfo_exists():
                return
            on = rv.enabled()           # Menu > Run value in Counter (on or off)
            if row.winfo_manager():
                slaves = view.pack_slaves()
                if row in slaves and slaves.index(row) + 1 < len(slaves):
                    nxt[0] = slaves[slaves.index(row) + 1]      # its place, to come back to
            if on and not row.winfo_manager():
                spot = nxt[0] if nxt[0] is not None and nxt[0].winfo_manager() else before
                row.pack(fill='x', padx=10, pady=(0, 4), **({'before': spot} if spot is not None else {}))
            elif not on and row.winfo_manager():
                row.pack_forget()
            show()
            st = rv.state(char())
            row.after(500 if st and st['busy'] else 700, tick)
        except tk.TclError:
            pass

    def go():
        ok, text = rv.start(char(), getattr(view, '_last_payload', None) or {})
        if not ok:
            msg.config(text=text, fg=th['BAD'])
            if 'server' in text:
                import mogwatch_ahprice as ahprice
                ahprice.need_server(view)
        else:
            show()

    ttk.Button(row, text='Run value', command=go).pack(side='left', padx=(4, 0))
    ttk.Button(row, text='Details...', command=lambda: details(view, rv, char())).pack(side='left', padx=(4, 0))
    total.pack(side='left', padx=(8, 0))
    msg.pack(side='left', padx=(8, 0), fill='x', expand=True)
    # The Counter asks for no more height than before: the list's starting
    # height gives up this row's (the list still grows to fill the page).
    canvas = getattr(view, '_list_canvas', None)
    if canvas is not None:
        try:
            row.update_idletasks()
            canvas.configure(height=max(40, int(float(canvas.cget('height'))) - row.winfo_reqheight() - 4))
        except (tk.TclError, ValueError):
            pass
    tick()
    return row


def details(parent, rv, char):
    """A window listing each item: count, how it's priced, and its value."""
    import tkinter as tk
    import mogwatch_gamecmd as gamecmd
    import mogwatch_dialogs as dialogs
    th = gamecmd.THEME
    top = tk.Toplevel(parent.winfo_toplevel())
    top.title('MogWatch - Run value')
    top.configure(bg=th['BG'])
    top.transient(parent.winfo_toplevel())
    head = tk.Label(top, text='', bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 12, 'bold'), anchor='w')
    head.pack(fill='x', padx=12, pady=(12, 4))
    body = tk.Frame(top, bg=th['PANEL_BG'])
    body.pack(fill='both', expand=True, padx=12)
    tk.Label(top, text='Each price: the last %d FFXIAH sales, leaving out any over 3x or under 1/3 of their median, '
             'averaged. Full stacks at the stack price, the rest at the single price. %s.' % (LAST_SALES, ffxiah.CREDIT),
             bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), justify='left', wraplength=460, anchor='w').pack(
        fill='x', padx=12, pady=(6, 12))
    sig = [None]

    def fill():
        try:
            if not top.winfo_exists():
                return
        except tk.TclError:
            return
        st = rv.state(char) or {'rows': [], 'total': None, 'busy': False}
        s = repr(st)
        if s != sig[0]:
            sig[0] = s
            head.config(text=('Reading prices...  ' if st['busy'] else 'This run: ≈ ') + '%s gil' % gil(st['total'] or 0))
            for w in body.winfo_children():
                w.destroy()
            if not st['rows']:
                tk.Label(body, text='Tap Run value in the Counter first.', bg=th['PANEL_BG'], fg=th['MUTED'],
                         font=(th['FONT'], 9)).pack(anchor='w', padx=8, pady=8)
            for r in st['rows']:
                line = tk.Frame(body, bg=th['PANEL_BG'])
                line.pack(fill='x', padx=8, pady=2)
                tk.Label(line, text=r['name'], bg=th['PANEL_BG'], fg=th['TEXT'], font=(th['FONT'], 10), width=24,
                         anchor='w').pack(side='left')
                tk.Label(line, text=row_text(r), bg=th['PANEL_BG'], fg=th['MUTED'], font=(th['FONT'], 9),
                         anchor='w').pack(side='left', fill='x', expand=True)
                tk.Label(line, text=gil(r['value']), bg=th['PANEL_BG'], fg=th['GOLD_LIGHT'] if r['value'] else th['MUTED'],
                         font=(th['FONT'], 10, 'bold'), anchor='e').pack(side='right')
        top.after(700, fill)

    fill()
    dialogs.place_over(top, parent)
    return top


def install_menu(menu, rv):
    """Menu > Run value in Counter (AH prices): on or off."""
    import tkinter as tk
    var = tk.BooleanVar(value=rv.enabled())
    menu.add_checkbutton(label=MENU_LABEL, variable=var, command=lambda: rv.set_enabled(var.get()))
    return var
