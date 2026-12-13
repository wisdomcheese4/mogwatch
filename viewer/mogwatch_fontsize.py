"""MogWatch viewer: Menu > Font size.

Every font in MogWatch is given in points, so the size is set once, when
MogWatch starts and before any window or font exists: Tk's points-to-pixels
scaling goes up or down by the chosen percent, and Tk's own built-in fonts
(the ones text boxes and dropdown lists use) are sized to match. Every page,
pop-out, popup, right-click menu and dropdown then comes up at that size the
same way.

The size picked is saved in MogWatch's settings and used every time
MogWatch opens, until another is picked; Reset to the default size goes
back to Normal (100%).

Changing it takes a restart: windows already open keep the size they were
built with, so mixing sizes on the fly is what made menus come out wrong.
Picking a size offers to restart MogWatch right away.

Asked for on the FFXIAH forums by Asura.Hinox.
"""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import font as tkfont

SIZES = [(80, '80%'), (90, '90%'), (100, 'Normal (100%)'), (115, '115%'), (130, '130%'),
         (150, '150%'), (175, '175%'), (200, '200%'), (250, '250%'), (300, '300%')]
DEFAULT = 100
KEY = 'fontSize'
# Tk's own fonts (used where MogWatch doesn't name one: text boxes, dropdown lists)
TK_FONTS = ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont', 'TkCaptionFont',
            'TkSmallCaptionFont', 'TkIconFont', 'TkTooltipFont', 'TkFixedFont')

_state = {'pct': DEFAULT}


def valid(pct):
    return pct if pct in dict(SIZES) else DEFAULT


def percent():
    """The size this MogWatch started with (100 = normal)."""
    return _state['pct']


def factor():
    return _state['pct'] / 100.0


def px(n):
    """A size in pixels that holds text, grown or shrunk to match the font size."""
    return int(round(n * factor()))


def grow_canvas(canvas):
    """For a canvas drawn at normal-size spacing: move everything apart by the
    font size (its text is already the bigger size) and widen text that wraps."""
    f = factor()
    if f == 1:
        return
    canvas.scale('all', 0, 0, f, f)
    for item in canvas.find_all():
        if canvas.type(item) == 'text':
            w = float(canvas.itemcget(item, 'width') or 0)
            if w > 0:
                canvas.itemconfigure(item, width=int(w * f))


def size(widget, w, h):
    """A window's size (w x h at normal size) grown or shrunk with the text,
    but never bigger than the screen it's on (less room for the taskbar)."""
    try:
        sw, sh = widget.winfo_screenwidth() - 40, widget.winfo_screenheight() - 160    # taskbar, title bar and a little room
    except tk.TclError:
        sw, sh = 10 ** 5, 10 ** 5
    return min(max(px(w), w), max(w, sw)), min(max(px(h), h), max(h, sh))     # never smaller than normal


def geometry(widget, w, h):
    return '%dx%d' % size(widget, w, h)


def apply(root, load_settings):
    """Sets the saved size on a new Tk root, before any widget is made."""
    try:
        pct = valid(int(load_settings().get(KEY, DEFAULT)))
    except (TypeError, ValueError):
        pct = DEFAULT
    _state['pct'] = pct
    if pct == DEFAULT:
        return pct
    f = pct / 100.0
    base = float(root.tk.call('tk', 'scaling'))
    root.tk.call('tk', 'scaling', base * f)
    for name in TK_FONTS:
        try:
            fnt = tkfont.nametofont(name, root=root)
        except (tk.TclError, TypeError):
            try:
                fnt = tkfont.nametofont(name)
            except tk.TclError:
                continue
        size = int(fnt.cget('size'))
        if size < 0:            # given in pixels: those don't follow the scaling, so size it here
            fnt.configure(size=min(-1, int(round(size * f))))
    return pct


def restart_args(pid):
    """The command that starts MogWatch again: the .exe, or python and this script."""
    args = [a for a in sys.argv[1:]]
    for flag in ('--after-update', '--after-restart'):
        if flag in args:
            i = args.index(flag)
            del args[i:i + 2]
    if getattr(sys, 'frozen', False):
        cmd = [sys.executable]
    else:
        cmd = [sys.executable, os.path.abspath(sys.argv[0])]
    return cmd + args + ['--after-restart', str(pid)]


def restart(app):
    """Starts a new MogWatch (it waits for this one to close) and closes this one."""
    env = dict(os.environ)
    # A one-file .exe starting another copy of itself must not reuse this copy's unpacked files.
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    for key in ('_MEIPASS2', '_PYI_APPLICATION_HOME_DIR', '_PYI_ARCHIVE_FILE', '_PYI_PARENT_PROCESS_LEVEL'):
        env.pop(key, None)
    flags = 0x00000008 | 0x00000200   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    exe = restart_args(os.getpid())
    cwd = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.getcwd()
    subprocess.Popen(exe, cwd=cwd, env=env, creationflags=flags, close_fds=True)
    app.on_close()


def install_menu(app, menu, load_settings, save_settings, dialogs, theme):
    """Menu > Font size, with a choice for each size (the one in use ticked)."""
    var = tk.IntVar(master=app.root, value=_state['pct'])
    sub = tk.Menu(menu, tearoff=0, bg=menu.cget('bg'), fg=menu.cget('fg'),
                  activebackground=menu.cget('activebackground'), activeforeground=menu.cget('activeforeground'),
                  font=menu.cget('font'), selectcolor=menu.cget('selectcolor'), bd=1, relief='solid')

    def pick(pct):
        settings = load_settings()
        settings[KEY] = pct
        save_settings(settings)
        var.set(pct)
        if pct == _state['pct']:
            return                      # already this size (Reset when it's already Normal)
        name = dict(SIZES)[pct]
        if dialogs.ask_yes_no(app.root, 'Font size',
                              'Font size: %s.\n\nMogWatch needs to restart to use it. Restart now?\n'
                              '(Otherwise it changes the next time you open MogWatch.)' % name,
                              yes='Restart now', no='Later'):
            try:
                restart(app)
            except OSError as exc:
                dialogs.show_info(app.root, 'Font size', 'Please close and open MogWatch again (%s).' % exc)

    for pct, label in SIZES:
        sub.add_radiobutton(label=label, value=pct, variable=var, command=lambda p=pct: pick(p))
    sub.add_separator()
    sub.add_command(label='Reset to the default size', command=lambda: pick(DEFAULT))
    menu.add_cascade(label='Font size', menu=sub)
    app.font_size_menu = sub
    return sub
