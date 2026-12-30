"""Doors, ways out and delivery routes, checked against the rooms they join.

The rule file with the `rooms:` list may also have `doors:` (which two rooms, or a room
and an outside edge, and the clear opening), `exits:` (how many ways out a room needs)
and `routes:` (the rooms a load passes through). This module writes the formulas those
lists imply. The numbers a code asks for are inputs, each with a source: the engine
counts and measures, and the architect decides.
"""
from collections import deque
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from graph_engine import evaluate, names_in
from openings import (check_place, listed_openings, opening_box, opening_problem, place_label, place_nodes, place_rect,
                      side_problem, side_rule)
from rooms import SIDES, TOLERANCE, Value, item_node, least, most
from swings import hand, leaves

SECTION = "Doors, exits and routes"                  # the report section that lists the nodes made here
NAME = Field(pattern=r"^[a-z][a-z0-9_]*$")
DOUBLE = "double_door_over_m"                        # a door wider than this has two leaves
KINDS = {"swing": "swing", "roll_up": "roll-up", "open": "open"}     # as the files write them, and in words
MAT_REACH = 0.6                                      # m an open side's floor mat reaches into each place
SWING_Z = 0.03                                       # m above the floor: swings are drawn over the floor's other markings


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Door(Strict):
    """An opening in the wall between two rooms, or a room and one outside edge."""
    between: tuple[str, str]
    name: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]*$")   # needed when two doors join the same rooms
    kind: Literal["swing", "roll_up", "open"] = "swing"   # open: no door in it
    width: Value | None = None                       # clear opening, as a load passes it; none: the whole side is open
    height: Value | None = None                      # none: open up to the lower ceiling
    swing_into: str | None = None                    # which of the two places it opens into; none: see Access.into
    hinge: Literal["near", "far"] | None = None      # which end of the wall; none: nearer the side wall. A pair: its active leaf's
    offset: Value | None = None                      # from the shared wall's near end to the opening; none: centred
    one_way: bool = False                            # opens only from the first of `between` to the second
    egress: bool = True                              # false: not a way out, such as a roll-up truck door
    source: str = Field(min_length=1)
    assumption: str = ""

    @model_validator(mode="after")
    def _fields_fit_the_kind(self):
        """A door has a size, and only a swing door has a swing."""
        if self.kind != "open" and (self.width is None or self.height is None):
            raise ValueError("a door needs a width and a height; only kind: open can leave them out")
        if self.kind != "swing" and (self.swing_into or self.hinge):
            raise ValueError("only a swing door has swing_into and hinge")
        if self.swing_into and self.swing_into not in self.between:
            raise ValueError(f"swing_into: '{self.swing_into}' is not one of the two places it joins")
        return self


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
        into: The place each door opens into, by node prefix.
        key_side: The place you come from to each door: the outside, or the side nearer the entrance.
    """

    def __init__(self, layout, doors, exits, routes, entrance=None):
        """Check every room and door the lists name, and work out which way the doors open.

        Raises:
            ValueError: Naming the entry that is wrong.
        """
        self.layout, self.exits, self.routes = layout, {}, {}
        self.doors = listed_openings(layout, "door", doors)
        for e in exits:
            if e.room not in layout.rooms or e.room in self.exits:
                raise ValueError(f"exits: '{e.room}' is not a room, or is listed twice")
            self.exits[e.room] = e
        for r in routes:
            if r.name in self.routes:
                raise ValueError(f"routes: '{r.name}' is listed twice")
            for place in r.through:
                check_place(layout, place, f"route '{r.name}'")
            for a, b in zip(r.through, r.through[1:]):
                if not self.between(a, b):
                    why = "only opens the other way" if self.between(b, a) else "isn't in the doors list"
                    raise ValueError(f"route '{r.name}': a door from {a} to {b} {why}")
            self.routes[r.name] = r
        if entrance is not None:
            check_place(layout, entrance, "entrance")
        steps, self.into, self.key_side = self._steps_from(entrance), {}, {}
        far = len(layout.rooms) + 1                  # a room you can't reach counts as farthest
        for key, d in self.doors.items():
            a, b = d.between
            outside = next((p for p in d.between if p in SIDES), None)
            beyond = a if steps.get(a, far) > steps.get(b, far) else b       # as far either way: the second
            self.key_side[key] = outside or (a if beyond == b else b)
            self.into[key] = d.swing_into or outside or beyond

    def _steps_from(self, start):
        """How many doors each room is from a room, going only through the building: {room: count}."""
        steps, waiting = ({start: 0}, deque([start])) if start else ({}, deque())
        while waiting:
            place = waiting.popleft()
            for d in self.doors.values():
                if place in d.between:
                    other = d.between[1] if d.between[0] == place else d.between[0]
                    if other not in SIDES and other not in steps:
                        steps[other] = steps[place] + 1
                        waiting.append(other)
        return steps

    def swinging(self):
        """The doors that swing."""
        return [key for key, d in self.doors.items() if d.kind == "swing"]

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
        return place_label(self.layout, place)

    def door_label(self, key):
        """A door in words: "Corridor to Mechanical"."""
        a, b = self.doors[key].between
        return f"{self.label(a)} to {self.label(b)}"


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
        words = {"source": about.source, "assumption": about.assumption} if about else {"source": "", "assumption": ""}
        made.append(item_node(name, value, units, schedule=SECTION, **words | info))

    def check(name, rule, message, detail=None):
        """Add one pass/fail check."""
        made.append({"name": name, "formula": rule, "category": "check", "message": message,
                     "detail": detail, "schedule": SECTION})

    for key, d in access.doors.items():
        ceilings = [layout.top(p) for p in d.between if p not in SIDES]
        node(f"{key}_width_m", d.width if d.width is not None else f"{key}_wall_m", "m", d)
        node(f"{key}_height_m", d.height if d.height is not None else least(ceilings), "m", d)
        place_nodes(layout, key, d, node)
        if d.kind == "swing":
            _swing_nodes(access, key, d, node)

    if access.doors:
        check("doors_join_ok", f"{most([f'{k}_gap_m' for k in access.doors])} <= {TOLERANCE}",
              "A door joins rooms that don't share a wall", _apart)
        check("doors_fit_ok", f"{least([f'{k}_spare_m' for k in access.doors])} >= -{TOLERANCE}",
              "A door doesn't fit in its wall", _too_big)
        framed = [k for k, d in access.doors.items() if d.kind != "open"]
        if framed:
            check("doors_side_ok", side_rule(framed), "A door is too close to a side wall", _crowded)
        room = [f"{k}_swing_spare_m" for k in access.swinging() if access.into[k] not in SIDES]
        for p, q in _pairs(access):
            node(_gap(p, q), f"swing_gap({_swept(access, p)}, {_swept(access, q)})", "m")
            room.append(_gap(p, q))
        if room:
            check("doors_swing_ok", f"{least(room)} >= -{TOLERANCE}", "A door can't open all the way", _blocked)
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
        node(f"{key}_spare_m", least([*doors, *(f"{layout.top(p)} - {key}_height_m" for p in rooms)]), "m")
        check(f"{key}_fits_ok", f"{key}_spare_m >= -{TOLERANCE}", f"Route '{r.label}': the load doesn't fit", _tight(name))
        turns = [_turn(key, p, into, out) for p, into, out in zip(r.through[1:], steps, steps[1:])]
        if turns:
            node(f"{key}_turn_m", least(turns), "m")
            check(f"{key}_turns_ok", f"{key}_turn_m >= -{TOLERANCE}", f"Route '{r.label}': no room to turn the load", _stuck(name))
    return made


def _swing_nodes(access, key, d, node):
    """The nodes that say how one door swings: its leaves, its hinges, which way it opens and how much room that leaves."""
    a, b = d.between
    pair, into = f"{place_rect(a)}, {place_rect(b)}", access.into[key]
    node(f"{key}_leaves", f"1 + ({key}_width_m > {DOUBLE})")
    node(f"{key}_leaf_m", f"{key}_width_m / {key}_leaves", "m")
    far = f"{key}_offset_m > {key}_wall_m - {key}_offset_m - {key}_width_m + {TOLERANCE}"
    node(f"{key}_hinge", f"1 * ({far})" if d.hinge is None else int(d.hinge == "far"), "", d,
         assumption="0 = at the near end of the wall, 1 = at the far end" + ("; nearer the side wall" if d.hinge is None else ""))
    node(f"{key}_way", f"{'' if into == b else '-'}wall_side({pair})", "", assumption="1 = opens toward larger x or y, -1 = toward smaller")
    if into not in SIDES:
        node(f"{key}_swing_spare_m", f"(1 - {key}_axis) * {into}_length_m + {key}_axis * {into}_width_m - {key}_leaf_m", "m")


def _pairs(access):
    """Pairs of doors that open into the same place, so they could hit each other. Walls keep the others apart."""
    keys = access.swinging()
    return [(p, q) for i, p in enumerate(keys) for q in keys[i + 1:] if access.into[p] == access.into[q]]


def _gap(p, q):
    """The node holding the space between what two doors sweep."""
    return f"{p}_swing_to_{q}_m"


def _swept(access, key):
    """Arguments for swings.leaves(), as formula text."""
    a, b = access.doors[key].between
    wall = access.layout.wall(*((b, a) if a in SIDES else (a, b)))
    return f"{key}_axis, {key}_x_m, {key}_y_m, {key}_width_m, {wall}, {key}_hinge, {key}_leaves, {key}_way"


def _turn(route, room, d1, d2):
    """Formula: what is left of a room as the load goes from one door to the next."""
    return (f"turn_spare({d1}_axis, {d1}_x_m, {d1}_y_m, {d1}_width_m, {d2}_axis, {d2}_x_m, {d2}_y_m, {d2}_width_m, "
            f"{room}_length_m, {room}_width_m, {route}_width_m, {route}_length_m)")


# ---------------------------------------------------------------- reading a built layout

def is_double(g, key):
    """True when a door swings and is wide enough to have two leaves."""
    return g.access.doors[key].kind == "swing" and g.get(f"{key}_leaves") == 2


def door_hand(g, key):
    """A door's hand, such as "RH" or "LHR", read from its key side; "" when it doesn't swing.

    A pair without a hinge entry has its active leaf on the right, as is usual in the US.
    """
    d = g.access.doors[key]
    if d.kind != "swing" or g.get(f"{key}_gap_m") > g.get(TOLERANCE):
        return ""
    axis, way, from_b = g.get(f"{key}_axis"), g.get(f"{key}_way"), g.access.key_side[key] == d.between[1]
    b_past_a = (way == 1) == (g.access.into[key] == d.between[1])
    first, double = b_past_a != from_b, is_double(g, key)
    if double and d.hinge is None:
        return "RHA" if g.access.into[key] != g.access.key_side[key] else "RHRA"
    return hand(axis, way, g.get(f"{key}_hinge"), first, double)


def swing_lines(g):
    """Each leaf standing open and the arc it sweeps, as line segments just above the floor: [(x0, y0, z0, x1, y1, z1), ...]."""
    found = []
    for key in g.access.swinging() if g.access else []:
        if g.get(f"{key}_gap_m") > g.get(TOLERANCE):
            continue                                 # no wall to hang in; doors_join_ok names it
        for path in leaves(*(evaluate(part, {n: g.get(n) for n in names_in(part)}) for part in _swept(g.access, key).split(", "))):
            path = [*path[1:], path[0]]              # along the arc, then back down the open leaf to the hinge
            found += [(*p, SWING_Z, *q, SWING_Z) for p, q in zip(path, path[1:])]
    return found


door_problem = opening_problem                       # a door has no reasons of its own


def open_boxes(g):
    """Every open side as two boxes: the space where its wall would be, and a mat on the floor through it.

    A wall is only a few pixels thick in plan, so the mat reaches into both places to show.
    """
    found = []
    for key, d in (g.access.doors if g.access else {}).items():
        if d.kind == "open":
            for x, y, z, dx, dy, dz in opening_box(g, key, d):
                a, b = (MAT_REACH, 0) if g.get(f"{key}_axis") == 0 else (0, MAT_REACH)
                found += [(x, y, z, dx, dy, dz), (x - a, y - b, z, dx + 2 * a, dy + 2 * b, SWING_Z)]
    return found


def door_boxes(g):
    """Every door leaf as a box filling its wall (x0, y0, z0, dx, dy, dz): two side by side for a double door.

    A door between rooms that don't share a wall has no wall to be drawn in, so it is
    left out; the doors_join_ok check names it. An open side has no door: see open_boxes().
    """
    return [box for key, d in (g.access.doors if g.access else {}).items()
            if d.kind != "open" for box in opening_box(g, key, d, leaves=2 if is_double(g, key) else 1)]


def _named(g, keys):
    """Door names in words."""
    return "; ".join(g.access.door_label(k) for k in keys)


def _apart(g):
    """Which doors fail doors_join_ok."""
    return _named(g, [k for k in g.access.doors if g.get(f"{k}_gap_m") > g.get(TOLERANCE)])


def _too_big(g):
    """Which doors fail doors_fit_ok."""
    return _named(g, [k for k in g.access.doors if g.get(f"{k}_spare_m") < -g.get(TOLERANCE)])


def _crowded(g):
    """Which doors fail doors_side_ok, and by how much."""
    return "; ".join(f"{g.access.door_label(k)}, {side_problem(g, k)}" for k in g.access.doors if side_problem(g, k))


def swing_problems(g):
    """What stops doors opening all the way: [(the doors' prefixes, why in words), ...]."""
    tol, a = g.get(TOLERANCE), g.access
    found = [((k,), f"{a.door_label(k)} hits the far wall of {a.label(a.into[k])}") for k in a.swinging()
             if a.into[k] not in SIDES and g.get(f"{k}_swing_spare_m") < -tol]
    return found + [((p, q), f"{a.door_label(p)} hits {a.door_label(q)}") for p, q in _pairs(a) if g.get(_gap(p, q)) < -tol]


def _blocked(g):
    """Which doors fail doors_swing_ok, and what they hit."""
    return "; ".join(why for _, why in swing_problems(g))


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
        found += [f"{g.access.label(p)} (height)" for p in r.through if p not in SIDES and g.get(g.layout.top(p)) - h < -tol]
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
    lines = [f"Clear openings. A swing door wider than {m(DOUBLE)} is a double door. A door works both ways unless it says "
             "one way, which is from the first room to the second. The hand is read from the outside, or from the side nearer the "
             "entrance: LH or RH for where the hinges are, R (reverse) when it opens toward you, A for the active leaf of a pair.", "",
             "| Door | Width | Height | Type | Opens into | Hand | Shared wall | From its near end | Way out | Assumption | Source |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for k, d in a.doors.items():
        kind = KINDS[d.kind] if d.kind != "swing" else "double" if is_double(g, k) else "single"
        kind, into = kind + (", one way" if d.one_way else ""), a.label(a.into[k]) if d.kind == "swing" else ""
        lines.append(f"| {a.door_label(k)} | {m(f'{k}_width_m')} | {m(f'{k}_height_m')} | {kind} | {into} | {door_hand(g, k)} | {m(f'{k}_wall_m')} "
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
