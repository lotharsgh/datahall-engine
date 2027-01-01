"""The mechanical room for the mechanical stand-in: pumps on the inner wall, their drives, and the pipes between.
SIMPLIFIED, NOT FOR DESIGN.

A supply comes up at the outer wall, with a straight length at a height people can reach, and crosses near the
trusses to the data hall. A return comes through the inner wall at the same height, beside the supplies so that either
can turn down through the hall's ceiling, and drops to its loop's pumps. From them it goes
under the floor, at the depth it has in the yard, so only the supplies cross the room overhead.

Pipes are lined up where they can be. Where one still has to move sideways it takes two 45 degree bends, or two
90s when there is no room for that.

Everything here is in the room's own directions: u along the outer wall, n in from it, both in m.
"""
import math

from engines.common import along_walls, grown, rooms_for, size, span
from engines.piping import START, _steps
from rooms import SIDES

RISES = 0.3                                          # m: how far a route's pipe stands out of the floor; see site_plan.RISER
INTO = 0.3                                           # m: how far a pipe goes into the data hall, for that room's own piping to join
TINY = 1e-6
MOVES = 400                                          # the most places to try to either side for a row of pumps
NUDGE = 0.05                                         # m: how far a pipe's place is moved at a time to miss another


class Room:
    """A room in its own directions, from the wall a route comes in under."""

    def __init__(self, area, enters):
        """Take a room, as the inputs give it, and the edge of the building it is entered by."""
        self.area = area
        self.axis, end = SIDES[enters]
        self.along = "y" if self.axis == "x" else "x"
        low, self.deep = span(area, self.axis)
        self.edge, self.inward = (low + self.deep, -1) if end else (low, 1)
        self.outer, self.inner = (self.axis, end), (self.axis, 1 - end)

    def point(self, u, n):
        """(x, y) of a point."""
        b = self.edge + self.inward * n
        return (b, u) if self.axis == "x" else (u, b)

    def place(self, x, y):
        """(u, n) of a point."""
        a, u = (x, y) if self.axis == "x" else (y, x)
        return u, (a - self.edge) * self.inward

    def lanes(self, route, mains):
        """Where each main comes in, in the order they lie: ({(kind, number): u}, how far in the route comes up)."""
        center, n = self.place(route["comes_up"]["x"], route["comes_up"]["y"])
        left = self.inward if self.axis == "x" else -self.inward             # the first main is on the left, going in
        at, found = (sum(mains.values()) + max(0, len(mains) - 1) * route["working_space"]) / 2, {}
        for key, w in mains.items():
            found[key] = center + left * (at - w / 2)
            at -= w + route["working_space"]
        return found, n


def stand_pumps(v, room, loops, lanes, unit, avoid, spares, marks, fields):
    """The pumps along the inner wall, each loop's together and the loops in the order their mains lie: ({loop's key: [item, ...]}, all of them).

    Args:
        unit: (length, width, height) of one, in m.
        avoid: Areas they may not stand on, such as in front of a door.
        spares: How many of each loop's stand by.
        marks: {kind: the letters its pumps' marks start with}.
        fields: Other fields every pump has.
    """
    first, count = {}, {}                            # each kind's pumps are numbered by loop, wherever the loop lies
    for l in sorted(loops, key=lambda l: l.number):
        first[l.keys[1]] = count.get(l.kind, 0)
        count[l.kind] = count.get(l.kind, 0) + l.pumps
    spots = along_walls(room.area, [room.inner], "P", "pump", sum(l.pumps for l in loops), unit, v("pump_gap_m"),
                        v("pump_wall_gap_m"), v("pump_front_m"), avoid, **fields)
    found = {}
    for l in sorted(loops, key=lambda l: lanes[l.keys[1]]):
        mine, spots = spots[:l.pumps], spots[l.pumps:]
        for n, p in enumerate(mine):
            p |= {"id": f"{marks[l.kind]}P-{first[l.keys[1]] + n + 1}", "assumption": f"{l.kind} water, loop {l.number}",
                  "needs": {"power": l.flow / (l.pumps - spares) * v("pump_head_kpa") / v("pump_efficiency")}} | ({"spare": True} if n >= l.pumps - spares else {})
        found[l.keys[1]] = mine
    return found, [p for l in loops for p in found[l.keys[1]]]


def hang_drives(v, room, pumps, inputs, avoid, name):
    """A variable speed drive for each pump, on the walls to either side: the electrical room's first, for short conduits."""
    sides = [(room.along, 0), (room.along, 1)]
    low, long = span(room.area, room.along)
    def shares(side):
        """True when an electrical room is on the other side of that wall."""
        ends = [span(area, room.along) for _, area in rooms_for(inputs, "electrical")]
        return any(abs((a - low - long) if side[1] else (low - a - far)) < 1.0 for a, far in ends)
    sides.sort(key=lambda s: not shares(s))
    return [d | {"id": f"VFD-{p['id']}", "assumption": f"drive for {p['id']}"} for p, d in zip(pumps, along_walls(
        room.area, [*sides, room.outer], "D", "pump drive", len(pumps), size(v, "drive"),
        v("drive_gap_m"), 0.0, v("drive_front_m"), [*avoid, *(grown(_foot(p), v("pump_gap_m")) for p in pumps)],
        room=name, bottom=f"{v('drive_up_m'):.6f} m above floor", note="on the wall; runs its pump at the speed the load needs"))]


def _foot(item):
    """Where an item stands, as an area."""
    return item["position"] | {k: item["size"][k] for k in ("length", "width")}


class Wall:
    """The wall between the room and the data hall, which may not be behind the whole room."""

    def __init__(self, v, room, hall, wide):
        """Take the Room, the data hall as the inputs give it or None, and the widest pipe, in m."""
        self.pitch = wide + v("cross_gap_m")
        self.low, long = span(hall, room.along) if hall else (0.0, 0.0)
        ns = [room.place(x, y)[1] for x, y in ((hall["x"], hall["y"]), (hall["x"] + hall["length"], hall["y"] + hall["width"]))] if hall else [math.inf]
        self.near, self.beside = min(ns), abs(min(ns) - room.deep) < 1.0
        self.first, self.last = self.low + self.pitch - wide / 2, self.low + long - self.pitch + wide / 2

    def through(self, wants, places=None):
        """Where pipes side by side go through it: {key: u}, as near as they can be to where they are wanted.

        Args:
            wants: {key: u}.
            places: {key: [u, ...]}, where each would need no jog; None for anywhere.
        """
        if not self.beside:
            return {k: min((places or {}).get(k) or [u], key=lambda p: abs(p - u)) for k, u in wants.items()}
        order, found, last, first = sorted(wants, key=wants.get), {}, self.last, self.first
        for key in reversed(order):
            fits = [u for u in (places or {}).get(key, []) if u <= last + 1e-9]
            found[key] = min(fits, key=lambda u: abs(u - wants[key])) if fits else min(wants[key], last)
            last = found[key] - self.pitch
        for key in order:
            found[key] = max(found[key], first)
            first = found[key] + self.pitch
        return found


    def between(self, wants, taken):
        """Where pipes go through it beside others that already do, in the order they come: {key: u}, or None when there is no room for them all.

        Args:
            wants: {key: u}.
            taken: [u, ...] of the others.
        """
        def clear(u, way):
            """The nearest place from u on, the way given, that is clear of the others."""
            for t in sorted(taken, key=lambda t: way * t):
                if abs(u - t) < self.pitch - 1e-9:
                    u = t + way * self.pitch
            return u
        order, found, last, first = sorted(wants, key=wants.get), {}, self.last, self.first
        for key in reversed(order):
            last = found[key] = clear(min(wants[key], last), -1)
            last -= self.pitch
        for key in order:
            first = found[key] = clear(max(found[key], first), 1)
            first += self.pitch
        return found if self.beside and all(self.first - 1e-6 <= u <= self.last + 1e-6 for u in found.values()) else None


def clear_places(loop, at, size_of, want, past=0.0):
    """Where along a loop's pumps a pipe can come down behind them, clear of the ones into each: [u, ...].

    Args:
        want: Where it is wanted, one of the places when it is clear.
        past: How far past the first and last pump it may be, in m.
    """
    big, small = size_of(loop, loop.flow), size_of(loop, loop.flow / loop.running_pumps)
    first, last = at[0][0] - past, at[-1][0] + past
    tries = [first + n * NUDGE for n in range(int((last - first) / NUDGE) + 1)] + ([want] if first <= want <= last else [])
    return [u for u in tries if all(abs(u - s) >= (big + small) / 2 + NUDGE for s, _ in at)]


def line_up(loops, lanes, middles, wall, size_of):
    """Where each loop's return comes in, meets its pumps, and goes down from them: ({key: u}, {key: u}, {key: u}).

    Args:
        middles: {loop's key: [(u, n) of each pump's middle, ...]}.
    """
    comes, downs, places = {}, {}, {}
    for l in loops:
        key, at = l.keys[1], middles[l.keys[1]]
        if l.pumps == 1:                             # one pump: a pipe to either side of its middle
            aside = size_of(l, l.flow) / 2 + NUDGE / 2
            downs[key], comes[key] = at[0][0] - aside, at[0][0] + aside
            places[key] = [comes[key]]
            continue
        middle = sum(u for u, _ in at[:2]) / 2
        below = clear_places(l, at, size_of, lanes[key]) or [middle]
        downs[key] = min(below, key=lambda u: abs(u - lanes[key]))
        half = (at[1][0] - at[0][0] - wall.pitch) / 2                         # overhead it may go halfway to the next loop's pump
        places[key] = clear_places(l, at, size_of, wall.last, half) or [middle]
        comes[key] = sum(u for u, _ in at) / len(at)
    into = wall.through(comes, places)
    return into, {k: min(places[k], key=lambda u: abs(u - into[k])) for k in into}, downs


def move_row(v, room, wall, loops, lanes, pumps, avoid, size_of):
    """Move the row of pumps along the wall, no further than it takes for the returns to come in straight to them."""
    every = [p for units in pumps.values() for p in units]
    low, long = span(room.area, room.along)
    ends = [span(_foot(p), room.along) for p in every]
    margin = v("pump_gap_m") / 2
    left, right = min(a for a, _ in ends) - low - margin, low + long - max(a + w for a, w in ends) - margin
    middles = middles_of(room, pumps)

    def jogs(by):
        """How many returns would need a jog."""
        into, comes, _ = line_up(loops, lanes, {k: [(u + by, n) for u, n in at] for k, at in middles.items()}, wall, size_of)
        return sum(abs(into[k] - comes[k]) > TINY for k in into)

    far = max(left, right, 0)
    pace = max(NUDGE, far / MOVES)
    tries = [0.0, *(side * n * pace for n in range(1, int(far / pace) + 1) for side in (1, -1) if (right if side > 0 else left) >= n * pace)]
    stands = lambda by: not any(_overlap(_shifted(p, room.along, by), a) for p in every for a in avoid)
    by, fewest = 0.0, math.inf
    for t in tries:                                  # the nearest first, so the first with no jog is the one
        if (t == 0 or stands(t)) and (count := jogs(t)) < fewest:
            by, fewest = t, count
        if not fewest:
            break
    for p in every:
        p["position"] = {k: p["position"][k] + (by if k == room.along else 0.0) for k in ("x", "y")}


def middles_of(room, pumps):
    """{loop's key: [(u, n) of each pump's middle, ...]}."""
    return {k: [room.place(p["position"]["x"] + p["size"]["length"] / 2, p["position"]["y"] + p["size"]["width"] / 2) for p in units] for k, units in pumps.items()}


def _shifted(pump, along, by):
    """Where a pump would stand, moved along the wall."""
    foot = _foot(pump)
    return foot | {along: foot[along] + by}


def _overlap(a, b):
    """True when two areas share some floor."""
    return all(a[k] < b[k] + b[s] and b[k] < a[k] + a[s] for k, s in (("x", "length"), ("y", "width")))


def easy(moves, start, end):
    """True when every pipe side by side has room for 45s: they all take them or none does, so that none cuts across another.

    Args:
        moves: [(u, to), ...], where each is and where it goes.
    """
    return all(start + abs(to - u) <= end for u, to in moves)


def jog(u, start, to, end, turn):
    """The two bends that move a pipe sideways, as points (u, n): 45s when there is room before `end`, or 90s at `turn`; [] when it needs none.

    An `end` of 0 asks for 90s.
    """
    aside = abs(to - u)
    if aside < TINY:
        return []
    return [(u, start), (to, start + aside)] if start + aside <= end else [(u, start + turn), (to, start + turn)]


def heights(v, room, wide):
    """How high the middles of the pipes hang in a room so high: the supplies, the returns as they come in, then to the pumps, then from them."""
    high = room - v("busway_zone") - v("pipe_under_busway_m") - wide / 2
    return [high - k * (wide + v("cross_gap_m")) for k in range(4)]


def headroom(v, room, wide, pad):
    """What is left between the pumps' working space and the lowest pipes over them, in m; less than 0 when they don't fit."""
    return heights(v, room, wide)[-1] - wide / 2 - (pad + v("pump_height_m") + v("pump_gap_m"))


def room_pipes(v, room, name, racks, loops, lanes, comes_up, pumps, tops, size_of, pipe):
    """Add the room's pipes. The data hall may not be behind the whole wall, so they step sideways overhead to reach it.

    Args:
        v: The rules' values.
        room, name: The Room, and its name.
        racks: The data hall's name, and the room as the inputs give it; None for both when there is none.
        lanes, comes_up: As Room.lanes() gives them.
        pumps: {loop's key: [item, ...]}, as stand_pumps() gives them.
        tops: How deep each way lies, in m to the top of the pipe.
        size_of: Gives a loop's pipe for a flow, insulation and all, in m.
        pipe: Adds a pipe: see mechanical.design().
    """
    gap, wide = v("cross_gap_m"), max(size_of(l, l.flow) for l in loops)
    high, back, suction, given = heights(v, room.area["height"], wide)
    behind = room.deep - v("pump_wall_gap_m") / 2                             # between the pumps and the wall
    wall = Wall(v, room, racks[1], wide)
    to, far, more = (racks[0], wall.near + INTO, "") if wall.beside else (name, room.deep - wide / 2 - TINY, "to be carried on to the data hall")

    def steps(starts, ends):
        """How far on each pipe steps sideways from one line to another: {key: m, or None}."""
        return dict(zip(starts, _steps(list(starts.values()), [ends[k] for k in starts], wide + gap)))

    def line(points, across):
        """A run's path from points (u, n, height of its center above the floor, or below the ground)."""
        kept = [p for n, p in enumerate(points) if n == 0 or math.dist(p, points[n - 1]) > 1e-6]
        return {"path": [dict(zip("xy", room.point(u, n))) | {"bottom": f"{abs(z - across / 2):.6f} m {'below ground' if z < 0 else 'above floor'}"}
                         for u, n, z in kept]}

    middles = middles_of(room, pumps)
    into, comes, downs = line_up(loops, lanes, middles, wall, size_of)
    supplies = {l.keys[0]: lanes[l.keys[0]] for l in loops}
    beside = wall.between(supplies, list(into.values()))                      # all at one height, so that each can turn down through the hall's ceiling
    out, enters = (beside, high) if beside else (wall.through(supplies), back)             # or the returns under the supplies
    over, round_, turns = steps(supplies, out), steps(into, comes), steps({k: lanes[k] for k in downs}, downs)
    drops = room.deep - v("pump_wall_gap_m") / 2 - max([s - START for s in round_.values() if s is not None], default=0.0)           # the first of the returns to go down
    end = drops - wide if beside else room.deep
    crosses = end if easy([(u, out[k]) for k, u in supplies.items()], comes_up, end) else 0.0
    returns = behind - wide if easy([(lanes[k], u) for k, u in downs.items()], comes_up, behind - wide) else 0.0
    for l in loops:
        big, small = size_of(l, l.flow), size_of(l, l.flow / l.running_pumps)
        u, note = lanes[l.keys[0]], "isolation valve, flow meter, and temperature and pressure ports in the straight length above the floor"
        aside = [(*p, high) for p in jog(u, comes_up, out[l.keys[0]], crosses, over[l.keys[0]]) if p != (u, comes_up)]     # the riser's own elbow faces the way it goes
        pipe(f"{l.main('S')}-R", l, "supply", l.main("S"), to, l.flow, None, line([(u, comes_up, RISES), (u, comes_up, high), *aside, (out[l.keys[0]], far, high)], big), "; ".join(filter(None, (note, more))))

        main, units, at = l.main("R"), pumps[l.keys[1]], middles[l.keys[1]]
        ends, down, several = (at[0][0], at[-1][0]), downs[l.keys[1]], len(at) > 1
        come, at_wall, step = comes[l.keys[1]], into[l.keys[1]], round_[l.keys[1]]
        n = behind if step is None else room.deep - v("pump_wall_gap_m") / 2 - (step - START)
        pipe(f"{main}-R", l, "return", to, f"{main}-P" if several else units[0]["id"], l.flow, None,
             line([(at_wall, far, enters), (at_wall, n, enters), *([] if step is None else [(at_wall, n, back)]), *([] if step is None else [(come, n, back)]), (come, n, suction),
                   *([] if n == behind else [(come, behind, suction)]), *([] if several else _into(units[0], room, come, behind))], big), more)
        if several:
            start, end = min(ends[0], come), max(ends[1], come)
            pipe(f"{main}-P", l, "return", f"{main}-R" if start < ends[0] else f"{units[0]['id']}-S", f"{main}-R" if end > ends[1] else f"{units[-1]['id']}-S",
                 l.flow, None, line([(start, behind, suction), (end, behind, suction)], big),
                 "feeds every pump on the loop, so the spare can stand in for any")
            pipe(f"{main}-D", l, "return", f"{units[0]['id']}-D", f"{units[-1]['id']}-D", l.flow, None, line([(ends[0], at[0][1], given), (ends[1], at[0][1], given)], big))
            for p, (u, n) in zip(units, at):
                valves = "isolation valve and flex connector at the pump"
                pipe(f"{p['id']}-S", l, "return", f"{main}-P", p["id"], l.flow / l.running_pumps, None, line([(u, behind, suction), *_into(p, room, u, behind)], small), valves + "; strainer")
                pipe(f"{p['id']}-D", l, "return", p["id"], f"{main}-D", l.flow / l.running_pumps, None, line([(u, n, _top(p)), (u, n, given)], small), valves + "; check valve")
        under, lane, turn = -(tops["return"] + big / 2), lanes[l.keys[1]], turns[l.keys[1]]
        n = at[0][1]
        start = [(down, n, given)] if several else [(down, n, _top(units[0])), (down, n, given)]
        path = [*start, (down, behind, given), (down, behind, under), *((*p, under) for p in reversed(jog(lane, comes_up, down, returns, turn)) if p != (lane, comes_up)), (lane, comes_up, under)]
        pipe(f"{main}-F", l, "return", f"{main}-D" if several else units[0]["id"], main, l.flow, None, line(path, big), "under the floor to the yard")


def _top(pump):
    """The height of a pump's top above the floor, in m."""
    return _bottom(pump) + pump["size"]["height"]


def _bottom(pump):
    """The height of a pump's underside above the floor, in m."""
    return float(pump["bottom"].split()[0])


def _into(pump, room, u, behind):
    """A suction pipe's last two points: down behind the pump, then into its end."""
    z = _bottom(pump) + 0.35 * pump["size"]["height"]
    x, y = pump["position"]["x"], pump["position"]["y"]
    back = max(room.place(x, y)[1], room.place(x + pump["size"]["length"], y + pump["size"]["width"])[1])
    return [(u, behind, z), (u, back, z)]
