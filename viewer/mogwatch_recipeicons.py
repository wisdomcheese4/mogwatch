"""MogWatch viewer: item pictures in Craft (1.12.3).

The same pictures as Inventory, Bazaar and AH listings (mogwatch_icons.py,
from your own game files), for the Synth log and Recipes on the PC.

    row_icon(icons, item_id)     for a RowList row: the picture, 'blank' when the item has none,
                                 None when there are no pictures at all
    PickList(master, icons)      the recipe search's results, with pictures; used like a Listbox
"""
import mogwatch_rows as rows

SIZE = rows.ICON
SHOWN = 5                       # results in view before it scrolls


def picture(icons, item_id):
    if icons is None or not isinstance(item_id, int) or item_id <= 0 or item_id == 0xFFFF:
        return None
    try:
        return icons.get(item_id, SIZE)
    except Exception:
        return None


def row_icon(icons, item_id):
    return None if icons is None else picture(icons, item_id) or 'blank'


class PickList(rows.RowList):
    def __init__(self, master, icons, on_pick):
        super().__init__(master, 'line', on_click=lambda key: on_pick())
        self.icons = icons
        self.hits = []          # [(item id, name)]
        self.canvas.configure(takefocus=1)
        self.canvas.bind('<Down>', lambda e: self._step(1))
        self.canvas.bind('<Up>', lambda e: self._step(-1))
        self.canvas.bind('<Return>', lambda e: on_pick())

    def set_hits(self, hits):
        self.hits = list(hits)
        self._sel = self._hover = None
        self.set_rows([{'key': i, 'icon': row_icon(self.icons, iid), 'name': n} for i, (iid, n) in enumerate(self.hits)])
        if self._spans:
            # a short list fits whole (+4: the space under the last row), so its scrollbar never comes: in a list
            # that low, the bar makes room for itself, isn't needed any more, goes, and is needed again, forever
            self.canvas.configure(height=int(self._spans[min(len(self._spans), SHOWN) - 1][1]) + 4)
        self.canvas.yview_moveto(0)

    def _step(self, by):
        if self.hits:
            self.selection_set(max(0, min(len(self.hits) - 1, (-1 if self._sel is None else self._sel) + by)))
        return 'break'

    # the parts of a Listbox the recipe page uses
    def size(self):
        return len(self.hits)

    def get(self, i):
        return self.hits[i][1]

    def curselection(self):
        return () if self._sel is None else (self._sel,)

    def selection_clear(self, _first=0, _last=None):
        self._sel = None
        self._paint_states()

    def selection_set(self, i):
        self._sel = i
        self._paint_states()
        y0, y1 = self._spans[i][:2]
        top, height, whole = self.canvas.canvasy(0), self.canvas.winfo_height(), self._spans[-1][1] + 4
        if y0 < top or y1 > top + height:       # keep it in view
            self.canvas.yview_moveto(max(0, (y0 if y0 < top else y1 - height) / whole))

    def focus_set(self):
        self.canvas.focus_set()
