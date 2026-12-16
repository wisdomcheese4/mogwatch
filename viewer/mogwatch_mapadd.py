"""
Map images added after the map pack
-----------------------------------
A few zones had no picture in MogWatch-Maps.zip (Windurst Walls, until
1.11.0). Their images ship inside MogWatch itself (the newmaps folder) and
are copied into your Maps folder when MogWatch starts, so an update adds
them without downloading the whole map pack again.

A map is only added when the Maps folder has no picture at all for that
zone and map number: a map you already have, or drew yourself, under any
file type or version, is never replaced. Nothing is added to a folder that
isn't a Maps folder.
"""

import os
import shutil
import sys

FOLDER = 'newmaps'


def source_dir():
    """The newmaps folder: inside MogWatch.exe once built, else next to
    this file."""
    base = getattr(sys, '_MEIPASS', None) if getattr(sys, 'frozen', False) else None
    return os.path.join(base or os.path.dirname(os.path.abspath(__file__)), FOLDER)


def _key(match, normalize):
    num = int(match.group('num')) if match.group('num') else 1
    return normalize(match.group('area').strip()), num


def add_missing(maps_folder, filename_re, normalize, source=None):
    """Copies each bundled map into maps_folder unless the folder already
    has a picture for that zone and map number. Returns the file names
    added. Never raises: a folder it can't write to is left as it is."""
    source = source or source_dir()
    added = []
    try:
        bundled = sorted(os.listdir(source))
        present = os.listdir(maps_folder)
    except OSError:
        return added
    have = set()
    for name in present:
        m = filename_re.match(name)
        if m:
            have.add(_key(m, normalize))
    for name in bundled:
        m = filename_re.match(name)
        if not m or _key(m, normalize) in have:
            continue
        dest = os.path.join(maps_folder, name)
        tmp = dest + '.new'
        try:
            shutil.copyfile(os.path.join(source, name), tmp)
            os.replace(tmp, dest)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            continue
        have.add(_key(m, normalize))
        added.append(name)
    return added
