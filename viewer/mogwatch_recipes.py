"""MogWatch viewer: Recipe lookup (Craft > Recipes).

Type an item's name (from Windower's item list, mogwatch_itemnames.py),
pick it, and MogWatch reads the recipes that make it from the item's
FFXIAH page (mogwatch_ffxiah.py) and its own recipe book
(mogwatch_recipebook.py: FFXIAH's page leaves many out): the crystal, the ingredients, and the
craft levels (skill caps) it needs. Ingredients you have are marked (your
addon counts them in every bag it can reach: modules/bagcount.lua), and
the ones you're missing make a shopping list with FFXIAH's median prices
on your server.

Synth asks the game for one synthesis of that recipe (modules/synthcmd.lua):
one tap, one synth; nothing repeats, queues or retries. It needs game
commands on (Menu > Game commands: off until you turn them on, PIN, local
network only), and goes ahead only when the crystal and every ingredient
are in your inventory; otherwise it says what's missing.

    RecipeView(master, game_cmds, current_char, open_settings, send_line, payload_for, icons=None)
"""
import re
import tkinter as tk
from tkinter import ttk

import mogwatch_ffxiah as ffxiah
import mogwatch_gamecmd as gamecmd
import mogwatch_recipebook as recipebook
import mogwatch_recipes_more as more
import mogwatch_recipeicons as recipeicons
import mogwatch_rows as rows
import mogwatch_itemnames as itemnames
import mogwatch_fontsize as fontsize

SPEC_RE = re.compile(r'^\d+:\d+(,\d+:\d+){0,7}$')


def check(args):
    if len(args) < 2 or not str(args[0]).isdigit() or not SPEC_RE.match(str(args[1])):
        return 'That recipe can\'t be sent.'
    if sum(int(p.split(':')[1]) for p in str(args[1]).split(',')) > 8:
        return 'A synthesis takes 8 ingredients at most.'
    return None


gamecmd.EXTRA_CHECKS['synth'] = check


def recipes_making(result, item_id):
    """The recipes that make an item: those on its page (which also lists the
    ones it's an ingredient in), then the recipe book's others."""
    out = []
    for r in result.get('recipes') or []:
        ids = [m['id'] for m in r['results']]
        if item_id in ids:
            out.append(r)
    return recipebook.merge(out, item_id, result)


def skill_text(r):
    text = ', '.join('%s %s' % (s['craft'], '(level not known)' if s['level'] == '?' else s['level'])
                     for s in r['skills']) or 'no craft level listed'
    if r['skills'] and r['skills'][0]['craft'] == 'Any craft':
        text = 'Any craft, from ' + r['ingredients'][0]['name']
    if r.get('other'):      # for a guild kit: recipes that make something else
        text += ' (makes %s)' % r['results'][0]['name']
    return text + (' (desynthesis of %s)' % r['ingredients'][0]['name'] if r.get('desynth') else '') + (' + guild key item' if r.get('key_item') else '')


def spec(r):
    return ','.join('%d:%d' % (i['id'], i['n']) for i in r['ingredients'])


def shopping(r, have):
    """[(name, missing, median each, stack median)], total (None if a price is unknown).
    have: {id: count in every bag} (or {} before the addon answered)."""
    rows, total, known = [], 0, True
    for it in [dict(r['crystal'], n=1)] + r['ingredients']:
        missing = max(0, it['n'] - have.get(it['id'], 0))
        if not missing:
            continue
        each = it.get('median') or None
        rows.append((it['name'], missing, each, it.get('stack_median') or None))
        if each:
            total += each * missing
        else:
            known = False
    return rows, (total if known else None)


class RecipeView(tk.Frame):
    def __init__(self, master, game_cmds, current_char, open_settings, send_line, payload_for, icons=None):
        th = gamecmd.THEME
        super().__init__(master, bg=th['BG'])
        self.cmds, self.current_char, self.send_line, self.payload_for = game_cmds, current_char, send_line, payload_for
        self.open_settings = open_settings
        self.icons = icons          # item pictures (mogwatch_icons.TkIcons), or None
        self.item = None            # (id, name)
        self.result = None          # the FFXIAH page
        self.recipes = []
        self.price_note = ''        # why there are no prices, when only the recipe book answered
        self.have = {}              # id -> {'inv', 'all'}
        tk.Label(self, text='RECIPES', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9, 'bold'),
                 anchor='w').pack(fill='x', padx=10, pady=(10, 4))
        bar = tk.Frame(self, bg=th['BG'])
        bar.pack(fill='x', padx=10)
        tk.Label(bar, text='Item:', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9)).pack(side='left')
        self.query = tk.StringVar()
        self.entry = ttk.Entry(bar, textvariable=self.query, width=30)
        self.entry.pack(side='left', padx=(6, 0))
        self.entry.bind('<Return>', lambda e: self._pick_first())
        self.entry.bind('<Down>', lambda e: (self.matches.focus_set(), self.matches.selection_set(0)) if self.matches.size() else None)
        self.note = tk.Label(bar, text='', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 9))
        self.note.pack(side='left', padx=(8, 0))
        self.matches = recipeicons.PickList(self, icons, self._picked)     # with each item's picture
        self._match_ids = []
        cb = self.query.trace_add('write', lambda *_a: self._search())
        def gone(e, cb=cb):
            # let go of the variable here, on Tk's thread: if this view were later freed by Python's cycle
            # collector on another thread (FFXIAH, phone server), the variable's cleanup would call Tk from there
            if e.widget is self and self.query is not None:
                self.query.trace_remove('write', cb)
                self.query = None
        self.bind('<Destroy>', gone, add='+')

        head = tk.Frame(self, bg=th['BG'])
        head.pack(fill='x', padx=10, pady=(8, 2))
        self.title = tk.Label(head, text='', bg=th['BG'], fg=th['GOLD_LIGHT'], font=(th['FONT'], 11, 'bold'))
        self.title.pack(side='left')
        self.choose = ttk.Combobox(head, state='readonly', width=42)
        self.choose.bind('<<ComboboxSelected>>', lambda e: self._show())
        self.skill = tk.Label(self, text='', bg=th['BG'], fg=th['TEXT'], font=(th['FONT'], 9), anchor='w',
                              justify='left', wraplength=fontsize.px(620))
        self.skill.pack(fill='x', padx=10)
        wrap = tk.Frame(self, bg=th['BG'])
        wrap.pack(fill='both', expand=True, padx=10, pady=(4, 0))
        self.tree = rows.RowList(wrap, 'line')     # one under another with a thin line, like the phone
        self.tree.pack(fill='both', expand=True)
        actions = tk.Frame(self, bg=th['BG'])
        actions.pack(fill='x', padx=10, pady=(6, 0))
        self.synth_button = ttk.Button(actions, text='Synth (one)', command=self._synth, state='disabled')
        self.synth_button.pack(side='left')
        ttk.Button(actions, text='Check my bags', command=self._ask_have).pack(side='left', padx=(6, 0))
        self.result_label = gamecmd.ResultLabel(actions, game_cmds) if game_cmds is not None else None
        if self.result_label is not None:
            self.result_label.pack(side='left', padx=(10, 0), fill='x', expand=True)
        tk.Label(self, text='Recipes from FFXIAH.com, LandSandBoat and BG-Wiki, prices from FFXIAH.com (on your server: Menu > AH price server). Synth sends '
                            'one synthesis, once, only with game commands on and everything in your inventory. Each '
                            'recipe needs one synthesis done by hand in game first, so MogWatch can learn the game\'s '
                            'check for it.', bg=th['BG'], fg=th['MUTED'], font=(th['FONT'], 8), anchor='w',
                 justify='left', wraplength=fontsize.px(620)).pack(fill='x', padx=10, pady=(6, 10))
        payload = payload_for() or {}
        itemnames.note_payload(payload)
        self._waiting_names = False
        if not itemnames.ensure():
            self.note.configure(text='Reading item names...' if itemnames._state['root'] else
                                'Waiting for the game (item names come from Windower)...')
            self._wait_names()

    # -- search -----------------------------------------------------------
    def _wait_names(self):
        # the names are read on a thread; look for them from here (Tk can't be called from there)
        if self._waiting_names:
            return
        self._waiting_names = True

        def poll():
            if not self.winfo_exists():
                return
            if itemnames.ready() or (itemnames._state['root'] and not itemnames._state['loading']
                                     and itemnames._state['names'] is None and self._tries > 3):
                self._waiting_names = False
                self._names_ready()
                return
            self._tries += 1
            if itemnames._state['root'] and not itemnames._state['loading']:
                itemnames.ensure()
            self.after(250, poll)
        self._tries = 0
        self.after(250, poll)

    def _names_ready(self):
        if not self.winfo_exists():
            return
        self.note.configure(text='' if itemnames.ready() else 'Windower\'s item list wasn\'t found.')
        self._search()

    def _search(self):
        q = self.query.get().strip()
        if self.item is not None and q == self.item[1]:
            return
        hits = itemnames.search(q, 30, recipebook.has) if len(q) >= 2 else []
        self._match_ids = [iid for iid, _n in hits]
        self.matches.set_hits(hits)
        if hits:
            if not self.matches.winfo_ismapped():
                self.matches.pack(fill='x', padx=10, pady=(2, 0), after=self.entry.master)
        else:
            self.matches.pack_forget()

    def _pick_first(self):
        if self._match_ids:
            self.matches.selection_clear(0, 'end')
            self.matches.selection_set(0)
            self._picked()

    def _picked(self):
        sel = self.matches.curselection()
        if not sel:
            return
        iid = self._match_ids[sel[0]]
        name = self.matches.get(sel[0])
        self.matches.pack_forget()
        self.item = (iid, name)
        self.query.set(name)
        self.lookup()

    # -- FFXIAH -----------------------------------------------------------
    def lookup(self):
        if self.item is None:
            return
        if ffxiah.server() is None and self._from_book(
                'Pick your AH price server for prices: Menu (top right) > AH price server.'):
            self._await_server(self.item[0])
            return
        if ffxiah.server() is None:
            # 1.10.0: say so here too (the screen stayed blank after the box), and show the recipe by
            # itself once a server is picked
            import mogwatch_ahprice as ahprice
            self._title()
            self.skill.configure(text='Pick your AH price server first: Menu (top right) > AH price server. '
                                      'The recipe shows here as soon as you do.')
            self.tree.set_rows([])
            self.choose.pack_forget()
            self.synth_button.configure(state='disabled')
            self._await_server(self.item[0])
            ahprice.need_server(self)
            return
        iid, name = self.item
        self._title()
        self.skill.configure(text='Asking FFXIAH...')
        self.tree.set_rows([])
        self.choose.pack_forget()
        self.synth_button.configure(state='disabled')
        ffxiah.fetch_async(self, iid, False, lambda r, err, i=iid: self._got(i, r, err))

    def _title(self):
        pic = recipeicons.picture(self.icons, self.item[0])
        self.title.configure(text=(' ' if pic else '') + self.item[1], image=pic or '', compound='left')

    def _await_server(self, iid):
        if getattr(self, '_awaiting', None) == iid:
            return
        self._awaiting = iid

        def check():
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            if self.item is None or self.item[0] != iid:
                self._awaiting = None
                return
            if ffxiah.server() is not None:
                self._awaiting = None
                self.lookup()
                return
            self.after(1000, check)
        self.after(1000, check)

    def _got(self, iid, result, error):
        if self.item is None or self.item[0] != iid:
            return
        if error and self._from_book('No prices: %s.' % error):
            return
        if error:
            self.skill.configure(text='No recipe: %s.' % error)
            return
        self.result = result
        self._found(recipes_making(result, iid))

    def _from_book(self, note):
        """No FFXIAH page: the recipe book's recipes, if it has any."""
        found = recipebook.making(self.item[0])
        if not found:
            return False
        self.result = None
        self._title()
        self.tree.set_rows([])
        self.choose.pack_forget()
        self._found(found, note)
        return True

    def _found(self, found, note=''):
        self.recipes = found
        self.price_note = '\n'.join(t for t in (more.note(self.item[0]), note) if t)
        if not self.recipes:
            self.skill.configure(text='No recipe found that makes %s.' % self.item[1])
            return
        if len(self.recipes) > 1:
            self.choose.configure(values=['%d. %s' % (k + 1, skill_text(r)) for k, r in enumerate(self.recipes)])
            self.choose.current(0)
            self.choose.pack(side='right')
        self._ask_have()
        self._show()

    def _recipe(self):
        if not self.recipes:
            return None
        k = self.choose.current() if len(self.recipes) > 1 else 0
        return self.recipes[max(0, k)]

    # -- your bags ----------------------------------------------------------
    def _ask_have(self):
        r = self._recipe()
        if r is None:
            return
        ids = [r['crystal']['id']] + [i['id'] for i in r['ingredients']]
        try:
            self.send_line('MOGREQ1 have ' + ','.join(str(i) for i in ids if i), self.current_char())
        except Exception:
            pass

    def update_payload(self, payload):
        have = payload.get('have')
        if isinstance(have, dict) and isinstance(have.get('c'), dict):
            got = {}
            for k, v in have['c'].items():
                if str(k).isdigit() and isinstance(v, dict):
                    got[int(k)] = {'inv': int(v.get('inv') or 0), 'all': int(v.get('all') or 0)}
            if got and any(self.have.get(k) != v for k, v in got.items()):
                self.have.update(got)
                self._show()
        if not itemnames.ready() and not itemnames._state['root']:
            itemnames.note_payload(payload)
            itemnames.ensure()

    # -- the recipe -----------------------------------------------------------
    def _show(self):
        r = self._recipe()
        self.tree.set_rows([])
        if r is None:
            return
        made = ' / '.join('%s%s' % (m['name'], ' x%d' % m['n'] if m['n'] > 1 else '') for m in r['results'])
        self.skill.configure(text='Skill: %s\nMakes: %s  (NQ, then the HQ tiers)' % (skill_text(r), made)
                             + ('\n' + self.price_note if self.price_note else ''))
        all_have = {k: v['all'] for k, v in self.have.items()}
        ready = True
        th = gamecmd.THEME
        out = []
        for i, it in enumerate([dict(r['crystal'], n=1)] + r['ingredients']):
            h = self.have.get(it['id'])
            if h is None:
                have_text, tag = '?', 'head'
                ready = False
            else:
                elsewhere = h['all'] - h['inv']
                have_text = '%d in inventory' % h['inv'] + (' (+%d elsewhere)' % elsewhere if elsewhere > 0 else '')
                tag = 'have' if h['all'] >= it['n'] else 'missing'
                ready = ready and h['inv'] >= it['n']
            price = ffxiah.gil(it.get('median')) if it.get('median') else '—'
            out.append({'key': ('ing', i), 'icon': recipeicons.row_icon(self.icons, it['id']), 'name': ('✓ ' if tag == 'have' else '') + it['name']
                        + (' x%d' % it['n'] if it['n'] > 1 else ''),
                        'name_color': th['GOLD_LIGHT'] if tag == 'have' else th['MUTED'] if tag == 'missing' else None,
                        'tail': '%s  ·  %s' % (have_text, price)})
        shop_rows, total = shopping(r, all_have) if self.have else ([], None)
        if shop_rows:
            out.append({'head': 'Shopping list', 'right': ('about %s gil' % ffxiah.gil(total)) if total is not None
                        else 'some prices unknown'})
            ids = {it['name']: it['id'] for it in [r['crystal']] + r['ingredients']}
            for j, (name, missing, each, _stack) in enumerate(shop_rows):
                out.append({'key': ('shop', j), 'icon': recipeicons.row_icon(self.icons, ids.get(name)), 'name': '%s x%d' % (name, missing) if missing > 1 else name,
                            'right': ('%s each' % ffxiah.gil(each)) if each else 'no price', 'right_color': th['MUTED']})
        self.tree.set_rows(out)
        self.synth_button.configure(state='normal')
        self._ready = ready

    def _synth(self):
        r = self._recipe()
        if r is None or self.cmds is None:
            return
        report = self.result_label.show if self.result_label is not None else (lambda *_a: None)
        ok, message = self.cmds.request('synth', str(r['crystal']['id']), spec(r), char=self.current_char(),
                                        what='synthesize %s' % (r['results'][0]['name'] if r.get('other') else self.item[1] if self.item else 'that'), report=report)
        report(message, None if ok else False)
