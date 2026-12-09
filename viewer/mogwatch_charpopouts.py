"""MogWatch viewer: pop-outs tied to one character (multi-boxing).

With two or more characters, Pop out opens the page in its own window for
the character on screen, and that window stays with that character: switch
the dashboard to another character and pop out the same page again, and you
get a second window for them. Two Counters, two Inventories or two Maps side
by side, one per character. Each window's title says whose it is
("MogWatch - Counter - Kaelynn"), and its buttons act for that character.
Pop out on a page that already has a window for that character brings it to
the front. Close a window with its close button.

With one character, Pop out works as before (the window follows the
character on screen); its title shows the character's name too.

Saved pop-out layouts (mogwatch_layouts.py) include these windows: each is
kept as "page@character" with its size and place, in the last layout and in
named ones. When MogWatch starts, a character's windows come back as soon as
that character is heard from (characters aren't connected yet at start).

How: a page is built by the app's own _build_view, given a stand-in for the
app (CharApp) whose "current character" is the window's character, and fed
that character's frames as they arrive.
"""
import mogwatch_multi as multi


class CharRoster:
    """The app's roster, but with `current` fixed to one character."""

    def __init__(self, roster, key):
        self._roster, self._key = roster, key
        self._char = roster.chars.get(key)

    @property
    def current(self):
        char = self._roster.chars.get(self._key)
        if char is not None:
            self._char = char
        return self._char if self._char is not None else self._roster.current

    def map_payload(self, char=None):
        return self._roster.map_payload(char or self.current)

    def __getattr__(self, name):
        return getattr(self._roster, name)


class CharTarget:
    """Sends Counter commands to one character."""

    def __init__(self, server, key):
        self.server, self.key = server, key

    def send_command(self, command_text):
        return self.server.send_command(command_text, char=self.key)


class CharApp:
    """Stands in for the app while one character's page is built: the same
    app, except that "the character on screen" is this one."""

    def __init__(self, app, key):
        self._app, self._key = app, key
        self.roster = CharRoster(app.roster, key)
        self.command_target = CharTarget(app.command_server, key)

    def __getattr__(self, name):
        return getattr(self._app, name)

    def _current_char_key(self):
        return self._key

    chat_history = property(lambda self: self.roster.current.chat_history)
    battle_history = property(lambda self: self.roster.current.battle_history)
    meter = property(lambda self: self.roster.current.meter)

    def _tellbook(self, char_key=None):
        return self._app._tellbook(char_key or self._key)

    def _reset_meter(self, char_key=None):
        return self._app._reset_meter(char_key or self._key)

    def _reset_exp(self, char_key=None):
        return self._app._reset_exp(char_key or self._key)


def title_for(app, page, name):
    base = app.VIEW_TITLES[page][0]
    return 'MogWatch - %s - %s' % (base, name) if name else 'MogWatch - %s' % base


class CharPopouts:
    """The windows tied to a character: (page, character key) -> window."""

    def __init__(self, app, popout_window, app_class):
        self.app = app
        self.popout_window = popout_window
        self.app_class = app_class
        self.windows = {}
        self.waiting = {}      # (page, key) -> geometry: from a layout, for a character not heard from yet

    def name(self, key):
        char = self.app.roster.chars.get(key)
        return (char.name if char is not None else None) or ''

    def open(self, page, key):
        """Opens (or brings forward) the page's window for one character."""
        win = self.windows.get((page, key))
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            return win
        proxy = CharApp(self.app, key)
        _name, geometry = self.app.VIEW_TITLES[page]
        win = self.popout_window(
            self.app.root, title_for(self.app, page, self.name(key)), geometry,
            lambda parent: self.app_class._build_view(proxy, page, parent, docked=False),
            on_close=lambda: self.close(page, key), scroll=page in ('player', 'target'))
        win.char_key = key
        self.windows[(page, key)] = win
        layouts = getattr(self.app, 'layouts', None)
        if layouts is not None:
            layouts.watch(win)          # moving or resizing it is remembered
        char = self.app.roster.chars.get(key)
        if char is not None and char.payload is not None:
            self._feed(page, win, char, dict(char.payload, chat=[], battle=[]))   # history is already in it
        return win

    def close(self, page, key):
        win = self.windows.pop((page, key), None)
        if win is not None and win.winfo_exists():
            win.destroy()
        layouts = getattr(self.app, 'layouts', None)
        if layouts is not None:
            layouts.changed()

    def _feed(self, page, win, char, payload):
        view = win.view
        if page == 'counter':
            if 'counter' in payload:
                view.update_payload(payload.get('counter') or {})
        elif page == 'map':
            mp = self.app.roster.map_payload(char)
            view.update_payload(dict(mp, chat=[], battle=[]) if mp is not None else payload)
        elif hasattr(view, 'update_payload'):
            view.update_payload(payload)

    def feed(self, payload):
        """A frame arrived: on to that character's windows (and, for maps,
        to the maps of anyone else in the same zone)."""
        key = multi.payload_key(payload)
        char = self.app.roster.chars.get(key)
        if char is not None:
            self.open_waiting(key)
        for (page, ck), win in list(self.windows.items()):
            if not win.winfo_exists():
                self.windows.pop((page, ck), None)
                continue
            title = title_for(self.app, page, self.name(ck))
            if win.title() != title:
                win.title(title)
            if ck == key:
                self._feed(page, win, char, payload)
            elif page == 'map' and char is not None:
                mine = self.app.roster.chars.get(ck)
                if mine is not None and mine.zone_id is not None and mine.zone_id == char.zone_id:
                    self._feed(page, win, mine, dict(mine.payload or {}, chat=[], battle=[]))

    # -- saved layouts -----------------------------------------------------

    def layout(self):
        """{'page@key': geometry} for these windows, and the ones still
        waiting for their character."""
        out = {LAYOUT_SEP.join(k): g for k, g in self.waiting.items()}
        for (page, key), win in list(self.windows.items()):
            try:
                if win.winfo_exists() and win.winfo_viewable():
                    out[LAYOUT_SEP.join((page, key))] = win.geometry()
            except Exception:
                pass
        return out

    def apply_layout(self, entries, close_others, place):
        """entries: {(page, key): geometry}. Opens each window now if its
        character is here, or as soon as it is; place(win, geometry) puts it."""
        self._place = place
        if close_others:
            for pk in list(self.windows):
                if pk not in entries:
                    self.close(*pk)
            self.waiting = {}
        for (page, key), geo in entries.items():
            win = self.windows.get((page, key))
            if win is not None and win.winfo_exists():
                place(win, geo)
            else:
                self.waiting[(page, key)] = geo
        for key in {k for _p, k in list(self.waiting)}:
            if key in self.app.roster.chars:
                self.open_waiting(key)

    def open_waiting(self, key):
        for (page, ck), geo in list(self.waiting.items()):
            if ck == key:
                del self.waiting[(page, ck)]
                win = self.open(page, ck)
                place = getattr(self, '_place', None)
                if place is not None:
                    place(win, geo)

    def retitle_shared(self):
        """The ordinary pop-outs (they follow the character on screen) say whose they are."""
        name = self.app.roster.current.name if self.app.roster.chars else ''
        for page, win in list(self.app.popouts.items()):
            try:
                if win.winfo_exists():
                    title = title_for(self.app, page, name)
                    if win.title() != title:
                        win.title(title)
            except Exception:
                pass


LAYOUT_SEP = '@'


def install_layouts(app, pops, layouts_mod):
    """Saved pop-out layouts include each character's windows."""
    lay = getattr(app, 'layouts', None)
    if lay is None:
        return
    known_pages = set(app.VIEW_TITLES)

    class Known(set):
        def __contains__(self, key):
            page, sep, char = str(key).partition(LAYOUT_SEP)
            return set.__contains__(self, key) or (sep and page in known_pages and char != '')

    plain_current, plain_apply = lay.current, lay.apply
    lay.known = lambda: Known(known_pages)
    lay.current = lambda: dict(plain_current(), **pops.layout())

    def place(win, geo):
        root = app.root
        try:
            win.geometry(layouts_mod.on_screen(geo, root.winfo_vrootwidth(), root.winfo_vrootheight(),
                                               root.winfo_vrootx(), root.winfo_vrooty()))
        except Exception:
            pass

    def apply(layout, dock_others=True):
        shared = {k: g for k, g in layout.items() if LAYOUT_SEP not in k}
        mine = {tuple(k.split(LAYOUT_SEP, 1)): g for k, g in layout.items() if LAYOUT_SEP in k}
        plain_apply(shared, dock_others)
        pops.apply_layout(mine, dock_others, place)

    lay.apply = apply


def install(app, popout_window, app_class):
    """Pop out ties the window to the character on screen while multi-boxing."""
    pops = app.char_popouts = CharPopouts(app, popout_window, app_class)
    plain_toggle, plain_apply = app._toggle_popout, app.apply_payload
    plain_show = app._show_character

    def toggle(page):
        shared = app.popouts.get(page)
        if not app.roster.multi or (shared is not None and shared.winfo_exists()):
            plain_toggle(page)
        else:
            pops.open(page, app._current_char_key())
        pops.retitle_shared()

    def apply_payload(payload):
        plain_apply(payload)
        pops.feed(payload)
        pops.retitle_shared()

    def show_character():
        plain_show()
        pops.retitle_shared()

    app._toggle_popout = toggle
    app.apply_payload = apply_payload
    app._show_character = show_character
    import mogwatch_layouts
    install_layouts(app, pops, mogwatch_layouts)
    return pops
