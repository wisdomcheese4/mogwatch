"""MogWatch viewer: where dropdown lists and menus open.

Tk's own dropdown lists only check the height of the main screen: on a
window low on the screen the list ran under the taskbar or off the
bottom, and on a second monitor it could open away from its box. Here a
list (every ttk.Combobox) and a menu opened from a button open right
under their box, or right above it when there isn't room below, inside
the monitor the box is on (its work area, so never under the taskbar).
"""
import ctypes
import sys
import tkinter as tk

MARGIN = 2


class _RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', ctypes.c_ulong), ('rcMonitor', _RECT), ('rcWork', _RECT), ('dwFlags', ctypes.c_ulong)]


def work_area(widget, x, y):
    """(left, top, right, bottom) of the usable part of the monitor at x, y
    (the whole virtual screen if Windows can't tell)."""
    if sys.platform == 'win32':
        try:
            user32 = ctypes.windll.user32
            user32.MonitorFromPoint.restype = ctypes.c_void_p
            mon = user32.MonitorFromPoint(_point(x, y), 2)      # MONITOR_DEFAULTTONEAREST
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(_MONITORINFO)
            if mon and user32.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(info)):
                r = info.rcWork
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    left, top = widget.winfo_vrootx(), widget.winfo_vrooty()
    return left, top, left + widget.winfo_vrootwidth(), top + widget.winfo_vrootheight()


def _point(x, y):
    import ctypes.wintypes as wt
    return wt.POINT(int(x), int(y))


def place(box_x, box_y, box_w, box_h, want_w, want_h, area):
    """(x, y, w, h) for a list or menu of want_w x want_h opening from a box
    at box_x, box_y (box_w x box_h): under it if it fits, else above it if
    that fits, else on the side with more room, cut to fit (it scrolls)."""
    left, top, right, bottom = area
    below = bottom - (box_y + box_h) - MARGIN
    above = box_y - top - MARGIN
    h = want_h
    if want_h <= below:
        y = box_y + box_h
    elif want_h <= above:
        y = box_y - want_h
    elif below >= above:
        h, y = max(40, below), box_y + box_h
    else:
        h = max(40, above)
        y = box_y - h
    w = min(want_w, right - left)
    x = min(max(box_x, left), right - w)
    return x, y, w, h


def _combobox_geometry(root, cb, popdown):
    call = root.tk.call
    x, y = int(call('winfo', 'rootx', cb)), int(call('winfo', 'rooty', cb))
    w, h = int(call('winfo', 'width', cb)), int(call('winfo', 'height', cb))
    want_h = int(call('winfo', 'reqheight', popdown))
    want_w = max(w, int(call('winfo', 'reqwidth', popdown)) if w <= 1 else w)
    widget = root.nametowidget(cb) if cb else root
    gx, gy, gw, gh = place(x, y, w, h, want_w, want_h, work_area(widget, x + w // 2, y + h // 2))
    return '%dx%d+%d+%d' % (gw, gh, gx, gy)


def install(root):
    """Makes every ttk.Combobox in this program open its list in the right
    place. Call once, after the Tk root exists."""
    # Tk loads its combobox code when it starts. (Don't call PopdownWindow
    # here to load it: on the main window that opens an empty window.)
    if not root.tk.eval('info procs ::ttk::combobox::Post'):
        return
    root.createcommand('mw_popdown_geometry', lambda cb, popdown: _combobox_geometry(root, cb, popdown))
    root.tk.eval('''
        proc ::ttk::combobox::PlacePopdown {cb popdown} {
            wm geometry $popdown [mw_popdown_geometry $cb $popdown]
        }
        if {[info commands ::ttk::combobox::mw_Post] eq ""} {
            rename ::ttk::combobox::Post ::ttk::combobox::mw_Post
            proc ::ttk::combobox::Post {cb} {
                ::ttk::combobox::mw_Post $cb
                set popdown [::ttk::combobox::PopdownWindow $cb]
                if {[winfo ismapped $popdown]} {
                    # once it's on screen, place it again: Windows can move a
                    # window that appears on a monitor with another scale
                    after idle [list catch [list ::ttk::combobox::PlacePopdown $cb $popdown]]
                }
            }
        }
    ''')


def popup_under(menu, widget):
    """Opens a menu from a button: under it, or above it when there isn't
    room below."""
    try:
        menu.update_idletasks()
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        w, h = widget.winfo_width(), widget.winfo_height()
        mw, mh = menu.winfo_reqwidth(), menu.winfo_reqheight()
        px, py, _w, _h = place(x, y, w, h, mw, mh, work_area(widget, x + w // 2, y + h // 2))
        menu.tk_popup(px, py)
    finally:
        try:
            menu.grab_release()
        except tk.TclError:
            pass


def popup_at(menu, x, y, widget=None):
    """Opens a right-click menu at the pointer: down from it, or up from it
    when there isn't room below."""
    try:
        menu.update_idletasks()
        mw, mh = menu.winfo_reqwidth(), menu.winfo_reqheight()
        px, py, _w, _h = place(x, y, 0, 0, mw, mh, work_area(widget or menu, x, y))
        menu.tk_popup(px, py)
    finally:
        try:
            menu.grab_release()
        except tk.TclError:
            pass
