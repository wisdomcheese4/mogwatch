"""FFXI config (1.12.3): Menu > FFXI config.

Opens the game's own config tools, so gamepad and game settings can be
changed without logging out:

    Gamepad settings...   ToolsUS/FFXiPadConfig.exe
    Game settings...      ToolsUS/FINAL FANTASY XI Config.exe

    Use saved gamepad settings now    the games that are open read them again

The game has a gamepad config of its own (it starts the same tool with
"/game"), but that way the tool looks for a window called "FINAL FANTASY XI".
Windower names each window after its character, so the tool closes again
without a word. Started the normal way it doesn't look for the game, and it
works with any number of clients open. The games are then told about a save
by MogWatch's helper: see mogwatch_padhelper.py.

The tools keep their settings in the registry, shared by every client. Game
settings are only read when a game starts. The tools can only save with
administrator rights, so Windows asks first. MogWatch itself changes no setting.

    install_menu(app, menu)
"""
import ctypes
import os
import sys
import threading
import tkinter as tk

import mogwatch_dialogs as dialogs
import mogwatch_padhelper as padhelper

LABEL = 'FFXI config'
TITLE = 'FFXI config'
# What to open: file, window title once it's open.
GAMEPAD = ('FFXiPadConfig.exe', 'FINAL FANTASY XI GAMEPAD Config')
GAME = ('FINAL FANTASY XI Config.exe', 'FINAL FANTASY XI Config')
# Registry name (also PlayOnline's window class) and the tools' folder.
REGIONS = (('PlayOnlineUS', 'ToolsUS'), ('PlayOnlineEU', 'ToolsEU'), ('PlayOnline', 'Tools'))
WAIT_FOREVER = 0xFFFFFFFF
CANCELLED = 1223            # the user said no to Windows' prompt


def _installs():
    """(region, folder of "FINAL FANTASY XI") for each install in the registry."""
    out = []
    if sys.platform != 'win32':
        return out
    import winreg
    for region, _tools in REGIONS:
        for root in ('SOFTWARE\\WOW6432Node', 'SOFTWARE'):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, '%s\\%s\\InstallFolder' % (root, region)) as k:
                    path = winreg.QueryValueEx(k, '0001')[0]
            except OSError:
                continue
            if isinstance(path, str) and path and (region, path) not in out:
                out.append((region, path))
    return out


def find_tool(exe):
    """(region, full path) of a config tool; (None, why not) when there is none."""
    installs = _installs()
    if not installs:
        return None, ("FFXI's folder isn't in the registry, so MogWatch can't tell where the game is installed.\n\n"
                      "Starting the game once from PlayOnline, or repairing the install, puts it back.")
    tools = dict(REGIONS)
    looked = []
    for region, path in installs:
        full = os.path.join(os.path.normpath(path), tools[region], exe)
        if os.path.isfile(full):
            return region, full
        looked.append(full)
    return None, '%s wasn\'t found. MogWatch looked here:\n\n%s' % (exe, '\n'.join(looked))


def _user32():
    from ctypes import wintypes as w
    u = ctypes.WinDLL('user32', use_last_error=True)
    u.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
    u.FindWindowW.restype = w.HWND
    u.SetForegroundWindow.argtypes = [w.HWND]
    return u


def bring_up(title):
    """True if a tool with this window title is open already (it's brought to the front)."""
    u = _user32()
    h = u.FindWindowW(None, title)
    if h:
        u.SetForegroundWindow(h)
    return bool(h)


def playonline_open(region):
    return bool(_user32().FindWindowW(region, None))


def _shell_run(path, args='', wait=0, verb='runas'):
    """Starts a program through Windows' administrator prompt, and waits up to
    `wait` ms for it to end. Returns (error, exit code): error is 0 when it
    started, the exit code None while it's still running."""
    from ctypes import wintypes as w

    class Info(ctypes.Structure):
        _fields_ = [('cbSize', w.DWORD), ('fMask', w.ULONG), ('hwnd', w.HWND), ('lpVerb', w.LPCWSTR),
                    ('lpFile', w.LPCWSTR), ('lpParameters', w.LPCWSTR), ('lpDirectory', w.LPCWSTR),
                    ('nShow', ctypes.c_int), ('hInstApp', w.HINSTANCE), ('lpIDList', ctypes.c_void_p),
                    ('lpClass', w.LPCWSTR), ('hkeyClass', w.HKEY), ('dwHotKey', w.DWORD),
                    ('hIcon', w.HANDLE), ('hProcess', w.HANDLE)]

    shell = ctypes.WinDLL('shell32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    shell.ShellExecuteExW.argtypes = [ctypes.POINTER(Info)]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    info = Info(cbSize=ctypes.sizeof(Info), fMask=0x40 | 0x400,     # keep the process handle, no error box
                lpVerb=verb, lpFile=path, lpParameters=args or None, lpDirectory=os.path.dirname(path), nShow=1)
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        return ctypes.get_last_error() or -1, None
    if not info.hProcess:
        return 0, None
    try:
        if kernel.WaitForSingleObject(info.hProcess, wait) != 0:
            return 0, None
        code = w.DWORD()
        kernel.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return 0, code.value
    finally:
        kernel.CloseHandle(info.hProcess)


def _closed_itself(region, path):
    if playonline_open(region):
        return ("The config tool closed itself because PlayOnline is open.\n\n"
                "Close PlayOnline's window (games already running are fine), then try again.")
    return 'The config tool closed itself right after it opened:\n\n%s' % path


def _not_opened(error, path):
    return "Windows couldn't open the config tool (error %s):\n\n%s" % (error, path)


NO_ANSWER = ("A game that's open didn't answer when MogWatch asked it to use the saved gamepad settings. "
             "They are saved, and that game uses them the next time it starts.")


def _helper(what):
    """(program, arguments) that run MogWatch's helper."""
    if getattr(sys, 'frozen', False):
        return sys.executable, '%s %s' % (padhelper.FLAG, what)
    viewer = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mogwatch_viewer.py')
    return sys.executable, '"%s" %s %s' % (viewer, padhelper.FLAG, what)


def open_game_settings(run=None):
    """Opens FINAL FANTASY XI Config. Returns a message for the user, or ''."""
    exe, title = GAME
    region, path = find_tool(exe)
    if region is None:
        return path
    if bring_up(title):
        return ''
    error, _code = (run or _shell_run)(path)
    if error == CANCELLED:
        return ''
    if error:
        return _not_opened(error, path)
    return ''       # this tool says so itself when it can't open


def open_gamepad_settings(run=None):
    """Opens the gamepad tool through the helper, and waits until it's closed.
    Returns a message for the user, or ''."""
    exe, title = GAMEPAD
    region, path = find_tool(exe)
    if region is None:
        return path
    if bring_up(title):
        return ''
    program, args = _helper('edit')
    error, code = (run or _shell_run)(program, args, WAIT_FOREVER)
    if error == CANCELLED:
        return ''
    if error:
        return _not_opened(error, path)
    if code == padhelper.CLOSED_ITSELF:
        return _closed_itself(region, path)
    if code == padhelper.NOT_STARTED:
        return "The config tool couldn't be started:\n\n%s" % path
    return NO_ANSWER if code == padhelper.NO_ANSWER else ''


def use_saved_now(run=None):
    """The games that are open read the saved gamepad settings again."""
    if not padhelper.game_windows():
        return 'No game is open. A game reads the gamepad settings when it starts.'
    program, args = _helper('reload')
    error, code = (run or _shell_run)(program, args, WAIT_FOREVER)
    if error == CANCELLED:
        return ''
    if error:
        return "Windows couldn't start MogWatch's helper (error %s)." % error
    return NO_ANSWER if code == padhelper.NO_ANSWER else ''


def install_menu(app, menu):
    """Menu > FFXI config."""
    look = {k: menu.cget(k) for k in ('bg', 'fg', 'activebackground', 'activeforeground', 'font')}
    sub = tk.Menu(menu, tearoff=0, **look)
    busy = set()        # what is open or waiting at Windows' prompt

    def start(name, action, title=None):
        if name in busy:
            if title:
                bring_up(title)
            return
        busy.add(name)
        result = []

        def work():
            try:
                result.append(action())
            except Exception as e:      # say so instead of nothing happening
                result.append("That didn't work: %s" % e)

        def check():
            if not result:
                app.root.after(200, check)
                return
            busy.discard(name)
            if result[0]:
                dialogs.show_error(app.root, TITLE, result[0])

        threading.Thread(target=work, daemon=True).start()
        app.root.after(200, check)

    sub.add_command(label='Gamepad settings...',
                    command=lambda: start('pad', lambda: open_gamepad_settings(), GAMEPAD[1]))
    sub.add_command(label='Use saved gamepad settings now', command=lambda: start('reload', lambda: use_saved_now()))
    sub.add_separator()
    sub.add_command(label='Game settings...', command=lambda: start('game', lambda: open_game_settings(), GAME[1]))
    sub.add_command(label='(used the next time each game starts)', state='disabled')
    menu.add_cascade(label=LABEL, menu=sub)
    return sub
