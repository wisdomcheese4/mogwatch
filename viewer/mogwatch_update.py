"""
MogWatch updater
----------------
Finds a newer release on GitHub, downloads MogWatch.exe and the addon zip,
checks both against the SHA-256 checksums GitHub publishes for release
files, then (only once everything is downloaded and checked) installs:

  1. the Windower addon: mogwatch.lua is backed up and replaced (and
     lootpopup.lua too, but only if LootPopup is already installed);
  2. MogWatch.exe: Windows won't let a running program overwrite itself,
     but it can be renamed, so the running copy becomes MogWatch.exe.old,
     the new one takes its place, and MogWatch restarts into it. The .old
     file is deleted on the next start.

If anything fails, nothing is left half-updated: a failed exe swap puts
the addon back too. Maps, settings, watch lists, calibration and phone
pairing are separate files and are never touched.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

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


def read_addon_zip(zip_path):
    """{'mogwatch': bytes, 'lootpopup': bytes or None} from the addon zip."""
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = set(z.namelist())
            mog = z.read('mogwatch/mogwatch.lua') if 'mogwatch/mogwatch.lua' in names else None
            loot = z.read('lootpopup/lootpopup.lua') if 'lootpopup/lootpopup.lua' in names else None
    except (OSError, zipfile.BadZipFile):
        raise UpdateError('The addon download is damaged.')
    if not mog or b'_addon.name' not in mog:
        raise UpdateError('The addon download doesn\'t contain mogwatch.lua.')
    return {'mogwatch': mog, 'lootpopup': loot}


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _replace_file(path, data, backup_suffix):
    """Backs path up (path + backup_suffix) and writes data in its place,
    atomically. Returns the backup path."""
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
    loot_path = os.path.join(os.path.dirname(addon_dir), 'lootpopup', 'lootpopup.lua')
    targets = [(os.path.join(addon_dir, 'mogwatch.lua'), addon_files['mogwatch'], 'MogWatch addon')]
    if addon_files.get('lootpopup') and os.path.isfile(loot_path):
        targets.append((loot_path, addon_files['lootpopup'], 'LootPopup addon'))
    for folder in {exe_dir} | {os.path.dirname(p) for p, _, _ in targets}:
        if not check_writable(folder):
            raise UpdateError('MogWatch isn\'t allowed to write to %s. Download the update by hand, '
                              'or run MogWatch from a folder you own, like Documents.' % folder)
    suffix = '.bak-v%s' % old_version
    done = []
    try:
        for path, data, label in targets:
            done.append((path, _replace_file(path, data, suffix), label))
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
                shutil.copy2(backup, path)
            except OSError:
                pass
        raise UpdateError('The update couldn\'t be installed (%s). Nothing was changed.' % exc)
    return [label for _p, _b, label in done] + ['MogWatch']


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
