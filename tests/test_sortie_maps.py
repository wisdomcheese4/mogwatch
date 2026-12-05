"""Sortie map check -- run before every release, and after any change to the
map pack or to how maps are picked. Sortie maps must always work.

    python tests/test_sortie_maps.py <Maps folder>

The <Maps folder> is the unzipped MogWatch-Maps.zip (the one users get).
No window opens. Exit code 0 means everything passed.

Sortie takes place in Outer Ra'Kaznar [U1]/[U2]/[U3]. The map pack has the
Sortie maps (upper floor sectors A-D, basement E-H) only under [U2]; the
other versions must use those, never the regular Outer Ra'Kaznar maps, whose
layout is different.
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VIEWER = os.path.join(HERE, '..', 'viewer', 'mogwatch_viewer.py')
sys.path.insert(0, os.path.dirname(VIEWER))

if len(sys.argv) < 2:
    sys.exit(__doc__)
maps = os.path.abspath(sys.argv[1])
spec = importlib.util.spec_from_file_location('mwv', VIEWER)
mwv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mwv)
mwv.MAPS_FOLDER = maps
mwv.MAP_INI_FILE = os.path.join(maps, 'map.ini')

results = []


def check(name, ok, extra=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '   ' + repr(extra)))


# Zone ids (Windower res/zones.lua; map.ini writes them in hex: 113_, 85_, bd_).
SORTIE = {'Outer Ra\'Kaznar [U1]': 275, 'Outer Ra\'Kaznar [U2]': 133, 'Outer Ra\'Kaznar [U3]': 189}
SORTIE_UPPER = "Outer Ra'Kaznar [U2] - Map 1"     # sectors A-D
SORTIE_BASEMENT = "Outer Ra'Kaznar [U2] - Map 2"  # sectors E-H

found = mwv.scan_maps_folder()
ini = mwv.load_map_ini()
check('map pack has the Sortie upper floor map', any(os.path.basename(e['path']).startswith(SORTIE_UPPER)
                                                     for e in found.get("outer ra'kaznar (u2)", [])))
check('map pack has the Sortie basement map', any(os.path.basename(e['path']).startswith(SORTIE_BASEMENT)
                                                  for e in found.get("outer ra'kaznar (u2)", [])))

for zone, zone_id in SORTIE.items():
    entries = mwv.maps_for_zone(found, mwv.normalize_zone_name(zone))
    names = [os.path.splitext(os.path.basename(e['path']))[0] for e in entries]
    by_num = {e['num']: os.path.splitext(os.path.basename(e['path']))[0] for e in entries}
    check('%s: Map 1 is the Sortie upper floor' % zone, by_num.get(1) == SORTIE_UPPER, names)
    check('%s: Map 2 is the Sortie basement' % zone, by_num.get(2) == SORTIE_BASEMENT, names)
    check('%s: never the regular zone\'s Map 1 or 2' % zone,
          not any(n.startswith("Outer Ra'Kaznar - Map 1") or n.startswith("Outer Ra'Kaznar - Map 2") for n in names), names)
    for idx in (0, 1):
        check('%s: map.ini calibrates map %d' % (zone, idx + 1), (zone_id, idx) in ini)
    # Same calibration as [U2], whose images these are.
    check('%s: calibrated the same as [U2]' % zone,
          all(ini.get((zone_id, i), {}).get('coef') == ini.get((0x85, i), {}).get('coef') for i in (0, 1)))
    # The right floor by height: upper floor around -200, basement around 100.
    upper = mwv.map_index_for_position(ini, zone_id, 0.0, 0.0, -200.0)
    lower = mwv.map_index_for_position(ini, zone_id, 0.0, 0.0, 100.0)
    check('%s: upper floor picks Map 1, basement picks Map 2' % zone, (upper, lower) == (0, 1), (upper, lower))

print('%d/%d passed' % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
