"""MogWatch viewer: lists drawn like the phone and tablet pages.

The phone shows items either boxed in (a card per item, like Bazaar and AH
listings) or one under another with a thin line between them (like the
Inventory). RowList draws both on the PC, with the phone's font and colors,
the item's picture left of its name, a gold value on the right, a smaller
muted line of details under the name, section heads, and an optional
button on each row. Clicks, double-clicks and right-clicks call back with
the row's key, so each page keeps its PC menus.

    lst = RowList(parent, style='box' | 'line', on_click=None, on_double=None, on_menu=None)
    lst.set_rows([
        {'head': 'For sale (2)', 'right': '95,700 gil'},
        {'key': 1, 'icon': photo, 'name': 'Beehive Chip x47', 'right': '1,500 gil',
         'stats': ['each', '70,500 for all'], 'button': ('Change', fn)},
        {'note': 'Nothing sold yet.'},
    ])
    lst.keys(), lst.row(key), lst.select(key), lst.selected()

Row fields: name, name_color, after (muted text just after the name),
right, right_color, tail (muted text at the
far right, like the phone's bag name), bar (0 to 1: a thin gold progress
bar under the name), stats (list of text, or (text, color)),
icon (a Tk image; 'blank' keeps the space), dim (grayed, like the phone's
"none left"), button (label, callback(key)).
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import mogwatch_fontsize as fontsize
import mogwatch_gamecmd as gamecmd

PAD_X, PAD_Y, GAP = 9, 7, 6          # the phone's .mrow padding and the space between boxes
ICON = 28


def _theme(name, default):
    return gamecmd.THEME.get(name) or default


class RowList(tk.Frame):
    def __init__(self, master, style='box', on_click=None, on_double=None, on_menu=None, icon_size=ICON, width=None):
        bg = _theme('BG', '#0b1530')
        super().__init__(master, bg=bg)
        self.style = style
        self.on_click, self.on_double, self.on_menu = on_click, on_double, on_menu
        self.icon_size = icon_size
        face = _theme('FONT', 'Georgia')
        self.f_name = tkfont.Font(self, family=face, size=11)
        self.f_stats = tkfont.Font(self, family=face, size=9)
        self.f_head = tkfont.Font(self, family=face, size=8)
        self.f_btn = tkfont.Font(self, family=face, size=9)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, yscrollincrement=12,
                                **({'width': width} if width else {}))
        self.last_event = None      # the click that called back (for menus placed at the mouse)
        self.bar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrolled)
        self.canvas.pack(side='left', fill='both', expand=True)
        self._rows, self._spans, self._sel, self._hover = [], [], None, None
        self._buttons = []          # (x0, y0, x1, y1, key, fn)
        self._sig = None
        self._width = 0
        self.canvas.bind('<Configure>', self._resized)
        self.canvas.bind('<Button-1>', self._click)
        self.canvas.bind('<Double-1>', self._double)
        self.canvas.bind('<Button-3>', self._menu)
        self.canvas.bind('<Motion>', self._motion)
        self.canvas.bind('<Leave>', lambda e: self._set_hover(None))
        self.canvas.bind('<MouseWheel>', self._wheel)

    # -- what's shown -----------------------------------------------------------
    def set_rows(self, rows):
        self._rows = list(rows)
        keys = set(self.keys())
        if self._sel not in keys:
            self._sel = None
        self._draw()

    def keys(self):
        return [r['key'] for r in self._rows if r.get('key') is not None]

    def row(self, key):
        for r in self._rows:
            if r.get('key') == key:
                return r
        return None

    def rows(self):
        return list(self._rows)

    def selected(self):
        return self._sel

    def select(self, key):
        self._sel = key
        self._draw()

    # -- drawing ----------------------------------------------------------------
    def _resized(self, e):
        if e.width != self._width:
            self._width = e.width
            self._draw()

    def _scrolled(self, first, last):
        self.bar.set(first, last)
        need = float(first) > 0 or float(last) < 1
        if need and not self.bar.winfo_ismapped():
            self.bar.pack(side='right', fill='y', before=self.canvas)
        elif not need and self.bar.winfo_ismapped():
            self.bar.pack_forget()

    def _fit(self, text, font, width):
        text = str(text)
        if width <= 0:
            return ''
        if font.measure(text) <= width:
            return text
        while text and font.measure(text + '…') > width:
            text = text[:-1]
        return text + '…' if text else ''

    def _draw(self):
        c = self.canvas
        c.delete('all')
        self._spans, self._buttons = [], []
        w = max(self._width or c.winfo_width(), 120)
        bg, inset, line = _theme('BG', '#0b1530'), _theme('INSET_BG', '#0a1430'), _theme('INSET_BORDER', '#3b4d80')
        text, muted, gold = _theme('TEXT', '#ffffff'), _theme('MUTED', '#93a2cc'), _theme('GOLD_LIGHT', '#f3dfa8')
        y = 2
        lh_name = self.f_name.metrics('linespace')
        lh_stats = self.f_stats.metrics('linespace')
        for i, r in enumerate(self._rows):
            if 'head' in r:
                y += 8 if i else 2
                c.create_text(2, y, text=str(r['head']).upper(), anchor='nw', fill=muted, font=self.f_head)
                if r.get('right'):
                    c.create_text(w - 4, y, text=str(r['right']).upper(), anchor='ne', fill=muted, font=self.f_head)
                y += self.f_head.metrics('linespace') + 5
                continue
            if 'note' in r:
                c.create_text(4, y + 4, text=str(r['note']), anchor='nw', fill=muted, font=self.f_stats,
                              width=w - 8)
                y += lh_stats * max(1, 1 + self.f_stats.measure(str(r['note'])) // max(1, w - 8)) + 10
                continue
            stats = [s for s in (r.get('stats') or []) if s and (not isinstance(s, tuple) or s[0])]
            bar = r.get('bar')
            inner = lh_name + ((lh_stats + 2) if stats else 0) + (11 if bar is not None else 0)
            has_icon = r.get('icon') is not None
            pic = r['icon'] if has_icon and r['icon'] != 'blank' else None
            try:
                pic_h = pic.height() if pic is not None else (ICON if has_icon else 0)
            except Exception:
                pic_h = ICON
            body_h = max(inner, min(pic_h, ICON))
            box = self.style == 'box'
            h = body_h + 2 * PAD_Y if box else body_h + 2 * (PAD_Y + 1)
            key = r.get('key')
            x0, x1 = (1, w - 2) if box else (0, w)
            rect = c.create_rectangle(x0, y, x1, y + h - (0 if box else 2), fill=inset if box else bg,
                                      outline=line if box else '', width=1)
            if not box:
                c.create_line(0, y + h - 1, w, y + h - 1, fill=line)
            self._spans.append((y, y + h, key, rect))
            x = x0 + PAD_X
            if has_icon:
                if pic is not None:
                    c.create_image(x, y + h / 2, image=pic, anchor='w')
                x += self.icon_size + 8
            right_edge = x1 - PAD_X
            btn = r.get('button')
            if btn:
                label = str(btn[0])
                bw = self.f_btn.measure(label) + 18
                bh = self.f_btn.metrics('linespace') + 8
                bx1, by0 = right_edge, y + (h - bh) / 2
                c.create_rectangle(bx1 - bw, by0, bx1, by0 + bh, fill=_theme('BUTTON_BG', '#1d2f5e'), outline=line)
                c.create_text(bx1 - bw / 2, by0 + bh / 2, text=label, fill=gold, font=self.f_btn)
                self._buttons.append((bx1 - bw, by0, bx1, by0 + bh, key, btn[1]))
                right_edge = bx1 - bw - 10
            dim = r.get('dim')
            ty = y + (h - inner) / 2
            tail = r.get('tail')
            if tail not in (None, ''):
                c.create_text(right_edge, ty + (lh_name - self.f_stats.metrics('linespace')) / 2 if not stats else ty,
                              text=str(tail), anchor='ne', font=self.f_stats, fill=muted)
                right_edge -= self.f_stats.measure(str(tail)) + 14
            right = r.get('right')
            rw = 0
            if right not in (None, ''):
                rw = self.f_name.measure(str(right))
                c.create_text(right_edge, ty, text=str(right), anchor='ne', font=self.f_name,
                              fill=muted if dim else (r.get('right_color') or gold))
            room = right_edge - x - (rw + 12 if rw else 0)
            after = r.get('after')          # muted text right after the name (the widescan list's hex ID)
            aw = self.f_stats.measure(str(after)) + 8 if after not in (None, '') else 0
            name = self._fit(r.get('name', ''), self.f_name, room - aw)
            c.create_text(x, ty, text=name, anchor='nw', font=self.f_name,
                          fill=muted if dim else (r.get('name_color') or text))
            if aw:
                c.create_text(x + self.f_name.measure(name) + 8, ty + lh_name - self.f_stats.metrics('linespace'),
                              text=str(after), anchor='nw', font=self.f_stats, fill=muted)
            if bar is not None:     # the phone's .share bar
                bx0, bx1, by = x, x1 - PAD_X, ty + lh_name + 3
                c.create_rectangle(bx0, by, bx1, by + 6, fill='#17264f', outline='')     # the track
                if bar > 0:
                    c.create_rectangle(bx0, by, bx0 + (bx1 - bx0) * min(1.0, bar), by + 6,
                                       fill=_theme('GOLD', '#c9a75a'), outline='')
                ty += 11
            if stats:           # each part muted, or (text, color) for one in color (like the phone's status)
                sx, room = x, x1 - PAD_X - x
                for n, part in enumerate(stats):
                    label, color = part if isinstance(part, tuple) else (part, r.get('stats_color') or muted)
                    label = self._fit(('    ' if n else '') + str(label), self.f_stats, room)
                    if not label:
                        break
                    c.create_text(sx, ty + lh_name + 2, text=label, anchor='nw', font=self.f_stats,
                                  fill=muted if dim else color)
                    used = self.f_stats.measure(label)
                    sx, room = sx + used, room - used
            y += h + (GAP if box else 0)
        c.configure(scrollregion=(0, 0, w, y + 4))
        self._paint_states()

    def _paint_states(self):
        inset, line = _theme('INSET_BG', '#0a1430'), _theme('INSET_BORDER', '#3b4d80')
        hover_bg, gold = _theme('BUTTON_BG', '#1d2f5e'), _theme('GOLD', '#c9a75a')
        bg = _theme('BG', '#0b1530')
        box = self.style == 'box'
        for y0, y1, key, rect in self._spans:
            if key is None:
                continue
            fill = hover_bg if key in (self._sel, self._hover) else (inset if box else bg)
            self.canvas.itemconfigure(rect, fill=fill, outline=gold if key == self._sel and box else
                                      (line if box else ''))

    # -- mouse ------------------------------------------------------------------
    def _at(self, e):
        y = self.canvas.canvasy(e.y)
        for y0, y1, key, rect in self._spans:
            if y0 <= y <= y1:
                return key
        return None

    def _button_at(self, e):
        x, y = self.canvas.canvasx(e.x), self.canvas.canvasy(e.y)
        for x0, y0, x1, y1, key, fn in self._buttons:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key, fn
        return None

    def _click(self, e):
        self.last_event = e
        hit = self._button_at(e)
        key = self._at(e)
        if key is not None:
            self._sel = key
            self._paint_states()
        if hit:
            hit[1](hit[0])
        elif key is not None and self.on_click:
            self.on_click(key)

    def _double(self, e):
        self.last_event = e
        if self._button_at(e):
            return
        key = self._at(e)
        if key is not None and self.on_double:
            self.on_double(key)

    def _menu(self, e):
        self.last_event = e
        key = self._at(e)
        if key is None:
            return
        self._sel = key
        self._paint_states()
        if self.on_menu:
            self.on_menu(key, e)

    def _set_hover(self, key):
        if key != self._hover:
            self._hover = key
            self._paint_states()

    def _motion(self, e):
        self._set_hover(self._at(e))
        self.canvas.configure(cursor='hand2' if self._button_at(e) else '')

    def _wheel(self, e):
        first, last = self.canvas.yview()
        if first <= 0 and last >= 1:
            return
        self.canvas.yview_scroll(int(-e.delta / 120) * 3, 'units')


def when_text(at):
    """Like the phone: the time for today, the date and time before that."""
    import time
    if not at:
        return ''
    t, now = time.localtime(at), time.localtime()
    hm = time.strftime('%H:%M', t)
    if t[:3] == now[:3]:
        return hm
    return '%s %d %s' % (time.strftime('%b', t), t.tm_mday, hm)


class Table(tk.Canvas):
    """A small table like the phone's AH sales: muted headings, a thin line
    under each row, the first column in gold.

        t = Table(parent, [('Price', 90), ('When', 110), ('Seller', 120), ('Buyer', 120)])
        t.set_rows([('1,800', '25 min ago', 'Rhaek', 'Ormund'), ...])"""

    def __init__(self, master, columns, row_h=26):
        face = _theme('FONT', 'Georgia')
        self.columns = [(h, fontsize.px(w)) for h, w in columns]     # wider and taller with the font size
        self.row_h = row_h = fontsize.px(row_h)
        self.f_head = tkfont.Font(master, family=face, size=9)
        self.f_cell = tkfont.Font(master, family=face, size=10)
        super().__init__(master, bg=_theme('BG', '#0b1530'), highlightthickness=0, bd=0,
                         width=sum(w for _h, w in self.columns), height=row_h * 11)
        self.data = []
        self.bind('<Configure>', lambda e: self._draw())

    def set_rows(self, data):
        self.data = [tuple(r) for r in data]
        self._draw()

    def _draw(self):
        self.delete('all')
        line, muted = _theme('INSET_BORDER', '#3b4d80'), _theme('MUTED', '#93a2cc')
        text, gold = _theme('TEXT', '#ffffff'), _theme('GOLD_LIGHT', '#f3dfa8')
        w = max(self.winfo_width(), 100)
        fixed = sum(cw for _h, cw in self.columns)
        scale = w / fixed if fixed else 1
        y = 0
        for cells, font, colors in [([h for h, _w in self.columns], self.f_head, [muted] * len(self.columns))] + \
                [(r, self.f_cell, [gold] + [text] * (len(self.columns) - 1)) for r in self.data]:
            x = 4
            for i, (_h, cw) in enumerate(self.columns):
                if i < len(cells):
                    self.create_text(x, y + self.row_h / 2, text=str(cells[i]), anchor='w', font=font, fill=colors[i])
                x += cw * scale
            y += self.row_h
            self.create_line(0, y - 1, w, y - 1, fill=line)
        self.configure(scrollregion=(0, 0, w, y))
