"""What the stand-in engines share: running their rules, and setting equipment out in rows."""
from graph_engine import Graph
from rules import RuleFile
from units import load_settings, read_yaml, shower


def sizing(rules_file, discipline, read):
    """An engine's rules on what it read from the others.

    Args:
        rules_file: Its YAML file, in the form of the files in rules/.
        discipline: Whose rules they are.
        read: {name: (value, unit, who it came from)}.

    Returns:
        A Graph, so every number can be traced as in the building's.
    """
    g, rules = Graph(), RuleFile.model_validate(read_yaml(rules_file))
    for name, (value, units, source) in read.items():
        g.add(name, value=value, units=units, category="requirement", source=source, discipline=discipline)
    for i in rules.inputs:
        g.add(i.name, value=i.value, units=i.units, category=i.category, source=i.source, assumption=i.assumption, discipline=discipline)
    for c in rules.calculations:
        g.add(c.name, c.formula, units=c.units, assumption=c.assumption, source=c.source, discipline=discipline)
    g.order()
    g.show = shower(load_settings().display)
    return g


def size(v, unit):
    """(length, width, height) of a unit in m, from inputs named such as chiller_length_m."""
    return [v(f"{unit}_{d}_m") for d in ("length", "width", "height")]


def span(area, axis):
    """Where an area starts along an axis, and how far it goes: (m, m). Lengths run along x and widths along y."""
    return (area["x"], area["length"]) if axis == "x" else (area["y"], area["width"])


def row(area, axis, near, mark, kind, count, unit, gap, pitch=None, start=1, **more):
    """Units side by side, centered along an area: items as a design writes them.

    Args:
        area: Where they stand: its x, y, length (along x) and width (along y).
        axis: "x" or "y", the way each unit's length runs; the row runs along the other.
        near: Where the units' low end is along that axis.
        mark, kind: What they are called (CH gives CH-1, CH-2) and their type.
        unit: (length, width, height) of one, in m.
        gap: The space between them, and the clearance each one needs; None asks for no clearance.
        pitch: From one to the next, when it isn't the unit's width and the gap.
        start: The first one's number.
        **more: Other fields every one of them has.
    """
    length, width, height = unit
    pitch = pitch or width + gap
    low, across = span(area, "y" if axis == "x" else "x")
    low += (across - (count - 1) * pitch - width) / 2
    items = []
    for n in range(count):
        at = low + n * pitch
        x, y, dx, dy = (near, at, length, width) if axis == "x" else (at, near, width, length)
        items.append({"id": f"{mark}-{n + start}", "type": kind, "position": {"x": x, "y": y},
                      "size": {"length": dx, "width": dy, "height": height}} | ({"clearance": gap} if gap else {}) | more)
    return items


def rows_that_fit(yard, side, kinds, gap):
    """How many of each kind to put in each row of a yard.

    One row for each kind, unless that is too long for the yard and there is depth for more: then a kind that
    doesn't fit in one row is spread over as many as it needs. When the yard is too small either way it is one
    row each, and the platform's checks say how far they reach.

    Args:
        yard: The yard, with its clear_around.
        side: (axis, end) of the building's side it is on.
        kinds: [(how many, unit size), ...], nearest the building first.
        gap: Between units, and between rows.

    Returns:
        [[count in the first row, ...], ...], one list for each kind; empty for a kind with none.
    """
    away, along = side[0], "y" if side[0] == "x" else "x"
    long, deep = (span(yard, a)[1] - 2 * yard["clear_around"] + 1e-6 for a in (along, away))
    spread = []
    for count, (_, width, _) in kinds:
        most = max(1, int((long + gap) // (width + gap)))
        lines = -(-count // most)
        spread.append([count // lines + (n < count % lines) for n in range(lines)] if count else [])
    needs = sum(unit[0] + gap for (_, unit), lines in zip(kinds, spread) for _ in lines) - gap
    return spread if needs <= deep else [[count] if count else [] for count, _ in kinds]


def ranks(yard, side, depths, gap):
    """Where each rank of units starts, one behind the other, going away from the building.

    Args:
        yard: The yard, with its clear_around.
        side: (axis, end) of the building's side it is on, as rooms.SIDES gives it.
        depths: How deep each rank is, nearest the building first.
        gap: Between ranks.

    Returns:
        [(low end along the axis), ...].
    """
    axis, far = side
    low, deep = span(yard, axis)
    at, found = (low if far else low + deep), []
    out = 1 if far else -1
    at += out * yard["clear_around"]
    for d in depths:
        found.append(at if far else at - d)
        at += out * (d + gap)
    return found


def door_fronts(inputs, room):
    """The floor to keep clear at each of a room's doors, as the inputs give it."""
    return [d["keep_clear"][room] for d in inputs["doors"].values() if room in d["keep_clear"]]


def grown(area, by):
    """An area with a margin all round it."""
    return {"x": area["x"] - by, "y": area["y"] - by, "length": area["length"] + 2 * by, "width": area["width"] + 2 * by}


def _meet(a, b):
    """True when two areas overlap."""
    return all(p[0] < q[0] + q[1] - 1e-6 and q[0] < p[0] + p[1] - 1e-6 for p, q in ((span(a, k), span(b, k)) for k in "xy"))


def slots(low, high, width, gap, blocked, count):
    """Where units side by side can start between two points, stepping past blocked stretches.

    They are centered when nothing blocks them. Those with no place go on past the end, where the platform's checks find them.

    Args:
        low, high: The stretch, in m.
        width, gap: A unit's width, and the space to the next.
        blocked: [(from, to), ...].
        count: How many are wanted.
    """
    whole = count * width + (count - 1) * gap
    middle = (low + high - whole) / 2
    if whole <= high - low + 1e-6 and not any(a < middle + whole and middle < b for a, b in blocked):
        return [middle + n * (width + gap) for n in range(count)]
    found, at = [], low
    while len(found) < count:
        ahead = [b for a, b in blocked if a < at + width - 1e-6 and at < b - 1e-6]
        if ahead and at < high:
            at = max(ahead)
            continue
        if at < high and at + width > high + 1e-6:
            at = high                                # no more room: the rest go past the end
        found.append(at)
        at += width + gap
    return found


def along_walls(area, walls, mark, kind, count, unit, gap, wall_gap, front, avoid, **more):
    """Units backed against a room's walls, clear of doors and of each other's working space.

    Args:
        area: The room, as the inputs give it.
        walls: Sides of the room in the order to fill them: ("x", 0) is its low x side, as rooms.SIDES gives them.
        mark, kind, count, more: As for row().
        unit: (depth out from the wall, width along it, height), in m.
        gap: Between units side by side.
        wall_gap: Behind them.
        front: Working space to keep clear in front of them.
        avoid: Areas they may not stand on, such as door_fronts().
    """
    deep, width, height = unit
    placed = []                                      # (the unit's area, its working space in front)

    def spot(wall, at, thick, out):
        """An area `thick` deep, `out` from a wall, for one unit's width along it."""
        axis, far = wall
        low, long = span(area, axis)
        start = low + long - out - thick if far else low + out
        return ({"x": start, "y": at, "length": thick, "width": width} if axis == "x" else {"x": at, "y": start, "length": width, "width": thick})

    for wall in walls:
        along = "y" if wall[0] == "x" else "x"
        low, long = span(area, along)
        body = lambda at: spot(wall, at, deep, wall_gap)
        work = lambda at: spot(wall, at, front, wall_gap + deep)
        near, ahead = (_stretch(a, along, low, long) for a in (body(low), work(low)))      # the whole wall's units, and their fronts
        shut = [a for a in avoid if _meet(a, near)]
        shut += [a for b, w in placed for a, ours in ((b, near), (b, ahead), (w, near)) if _meet(a, ours)]
        blocked = [(start, start + far) for start, far in (span(a, along) for a in shut)]
        for at in slots(low, low + long, width, gap, blocked, count - len(placed)):
            if at + width > low + long + 1e-6 and wall != walls[-1]:
                break                                # no more room on this wall: try the next
            placed.append((body(at), work(at)))
        if len(placed) == count:
            break
    return [{"id": f"{mark}-{n}", "type": kind, "position": {"x": b["x"], "y": b["y"]},
             "size": {"length": b["length"], "width": b["width"], "height": height}} | ({"clearance": gap} if gap else {}) | more
            for n, (b, _) in enumerate(placed, 1)]


def _stretch(area, along, low, long):
    """An area made as long as a wall."""
    return area | ({"y": low, "width": long} if along == "y" else {"x": low, "length": long})
