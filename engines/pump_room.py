"""The mechanical room for the mechanical stand-in: pumps on the inner wall, their drives, and the pipes between.
SIMPLIFIED, NOT FOR DESIGN.

A supply comes up at the outer wall, with a straight length at a height people can reach, and crosses near the
trusses to the data hall. A return comes through the inner wall and drops to its loop's pumps. From them it goes
under the floor, at the depth it has in the yard, so only the supplies cross the room overhead.

Everything here is in the room's own directions: u along the outer wall, n in from it, both in m.
"""
import math

from engines.common import along_walls, grown, span
from engines.piping import START, _steps
from rooms import SIDES

RISES = 0.3                                          # m: how far a route's pipe stands out of the floor; see site_plan.RISER
INTO = 0.3                                           # m: how far a pipe goes into the data hall, for that room's own piping to join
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
        """True when the electrical room is on the other side of that wall."""
        power = inputs["rooms"].get("electrical")
        if not power:
            return False
        a, far = span(power, room.along)
        return abs((a - low - long) if side[1] else (low - a - far)) < 1.0
    sides.sort(key=lambda s: not shares(s))
    return [d | {"id": f"VFD-{p['id']}", "assumption": f"drive for {p['id']}"} for p, d in zip(pumps, along_walls(
        room.area, [*sides, room.outer], "D", "pump drive", len(pumps), (v("drive_depth_m"), v("drive_width_m"), v("drive_height_m")),
        v("drive_gap_m"), 0.0, v("drive_front_m"), [*avoid, *(grown(_foot(p), v("pump_gap_m")) for p in pumps)],
        room=name, bottom=f"{v('drive_up_m'):.6f} m above floor", note="on the wall; runs its pump at the speed the load needs"))]


def _foot(item):
    """Where an item stands, as an area."""
    return item["position"] | {k: item["size"][k] for k in ("length", "width")}


def room_pipes(v, room, name, hall, loops, lanes, comes_up, pumps, tops, size_of, pipe):
    """Add the room's pipes. The data hall may not be behind the whole wall, so they step sideways overhead to reach it.

    Args:
        v: The rules' values.
        room, name: The Room, and its name.
        hall: The data hall, as the inputs give it, or None.
        lanes, comes_up: As Room.lanes() gives them.
        pumps: {loop's key: [item, ...]}, as stand_pumps() gives them.
        tops: How deep each way lies, in m to the top of the pipe.
        size_of: Gives a loop's pipe for a flow, insulation and all, in m.
        pipe: Adds a pipe: see mechanical.design().
    """
    gap, wide = v("cross_gap_m"), max(size_of(l, l.flow) for l in loops)
    high = room.area["height"] - v("truss_gap_m") - wide / 2                  # the supplies
    back, suction, given = (high - k * (wide + gap) for k in (1, 2, 3))       # the returns as they come in, then to the pumps, then from them
    behind = room.deep - v("pump_wall_gap_m") / 2                             # between the pumps and the wall
    low, long = span(hall, room.along) if hall else (0.0, 0.0)
    near = min(room.place(hall["x"], hall["y"])[1], room.place(hall["x"] + hall["length"], hall["y"] + hall["width"])[1]) if hall else 0.0

    beside = bool(hall) and abs(near - room.deep) < 1.0 and long > 0
    to, far, more = ("data_hall", near + INTO, "") if beside else (name, room.deep - wide / 2, "to be carried on to the data hall")

    def through(wants):
        """Where pipes side by side go through the wall to the data hall: {key: u}, as near as they can be to where they are wanted."""
        order = sorted(wants, key=wants.get)
        if not beside:
            return wants
        found, last, first = {}, low + long - wide / 2 - gap, low + wide / 2 + gap
        for key in reversed(order):
            found[key] = last = min(wants[key], last)
            last -= wide + gap
        for key in order:
            found[key] = first = max(found[key], first)
            first += wide + gap
        return found

    def steps(starts, ends):
        """How far on each pipe steps sideways from one line to another: {key: m, or None}."""
        return dict(zip(starts, _steps(list(starts.values()), [ends[k] for k in starts], wide + gap)))

    def line(points, across):
        """A run's path from points (u, n, height of its center above the floor, or below the ground)."""
        return {"path": [dict(zip("xy", room.point(u, n))) | {"bottom": f"{abs(z - across / 2):.6f} m {'below ground' if z < 0 else 'above floor'}"}
                         for u, n, z in points]}

    middles, downs = {}, {}
    for l in loops:
        units = pumps[l.keys[1]]
        at = middles[l.number, l.kind] = [room.place(p["position"]["x"] + p["size"]["length"] / 2, p["position"]["y"] + p["size"]["width"] / 2) for p in units]
        downs[l.keys[1]] = (at[0][0] + at[1][0]) / 2 if len(at) > 1 else at[0][0] - (size_of(l, l.flow) / 2 + NUDGE / 2)
    keys = list(downs)
    turns = steps({k: lanes[k] for k in keys}, downs)
    supplies = {l.keys[0]: lanes[l.keys[0]] for l in loops}
    comes = {l.keys[1]: downs[l.keys[1]] if l.pumps > 1 else 2 * middles[l.number, l.kind][0][0] - downs[l.keys[1]] for l in loops}
    out, into = through(supplies), through(comes)
    over, round_ = steps(supplies, out), steps(into, comes)

    for l in loops:
        big, small = size_of(l, l.flow), size_of(l, l.flow / l.running_pumps)
        u, note = lanes[l.keys[0]], "isolation valve, flow meter, and temperature and pressure ports in the straight length above the floor"
        aside = [] if over[l.keys[0]] is None else [(u, comes_up + over[l.keys[0]], high), (out[l.keys[0]], comes_up + over[l.keys[0]], high)]
        pipe(f"{l.main('S')}-R", l, "supply", l.main("S"), to, l.flow, None, line([(u, comes_up, RISES), (u, comes_up, high), *aside, (out[l.keys[0]], far, high)], big), "; ".join(filter(None, (note, more))))

        main, units, at = l.main("R"), pumps[l.keys[1]], middles[l.number, l.kind]
        ends, down, several = (at[0][0], at[-1][0]), downs[l.keys[1]], len(at) > 1
        come, wall, step = comes[l.keys[1]], into[l.keys[1]], round_[l.keys[1]]      # between two pumps, over the pipe that goes down there
        n = behind if step is None else room.deep - v("pump_wall_gap_m") / 2 - (step - START)
        pipe(f"{main}-R", l, "return", to, f"{main}-P" if several else units[0]["id"], l.flow, None,
             line([(wall, far, back), (wall, n, back), *([] if step is None else [(come, n, back)]), (come, n, suction),
                   *([] if n == behind else [(come, behind, suction)]), *([] if several else _into(units[0], room, come, behind))], big), more)
        if several:
            pipe(f"{main}-P", l, "return", f"{units[0]['id']}-S", f"{units[-1]['id']}-S", l.flow, None, line([(ends[0], behind, suction), (ends[1], behind, suction)], big),
                 "feeds every pump on the loop, so the spare can stand in for any")
            pipe(f"{main}-D", l, "return", f"{units[0]['id']}-D", f"{units[-1]['id']}-D", l.flow, None, line([(ends[0], at[0][1], given), (ends[1], at[0][1], given)], big))
            for p, (u, n) in zip(units, at):
                valves = "isolation valve and flex connector at the pump"
                pipe(f"{p['id']}-S", l, "return", f"{main}-P", p["id"], l.flow / l.running_pumps, None, line([(u, behind, suction), *_into(p, room, u, behind)], small), valves + "; strainer")
                pipe(f"{p['id']}-D", l, "return", p["id"], f"{main}-D", l.flow / l.running_pumps, None, line([(u, n, _top(p)), (u, n, given)], small), valves + "; check valve")
        under, lane, turn = -(tops["return"] + big / 2), lanes[l.keys[1]], turns[l.keys[1]]
        n = at[0][1]
        start = [(down, n, given)] if several else [(down, n, _top(units[0])), (down, n, given)]
        path = [*start, (down, behind, given), (down, behind, under), *([] if turn is None else [(down, comes_up + turn, under), (lane, comes_up + turn, under)]), (lane, comes_up, under)]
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
