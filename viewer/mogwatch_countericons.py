"""MogWatch viewer: item icons on the Counter page.

Each tracked item (Item drops, Personal drops, Equipped ammo) gets its icon
before its name: the same icons as the Treasure pool and Inventory, read
once from your FFXI game files (mogwatch_icons.py). The addon sends each
item's number with the Counter list (modules/counter.lua). Key items aren't
items and have no icon. An item whose icon can't be found gets a blank of
the same size, so the names still line up.

    SIZE                    icon size on the Counter rows
    add(row, item, icon_for, bg, on_click=None) -> the icon widget, or None
"""
import tkinter as tk

SIZE = 22


def item_id(item):
    """The item's number from a Counter entry, or None."""
    value = item.get('id') if isinstance(item, dict) else None
    return int(value) if isinstance(value, (int, float)) and value > 0 else None


def add(row, item, icon_for, bg, on_click=None):
    """Packs the item's icon at the left of a Counter row (a blank the same
    size if it has none). icon_for(item_id) gives a Tk image or None; with
    no icon_for (no icons on this PC) nothing is added."""
    if icon_for is None:
        return None
    number = item_id(item)
    image = None
    if number is not None:
        try:
            image = icon_for(number)
        except Exception:
            image = None
    if image is not None:
        widget = tk.Label(row, image=image, bg=bg, bd=0, cursor='hand2' if on_click else '')
        widget.image = image          # keep a reference: Tk drops unreferenced images
    else:
        widget = tk.Frame(row, bg=bg, width=SIZE, height=SIZE)
    widget.pack(side='left', padx=(0, 6))
    if on_click is not None:
        widget.bind('<Button-1>', on_click)
    return widget
