"""Builds MogWatch-Addon.zip from the repo: mogwatch/mogwatch.lua, every
mogwatch/modules/*.lua, mogwatch/CREDITS.md and mogwatch/LICENSE. Refuses to build if a module
the loader lists is missing or carries another version.
usage: make_addon_zip.py <repo> <out.zip>"""
import os, re, sys, zipfile

repo, out = sys.argv[1], sys.argv[2]
addon = os.path.join(repo, 'addons', 'mogwatch')
main = open(os.path.join(addon, 'mogwatch.lua'), 'rb').read()
version = re.search(rb"_addon\.version = '([^']*)'", main).group(1)
listed = re.findall(rb"'([a-z0-9_]+)'", re.search(rb'local MODULES = \{(.*?)\}', main, re.S).group(1))
mod_dir = os.path.join(addon, 'modules')
present = sorted(n for n in os.listdir(mod_dir) if n.endswith('.lua'))
assert sorted(n.decode() + '.lua' for n in listed) == present, ('modules folder and MODULES list differ', present)
files = [('mogwatch/mogwatch.lua', os.path.join(addon, 'mogwatch.lua'))]
for n in present:
    data = open(os.path.join(mod_dir, n), 'rb').read()
    v = re.search(rb"return \{ version = '([^']*)'", data[:4096])
    assert v and v.group(1) == version, (n, v and v.group(1), version)
    files.append(('mogwatch/modules/' + n, os.path.join(mod_dir, n)))
files.append(('mogwatch/CREDITS.md', os.path.join(repo, 'CREDITS.md')))
files.append(('mogwatch/LICENSE', os.path.join(repo, 'LICENSE')))     # GPL-3.0 (1.10.0)
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for arc, path in files:
        z.write(path, arc)
print('zip %s (%s): %d files' % (out, version.decode(), len(files)))
