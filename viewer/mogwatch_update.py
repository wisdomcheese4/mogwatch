"""
MogWatch updater
----------------
Finds a newer release on GitHub, downloads MogWatch.exe and the addon zip,
checks both against the SHA-256 checksums GitHub publishes for release
files, then (only once everything is downloaded and checked) installs:

  1. the Windower addon: every file in the release's addon (mogwatch.lua,
     every module, CREDITS.md...) is backed up and replaced, new files are
     added, whatever version you're coming from: never just the files that
     changed. Afterwards every file the new addon needs is checked
     (mogwatch_addonfix.py); one that didn't go in right is written again,
     and if it still isn't right the whole update is undone and MogWatch
     says which file;
  2. MogWatch.exe: Windows won't let a running program overwrite itself,
     but it can be renamed, so the running copy becomes MogWatch.exe.old,
     the new one takes its place, and MogWatch restarts into it. The .old
     file is deleted on the next start.

If anything fails, nothing is left half-updated: a failed exe swap puts
the addon back too (files the update added are removed again). Maps, settings, watch lists, calibration and phone
pairing are separate files and are never touched. (A map image the map pack lacked ships inside
MogWatch.exe instead, and the new MogWatch adds it to your Maps folder when it starts: mogwatch_mapadd.py.)
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

try:
    import mogwatch_addonfix as addonfix
except ImportError:      # loaded by path (tests): its sibling is next to it
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import mogwatch_addonfix as addonfix

USER_AGENT = 'MogWatch-Updater'
EXE_ASSET = 'MogWatch.exe'
ADDON_ASSET = 'MogWatch-Addon.zip'


class UpdateError(Exception):
    """A step failed; the message is shown to the user as-is."""


def parse_version(tag):
    parts = []
    for p in str(tag).lstrip('vV').split('.'):
        digits = ''.join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts + [0] * (3 - len(parts)))


def fetch_latest(repo, timeout=8):
    """The latest release: {'tag', 'url', 'notes', 'assets': {name: {...}}},
    or None if it can't be checked (offline, rate-limited, ...)."""
    req = urllib.request.Request('https://api.github.com/repos/%s/releases/latest' % repo,
                                 headers={'User-Agent': USER_AGENT,
                                          'Accept': 'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except Exception:
        return None
    if not isinstance(data, dict) or not data.get('tag_name'):
        return None
    assets = {}
    for a in data.get('assets') or []:
        if isinstance(a, dict) and a.get('name'):
            assets[a['name']] = {'url': a.get('browser_download_url'), 'size': a.get('size'),
                                 'digest': a.get('digest')}
    return {'tag': data['tag_name'], 'url': data.get('html_url') or 'https://github.com/%s/releases' % repo,
            'notes': data.get('body') or '', 'assets': assets}


def can_auto_install(release):
    """Both files present, each with a SHA-256 checksum to verify against."""
    for name in (EXE_ASSET, ADDON_ASSET):
        a = release['assets'].get(name)
        if not a or not a.get('url') or not str(a.get('digest') or '').startswith('sha256:'):
            return False
    return True


def download(asset, dest, progress=None, timeout=30):
    """Downloads one release file to dest and verifies its size and
    SHA-256. progress(done_bytes, total_bytes) is called as it goes."""
    expected = str(asset.get('digest') or '')
    if not expected.startswith('sha256:'):
        raise UpdateError('GitHub gave no checksum for this file, so it can\'t be verified.')
    expected = expected.split(':', 1)[1].lower()
    total = asset.get('size') or 0
    sha = hashlib.sha256()
    done = 0
    req = urllib.request.Request(asset['url'], headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, 'wb') as out:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except OSError as exc:
        _remove(dest)
        raise UpdateError('Download failed: %s' % (getattr(exc, 'reason', None) or exc))
    if (total and done != total) or sha.hexdigest() != expected:
        _remove(dest)
        raise UpdateError('The downloaded file didn\'t match GitHub\'s checksum, so it wasn\'t installed.')


def find_addon_dir(reported, candidates):
    """The folder holding mogwatch.lua: the one the running addon reported
    first, then the usual Windower locations."""
    for folder in [reported] + list(candidates):
        if folder and os.path.isfile(os.path.join(folder, 'mogwatch.lua')):
            return os.path.normpath(folder)
    return None


MODULE_NAME = re.compile(r'^[a-z0-9_]+\.lua$')


def module_list(main_lua):
    """The module names mogwatch.lua loads (its MODULES list), or [] for a
    mogwatch.lua from before the addon was split into files."""
    m = re.search(rb'local MODULES = \{(.*?)\}', main_lua, re.S)
    return [n.decode('ascii') for n in re.findall(rb"'([a-z0-9_]+)'", m.group(1))] if m else []


def addon_version(main_lua):
    """The version a mogwatch.lua carries (its _addon.version)."""
    m = re.search(rb"_addon\.version = '([^']*)'", main_lua)
    return m.group(1).decode('ascii', 'replace') if m else None


def module_version(data):
    """The version a module file carries (on its first code line)."""
    m = re.search(rb"return \{ version = '([^']*)'", data[:4096])
    return m.group(1).decode('ascii', 'replace') if m else None


# LICENSE: the GPL-3.0 text the addon zip carries from 1.10.0 on
OTHER_NAME = re.compile(r'^([A-Za-z0-9_.-]+\.(md|txt|lua)|LICENSE)$')


def read_addon_zip(zip_path):
    """{'mogwatch': bytes, 'modules': {'battle.lua': bytes, ...},
    'other': {'CREDITS.md': bytes, ...}} from the addon zip: every file of
    the addon. Anything outside mogwatch/ is ignored (older zips also carried
    other addons), and so is mogwatch/data/ (the player's own settings).
    Every module mogwatch.lua loads has to be there."""
    modules, other = {}, {}
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = set(z.namelist())
            mog = z.read('mogwatch/mogwatch.lua') if 'mogwatch/mogwatch.lua' in names else None
            for name in names:
                if name.startswith('mogwatch/modules/') and not name.endswith('/'):
                    base = name[len('mogwatch/modules/'):]
                    if not MODULE_NAME.match(base):
                        raise UpdateError('The addon download has an unexpected file in it (%s).' % name)
                    modules[base] = z.read(name)
                elif (name.startswith('mogwatch/') and name.count('/') == 1 and name != 'mogwatch/mogwatch.lua'
                      and OTHER_NAME.match(name[len('mogwatch/'):])):
                    other[name[len('mogwatch/'):]] = z.read(name)
    except (OSError, zipfile.BadZipFile):
        raise UpdateError('The addon download is damaged.')
    if not mog or b'_addon.name' not in mog:
        raise UpdateError('The addon download doesn\'t contain mogwatch.lua.')
    for name in module_list(mog):
        if name + '.lua' not in modules:
            raise UpdateError('The addon download is missing modules/%s.lua.' % name)
    return {'mogwatch': mog, 'modules': modules, 'other': other}


def addon_file_set(addon_files):
    """{'mogwatch.lua': bytes, 'modules/x.lua': bytes, 'CREDITS.md': bytes...}:
    every file of the new addon, by its place in the addon folder."""
    out = {'mogwatch.lua': addon_files['mogwatch']}
    out.update({'modules/' + n: d for n, d in addon_files.get('modules', {}).items()})
    out.update(addon_files.get('other', {}))
    return out


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _replace_file(path, data, backup_suffix):
    """Backs path up (path + backup_suffix) and writes data in its place,
    atomically. Returns the backup path, or None if the file is new."""
    backup = None
    if os.path.exists(path):
        backup = path + backup_suffix
        shutil.copy2(path, backup)
    tmp = path + '.new'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)
    return backup


def check_writable(folder):
    probe = os.path.join(folder, '.mogwatch_write_test')
    try:
        with open(probe, 'wb') as f:
            f.write(b'ok')
        os.remove(probe)
        return True
    except OSError:
        return False


def install(exe_path, new_exe, addon_dir, addon_files, old_version):
    """Puts everything in place. Returns a list of what was updated.
    On failure, restores whatever was already replaced and raises."""
    exe_dir = os.path.dirname(exe_path)
    # The modules first and mogwatch.lua last: the addon only looks at its
    # modules once its new mogwatch.lua is in place.
    modules_dir = os.path.join(addon_dir, 'modules')
    targets = [(os.path.join(modules_dir, name), data, None)
               for name, data in sorted(addon_files.get('modules', {}).items())]
    targets += [(os.path.join(addon_dir, name), data, None)
                for name, data in sorted(addon_files.get('other', {}).items())]
    targets.append((os.path.join(addon_dir, 'mogwatch.lua'), addon_files['mogwatch'], 'MogWatch addon'))
    made_dir = False
    if targets[:-1] and not os.path.isdir(modules_dir):
        try:
            os.makedirs(modules_dir)
            made_dir = True
        except OSError:
            pass   # reported as not writable just below
    for folder in {exe_dir} | {os.path.dirname(p) for p, _, _ in targets}:
        if not check_writable(folder):
            raise UpdateError('MogWatch isn\'t allowed to write to %s. Download the update by hand, '
                              'or run MogWatch from a folder you own, like Documents.' % folder)
    suffix = '.bak-v%s' % old_version
    done = []
    try:
        for path, data, label in targets:
            done.append((path, _replace_file(path, data, suffix), label))
        verify_addon(addon_dir, addon_files)
        old = exe_path + '.old'
        _remove(old)
        os.replace(exe_path, old)          # allowed while running
        try:
            os.replace(new_exe, exe_path)
        except OSError:
            os.replace(old, exe_path)
            raise
    except Exception as exc:
        for path, backup, _label in done:
            try:
                if backup:
                    shutil.copy2(backup, path)
                else:
                    os.remove(path)        # added by this update
            except OSError:
                pass
        for path, _data, _label in targets:
            _remove(path + '.new')
        if made_dir:
            try:
                os.rmdir(modules_dir)
            except OSError:
                pass
        raise UpdateError('The update couldn\'t be installed (%s). Nothing was changed.' % exc)
    return [label for _p, _b, label in done if label] + ['MogWatch']


def verify_addon(addon_dir, addon_files):
    """After the addon's files are written: every file the new addon needs
    has to be there, from the new version, and every file of the release
    exactly as downloaded. A file that isn't is written once more; if it's
    still not right, raises (and install() undoes the whole update)."""
    expected = addon_file_set(addon_files)
    version = addonfix.addon_version(addon_files['mogwatch'])
    problems = addonfix.check(addon_dir, version, expected)
    for rel, _why in problems:
        if rel in expected:
            path = os.path.join(addon_dir, *rel.split('/'))
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'wb') as f:
                    f.write(expected[rel])
            except OSError:
                pass
    problems = addonfix.check(addon_dir, version, expected) if problems else problems
    if problems:
        raise UpdateError("these addon files didn't install properly: %s" % addonfix.describe(problems))


_TOOLHELP = {}


def _toolhelp():
    """kernel32 and the two Toolhelp structures, set up once. (Defining
    them on every call leaked: ctypes keeps every POINTER() type it makes,
    and MogWatch looks for the addon folder every few seconds.)"""
    if not _TOOLHELP:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD),
                        ('th32ProcessID', wintypes.DWORD), ('th32DefaultHeapID', ctypes.c_size_t),
                        ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                        ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', ctypes.c_long),
                        ('dwFlags', wintypes.DWORD), ('szExeFile', ctypes.c_wchar * 260)]

        class MODULEENTRY32W(ctypes.Structure):
            _fields_ = [('dwSize', wintypes.DWORD), ('th32ModuleID', wintypes.DWORD),
                        ('th32ProcessID', wintypes.DWORD), ('GlblcntUsage', wintypes.DWORD),
                        ('ProccntUsage', wintypes.DWORD), ('modBaseAddr', ctypes.c_void_p),
                        ('modBaseSize', wintypes.DWORD), ('hModule', ctypes.c_void_p),
                        ('szModule', ctypes.c_wchar * 256), ('szExePath', ctypes.c_wchar * 260)]

        k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        for fn in ('Process32FirstW', 'Process32NextW'):
            getattr(k32, fn).argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
        for fn in ('Module32FirstW', 'Module32NextW'):
            getattr(k32, fn).argtypes = [ctypes.c_void_p, ctypes.POINTER(MODULEENTRY32W)]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_wchar_p,
                                                   ctypes.POINTER(wintypes.DWORD)]
        _TOOLHELP.update(k32=k32, process=PROCESSENTRY32W, module=MODULEENTRY32W)
    return _TOOLHELP['k32'], _TOOLHELP['process'], _TOOLHELP['module']


def windower_addon_dirs():
    """addons\\mogwatch in the folder of every Windower running now: from
    Windower.exe itself, or from the Hook.dll Windower puts into the game
    (pol.exe). Finds Windower wherever it's installed. Empty off Windows
    or if nothing can be read."""
    found = []
    if sys.platform != 'win32':
        return found
    try:
        import ctypes
        from ctypes import wintypes
        k32, PROCESSENTRY32W, MODULEENTRY32W = _toolhelp()
        TH32CS_SNAPPROCESS, TH32CS_SNAPMODULE, TH32CS_SNAPMODULE32 = 0x2, 0x8, 0x10
        INVALID = ctypes.c_void_p(-1).value

        def add(windower_dir):
            folder = os.path.join(windower_dir, 'addons', 'mogwatch')
            if folder not in found:
                found.append(folder)

        procs = []
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID:
            return found
        try:
            e = PROCESSENTRY32W()
            e.dwSize = ctypes.sizeof(e)
            ok = k32.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                procs.append((e.th32ProcessID, e.szExeFile.lower()))
                ok = k32.Process32NextW(snap, ctypes.byref(e))
        finally:
            k32.CloseHandle(snap)
        for pid, name in procs:
            if name == 'windower.exe':
                handle = k32.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION
                if handle:
                    try:
                        buf = ctypes.create_unicode_buffer(1024)
                        size = wintypes.DWORD(1024)
                        if k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                            add(os.path.dirname(buf.value))
                    finally:
                        k32.CloseHandle(handle)
            elif name == 'pol.exe':
                snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
                if not snap or snap == INVALID:
                    continue
                try:
                    m = MODULEENTRY32W()
                    m.dwSize = ctypes.sizeof(m)
                    ok = k32.Module32FirstW(snap, ctypes.byref(m))
                    while ok:
                        if m.szModule.lower() == 'hook.dll':
                            add(os.path.dirname(m.szExePath))
                        ok = k32.Module32NextW(snap, ctypes.byref(m))
                finally:
                    k32.CloseHandle(snap)
    except Exception:
        pass
    return found


def bundled_modules(folder):
    """{'battle.lua': bytes, ...}: the addon's module files this MogWatch
    carries (bundled into MogWatch.exe, or next to the script)."""
    found = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return found
    for name in names:
        if MODULE_NAME.match(name):
            try:
                with open(os.path.join(folder, name), 'rb') as f:
                    found[name] = f.read()
            except OSError:
                pass
    return found


def repair_addon(folders, version, modules, failed=None):
    """Adds the addon's module files where they're missing or from another
    version, in every folder whose mogwatch.lua is this version and loads
    modules. That's the second half of an update from MogWatch 1.3.0,
    whose updater only replaced mogwatch.lua: the new mogwatch.lua waits
    for its modules, and this puts them in place (it reloads by itself).
    Returns [(folder, [file names written])] for the folders it fixed.
    A file it can't write (no permission...) is added to `failed` as
    (folder, file name, why), so MogWatch can say so; the addon keeps
    telling the player what to do too."""
    fixed = []
    seen = set()
    for folder in folders:
        if not folder:
            continue
        folder = os.path.normpath(folder)
        key = os.path.normcase(folder)       # compared without case; shown as it is
        if key in seen:
            continue
        seen.add(key)
        try:
            with open(os.path.join(folder, 'mogwatch.lua'), 'rb') as f:
                main = f.read()
        except OSError:
            continue
        if addon_version(main) != version:
            continue
        wanted = module_list(main)
        if not wanted:
            continue
        written = []
        for name in wanted:
            data = modules.get(name + '.lua')
            if data is None or module_version(data) != version:
                continue     # this MogWatch doesn't carry it: nothing to add
            path = os.path.join(folder, 'modules', name + '.lua')
            try:
                with open(path, 'rb') as f:
                    if module_version(f.read(4096)) == version:
                        continue
            except OSError:
                pass
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + '.new'
                with open(tmp, 'wb') as f:
                    f.write(data)
                os.replace(tmp, path)
                written.append(name + '.lua')
            except OSError as exc:
                _remove(path + '.new')
                if failed is not None:
                    failed.append((folder, name + '.lua', exc.strerror or str(exc)))
        if written:
            fixed.append((folder, written))
    return fixed


def cleanup_old(exe_path):
    """Deletes the previous version's MogWatch.exe.old, if it's there."""
    old = exe_path + '.old'
    for _ in range(20):
        if not os.path.exists(old):
            return
        try:
            os.remove(old)
            return
        except OSError:
            time.sleep(0.5)  # the old copy may still be closing


def wait_for_exit(pid, timeout=20):
    """Waits for the previous MogWatch to close (so the new one can use its ports)."""
    try:
        import ctypes
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if handle:
            ctypes.windll.kernel32.WaitForSingleObject(handle, int(timeout * 1000))
            ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        time.sleep(2)


def relaunch(exe_path, args):
    """Starts the new MogWatch, telling it to wait for this one to close."""
    env = dict(os.environ)
    # A one-file PyInstaller app starting another copy of itself must not
    # reuse this copy's unpacked files.
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    for key in ('_MEIPASS2', '_PYI_APPLICATION_HOME_DIR', '_PYI_ARCHIVE_FILE', '_PYI_PARENT_PROCESS_LEVEL'):
        env.pop(key, None)
    flags = 0x00000008 | 0x00000200   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    args = list(args)
    if '--after-update' in args:       # from an earlier update: drop the old pid
        i = args.index('--after-update')
        del args[i:i + 2]
    subprocess.Popen([exe_path] + args + ['--after-update', str(os.getpid())],
                     cwd=os.path.dirname(exe_path), env=env, creationflags=flags, close_fds=True)


def temp_download_dir():
    return tempfile.mkdtemp(prefix='mogwatch_update_')


def download_and_install(release, exe_path, reported_addon_dir, addon_candidates, old_version,
                         progress=None):
    """The whole update: download both files, verify, find the addon,
    install. progress(text, fraction) reports what's happening. Returns
    the list of what was updated; raises UpdateError on any failure."""
    assets = release['assets']
    exe_asset, zip_asset = assets[EXE_ASSET], assets[ADDON_ASSET]
    # The new exe is downloaded next to the old one: same drive, so it can
    # be swapped in with a rename.
    new_exe = exe_path + '.download'
    tmp = temp_download_dir()
    zip_path = os.path.join(tmp, ADDON_ASSET)
    total = (exe_asset.get('size') or 0) + (zip_asset.get('size') or 0) or 1
    try:
        addon_dir = find_addon_dir(reported_addon_dir, addon_candidates)
        if not addon_dir:
            raise UpdateError('Couldn\'t find your Windower addons\\mogwatch folder. Start the game with '
                              'the MogWatch addon loaded, then try again.')
        if progress:
            progress('Downloading the addon...', 0.0)
        download(zip_asset, zip_path,
                 lambda d, t: progress and progress('Downloading the addon...', d / total))
        addon_files = read_addon_zip(zip_path)
        base = zip_asset.get('size') or 0
        download(exe_asset, new_exe,
                 lambda d, t: progress and progress('Downloading MogWatch...', (base + d) / total))
        if progress:
            progress('Installing...', 1.0)
        return install(exe_path, new_exe, addon_dir, addon_files, old_version), addon_dir
    finally:
        _remove(new_exe)
        shutil.rmtree(tmp, ignore_errors=True)
