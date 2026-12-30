"""Openings: what doors and windows have in common, a rectangle in the wall two places share.

doors.py and windows.py write their own sizes and rules; where an opening sits, whether
it fits, how it is drawn and whether it runs into another one are worked out here.
"""
from rooms import SIDES, TOLERANCE, least, most, rect


def place_rect(name):
    """A place as room_gap() takes it: a room, or an outside edge as a flat rectangle on the slab's edge."""
    return {"outside_x0": "0, 0, 0, slab_width_m", "outside_x1": "slab_length_m, 0, 0, slab_width_m",
            "outside_y0": "0, 0, slab_length_m, 0", "outside_y1": "0, slab_width_m, slab_length_m, 0"}.get(name) or rect(name)


def side_margin(key):
    """The input that says how far this kind of opening stays from a side wall: door_side_margin_m or window_side_margin_m."""
    return f"{key.split('_')[0]}_side_margin_m"


def place_label(layout, place):
    """A room's label, or an outside edge in words."""
    return f"outside ({place[-2:]} side)" if place in SIDES else layout.rooms[place].label


def check_place(layout, name, where):
    """Raise unless `name` is a room or an outside edge."""
    if name not in layout.rooms and name not in SIDES:
        raise ValueError(f"{where}: '{name}' is not a room or an outside edge ({', '.join(SIDES)})")


def listed_openings(layout, kind, items):
    """Openings by node prefix, each checked: two real places, and one key each.

    Args:
        layout: The rooms.Layout.
        kind: "door" or "window", the first part of the prefix.
        items: Entries with `between` and `name`.

    Returns:
        {prefix: entry}, such as {"door_corridor_mechanical": Door(..)}.

    Raises:
        ValueError: Naming the entry that is wrong.
    """
    found = {}
    for item in items:
        a, b = item.between
        for end in (a, b):
            check_place(layout, end, f"{kind}s")
        if a == b or (a in SIDES and b in SIDES):
            raise ValueError(f"{kind}s: {a} to {b} isn't a {kind} between two places")
        key = f"{kind}_{item.name or f'{a}_{b}'}"
        if key in found or (not item.name and f"{kind}_{b}_{a}" in found):
            raise ValueError(f"{kind}s: two {kind}s between {a} and {b}; give one a name")
        found[key] = item
    return found


def place_nodes(layout, key, item, node, sill=False):
    """Make the nodes that place one opening, whose <key>_width_m and <key>_height_m exist.

    <key>_wall_m is the shared stretch of wall, <key>_offset_m the distance along it,
    <key>_x_m and <key>_y_m the opening's centre, <key>_axis 0 when you look through it
    along x and 1 along y, <key>_gap_m what is between the rooms besides their wall, and
    <key>_spare_m the least room left beside, above or below it. <key>_side_m is the
    shorter of its distances to the two ends of that stretch, where the side walls are.

    Args:
        layout: The rooms.Layout.
        key: The opening's node prefix.
        item: Its entry: between and offset are read.
        node: A function (name, value, units, about) that adds a node.
        sill: True when <key>_sill_m says how high its bottom is; False for a door.
    """
    a, b = item.between
    pair = f"{place_rect(a)}, {place_rect(b)}"
    room, other = (b, a) if a in SIDES else (a, b)
    node(f"{key}_wall_m", f"shared_wall({pair})", "m")
    node(f"{key}_offset_m", item.offset if item.offset is not None else f"({key}_wall_m - {key}_width_m) / 2", "m", item)
    for axis in "xy":
        node(f"{key}_{axis}_m", f"door_{axis}({pair}, {key}_offset_m, {key}_width_m)", "m")
    node(f"{key}_axis", f"wall_axis({pair})")
    node(f"{key}_gap_m", f"room_gap({pair}) - {layout.wall(room, other)}", "m")
    ends = [f"{key}_offset_m", f"{key}_wall_m - {key}_offset_m - {key}_width_m"]
    node(f"{key}_side_m", least(ends), "m")
    top = f"{key}_height_m" if not sill else f"{key}_sill_m - {key}_height_m"
    heights = [f"{layout.top(p)} - {top}" for p in (a, b) if p not in SIDES] + [f"{key}_sill_m"] * sill
    node(f"{key}_spare_m", least([*ends, *heights]), "m")


def side_rule(keys):
    """The rule that openings of one kind keep their distance from the side walls."""
    return f"{least([f'{k}_side_m' for k in keys])} >= {side_margin(keys[0])} - {TOLERANCE}"


def clash_nodes(openings, node, check):
    """Make the check that no two openings in one wall overlap.

    Args:
        openings: {prefix: (between, True when it has a sill)}.
        node: A function (name, value, units) that adds a node.
        check: A function (name, rule, message, detail) that adds a check.
    """
    keys, clear = list(openings), []
    for i, p in enumerate(keys):
        for q in keys[i + 1:]:
            if frozenset(openings[p][0]) != frozenset(openings[q][0]):
                continue                             # different walls
            terms = [f"{p}_offset_m - {q}_offset_m - {q}_width_m", f"{q}_offset_m - {p}_offset_m - {p}_width_m"]
            for low, high in ((p, q), (q, p)):       # one may be above the other, such as a window over a door
                if openings[high][1]:
                    terms.append(f"{high}_sill_m - {low}_height_m" + (f" - {low}_sill_m" if openings[low][1] else ""))
            clear.append(f"{p}_clear_of_{q}_m")
            node(clear[-1], most(terms), "m")
    if clear:
        check("openings_apart_ok", f"{least(clear)} >= -{TOLERANCE}", "Two openings in one wall overlap", _overlaps)


# ---------------------------------------------------------------- reading a built layout

def opening_label(g, key):
    """An opening in words: "door Corridor to Mechanical", with its name when it has one."""
    item = (g.access.doors if key.startswith("door_") else g.glazing.windows)[key]
    a, b = (place_label(g.layout, p) for p in item.between)
    return f"{key.split('_')[0]} {a} to {b}" + (f" ({item.name})" if item.name else "")


def clashes(g):
    """Pairs of openings that overlap: [(prefix, prefix), ...]."""
    names = [n for n in g.nodes if "_clear_of_" in n and g.get(n) < -g.get(TOLERANCE)]
    return [tuple(n.removesuffix("_m").split("_clear_of_")) for n in names]


def _overlaps(g):
    """Which openings fail openings_apart_ok."""
    return "; ".join(f"{opening_label(g, p)} and {opening_label(g, q)}" for p, q in clashes(g))


def side_problem(g, key):
    """How close an opening is to a side wall when that is too close, in words; "" when it isn't."""
    if key.startswith("door_") and g.access.doors[key].kind == "open":
        return ""                                    # no frame, so nothing to keep clear
    side, least_side = g.get(f"{key}_side_m"), g.get(side_margin(key))
    if side >= least_side - g.get(TOLERANCE):
        return ""
    return f"{g.shown(side, 'm')} from a side wall, and it needs {g.shown(least_side, 'm')}"


def opening_problem(g, key):
    """Why one opening can't be built, in words; "" when it can.

    Args:
        g: The design graph.
        key: The opening's node prefix.
    """
    tol = g.get(TOLERANCE)
    item = (g.access.doors if key.startswith("door_") else g.glazing.windows)[key]
    a, b = (place_label(g.layout, p) for p in item.between)
    if g.get(f"{key}_gap_m") > tol or g.get(f"{key}_wall_m") <= tol:
        return f"{a} and {b} don't share a wall"
    if g.get(f"{key}_spare_m") < -tol:
        return f"{a} to {b} doesn't fit: the wall they share is {g.shown(g.get(f'{key}_wall_m'), 'm')} long, or a room is too low"
    close = side_problem(g, key)
    return f"{a} to {b} is too close to a side wall: {close}" if close else ""


def overlap_problem(g, key):
    """Which openings one opening overlaps, in words; "" for none."""
    hit = [q if p == key else p for p, q in clashes(g) if key in (p, q)]
    return f"it overlaps the {', the '.join(opening_label(g, k) for k in hit)}" if hit else ""


def in_wall(g, a, b, skip=None):
    """The openings already in the wall between two places: [(prefix, offset, width, bottom, height), ...] in m.

    `skip` is the prefix of one to leave out, such as the one being edited.
    """
    return [(k, *(g.get(f"{k}_{part}_m") for part in ("offset", "width")), g.get(f"{k}_sill_m") if sill else 0.0, g.get(f"{k}_height_m"))
            for k, (between, sill) in g.openings.items() if frozenset(between) == frozenset((a, b)) and k != skip]


def opening_box(g, key, item, bottom=0.0, leaves=1):
    """An opening as boxes filling its wall (x0, y0, z0, dx, dy, dz), one per leaf; [] when it has no wall to be in."""
    if g.get(f"{key}_gap_m") > g.get(TOLERANCE):
        return []
    a, b = item.between
    room, other = (b, a) if a in SIDES else (a, b)
    deep, w, h = g.get(g.layout.wall(room, other)), g.get(f"{key}_width_m"), g.get(f"{key}_height_m")
    x, y, boxes = g.get(f"{key}_x_m"), g.get(f"{key}_y_m"), []
    for i in range(leaves):
        side = -w / 2 + i * w / leaves
        boxes.append((x - deep / 2, y + side, bottom, deep, w / leaves, h) if g.get(f"{key}_axis") == 0
                     else (x + side, y - deep / 2, bottom, w / leaves, deep, h))
    return boxes
