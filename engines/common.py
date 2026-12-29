"""What the stand-in engines share: running their rules, and setting equipment out in rows."""
from functools import lru_cache
from itertools import product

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


def _filled(units, long, gap):
    """Units put in rows in the order given, each row as full as it goes: [[(kind, across, deep), ...], ...]."""
    rows, used = [], 0.0
    for unit in units:
        if rows and used + gap + unit[1] <= long:
            rows[-1].append(unit)
            used += gap + unit[1]
        else:
            rows.append([unit])
            used = unit[1]
    return rows


def _evened(kind, count, across, deep, long, gap):
    """One kind in as few rows as it needs, with about as many in each."""
    lines = -(-count // max(1, int((long + gap) // (across + gap))))
    return [[(kind, across, deep)] * (count // lines + (n < count % lines)) for n in range(lines)] if count else []


@lru_cache(maxsize=64)
def rows_that_fit(long, deep, kinds, gap, between=None):
    """Set units out in rows so that as many as possible stand inside a space.

    It tries each kind in rows of its own, then rows that more than one kind share, and then turning some units
    sideways. It takes the first way that holds them all, turning as few as it can. When no way does, it takes the
    one that holds the most, and the rest reach out of the far side, where the platform's checks find them.

    Args:
        long, deep: The space along a row, and across the rows, in m.
        kinds: ((how many, length, width), ...), nearest the building first. A unit's length runs across the
            rows, unless it is turned.
        gap: Between units.
        between: Between rows; None for the same.

    Returns:
        [(turned, [kind's number, ...]), ...]: each row and the kind of each unit in it, nearest the building first.
    """
    long, deep, best, found, between = long + 1e-6, deep + 1e-6, None, [], gap if between is None else between
    for turned in sorted(product(*(range(count + 1) for count, _, _ in kinds)), key=sum):
        stand = [(k, count - t, width, length) for k, ((count, length, width), t) in enumerate(zip(kinds, turned))]
        lie = [(k, t, length, width) for k, ((_, length, width), t) in enumerate(zip(kinds, turned))]
        for shared in (False, True):
            rows = []
            for way, group in ((False, stand), (True, lie)):
                made = (_filled([(k, across, d) for k, n, across, d in group for _ in range(n)], long, gap) if shared
                        else [r for k, n, across, d in group for r in _evened(k, n, across, d, long, gap)])
                rows += [(way, r) for r in made]
            rows.sort(key=lambda r: (r[1][0][0], r[0]))
            at, inside = 0.0, 0
            for _, r in rows:
                at += max(d for _, _, d in r)
                inside += len(r) if at <= deep and sum(a + gap for _, a, _ in r) - gap <= long else 0
                at += between
            if best is None or inside > best:
                best, found = inside, [(way, [k for k, _, _ in r]) for way, r in rows]
            if inside == sum(count for count, _, _ in kinds):
                return found
    return found


def in_yard(yard, side, kinds, gap, between, **more):
    """Units standing in rows in a yard, as many of them inside it as can be: items as a design writes them.

    Args:
        yard: The yard, with its clear_around.
        side: (axis, end) of the building's side it is on, as rooms.SIDES gives it.
        kinds: [(mark, type, how many, unit size, other fields), ...], nearest the building first.
        gap: Between units, and the clearance each one needs.
        between: Between rows.
        **more: Other fields every one of them has.
    """
    away, along = side[0], "y" if side[0] == "x" else "x"
    long, deep = (span(yard, a)[1] - 2 * yard["clear_around"] for a in (along, away))
    rows = rows_that_fit(long, deep, tuple((count, unit[0], unit[1]) for _, _, count, unit, _ in kinds), gap, between)
    sizes = [[(kinds[k][3][1], kinds[k][3][0]) if not way else kinds[k][3][:2] for k in row] for way, row in rows]      # (along the row, across it)
    near, made, items = ranks(yard, side, [max(d for _, d in row) for row in sizes], between), [0] * len(kinds), []
    for (_, row), room, low in zip(rows, sizes, near):
        start, length = span(yard, along)
        at = start + (length - sum(a + gap for a, _ in room) + gap) / 2
        for k, (across, thick) in zip(row, room):
            mark, kind, _, unit, fields = kinds[k]
            made[k] += 1
            near_side = low if side[1] else low + max(d for _, d in room) - thick      # a row lines up on the side facing the building
            spot, lies = {away: near_side, along: at}, {away: thick, along: across}
            items.append({"id": f"{mark}-{made[k]}", "type": kind, "position": {"x": spot["x"], "y": spot["y"]},
                          "size": {"length": lies["x"], "width": lies["y"], "height": unit[2]}, "clearance": gap} | more | fields)
            at += across + gap
    return items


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
        shut += [a for b, w in placed for a, ours in ((grown(b, gap), near), (b, ahead), (w, near)) if _meet(a, ours)]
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
