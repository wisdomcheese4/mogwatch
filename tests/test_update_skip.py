r"""Updating straight to the version in this repo from every MogWatch that
has an auto updater (1.1.1 and every later release), with Windower in a
folder MogWatch doesn't usually look in (...\FINAL FANTASY XI\Windower).
Skipping any number of versions must still install every file the new
version needs.

For each old version (each v* tag from v1.1.1 up, read from git):
  1. its addon is installed as it shipped, plus the player's own settings;
  2. its own updater (that version's mogwatch_update.py, from git) installs
     the new release (MogWatch-Addon.zip and a stand-in MogWatch.exe);
  3. the installed new mogwatch.lua is run (Windower stubbed out,
     loader_harness.lua): if it's waiting for files it has to tell MogWatch
     its folder, on this PC only;
  4. the new app finds the folder (from that message, and separately by
     searching) and adds what's missing;
  5. every file the new addon needs is there, byte for byte what the new
     version ships; the player's settings are untouched; the addon then
     starts all its modules.
Then the new updater itself, to a made-up later version that adds a module
and a file: everything goes in; a file that doesn't is written again; one
that still won't go in undoes the whole update and says which file.

Needs git (with the release tags fetched) and luajit on the PATH.
Run it before every release:

    python tests/test_update_skip.py [<MogWatch-Addon.zip>]

With no zip it builds one from this repo (tests/make_addon_zip.py).
Exit code 0 means everything passed."""
import importlib.util, io, os, shutil, subprocess, sys, tarfile, tempfile, zipfile

here = os.path.dirname(os.path.abspath(__file__))
repo = os.path.dirname(here)
sys.path.insert(0, os.path.join(repo, 'viewer'))
import mogwatch_addonfix as addonfix
import mogwatch_update as upd

NEW = upd.addon_version(open(os.path.join(repo, 'addons', 'mogwatch', 'mogwatch.lua'), 'rb').read())
LATER = '%d.%d.0' % (upd.parse_version(NEW)[0], upd.parse_version(NEW)[1] + 1)   # a made-up next version
FIRST_UPDATER = (1, 1, 1)               # the first MogWatch that updates itself
Q = "'%s'"
results = []
work = tempfile.mkdtemp(prefix='mw_skip_')
if len(sys.argv) > 1:
    new_zip = sys.argv[1]
else:
    new_zip = os.path.join(work, 'MogWatch-Addon.zip')
    subprocess.run([sys.executable, os.path.join(here, 'make_addon_zip.py'), repo, new_zip], check=True)


def check(name, ok, extra=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name, '' if ok else extra)


def git(*args):
    return subprocess.run(['git', '-C', repo] + list(args), capture_output=True, check=True).stdout


def old_versions():
    """(version, tag) for every release tag from the first self-updater up to, not including, NEW."""
    out = []
    for tag in git('tag', '--list', 'v*').decode().split():
        v = upd.parse_version(tag)
        if FIRST_UPDATER <= v < upd.parse_version(NEW):
            out.append((v, tag))
    return [('%d.%d.%d' % v, tag) for v, tag in sorted(out)]


VERSIONS = old_versions()


def harness(folder, tick=False):
    out = subprocess.run(['luajit', os.path.join(here, 'loader_harness.lua'), folder.replace('\\', '/') + '/']
                         + (['tick'] if tick else []), capture_output=True, text=True).stdout
    return out.splitlines()


def old_updater(ref, tmp):
    path = os.path.join(tmp, 'old_updater_%s.py' % ref.replace('.', '_'))
    with open(path, 'wb') as f:
        f.write(git('show', '%s:viewer/mogwatch_update.py' % ref))
    spec = importlib.util.spec_from_file_location('old_upd_' + ref.replace('.', '_'), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def put_old_addon(ref, addon):
    data = git('archive', '--format=tar', ref, 'addons/mogwatch')
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for m in t.getmembers():
            if m.isfile():
                rel = m.name[len('addons/mogwatch/'):]
                dest = os.path.join(addon, *rel.split('/'))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, 'wb') as f:
                    f.write(t.extractfile(m).read())


with zipfile.ZipFile(new_zip) as z:
    shipped = {n[len('mogwatch/'):]: z.read(n) for n in z.namelist()
               if n.startswith('mogwatch/') and not n.endswith('/')}
modules_dir = os.path.join(repo, 'addons', 'mogwatch', 'modules')
bundled = upd.bundled_modules(modules_dir)          # what the new MogWatch.exe carries
required = addonfix.required_files(shipped['mogwatch.lua'])
check(f'the {NEW} zip has every file the addon needs', all(r in shipped for r in required),
      [r for r in required if r not in shipped])
SETTINGS = b'<?xml version="1.1" ?>\n<settings><global><host>127.0.0.1</host><port>8123</port></global></settings>\n'

for old, ref in VERSIONS:
    print('---- from %s to %s' % (old, NEW))
    tmp = tempfile.mkdtemp(prefix='mw_skip_')
    try:
        addon = os.path.join(tmp, 'FINAL FANTASY XI', 'Windower', 'addons', 'mogwatch')
        put_old_addon(ref, addon)
        os.makedirs(os.path.join(addon, 'data'), exist_ok=True)
        with open(os.path.join(addon, 'data', 'settings.xml'), 'wb') as f:
            f.write(SETTINGS)
        app = os.path.join(tmp, 'MogWatch')
        os.makedirs(app)
        exe, new_exe = os.path.join(app, 'MogWatch.exe'), os.path.join(app, 'MogWatch.exe.download')
        with open(exe, 'wb') as f:
            f.write(b'old exe ' + old.encode())
        with open(new_exe, 'wb') as f:
            f.write(b'new exe ' + NEW.encode())
        # 2. the old version's own updater
        mod = old_updater(ref, tmp)
        try:
            files = mod.read_addon_zip(new_zip)
            mod.install(exe, new_exe, addon, files, old)
            installed = True
        except Exception as exc:
            installed = False
            check(f'%s: its updater installs {NEW}' % old, False, repr(exc))
            continue
        check(f'%s: its updater installs {NEW} (new MogWatch.exe in place)' % old,
              installed and open(exe, 'rb').read() == b'new exe ' + NEW.encode())
        before = addonfix.check(addon, NEW)
        print('     left by the %s updater: %s' % (old, addonfix.describe(before) or 'nothing missing'))
        # 3. the new mogwatch.lua in game
        lines = harness(addon)
        waiting = 'WAITING' in lines
        check('%s: new mogwatch.lua waits only if files are missing' % old, waiting == bool(before), lines)
        sent = [l.split(' ', 3) for l in lines if l.startswith('SENT ')]
        if waiting:
            check('%s: the waiting addon tells MogWatch its folder, to 127.0.0.1 only' % old,
                  sent and all(s[2] == '127.0.0.1' for s in sent), lines)
            ports = sorted(int(s[1]) for s in sent)
            check('%s: on the port in its settings and the usual 8099' % old, ports == [8099, 8123], ports)
            note = bytes.fromhex(sent[0][3])
            folder = addonfix.parse_waiting(note, ('127.0.0.1', 50000))
            check('%s: MogWatch reads the folder from it' % old,
                  folder and os.path.normcase(folder) == os.path.normcase(addon), (note, folder))
            check('%s: the same message from another PC is ignored' % old,
                  addonfix.parse_waiting(note, ('192.168.1.20', 50000)) is None)
            found = addonfix.search_drives(roots=[tmp], budget=10)
            check('%s: the drive search finds it too' % old,
                  [os.path.normcase(f) for f in found] == [os.path.normcase(addon)], found)
            # 4. the new app adds what's missing
            go = os.path.join(tmp, 'go')
            waiter = subprocess.Popen(['luajit', os.path.join(here, 'loader_harness.lua'),
                                       addon.replace(os.sep, '/') + '/', 'tick', go], stdout=subprocess.PIPE, text=True)
            first = waiter.stdout.readline().strip()
            failed = []
            fixed = upd.repair_addon([folder], NEW, bundled, failed)
            check('%s: MogWatch adds the missing files' % old, fixed and not failed, (fixed, failed))
            open(go, 'w').close()
            rest = waiter.stdout.read().splitlines(); waiter.wait(30)
            check('%s: the waiting addon sees them and reloads itself' % old, first == 'READY' and 'RELOAD' in rest,
                  (first, rest))
        else:
            check('%s: nothing sent when nothing is missing' % old, not sent, lines)
        # 5. whole
        check(f'%s: every file the addon needs is there, from {NEW}' % old, not addonfix.check(addon, NEW),
              addonfix.describe(addonfix.check(addon, NEW)))
        same = [r for r in required if open(os.path.join(addon, *r.split('/')), 'rb').read() != shipped[r]]
        check(f'%s: byte for byte what {NEW} ships' % old, not same, same)
        check('%s: the player\'s settings untouched' % old,
              open(os.path.join(addon, 'data', 'settings.xml'), 'rb').read() == SETTINGS)
        lines = harness(addon)
        n = len(addonfix.module_names(shipped['mogwatch.lua']))
        check('%s: the addon starts, all %d modules' % (old, n), 'STARTED' in lines and ('MODULES %d' % n) in lines,
              lines)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- the new version's own updater, to a later one
print(f'---- the {NEW} updater, to a made-up {LATER}')


def future_zip(path):
    with zipfile.ZipFile(path, 'w') as z:
        for rel, data in shipped.items():
            data = data.replace((Q % NEW).encode(), (Q % LATER).encode())
            if rel == 'mogwatch.lua':
                data = data.replace(b"'mainloop',", b"'futurething', 'mainloop',")
            z.writestr('mogwatch/' + rel, data)
        z.writestr('mogwatch/modules/futurething.lua',
                   ("return { version = '%s', run = function(mw) end }\n" % LATER).encode())
        z.writestr('mogwatch/NOTES.md', ('new in %s\n' % LATER).encode())


def fresh(tmp):
    addon = os.path.join(tmp, 'FINAL FANTASY XI', 'Windower', 'addons', 'mogwatch')
    for rel, data in shipped.items():
        p = os.path.join(addon, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data)
    os.makedirs(os.path.join(addon, 'data'), exist_ok=True)
    with open(os.path.join(addon, 'data', 'settings.xml'), 'wb') as f:
        f.write(SETTINGS)
    exe = os.path.join(tmp, 'MogWatch.exe')
    with open(exe, 'wb') as f:
        f.write(('exe ' + NEW).encode())
    with open(exe + '.download', 'wb') as f:
        f.write(('exe ' + LATER).encode())
    return addon, exe


tmp = tempfile.mkdtemp(prefix='mw_skip_')
try:
    fz = os.path.join(tmp, 'future.zip')
    future_zip(fz)
    files = upd.read_addon_zip(fz)
    want = upd.addon_file_set(files)
    check(f'{LATER} zip read whole (every module, mogwatch.lua, CREDITS.md, NOTES.md)',
          len(want) == len(shipped) + 2 and 'CREDITS.md' in want and 'NOTES.md' in want, sorted(want))
    addon, exe = fresh(os.path.join(tmp, 'a'))
    upd.install(exe, exe + '.download', addon, files, NEW)
    check(f'{NEW} -> {LATER}: every file of the release in place, new ones too',
          not addonfix.check(addon, LATER, want), addonfix.describe(addonfix.check(addon, LATER, want)))
    check(f'{NEW} -> {LATER}: settings untouched', open(os.path.join(addon, 'data', 'settings.xml'), 'rb').read() == SETTINGS)
    # a file that didn't go in is written again
    addon, exe = fresh(os.path.join(tmp, 'b'))
    real = upd._replace_file

    def skip_one(path, data, suffix):
        if path.endswith('futurething.lua'):
            return None                     # "written", but it isn't there
        return real(path, data, suffix)
    upd._replace_file = skip_one
    try:
        upd.install(exe, exe + '.download', addon, files, NEW)
        ok = True
    except upd.UpdateError as exc:
        ok = repr(exc)
    upd._replace_file = real
    check('a file that didn\'t go in is written again, and the update finishes', ok is True
          and not addonfix.check(addon, LATER, want), ok)
    # one that still won't go in: the whole update is undone, and it says which
    addon, exe = fresh(os.path.join(tmp, 'c'))
    real_check = addonfix.check
    addonfix.check = lambda folder, version, expected=None: [('modules/futurething.lua', 'missing')]
    try:
        upd.install(exe, exe + '.download', addon, files, NEW)
        msg = None
    except upd.UpdateError as exc:
        msg = str(exc)
    addonfix.check = real_check
    check('still not right: the update stops and says which file', msg and 'modules/futurething.lua' in msg
          and 'Nothing was changed' in msg, msg)
    check(f'...and everything is back as it was ({NEW} addon, old MogWatch.exe)',
          not addonfix.check(addon, NEW) and open(exe, 'rb').read() == ('exe ' + NEW).encode()
          and not os.path.exists(os.path.join(addon, 'modules', 'futurething.lua')),
          addonfix.describe(addonfix.check(addon, NEW)))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print('%d/%d passed' % (sum(results), len(results)))
shutil.rmtree(work, ignore_errors=True)
print("ALL OK" if all(results) else "FAILURES")
sys.exit(0 if all(results) else 1)
