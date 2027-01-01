"""FFXI config's helper (1.12.3): saved gamepad settings reach the games that are open.

The game's gamepad tool saves to the registry, then sends the game a message
(RELOAD) so it reads them again. It looks for one window called "FINAL
FANTASY XI", so games that Windower named after their characters never get
it. This helper opens the tool, and after each save sends the same message
to every open game.

FFXI runs as administrator, and Windows lets only another administrator
program send it that message. So this is a short run of MogWatch of its own,
started through Windows' prompt (see mogwatch_ffxiconfig.py):

    MogWatch.exe --ffxi-config edit      open the tool, and watch for saves
    MogWatch.exe --ffxi-config reload    only send the message

It has no window, opens nothing but the tool the registry points to, never
changes a setting itself, and ends when the tool is closed. Its exit code
says how it went.
"""
import ctypes
import os
import subprocess
import time

FLAG = '--ffxi-config'
GAME_CLASS = 'FFXiClass'
RELOAD = 0x800B             # what FFXiPadConfig.exe sends after saving
ANSWER_MS = 2000            # a game that doesn't answer by then is skipped
VALUES = ('padmode000', 'padsin000', 'padguid000', 'padexsin000')
POLL = 0.25
QUICK_EXIT = 3.0            # a tool that closes itself does so well within this
OK, CLOSED_ITSELF, NOT_STARTED, NO_ANSWER, NO_GAME = 0, 20, 21, 40, 41


def pad_values(region):
    """The saved gamepad settings, as a tuple."""
    import winreg
    for root in ('SOFTWARE\\WOW6432Node', 'SOFTWARE'):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                '%s\\%s\\SquareEnix\\FinalFantasyXI' % (root, region)) as k:
                out = []
                for name in VALUES:
                    try:
                        out.append(winreg.QueryValueEx(k, name)[0])
                    except OSError:
                        out.append(None)
                return tuple(out)
        except OSError:
            continue
    return ()


def _user32():
    from ctypes import wintypes as w
    u = ctypes.WinDLL('user32', use_last_error=True)
    u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT,
                                      ctypes.POINTER(ctypes.c_size_t)]
    u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    return u


def game_windows():
    """Every open game's window, whatever it's called."""
    from ctypes import wintypes as w
    u, found = _user32(), []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(h, _):
        name = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, name, 64)
        if name.value == GAME_CLASS:
            found.append(h)
        return True

    u.EnumWindows(each, 0)
    return found


def tell_games():
    """Asks every open game to read the gamepad settings again: (told, no answer)."""
    u, told, silent = _user32(), 0, 0
    for h in game_windows():
        answer = ctypes.c_size_t()
        if u.SendMessageTimeoutW(h, RELOAD, 0, 0, 0x2, ANSWER_MS, ctypes.byref(answer)):    # 0x2: not if it hangs
            told += 1
        else:
            silent += 1
    return told, silent


def edit(region, path, start=subprocess.Popen, values=pad_values, tell=tell_games):
    """Opens the tool; after every save, tells the games. Returns an exit code."""
    before = values(region)
    try:
        tool = start([path], cwd=os.path.dirname(path))
    except OSError:
        return NOT_STARTED
    began, seen, saved, silent = time.monotonic(), before, False, 0
    while True:
        done = tool.poll() is not None
        now = values(region)
        # The tool saves its values one after the other: wait until they rest.
        if now != before and (now == seen or done):
            silent = tell()[1]
            before, saved = now, True
        seen = now
        if done:
            break
        time.sleep(POLL)
    # Closing itself, the tool ends with 0; closed by the user, it doesn't.
    if not saved and tool.poll() == 0 and time.monotonic() - began < QUICK_EXIT:
        return CLOSED_ITSELF
    return NO_ANSWER if silent else OK


def reload():
    told, silent = tell_games()
    return NO_ANSWER if silent else OK if told else NO_GAME


def run(what):
    """What MogWatch does instead of opening, when started with FLAG."""
    if what == 'reload':
        return reload()
    import mogwatch_ffxiconfig as ffxiconfig
    region, path = ffxiconfig.find_tool(ffxiconfig.GAMEPAD[0])
    return edit(region, path) if region else NOT_STARTED
