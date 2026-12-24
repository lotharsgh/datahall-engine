"""Doors, ways out and delivery routes, checked against the rooms they join.

The rule file with the `rooms:` list may also have `doors:` (which two rooms, or a room
and an outside edge, and the clear opening), `exits:` (how many ways out a room needs)
and `routes:` (the rooms a load passes through). This module writes the formulas those
lists imply. The numbers a code asks for are inputs, each with a source: the engine
counts and measures, and the architect decides.
"""
from pydantic import BaseModel, ConfigDict, Field

from graph_engine import evaluate, names_in
from rooms import SIDES, TOLERANCE, Value, item_node, most, least, rect

SECTION = "Doors, exits and routes"                  # the report section that lists the nodes made here
NAME = Field(pattern=r"^[a-z][a-z0-9_]*$")
DOUBLE = "double_door_over_m"                        # a door wider than this has two leaves


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Door(Strict):
    """An opening in the wall between two rooms, or a room and one outside edge."""
    between: tuple[str, str]
    name: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]*$")   # needed when two doors join the same rooms
    width: Value                                     # clear opening, as a load passes it
    height: Value
    offset: Value | None = None                      # from the shared wall's near end to the opening; none: centred
    one_way: bool = False                            # opens only from the first of `between` to the second
    egress: bool = True                              # false: not a way out, such as a roll-up truck door
    source: str = Field(min_length=1)
    assumption: str = ""


class Exit(Strict):
    """How many doors a room needs that lead outside, and how far apart."""
    room: str
    at_least: int = Field(ge=1)
    apart: float | None = Field(default=None, gt=0, le=1)   # least spacing, as a fraction of the room's diagonal
    source: str = Field(min_length=1)
    assumption: str = ""


class Route(Strict):
    """A delivery: a load, and the rooms it passes through, in order."""
    name: str = NAME
    label: str = Field(min_length=1)
    through: list[str] = Field(min_length=2)
    width: Value                                     # the load as it moves: length is the way it travels
    length: Value
    height: Value
    source: str = Field(min_length=1)
    assumption: str = ""


class Access:
    """The doors, exits and routes of a layout, checked against its rooms and each other.

    Attributes:
        layout: The rooms.Layout they belong to.
        doors: The Door entries, by node prefix ("door_corridor_mechanical").
        exits: The Exit entries, by room.
        routes: The Route entries, by name.
    """

    def __init__(self, layout, doors, exits, routes):
        """Check every room and door the lists name.

        Raises:
            ValueError: Naming the entry that is wrong.
        """
        self.layout, self.doors, self.exits, self.routes = layout, {}, {}, {}
        for d in doors:
            a, b = d.between
            for end in (a, b):
                self._known(end, "doors")
            if a == b or (a in SIDES and b in SIDES):
                raise ValueError(f"doors: {a} to {b} isn't a door between two places")
            key = f"door_{d.name or f'{a}_{b}'}"
            if key in self.doors or (not d.name and f"door_{b}_{a}" in self.doors):
                raise ValueError(f"doors: two doors between {a} and {b}; give one a name")
            self.doors[key] = d
        for e in exits:
            if e.room not in layout.rooms or e.room in self.exits:
                raise ValueError(f"exits: '{e.room}' is not a room, or is listed twice")
            self.exits[e.room] = e
        for r in routes:
            if r.name in self.routes:
                raise ValueError(f"routes: '{r.name}' is listed twice")
            for place in r.through:
                self._known(place, f"route '{r.name}'")
            for a, b in zip(r.through, r.through[1:]):
                if not self.between(a, b):
                    why = "only opens the other way" if self.between(b, a) else "isn't in the doors list"
                    raise ValueError(f"route '{r.name}': a door from {a} to {b} {why}")
            self.routes[r.name] = r

    def _known(self, name, where):
        """Raise unless `name` is a room or an outside edge."""
        if name not in self.layout.rooms and name not in SIDES:
            raise ValueError(f"{where}: '{name}' is not a room or an outside edge ({', '.join(SIDES)})")

    def between(self, a, b):
        """The doors that let you go from one place to another."""
        return [key for key, d in self.doors.items()
                if d.between == (a, b) or (d.between == (b, a) and not d.one_way)]

    def steps(self, route):
        """The door a route takes at each step: the first listed when two rooms have several."""
        through = self.routes[route].through
        return [self.between(a, b)[0] for a, b in zip(through, through[1:])]

    def ways_out(self, room):
        """The room's doors that lead outside, directly or through other rooms, without coming back."""
        def onward(place):
            """(door, next place) for each way out of a place."""
            for key, d in self.doors.items():
                a, b = d.between
                if d.egress and place == a:
                    yield key, b
                elif d.egress and place == b and not d.one_way:
                    yield key, a

        found = []
        for key, first in onward(room):
            seen, waiting = {room, first}, [first]
            while waiting:
                place = waiting.pop()
                if place in SIDES:
                    found.append(key)
                    break
                new = [p for _, p in onward(place) if p not in seen]
                seen.update(new)
                waiting += new
        return found

    def trapped(self):
        """Rooms with no way out at all."""
        return [name for name in self.layout.rooms if not self.ways_out(name)]

    def label(self, place):
        """A room's label, or an outside edge in words."""
        return f"outside ({place[-2:]} side)" if place in SIDES else self.layout.rooms[place].label

    def door_label(self, key):
        """A door in words: "Corridor to Mechanical"."""
        a, b = self.doors[key].between
        return f"{self.label(a)} to {self.label(b)}"


def _place_rect(name):
    """A place as room_gap() takes it: a room, or an outside edge as a flat rectangle on the slab's edge."""
    return {"outside_x0": "0, 0, 0, slab_width_m", "outside_x1": "slab_length_m, 0, 0, slab_width_m",
            "outside_y0": "0, 0, slab_length_m, 0", "outside_y1": "0, slab_width_m, slab_length_m, 0"}.get(name) or rect(name)


def access_nodes(access):
    """Every node the doors, exits and routes make, as keyword arguments for Graph.add().

    Args:
        access: A checked Access.

    Returns:
        A list of dicts. Each door D has D_width_m, D_height_m, D_wall_m (the shared
        stretch of wall), D_offset_m, D_x_m and D_y_m (its centre), D_axis (0 when you
        walk through it along x, 1 along y), D_gap_m and D_spare_m; exits and routes have
        their limits and results; plus the checks.
    """
    made, layout = [], access.layout

    def node(name, value, units="", about=None, **info):
        """Add one node: an input for a number, a calculation for a formula."""
        source, assumption = (about.source, about.assumption) if about else ("", "")
        made.append(item_node(name, value, units, source=source, assumption=assumption, schedule=SECTION, **info))

    def check(name, rule, message, detail=None):
        """Add one pass/fail check."""
        made.append({"name": name, "formula": rule, "category": "check", "message": message,
                     "detail": detail, "schedule": SECTION})

    for key, d in access.doors.items():
        a, b = d.between
        pair = f"{_place_rect(a)}, {_place_rect(b)}"
        room, other = (b, a) if a in SIDES else (a, b)
        node(f"{key}_width_m", d.width, "m", d)
        node(f"{key}_height_m", d.height, "m", d)
        node(f"{key}_wall_m", f"shared_wall({pair})", "m")
        node(f"{key}_offset_m", d.offset if d.offset is not None else f"({key}_wall_m - {key}_width_m) / 2", "m", d)
        for axis in "xy":
            node(f"{key}_{axis}_m", f"door_{axis}({pair}, {key}_offset_m, {key}_width_m)", "m")
        node(f"{key}_axis", f"wall_axis({pair})")
        node(f"{key}_gap_m", f"room_gap({pair}) - {layout.wall(room, other)}", "m")
        heights = [f"{p}_height_m - {key}_height_m" for p in (a, b) if p not in SIDES]
        node(f"{key}_spare_m", least([f"{key}_offset_m", f"{key}_wall_m - {key}_offset_m - {key}_width_m", *heights]), "m")

    if access.doors:
        check("doors_join_ok", f"{most([f'{k}_gap_m' for k in access.doors])} <= {TOLERANCE}",
              "A door joins rooms that don't share a wall", _apart)
        check("doors_fit_ok", f"{least([f'{k}_spare_m' for k in access.doors])} >= -{TOLERANCE}",
              "A door doesn't fit in its wall", _too_big)
        node("rooms_without_way_out", None, "rooms", formula=str(len(access.trapped())))
        check("rooms_way_out_ok", "rooms_without_way_out < 1", "A room has no door that leads outside", _trapped)

    for name, e in access.exits.items():
        out = access.ways_out(name)
        label = layout.rooms[name].label
        node(f"{name}_exits", None, "doors", formula=str(len(out)))      # follows from the doors list alone
        node(f"{name}_exits_min", e.at_least, "doors", e)
        check(f"{name}_exits_ok", f"{name}_exits >= {name}_exits_min", f"{label} has too few doors that lead outside")
        if e.apart is not None:
            node(f"{name}_exits_apart_fraction", e.apart, "", e)
            pairs = [f"sqrt(({p}_x_m - {q}_x_m) ** 2 + ({p}_y_m - {q}_y_m) ** 2)" for i, p in enumerate(out) for q in out[i + 1:]]
            if pairs:                                                    # fewer than two already fails the count
                node(f"{name}_exits_apart_m", most(pairs), "m")
                check(f"{name}_exits_apart_ok",
                      f"{name}_exits_apart_m >= {name}_exits_apart_fraction * sqrt({name}_length_m ** 2 + {name}_width_m ** 2)",
                      f"{label}: its ways out are too close together")

    for name, r in access.routes.items():
        key = f"route_{name}"
        for size in ("width", "length", "height"):
            node(f"{key}_{size}_m", getattr(r, size), "m", r)
        steps = access.steps(name)
        doors = [f"{d}_{size}_m - {key}_{size}_m" for d in steps for size in ("width", "height")]
        rooms = [p for p in r.through if p not in SIDES]
        node(f"{key}_spare_m", least([*doors, *(f"{p}_height_m - {key}_height_m" for p in rooms)]), "m")
        check(f"{key}_fits_ok", f"{key}_spare_m >= -{TOLERANCE}", f"Route '{r.label}': the load doesn't fit", _tight(name))
        turns = [_turn(key, p, into, out) for p, into, out in zip(r.through[1:], steps, steps[1:])]
        if turns:
            node(f"{key}_turn_m", least(turns), "m")
            check(f"{key}_turns_ok", f"{key}_turn_m >= -{TOLERANCE}", f"Route '{r.label}': no room to turn the load", _stuck(name))
    return made


def _turn(route, room, d1, d2):
    """Formula: what is left of a room as the load goes from one door to the next."""
    return (f"turn_spare({d1}_axis, {d1}_x_m, {d1}_y_m, {d1}_width_m, {d2}_axis, {d2}_x_m, {d2}_y_m, {d2}_width_m, "
            f"{room}_length_m, {room}_width_m, {route}_width_m, {route}_length_m)")


# ---------------------------------------------------------------- reading a built layout

def is_double(g, key):
    """True when a door is wide enough to have two leaves."""
    return g.get(f"{key}_width_m") > g.get(DOUBLE)


def door_problem(g, key):
    """Why one door can't be built, in words; "" when it can.

    Args:
        g: The design graph, with doors.
        key: The door's node prefix, such as "door_corridor_mechanical".
    """
    tol, name = g.get(TOLERANCE), g.access.door_label(key)
    a, b = (g.access.label(p) for p in g.access.doors[key].between)
    if g.get(f"{key}_gap_m") > tol or g.get(f"{key}_wall_m") <= tol:
        return f"{a} and {b} don't share a wall"
    if g.get(f"{key}_spare_m") < -tol:
        return f"{name} doesn't fit: the wall they share is {g.shown(g.get(f'{key}_wall_m'), 'm')} long, or a room is too low"
    return ""


def door_boxes(g):
    """Every door leaf as a box filling its wall (x0, y0, z0, dx, dy, dz): two side by side for a double door.

    A door between rooms that don't share a wall has no wall to be drawn in, so it is
    left out; the doors_join_ok check names it.
    """
    boxes = []
    for key, d in (g.access.doors if g.access else {}).items():
        if g.get(f"{key}_gap_m") > g.get(TOLERANCE):
            continue
        a, b = d.between
        room, other = (b, a) if a in SIDES else (a, b)
        deep, w, h = g.get(g.layout.wall(room, other)), g.get(f"{key}_width_m"), g.get(f"{key}_height_m")
        x, y, leaves = g.get(f"{key}_x_m"), g.get(f"{key}_y_m"), 2 if is_double(g, key) else 1
        for i in range(leaves):
            side = -w / 2 + i * w / leaves
            boxes.append((x - deep / 2, y + side, 0.0, deep, w / leaves, h) if g.get(f"{key}_axis") == 0
                         else (x + side, y - deep / 2, 0.0, w / leaves, deep, h))
    return boxes


def _named(g, keys):
    """Door names in words."""
    return "; ".join(g.access.door_label(k) for k in keys)


def _apart(g):
    """Which doors fail doors_join_ok."""
    return _named(g, [k for k in g.access.doors if g.get(f"{k}_gap_m") > g.get(TOLERANCE)])


def _too_big(g):
    """Which doors fail doors_fit_ok."""
    return _named(g, [k for k in g.access.doors if g.get(f"{k}_spare_m") < -g.get(TOLERANCE)])


def _trapped(g):
    """Which rooms fail rooms_way_out_ok."""
    return ", ".join(g.layout.rooms[r].label for r in g.access.trapped())


def _tight(name):
    """A detail function: the doors and rooms one route's load doesn't fit."""
    def detail(g):
        """The tight places, in order."""
        r, tol = g.access.routes[name], g.get(TOLERANCE)
        w, h = g.get(f"route_{name}_width_m"), g.get(f"route_{name}_height_m")
        found = [f"door {g.access.door_label(k)}" for k in g.access.steps(name)
                 if min(g.get(f"{k}_width_m") - w, g.get(f"{k}_height_m") - h) < -tol]
        found += [f"{g.access.label(p)} (height)" for p in r.through if p not in SIDES and g.get(f"{p}_height_m") - h < -tol]
        return "; ".join(found)
    return detail


def _stuck(name):
    """A detail function: the rooms one route's load can't turn in."""
    def detail(g):
        """The rooms too small for the turn."""
        a, found = g.access, []
        steps = a.steps(name)
        for room, into, out in zip(a.routes[name].through[1:], steps, steps[1:]):
            f = _turn(f"route_{name}", room, into, out)
            if evaluate(f, {n: g.get(n) for n in names_in(f)}) < -g.get(TOLERANCE):
                found.append(a.label(room))
        diagonal = (g.get(f"route_{name}_width_m") ** 2 + g.get(f"route_{name}_length_m") ** 2) ** 0.5
        return f"{', '.join(found)} (the load is {g.shown(diagonal, 'm')} corner to corner)"
    return detail


def access_section(g):
    """The doors for the calculation package: (heading, Markdown lines), in display units."""
    a, m = g.access, lambda name: g.shown(g.get(name), "m")
    result = lambda name: "PASS" if g.get(name) else "FAIL"
    lines = [f"Clear openings. A door wider than {m(DOUBLE)} is a double door. A door works both ways unless it says "
             "one way, which is from the first room to the second.", "",
             "| Door | Width | Height | Type | Shared wall | From its near end | Way out | Assumption | Source |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for k, d in a.doors.items():
        kind = ("double" if is_double(g, k) else "single") + (", one way" if d.one_way else "")
        lines.append(f"| {a.door_label(k)} | {m(f'{k}_width_m')} | {m(f'{k}_height_m')} | {kind} | {m(f'{k}_wall_m')} "
                     f"| {m(f'{k}_offset_m')} | {'yes' if d.egress else 'no'} | {d.assumption} | {d.source} |")
    if a.exits:
        lines += ["", "**Ways out.** A door counts when it leads outside, directly or through other rooms, without coming back "
                  "through the room. A PASS means the entered numbers are met, not that the building meets a code.", "",
                  "| Room | Doors that count | Needed | Result | Farthest apart | Needed (of the diagonal) | Result | Assumption | Source |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r, e in a.exits.items():
            spread = f"{r}_exits_apart_m"
            far = (m(spread), f"{e.apart:g}", result(f"{r}_exits_apart_ok")) if spread in g.nodes else ("", "" if e.apart is None else f"{e.apart:g}", "")
            lines.append(f"| {a.label(r)} | {g.get(f'{r}_exits')}: {_named(g, a.ways_out(r))} | {g.get(f'{r}_exits_min')} "
                         f"| {result(f'{r}_exits_ok')} | {' | '.join(far)} | {e.assumption} | {e.source} |")
    if a.routes:
        lines += ["", "**Delivery routes.** The load must pass every door and room height. Where it turns, the room must be wide "
                  "enough to spin it, which is safe but stricter than a careful crew needs.", "",
                  "| Route | Load (width x length x height) | Through | Fits | Turns | Assumption | Source |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for n, r in a.routes.items():
            size = " x ".join(m(f"route_{n}_{s}_m") for s in ("width", "length", "height"))
            turns = result(f"route_{n}_turns_ok") if f"route_{n}_turns_ok" in g.nodes else ""
            lines.append(f"| {r.label} | {size} | {', '.join(a.label(p) for p in r.through)} | {result(f'route_{n}_fits_ok')} "
                         f"| {turns} | {r.assumption} | {r.source} |")
    return SECTION, lines
