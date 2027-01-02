"""The overhead busway for the electrical stand-in: from the duct banks to the UPS units, and on to the racks. SIMPLIFIED, NOT FOR DESIGN.

Runs are put in order, so that they don't cross: the UPS farthest away has the outermost way in, the next farthest the
next, and so on, and each UPS feeds the racks nearest to it. Then they all lie at one height, with no bend they don't
need. The ways in hang on top and the ways out under them. Where an order with no crossing can't be had, runs that go one
way hang at one height and those that cross them at another.

`out` is the way from the data hall to the UPS room, and `along` is the wall between them; both are "x" or "y". Every UPS
has one busway in and one out, each at its own place along the room, so what crosses the hall to one unit never lines up
with another's.

What doesn't fit isn't drawn. It is said instead: past a certain size the power has to reach the UPS rooms another way.
"""
from dataclasses import dataclass, field

from engines.common import span

EDGE = 0.15                                          # m: from a wall to the nearest busway


class NoRoom(Exception):
    """The busway doesn't fit, and why."""

    short = 0.0                                      # m: how much longer the electrical room has to be for it to fit, where that is what is wrong


@dataclass
class Unit:
    """One UPS and what it is wired to."""
    number: int                                      # UPS-1 is 1
    block: int                                       # from 0
    box: dict                                        # x, y, length, width
    top: float                                       # how high it is
    racks: float                                     # how many racks it carries; 0 for a spare
    line: int = 0                                    # which row of UPS units it is in, counted out from the hall
    places: list = field(default_factory=list)       # where its busways in and out are, along the room


def lanes(spans, first, step, apart):
    """A lane for each stretch, shared by those that don't meet: ([its place, ...], how many lanes).

    Args:
        spans: [(from, to), ...], how far each one reaches along its lane.
        first: The first lane's middle.
        step: From one lane to the next, less than 0 to go down.
        apart: The least between two in one lane.
    """
    ends, found = [], [0] * len(spans)
    for n in sorted(range(len(spans)), key=lambda n: spans[n]):
        low, high = spans[n]
        lane = next((k for k, end in enumerate(ends) if end + apart <= low), len(ends))
        ends[lane:lane + 1] = [high]
        found[n] = first + lane * step
    return found, len(ends)


def crossings(paths):
    """How many times the runs cross one another, seen from above. Each path is [{x, y, z}, ...] with square corners."""
    legs = [[(min(a["x"], b["x"]), max(a["x"], b["x"]), min(a["y"], b["y"]), max(a["y"], b["y"])) for a, b in zip(p, p[1:])] for p in paths]
    meet = lambda a, b: a[0] <= b[1] and b[0] <= a[1] and a[2] <= b[3] and b[2] <= a[3]
    return sum(any(meet(a, b) for a in one for b in other) for n, one in enumerate(legs) for other in legs[:n])


def outward(runs, apart):
    """A lane for each way out, 0 by the UPS room, so that none crosses another: [lane, ...], or None when it can't be done.

    A run goes straight out to its lane, then along it. So one whose stretch passes the place where another comes out
    has to lie beyond that one's lane.

    Args:
        runs: [(the place it comes out, (from, to) along its lane), ...].
        apart: The least between two side by side.
    """
    beyond = {n: {m for m, (place, _) in enumerate(runs) if m != n and low - apart < place < high + apart} for n, (_, (low, high)) in enumerate(runs)}
    found, left = {}, set(beyond)
    while left:
        ready = sorted(n for n in left if not beyond[n] & left)
        if not ready:
            return None
        for n in ready:
            (low, high), lane = runs[n][1], 1 + max((found[m] for m in beyond[n]), default=-1)
            taken = {found[m] for m in found if runs[m][1][0] < high + apart and low - apart < runs[m][1][1]}
            while lane in taken:
                lane += 1
            found[n] = lane
        left -= set(ready)
    return [found[n] for n in range(len(runs))]


def way_out(hall, room):
    """Which way the UPS room lies from the hall: (axis, 1 or -1)."""
    gaps = {}
    for axis in "xy":
        (a, da), (b, db) = span(hall, axis), span(room, axis)
        gaps[axis, 1], gaps[axis, -1] = b - a - da, a - b - db
    return max(gaps, key=gaps.get)


def in_line(hall, ups_room, home):
    """True when the UPS room stands between the electrical room and the hall, so the power goes straight through from one to the next."""
    out, way = way_out(hall, ups_room)
    along = "y" if out == "x" else "x"
    (u, du), (e, de), (a, da), (b, db) = span(ups_room, out), span(home, out), span(ups_room, along), span(home, along)
    return (e >= u + du - 1e-6 if way > 0 else e + de <= u + 1e-6) and min(a + da, b + db) > max(a, b)


def give_places(units, ups_room, out, way, wide):
    """Give each unit its two places along the room, for its busways in and out. Units across an aisle from each other stand level, so each row has its own.

    Raises:
        NoRoom: When too many stand level.
    """
    along = "y" if out == "x" else "x"
    middle = lambda u: sum(span(u.box, out)) - span(u.box, out)[1] / 2
    levels = sorted({round(middle(u), 2) for u in units}, key=lambda o: way * o)
    for u in units:
        u.line = levels.index(round(middle(u), 2))
        low, long = span(u.box, along)
        if long / (2 * len(levels)) < wide:
            raise NoRoom("the UPS units stand too many deep for each to have its own way in and out")
        u.places = [low + long * (2 * u.line + n + 0.5) / (2 * len(levels)) for n in (0, 1)]


def spread_places(units, ups_room, out, way, step):
    """Two places for each unit along the room, all at least a busway and its gap apart, for rows that don't stand level: every busway passes over the rows nearer to where it comes from or goes to.

    The first is for the way in. They are spread as far apart as they all can be.

    Raises:
        NoRoom: When there are more busways than places for them.
    """
    along, middle = "y" if out == "x" else "x", lambda u: sum(span(u.box, out)) - span(u.box, out)[1] / 2
    rows = sorted({round(middle(u), 2) for u in units}, key=lambda o: way * o)
    spans = [(span(u.box, along)[0] + step / 2, sum(span(u.box, along)) - step / 2) for u in units]
    for pitch in [step * (1 + k / 10) for k in range(20, -1, -1)]:
        found, at, left = [[] for _ in units], min(low for low, _ in spans), {n: 2 for n in range(len(units))}
        while left:
            ready = [n for n in left if spans[n][0] <= at + 1e-9]
            if not ready:
                at = min(spans[n][0] for n in left)
                continue
            n = min(ready, key=lambda n: (spans[n][1] - (left[n] - 1) * pitch, n))         # the one that must be served soonest
            if at > spans[n][1] + 1e-9:
                break
            found[n].append(at)
            left[n] -= 1
            if not left[n]:
                del left[n]
            at += pitch
        if not left:
            for u, places in zip(units, found):
                u.places, u.line = places, rows.index(round(middle(u), 2))
            return
    raise NoRoom("there isn't a place along the UPS room for every busway in and out")


def straight_in(units, risers, out, way, level, high, step, at, middle, shown):
    """The ways in where the electrical room, the UPS room and the hall stand in line: [[run, ...], ...], none crossing another.

    The units are numbered in the order their risers stand, so each busway only steps along to its unit's place, in a
    lane of its own over the electrical room. Of those that step the same way, the farthest along turns first.

    Raises:
        NoRoom: When the lanes don't fit before the first row of units; `short` says by how much.
    """
    on, along = -way, (lambda p: p[1]) if out == "x" else (lambda p: p[0])
    far = lambda p: p[0] if out == "x" else p[1]
    order = sorted(units, key=lambda u: u.places[0])
    start, turns = {u.number: along(risers[u.number]) for u in order}, {}
    if sorted(start.values()) != [start[u.number] for u in order]:
        raise NoRoom("the busways come up in another order than their UPS units stand in")
    for right in (True, False):                      # a lane for each that steps the same way without a break
        group = []
        for u in (order[::-1] if right else order):
            steps = u.places[0] - start[u.number]
            if abs(steps) > 0.01 and (steps > 0) == right:
                group.append(u)
                turns[u.number] = len(group)
            else:
                group = []
    lanes_, first = max(turns.values(), default=0), far(next(iter(risers.values())))
    nearest = min((middle(u) for u in units), key=lambda o: on * o)
    short = (lanes_ + 1) * step - on * (nearest - first)
    if short > 1e-6:
        why = NoRoom(f"{lanes_} busways side by side take {shown(lanes_ * step)} over the electrical room, and there is {shown(max(on * (nearest - first) - step, 0))}")
        why.short = short
        raise why
    runs = []
    for u in order:
        a, o = start[u.number], middle(u)
        lane = first + on * step * turns.get(u.number, 0)
        path = [at(first, a, high), at(first, a, level)]
        path += [at(lane, a, level), at(lane, u.places[0], level)] if u.number in turns else []
        end = u.places[0] if u.number in turns else a
        runs.append([f"IN-{u.number}", f"BANK-{u.block + 1}", f"UPS-{u.number}", [*path, at(o, end, level), at(o, end, u.top)], "from its block's switchgear"])
    return runs


def share_racks_out(units, rows):
    """Which racks each UPS feeds, row after row: {UPS number: [(row, its first rack, the one after its last), ...]}."""
    live, total = [u for u in units if u.racks > 0], sum(r["racks"] for r in rows)
    found, given, so_far = {}, 0, 0.0
    whole = sum(u.racks for u in live)
    for u in live:
        so_far += u.racks
        upto, start = round(total * so_far / whole), 0
        found[u.number] = []
        for n, r in enumerate(rows):
            low, high = max(given, start), min(upto, start + r["racks"])
            if low < high:
                found[u.number].append((n, low - start, high - start))
            start += r["racks"]
        given = upto
    return found


def dc(v, battery, disconnect, ups, axis, top):
    """The battery's cables: over to its disconnect, and from there across the aisle to its UPS: [run, ...].

    Args:
        v: The rules' values.
        battery, disconnect, ups: The items, as the design holds them.
        axis: The way across the aisle, "x" or "y".
        top: How high the UPS is, from the floor.
    """
    wide, high, along = v("dc_tray_width_m"), v("dc_tray_height_m"), "y" if axis == "x" else "x"
    of = {"x": "length", "y": "width"}
    box = lambda item: {k: item["position"][k] for k in "xy"} | {k: item["size"][k] for k in ("length", "width", "height")}
    battery_, cut, ups_ = box(battery), box(disconnect), box(ups)
    level = top + v("ups_headroom_m") + high / 2
    base = top - ups_["height"]                      # they all stand on pads
    middle = lambda b, k: b[k] + b[of[k]] / 2
    toward = 1 if middle(ups_, axis) > middle(battery_, axis) else -1
    down, up = (cut[along] + cut[of[along]] * share for share in (0.25, 0.75))        # the battery's come down into one end of the disconnect, and the UPS's go up from the other
    half = wide / 2
    face = lambda b, way: b[axis] + (b[of[axis]] if way > 0 else 0.0)
    from_battery = battery_[along] + battery_[of[along]] - half - 0.05
    over = min(max(up, ups_[along] + half), ups_[along] + ups_[of[along]] - half)               # a long row of batteries ends past its UPS
    onto = face(ups_, -toward) + toward * (half + 0.02)
    at = lambda o, a, z: {"x": o, "y": a, "z": z} if axis == "x" else {"x": a, "y": o, "z": z}
    o = middle(cut, axis)
    number = ups["id"].split("-")[1]
    runs = [(f"DC-{number}A", battery["id"], disconnect["id"], [at(o, from_battery, base + battery_["height"]), at(o, from_battery, level), at(o, down, level), at(o, down, base + cut["height"])]),
            (f"DC-{number}B", disconnect["id"], ups["id"], [at(o, up, base + cut["height"]), at(o, up, level), at(onto, up, level), *([at(onto, over, level)] if abs(over - up) > 0.01 else []), at(onto, over, top)])]
    return [_run(key, "cable tray", start, end, wide, high, path, "battery cables, DC") for key, start, end, path in runs]


def _run(key, kind, start, end, wide, high, path, note):
    """One run as a design holds it."""
    return {"id": key, "type": kind, "from": start, "to": end, "width": wide, "height": high, "note": note,
            "path": [{"x": p["x"], "y": p["y"], "bottom": f"{p['z'] - high / 2:.6f} m above floor"} for p in path]}


def wire(v, units, hall, rooms, rack_layout, risers, home, bank_axis, shown, trial=False, power_way=None, used=None):
    """Every busway: [run, ...] as a design holds them, or for a trial only how many of the ways in cross.

    Args:
        v: The rules' values.
        units: [Unit, ...] in one UPS room.
        hall: The data hall's area, height and all.
        rooms: Every room the busway may pass, for the lowest of their tops.
        rack_layout: As the inputs give it.
        risers: {UPS number: (x, y) where its busway leaves the duct bank's}.
        home: The electrical room's area.
        bank_axis: The way the duct banks lie side by side, "x" or "y".
        shown: Writes a length in m in the project's units.
        power_way: The strip between the UPS room and the hall where the ways out turn, when the layout has one; otherwise they turn over the hall.
        used: A dict to be told how wide the lanes of the ways out are, under "lanes", in m.

    Raises:
        NoRoom: When they can't all hang side by side.
    """
    ups_room, rows = rooms[0], sorted(rack_layout["rows"], key=lambda r: r["y"])
    out, way = way_out(hall, ups_room)
    along = "y" if out == "x" else "x"
    wide, high = v("busway_width_m"), v("busway_height_m")
    step = wide + v("busway_gap_m")
    ceiling = min(r["height"] for r in rooms)
    level = [ceiling - v("busway_below_trusses_m") - high / 2 - n * (high + v("busway_layer_gap_m")) for n in range(3)]      # out from the hall; along it; along the racks when that is out too
    over_racks = rack_layout["rack"]["height"] + v("busway_over_racks_m") + high / 2
    if over_racks > level[1 if out == "x" else 2] - high or max(u.top for u in units) + v("ups_headroom_m") > level[0] - high:
        raise NoRoom("there isn't the height for it between the equipment and the trusses")
    at = lambda o, a, z: {"x": o, "y": a, "z": z} if out == "x" else {"x": a, "y": o, "z": z}
    (h_low, h_long), (e_low, e_long) = span(hall, out), span(home, out)
    middle = lambda u: sum(span(u.box, out)) - span(u.box, out)[1] / 2

    through = in_line(hall, ups_room, home)
    spread_places(units, ups_room, out, way, step) if through else give_places(units, ups_room, out, way, wide)
    units = sorted(units, key=lambda u: u.places[1])

    # In: up from the duct bank, over to a lane that runs the length of the hall, and across to the unit.
    near_far = [h_low, h_low + h_long] if way > 0 else [h_low + h_long, h_low]       # the hall's far wall from the UPS room, and the near one
    (u_low, u_long), (e_by, e_deep), (u_by, u_deep) = span(ups_room, out), span(home, along), span(ups_room, along)
    beside = min(u_low + u_long, e_low + e_long) - max(u_low, e_low) > step and min(abs(u_by - e_by - e_deep), abs(e_by - u_by - u_deep)) < 1.0
    past = (u_low, u_low + u_long) if beside else (h_low, h_low + h_long)     # next to the UPS room, the lanes run down that instead of the hall
    shared = max(past[0], e_low), min(past[1], e_low + e_long)
    straight = shared[1] - shared[0] > step         # the electrical room looks into the hall
    jog = bank_axis == out                           # the banks lie one behind the other, so each busway steps aside first
    if straight:
        ups_from = max([shared[0] + EDGE + wide / 2, *(p[0 if out == "x" else 1] + step for p in risers.values() if not jog)])
        room_for_in = shared[1] - EDGE - wide / 2
        first, turn = ups_from, 1
    else:
        first, turn = near_far[0] + way * (EDGE + wide / 2), way
        room_for_in = near_far[1] - way * (EDGE + wide / 2)
    needs = (len(units) - 1) * step
    if beside and straight:                          # one that turned back over its own UPS would run into the next: all of them pass on one side of a row
        for over in sorted({middle(u) for u in units}):
            if first - step < over < first + needs + step and over + step + needs <= room_for_in:
                first = over + step
    has = (room_for_in - first) * turn
    if needs > has + 1e-6 and not through:
        why = NoRoom(f"{len(units)} busways side by side take {shown(needs + wide)}, and there is {shown(max(has, 0) + wide)} between the electrical room and the {'UPS room' if beside else 'data hall'}")
        over = past[1] - e_low - e_long              # how much of the UPS room's side the electrical room leaves: longer than that doesn't help
        why.short = needs - has if beside and straight and needs - has <= over + 1e-6 else 0.0
        raise why
    e_side = span(home, along)
    center = lambda area: sum(span(area, along)) - span(area, along)[1] / 2
    onward = 1 if sum(u.places[0] for u in units) / len(units) > center(home) else -1              # the way from the electrical room to the UPS units
    runs, flat, stepped, last_in = [], [], [], first + (len(units) - 1) * step * turn
    lanes_middle = first + (len(units) - 1) * step * turn / 2
    before = [u for u in units if (middle(u) - lanes_middle) * turn < 0]                          # those on the side the lanes start from: the nearest first
    after = [u for u in units if u not in before]                                                 # the others: the farthest first
    in_order = sorted(before, key=lambda u: onward * u.places[0]) + sorted(after, key=lambda u: -onward * u.places[0])
    if through:
        runs, in_order, last_in = straight_in(units, risers, out, way, level[0], high, step, at, middle, shown), [], 0.0
        flat = [r[3] for r in runs]
    for n, u in enumerate(in_order):
        x, y = risers[u.number]
        o, a = (x, y) if out == "x" else (y, x)
        lane = first + n * step * turn
        low, high_ = [at(o, a, high)], [at(o, a, high)]                      # from inside the top of the duct bank's riser
        if jog:
            side = 1 if sum(e_side) - a > a - e_side[0] else -1
            aside = a + side * step * ((len(units) - 1 - n if side == onward else n) + 1.5)
            if not e_side[0] + wide / 2 <= aside <= sum(e_side) - wide / 2:
                raise NoRoom("the electrical room is too narrow for each to step aside from its duct bank")
            low += [at(o, a, level[1]), at(o, aside, level[1])]
            high_ += [at(o, a, level[0])]
            a = aside
        ends_ = [at(lane, u.places[0], level[0]), at(middle(u), u.places[0], level[0]), at(middle(u), u.places[0], u.top)]
        stepped.append([*low, at(o, a, level[0]), at(lane, a, level[0]), at(lane, a, level[1]), at(lane, u.places[0], level[1]), *ends_])
        flat.append([*high_, at(o, a, level[0]), at(lane, a, level[0]), *ends_])
        runs.append([f"IN-{u.number}", f"BANK-{u.block + 1}", f"UPS-{u.number}", None, "from its block's switchgear"])
    crossed = crossings(flat)
    if trial:
        return crossed
    for run, path in zip(runs, stepped if crossed else flat):
        run[3] = path

    # Out: back to the hall, along it over the rows it feeds, and down to a busway over each row.
    level_out = {}                                   # {unit: 1} for those that come out at the height they go on at
    feeds, across_rows = share_racks_out(units, rows), [r["y"] + rack_layout["rack"]["width"] / 2 for r in rows]
    ends = {u.number: [across_rows[n] for n, _, _ in feeds.get(u.number, [])] or [across_rows[0], across_rows[-1]] for u in units}
    near = near_far[1] - way * (EDGE + wide / 2)
    if power_way:
        low, long = span(power_way, out)
        near = (low + long if way > 0 else low) - way * (EDGE + wide / 2)
    if out == "x":                                   # the lane along the hall crosses the rows
        near = min(near, max(r["x"] + r["length"] for r in rows) - wide) if way > 0 else max(near, min(r["x"] for r in rows) + wide)         # it comes down over the racks, not in the walk past their ends
        reach = [(min(u.places[1], *ends[u.number]) - wide, max(u.places[1], *ends[u.number]) + wide) for u in units]
        place, count = lanes(reach, near, -way * step, step)
        live = [n for n, u in enumerate(units) if u.number in feeds]
        order = outward([(units[n].places[1], reach[n]) for n in live], step) if live else None
        if order:                                    # the spares' pass every row, so they lie beyond the others, and come out over them
            count = max(order) + 1 + len(units) - len(live)
            spare = iter(range(max(order) + 1, count))
            lane_of = dict(zip(live, order))
            place, level_out = [near - way * step * (lane_of[n] if n in lane_of else next(spare)) for n in range(len(units))], {n: 1 for n in live}
        mains = place
    else:                                            # it runs along them, so another crosses them
        begin, long = min(r["x"] for r in rows), max(r["x"] + r["length"] for r in rows) - min(r["x"] for r in rows)
        reach = [(min(ends[u.number]) - wide, max(ends[u.number]) + wide) for u in units]
        reach = [(min(low, near), max(high_, near)) for low, high_ in reach]       # from the lanes by the UPS room to its farthest row
        mains, count = lanes(reach, begin + wide, step, step)
        if count * step > long:
            raise NoRoom(f"{count} busways side by side over the racks take {shown(count * step)}, and the rows are {shown(long)} long")
        place, count = lanes([(min(u.places[1], m) - wide, max(u.places[1], m) + wide) for u, m in zip(units, mains)], near, -way * step, step)
    if used is not None:
        used["lanes"] = 2 * EDGE + wide + (count - 1) * step
    clear = near - way * (count - 1) * step
    if not through and (crossed or not beside) and (clear - last_in) * way < step - 1e-6 and not (level_out and not crossed and len(level_out) == len(units)):
        raise NoRoom("the busways into the UPS units and out of them don't both fit over the data hall")
    so_far = {}                                      # {row: how many busways it has so far}
    of_row = [sum(1 for given in feeds.values() for n, _, _ in given if n == row) for row in range(len(rows))]
    for n, (u, lane, main) in enumerate(zip(units, place, mains)):
        high_ = level[level_out.get(n, 0)]
        path = [at(middle(u), u.places[1], u.top), at(middle(u), u.places[1], high_), at(lane, u.places[1], high_)] + ([] if n in level_out else [at(lane, u.places[1], level[1])])
        if beside and level_out and n not in level_out:                       # under the ways in as far as the hall, and over the other ways out from there
            wall = near_far[1]
            path[1:2] = [at(middle(u), u.places[1], level[1]), at(wall, u.places[1], level[1]), at(wall, u.places[1], level[0])]
        stops, z = sorted({min(ends[u.number]), max(ends[u.number])}), level[1]
        if out == "y":
            path += [at(lane, main, level[1]), at(lane, main, level[2])]
            z = level[2]
        here = path[-1]["y"]
        path += [{"x": main, "y": y, "z": z} for y in sorted(stops, key=lambda y: abs(y - here)) if abs(y - here) > 0.01]
        note = f"feeds {sum(b - a for _, a, b in feeds[u.number])} racks" if u.number in feeds else "spare: passes every row; how it takes over a failed block's racks is TBD"
        runs.append((f"OUT-{u.number}", f"UPS-{u.number}", rack_layout["hall"], path, note))
        for row, a, b in feeds.get(u.number, []):
            r, k = rows[row], so_far.get(row, 0)
            so_far[row] = k + 1
            y, each = across_rows[row] + (k - (of_row[row] - 1) / 2) * step, r["length"] / r["racks"]
            low, high_ = r["x"] + a * each, r["x"] + b * each
            to = sorted((low, high_), key=lambda x: abs(x - main))
            path = [{"x": main, "y": across_rows[row], "z": z}, *([{"x": main, "y": y, "z": z}] if abs(y - across_rows[row]) > 0.01 else []), {"x": main, "y": y, "z": over_racks}]
            path += [{"x": x, "y": y, "z": over_racks} for x in (to if low < main < high_ else to[1:]) if abs(x - main) > 0.01]
            runs.append((f"ROW-{row + 1}{chr(65 + k)}", f"OUT-{u.number}", rack_layout["hall"], path, f"{b - a} racks"))
    return [_run(key, "busway", start, end, wide, high, path, note) for key, start, end, path, note in runs]
