"""MogWatch viewer: maps whose one picture shows the zone in parts (1.12.0).

Some zones' map pictures draw far-apart parts of the zone side by side,
each at its own offset, so one picture needs more than one map.ini line.
map.ini says which line applies where with its boxes, but for these zones
its boxes are wrong, so MogWatch picks the line by where you are instead.

    Riverne - Site #B01 (zone 29): its picture is the south islands
    (Unstable Cluster, Boroka, Imdugud, the way to Misareaux Coast) and
    the north chain of displacements down to the Stone Monument, drawn
    100 map units lower. map.ini has a line for each (29_0 south, 29_1
    north) and splits them at y = 300, but nothing in the zone lies
    between y = -380 and y = 140 and the north chain reaches down to the
    Monument at y = 140, so the split here is y = -120. Checked against
    the game's own positions of the zone's displacements, the ??? at
    Unstable Cluster and the Stone Monument (LandSandBoat's zone data),
    each of which lands on its mark on the picture.

The PC and the phone draw the whole map with one alignment: the part
you're in, so you and everything near you line up. (Someone in the other
part, 500+ yalms away, would show off by that part's offset.)

    ini_row(ini, zone_id, map_num, pos) -> map.ini row ({'coef': ...}) or None
    phone_parts(ini, zone_id, map_num, scale, dx, dy) -> [[y_min, y_max, [ax, bx, ay, by]], ...] or None
"""

# zone id -> {map number: [(map.ini index, lowest y, highest y), ...]}
PARTS = {
    29: {1: [(0, -100000.0, -120.0), (1, -120.0, 100000.0)]},     # Riverne - Site #B01
}


def _index_for(zone_id, map_num, pos):
    parts = PARTS.get(zone_id, {}).get(map_num)
    if not parts:
        return None
    y = pos[1] if pos is not None and isinstance(pos[1], (int, float)) else None
    if y is not None:
        for idx, lo, hi in parts:
            if lo <= y < hi:
                return idx
    return parts[0][0]


def ini_row(ini, zone_id, map_num, pos):
    """The map.ini row for this picture, for someone standing at pos (x, y)."""
    if zone_id is None:
        return None
    idx = _index_for(zone_id, map_num, pos)
    if idx is None:
        idx = map_num - 1
    return ini.get((zone_id, idx))


def phone_parts(ini, zone_id, map_num, scale, dx=0.0, dy=0.0):
    """For the phone: each part's y range and its image transform, so the
    phone picks the one for where you are (same rule as the PC)."""
    parts = PARTS.get(zone_id, {}).get(map_num) if zone_id is not None else None
    if not parts:
        return None
    out = []
    for idx, lo, hi in parts:
        row = ini.get((zone_id, idx))
        if row is None:
            return None
        a, b, c, d = row['coef']
        out.append([lo, hi, [a * scale, b * scale + dx, c * scale, d * scale + dy]])
    return out
