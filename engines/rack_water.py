"""The water to the racks: cooling units (CDUs) in the data hall, and their pipes. SIMPLIFIED, NOT FOR DESIGN.

A CDU holds a heat exchanger and pumps. The building's warm water goes through one side of it and the racks' own water
through the other, so the two never mix. The CDUs stand in a line past the far ends of the rows. The building's mains
hang above the false ceiling over them, and come straight down through it to each. The racks' water stays below the
ceiling: every CDU is on one pair of mains along the line, so the spare can stand in for any, and from those a pair
goes down each aisle behind the racks. Pipes that go one way hang at one height, and those that cross them at another.

What doesn't fit isn't drawn, and is said instead.
"""
import math

from engines.common import size
from engines.pump_room import INTO


class NoRoom(Exception):
    """The cooling units or their pipes don't fit, and why."""


def behind(rack_layout, hall):
    """The aisles behind the racks: ([(its middle's y, [row, ...]), ...], how wide they are). Rows stand in pairs, face to face, so every other one backs onto the next; the first and the last may back onto a wall."""
    deep, rows = rack_layout["rack"]["width"], sorted(rack_layout["rows"], key=lambda r: r["y"])
    hot = rows[2]["y"] - rows[1]["y"] - deep if len(rows) > 2 else 2 * (rows[0]["y"] - hall["y"])
    found = [(rows[0]["y"] - min(hot, rows[0]["y"] - hall["y"]) / 2, rows[:1])]
    for n in range(1, len(rows), 2):
        pair = rows[n:n + 2]
        back = pair[0]["y"] + deep
        found.append((back + min(hot, hall["y"] + hall["width"] - back) / 2 if len(pair) == 1 else (back + pair[1]["y"]) / 2, pair))
    return found, hot


NUDGE = 0.05                                         # m: how far a CDU is moved at a time


def turn(v, loops, size_of, n):
    """How far into the hall the n-th warm water main turns toward the CDUs, past the ends of the chilled ones, in m."""
    wide = {kind: max((size_of(l, l.flow) for l in loops if l.kind == kind), default=0.0) for kind in ("chilled", "warm")}
    return INTO + (wide["chilled"] + v("cross_gap_m") + wide["warm"]) / 2 + n * (wide["warm"] + v("cross_gap_m"))


def stand(v, g_says, hall, rack_layout, name, pad, avoid, size_of, loops, low_side):
    """The CDUs along the far ends of the rows, with their fronts to them: [item, ...].

    They stand evenly, each moved as little as keeps it clear of the doors and its pipes clear of the aisles'.

    Args:
        g_says: What the catalog says about one.
        avoid: The floor in front of the hall's doors, as areas.
        size_of: As lay() takes it.
        loops: Every cooling loop.
        low_side: Whether the building's mains come in by the hall's low side.
    """
    (wide, deep, high), count = size(v, "cdu"), int(v("cdus"))
    rows = rack_layout["rows"]
    low, far = min(r["y"] for r in rows), max(r["y"] for r in rows) + rack_layout["rack"]["width"]
    first, end, x = hall["y"] + v("cdu_gap_m"), hall["y"] + hall["width"] - v("cdu_gap_m"), hall["x"] + v("cdu_wall_gap_m")
    each, middle = max((far - low) / count, wide + v("cdu_gap_m")), (low + far) / 2
    if x + deep + v("cdu_front_m") > min(r["x"] for r in rows) + 1e-6:
        raise NoRoom("the space past the far ends of the rows is too short for the CDUs and the floor to work on them")
    part, big = v("cdu_load_kw") / v("cdus_running"), _biggest(v, rack_layout, hall, size_of)
    aside, apart = (big + v("cross_gap_m")) / 2, big + NUDGE
    doors = [(a["y"], a["y"] + a["width"]) for a in avoid if a["x"] < x + deep + v("cdu_front_m") and a["x"] + a["length"] > x]
    lines, warm = [y for y, _ in behind(rack_layout, hall)[0]], [l for l in loops if l.kind == "warm"]
    past = turn(v, loops, size_of, 2 * len(warm)) - v("cross_gap_m") / 2               # the mains turn before the first CDU
    begins, ends = (hall["y"] + past, math.inf) if low_side else (-math.inf, hall["y"] + hall["width"] - past)
    def clear(y):
        """Whether a CDU can have its middle there."""
        return (all(abs(y + side * wide / 4 - line - side * aside) >= apart for line in lines for side in (1, -1))
                and begins <= y <= ends and all(y + wide / 2 <= a or y - wide / 2 >= b for a, b in doors))
    places, last = [], first - v("cdu_gap_m")
    for n in range(count):
        want, left = middle + (n + 0.5 - count / 2) * each, (count - n - 1) * (wide + v("cdu_gap_m"))             # room for the ones after it
        tries = [want + side * k * NUDGE for k in range(int((end - first) / NUDGE) + 2) for side in (1, -1)]
        fits = [y for y in tries if y - wide / 2 >= last + v("cdu_gap_m") - 1e-9 and y + wide / 2 + left <= end + 1e-9]
        found = next((y for y in fits if clear(y)), None)
        if found is None:
            raise NoRoom(f"{count} CDUs don't fit side by side past the ends of the rows, clear of the doors")
        places.append(found)
        last = places[-1] + wide / 2
    return [{"id": f"CDU-{n + 1}", "type": "cdu", "room": name, "bottom": f"{pad:.6f} m above floor", "position": {"x": x, "y": places[n] - wide / 2},
             "size": {"length": deep, "width": wide, "height": high}, "front": {"side": "x1", "space": v("cdu_front_m")}, "keeps_running": True,
             "gives": {"cooling": v("cdu_kw")}, "needs": {"power": v("cdu_power_kw")} | ({} if n >= v("cdus_running") else {"cooling": part}),
             "note": "heat exchanger between the building's water and the racks'"} | ({"spare": True} if n >= v("cdus_running") else {}) | g_says for n in range(count)]


def _biggest(v, rack_layout, hall, size_of):
    """The widest of the racks' own pipes, in m."""
    total, rise = sum(r["racks"] for r in rack_layout["rows"]), v("water_heat_kj_per_m3_k") * v("rack_rise_k")
    most = max(sum(r["racks"] for r in rows) for _, rows in behind(rack_layout, hall)[0]) / total
    return size_of(None, v("cdu_load_kw") * max(most, 1 / v("cdus_running")) / rise)


def share(cdus, loops):
    """Which CDUs each loop serves, in the order they stand: {loop's number: [item, ...]}."""
    found, whole, upto, start = {}, sum(l.load for l in loops), 0.0, 0
    for l in loops:
        upto += l.load
        end = round(len(cdus) * upto / whole)
        found[l.number], start = cdus[start:end], end
    return found


def lay(v, cdus, every, hall, rack_layout, name, runs, size_of, pipe, ceiling):
    """The pipes from the mains in the hall to the CDUs, and from those to the aisles behind the racks.

    Args:
        v: The rules' values.
        cdus: As stand() gives them.
        every: Every cooling loop; the warm ones serve the CDUs.
        hall, name: The data hall's area and name.
        runs: The design's runs so far: each loop's mains end, or begin, just inside the hall.
        size_of: Gives a loop's pipe for a flow, insulation and all, in m.
        pipe: Adds a pipe: see mechanical.design().
        ceiling: The height of the hall's false ceiling, or None.
    """
    gap, (_, deep, high) = v("cross_gap_m"), size(v, "cdu")
    loops = [l for l in every if l.kind == "warm"]
    at = {r["id"]: r for r in runs}
    above = lambda text: float(text.split()[0])
    top = above(cdus[0]["bottom"]) + high
    back = cdus[0]["position"]["x"]
    middle = lambda c: c["position"]["y"] + c["size"]["width"] / 2

    def path(points, across, way):
        """A run's path from points (x, y, height of its middle), given from the building's side out to the racks; a return runs the other way."""
        return {"path": [{"x": x, "y": y, "bottom": f"{z - across / 2:.6f} m above floor"} for x, y, z in (points if way == "supply" else points[::-1])]}

    # The building's water, above the ceiling. Each main keeps its place beside the others round both bends, so none crosses another.
    ends = []
    for l in loops:
        for way, key, which in (("supply", f"{l.main('S')}-R", -1), ("return", f"{l.main('R')}-R", 0)):
            p, across = at[key]["path"][which], at[key]["diameter"]
            if name not in (at[key]["from"], at[key]["to"]):
                raise NoRoom("the warm water mains don't come into the data hall")
            ends.append((p["x"], p["y"], above(p["bottom"]) + across / 2, l, way, key, across))
    ends.sort(key=lambda e: e[0])
    wide = max(e[6] for e in ends)
    pitch, under = wide + gap, 0.0
    if any(a[3] is not b[3] for a, b in zip(ends[::2], ends[1::2])):         # a loop's come in between another's: they have to cross
        if ceiling is not None:
            raise NoRoom("one loop's warm water mains come in between another's, and there isn't the height above the ceiling for them to cross")
        ends, under = sorted(ends, key=lambda e: (min(f[0] for f in ends if f[3] is e[3]), e[0])), pitch
    if min(e[0] for e in ends) < back + deep + (len(ends) - 2) * pitch:
        raise NoRoom("the warm water mains come in over the CDUs")
    order = [n for n, e in enumerate(ends) if n % 2 == 0]
    low = ends[0][1] < hall["y"] + hall["width"] / 2                         # the side of the hall they come in by
    into = 1 if low else -1
    edge = hall["y"] if low else hall["y"] + hall["width"]
    inner = [ends[n][3] for n in order]                                     # the loop furthest left serves the CDUs it reaches first
    serves = share(cdus if low else cdus[::-1], inner)
    places = [back + wide / 2 + 0.05 + n * pitch for n in range(len(ends))]
    low_to = lambda a, b, z: [(*a, z - under), (*b, z - under), (*b, z)] if under else [(*b, z)]                # across under the others, where they cross
    for n, (x, y, z, l, way, key, across) in enumerate(ends):
        mine, bend = serves[l.number], edge + into * turn(v, every, size_of, n)
        if not mine:
            continue
        over, first, last = places[n % 2], middle(mine[0]), middle(mine[-1])
        if n >= 2:                                   # past the CDUs of the loops before it, then over its own
            shift = first - into * (mine[0]["size"]["width"] / 2 + (1 - n % 2) * pitch)
            points = [(x, y, z), (x, bend, z), *low_to((x, bend), (places[n], bend), z), (places[n], shift, z), *low_to((places[n], shift), (over, shift), z), (over, last, z)]
        else:
            points = [(x, y, z), (x, bend, z), *low_to((x, bend), (over, bend), z), (over, last, z)]
        main = f"{l.main('S' if way == 'supply' else 'R')}-C"
        pipe(main, l, way, *((key, name) if way == "supply" else (name, key)), l.flow, None, path(points, across, way), "over the CDUs, above the false ceiling")
        flow = l.flow / max(1, sum(not c.get("spare") for c in mine))
        for c in mine:
            small = size_of(l, flow)
            pipe(f"{c['id']}-{'WS' if way == 'supply' else 'WR'}", l, way, *((main, c["id"]) if way == "supply" else (c["id"], main)), flow, None,
                 path([(over, middle(c), z), (over, middle(c), top)], small, way), "straight down through the ceiling; isolation valve, strainer and control valve at the CDU")

    # The racks' water, below it: the aisles' mains lowest, those along the CDUs over them, and the CDUs' own over those.
    aisles, hot = behind(rack_layout, hall)
    total, rise = sum(r["racks"] for r in rack_layout["rows"]), v("water_heat_kj_per_m3_k") * v("rack_rise_k")
    flow_of = lambda kw: kw / rise
    needs = [(y, rows, flow_of(v("cdu_load_kw") * sum(r["racks"] for r in rows) / total)) for y, rows in aisles]
    each = flow_of(v("cdu_load_kw") / v("cdus_running"))
    big = _biggest(v, rack_layout, hall, size_of)
    step = big + gap
    lowest = max(rack_layout["rack"]["height"] + v("rack_pipe_over_m"), top + 0.02) + big / 2
    levels = [lowest + n * step for n in range(3)]
    if levels[-1] + big / 2 > (min(e[2] for e in ends) - under - wide / 2 if ceiling is None else ceiling):
        raise NoRoom("there isn't the height for the pipes to the racks between them and " + ("the building's water mains" if ceiling is None else "the false ceiling"))
    if 2 * big + gap > hot:
        raise NoRoom("the aisles behind the racks are too narrow for a supply and a return side by side")
    front = back + deep
    lines = {"supply": front + 0.3 + step, "return": front + 0.3}
    if lines["supply"] + big / 2 > min(r["x"] for r in rack_layout["rows"]):
        raise NoRoom("the pipes along the CDUs don't fit between them and the racks")
    for way, side, mark in (("supply", 1, "RWS"), ("return", -1, "RWR")):
        x, aside = lines[way], side * step / 2
        joins = [y + aside for y, _, _ in needs] + [middle(c) + side * c["size"]["width"] / 4 for c in cdus]
        pipe(f"{mark}-H", None, way, name, name, each, None, path([(x, min(joins) - big / 2, levels[1]), (x, max(joins) + big / 2, levels[1])], size_of(None, each), way),
             "joins every CDU, so the spare can stand in for any")
        for c in cdus:
            y, rises = middle(c) + side * c["size"]["width"] / 4, front - 0.2
            pipe(f"{c['id']}-{'RS' if way == 'supply' else 'RR'}", None, way, *((c["id"], f"{mark}-H") if way == "supply" else (f"{mark}-H", c["id"])), each, None,
                 path([(rises, y, top), (rises, y, levels[2]), (x, y, levels[2]), (x, y, levels[1])], size_of(None, each), way))
        for n, (y, rows, flow) in enumerate(needs, 1):
            pipe(f"{mark}-{n}", None, way, *((f"{mark}-H", name) if way == "supply" else (name, f"{mark}-H")), flow, None,
                 path([(x, y + aside, levels[1]), (x, y + aside, levels[0]), (max(r["x"] + r["length"] for r in rows), y + aside, levels[0])], size_of(None, flow), way),
                 f"behind {sum(r['racks'] for r in rows)} racks, with a valved hose to each")
