"""What the stand-in engines share: running their rules, and setting equipment out in rows."""
from graph_engine import Graph
from equipment import choose, named
from rules import RuleFile, Strict
from units import load_settings, read_yaml, shower


class Pick(Strict):
    """One kind of unit that comes from a catalog."""
    name: str                                        # what the rules call it: "chiller" gives chiller_kw, chiller_length_m and so on
    catalog: str                                     # catalog/equipment/<this>.yaml
    needs: str                                       # the node all of them together must meet
    water: str | None = None                         # the node with the water temperature they must make, in °F
    most: int                                        # how many to have running at most, while a bigger one can be had


class EngineRules(RuleFile):
    """An engine's rule file: the form of the files in rules/, and the units it takes from the catalogs."""
    equipment: list[Pick] = []


def sizing(rules_file, discipline, read, wanted=None, tried=None):
    """An engine's rules on what it read from the others.

    Args:
        rules_file: Its YAML file, in the form of the files in rules/.
        discipline: Whose rules they are.
        read: {name: (value, unit, who it came from)}.
        wanted: {kind of unit: its name in the catalog}, the ones the project names.
        tried: {input: value}, what the engine tries in place of the rules' own.

    Returns:
        A Graph, so every number can be traced as in the building's. Its `picked` is {kind: equipment.Unit}.

    Raises:
        ValueError: If the project names a unit that isn't in its catalog.
    """
    g, rules = Graph(), EngineRules.model_validate(read_yaml(rules_file))
    for name, (value, units, source) in read.items():
        g.add(name, value=value, units=units, category="requirement", source=source, discipline=discipline)
    for i in rules.inputs:
        g.add(i.name, value=(tried or {}).get(i.name, i.value), units=i.units, category=i.category, source=i.source, assumption=i.assumption, discipline=discipline)
    for c in rules.calculations:
        g.add(c.name, c.formula, units=c.units, assumption=c.assumption, source=c.source, discipline=discipline)
    g.picked = {}
    for p in rules.equipment:                        # any unit will do until everything it needs is there
        _use(g, p, choose(p.catalog, 0, p.most), discipline)
    g.order()
    for p in rules.equipment:                        # in the file's order: each may depend on the ones before it
        name = (wanted or {}).get(p.name)
        _use(g, p, named(p.catalog, name) if name else choose(p.catalog, g.get(p.needs), p.most, g.get(p.water) if p.water else None), discipline)
    g.show = shower(load_settings().display)
    return g


def _use(g, pick, unit, discipline):
    """Give the rules a catalog unit's numbers."""
    for key, value in unit.values.items():
        name = f"{pick.name}_{key}"
        if name not in g.nodes:
            g.add(name, value=value, units=unit.units[key], category="criterion", discipline=discipline)
        g.set(name, value)
        g.nodes[name].source, g.nodes[name].assumption = f"{unit.title}: {unit.source}", unit.assumption
    g.picked[pick.name] = unit


def says(g, kind):
    """What a design says about a unit from a catalog: which one it is, and its weight when its maker gives one."""
    unit = g.picked[kind]
    return ({"weight": unit.values["weight_kg"]} if "weight_kg" in unit.values else {}) | {"model": unit.title}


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


def ranks(yard, side, depths, gap):
    """Where each rank of units starts, one behind the other, going away from the building.

    Args:
        yard: The yard, with its clear_around.
        side: (axis, end) of the building's side it is on, as rooms.SIDES gives it.
        depths: How deep each rank is, nearest the building first.
        gap: Between ranks, or a list with the one behind each.

    Returns:
        [(low end along the axis), ...].
    """
    axis, far = side
    low, deep = span(yard, axis)
    at, found = (low if far else low + deep), []
    out = 1 if far else -1
    at += out * yard["clear_around"]
    for n, d in enumerate(depths):
        found.append(at if far else at - d)
        at += out * (d + (gap[n] if isinstance(gap, list) else gap))
    return found


def rooms_for(inputs, purpose):
    """The rooms for one purpose, whatever they are called: [(name, area), ...], in the architect's order."""
    return [(name, room) for name, room in inputs["rooms"].items() if room.get("purpose") == purpose]


def both_ways(place, long_is_width, now, later, why, **more):
    """An entry for a design's `space` from (along, across) now and later. `long_is_width` when along runs along y, as a room's width does."""
    (a, b), (c, d) = (now[::-1], later[::-1]) if long_is_width else (now, later)
    return {"place": place, "length": a, "width": b, "later_length": c, "later_width": d, "why": why} | more


def fair(total, count):
    """A total in so many parts, as even as whole numbers allow, the bigger ones first."""
    return [total // count + (n < total % count) for n in range(count)]


def door_fronts(inputs, room):
    """The floor to keep clear at each of a room's doors, as the inputs give it."""
    return [d["keep_clear"][room] for d in inputs["doors"].values() if room in d["keep_clear"]]


def resized(room, doors, axis, long):
    """A room made so long along an axis, and its door_fronts() where they would be then: one near its far end moves with that end, and one in the middle stays in the middle."""
    size, (start, now) = "length" if axis == "x" else "width", span(room, axis)
    def moves(door):
        """How much of the room's change a door moves by."""
        at = (door[axis] + door[size] / 2 - start) / now
        return 0.0 if at < 1 / 3 else 1.0 if at > 2 / 3 else 0.5
    return room | {size: long}, [f | {axis: f[axis] + (long - now) * moves(f)} for f in doors]


def least_room(room, doors, axis, low, high, fits):
    """The shortest a room can be along an axis for what goes in it, within a couple of inches: m, or `high` when nothing fits.

    Args:
        room: The room as it is now.
        doors: Its door_fronts().
        axis: "x" or "y".
        low, high: The shortest and the longest to try, in m.
        fits: Says whether everything goes in: called with a room and its doors.
    """
    at = low
    while at < high:
        if fits(*resized(room, doors, axis, at)):
            return at
        at += 0.05
    return high


def inside(items, room):
    """True when nothing stands past a room's ends."""
    return all(i["position"][k] >= room[k] - 1e-6 and i["position"][k] + i["size"][s] <= room[k] + room[s] + 1e-6 for i in items for k, s in (("x", "length"), ("y", "width")))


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
