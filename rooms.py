"""Rooms: turn the architect's room list into nodes, checks and a report section.

A rule file's `rooms:` list gives each room's position and clear inside size, `walls:`
the walls that differ from the default thickness, and `room_rules:` which rooms must be
near or away from each other. This module writes the formulas those lists imply, so a
room is a few lines of YAML and its numbers are ordinary nodes: any formula can use
electrical_x_end_m. It knows geometry only; which room goes where is the architect's.

x runs along the racks' rows, y across them, both from the slab's corner. A room is a
rectangle between finished wall faces, so the space between two rooms is their wall.
"""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from graph_engine import names_in, room_gap
from units import check_declared, to_internal

SECTION = "Rooms"                                    # the report section that lists the nodes made here
OUTSIDE = "outside"
SIDES = {"outside_x0": ("x", 0), "outside_x1": ("x", 1), "outside_y0": ("y", 0), "outside_y1": ("y", 1)}
EXTERIOR, PARTITION, TOLERANCE = "exterior_wall_m", "partition_wall_m", "layout_tolerance_m"
NAME = Field(pattern=r"^[a-z][a-z0-9_]*$")
Value = int | float | str                            # a number, "20 ft", or a formula of other nodes


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Place(Strict):
    """Where a room starts along x or y: give one of the three."""
    after: str | list[str] | None = None             # past these rooms and the wall between; "outside" = the slab edge
    align: str | None = None                         # the same start as this room
    at: Value | None = None                          # a distance from the slab's corner

    @model_validator(mode="after")
    def _one(self):
        """Exactly one way to say where."""
        if sum(v is not None for v in (self.after, self.align, self.at)) != 1 or self.after == []:
            raise ValueError("give one of after, align or at")
        return self

    def rooms(self):
        """The rooms this position names."""
        after = [self.after] if isinstance(self.after, str) else self.after or []
        return [r for r in [*after, self.align] if r and r != OUTSIDE]


PURPOSES = Literal["racks", "electrical", "ups", "mechanical", "power way"]          # rooms a discipline's equipment or runs go in; a power way is a strip between the UPS room and the racks, for the busway to turn in


class Room(Strict):
    """One rectangular room: clear inside size, and where it starts."""
    name: str = NAME
    purpose: PURPOSES | None = None                  # how the engines find it, whatever it is called
    label: str = Field(min_length=1)                 # as the drawing and the report show it
    x: Place
    y: Place
    length: Value                                    # along x, inside face to inside face
    width: Value                                     # along y
    at_most: dict[Literal["length", "width"], Value] = {}      # how far it may go as its equipment needs more, before another row goes beside the first
    height: Value | None = None                      # floor to the underside of the trusses; none: clear_height_m
    ceiling: Value | None = None                     # floor to the false ceiling; none: open to the trusses
    floor_load: Value | None = None                  # kPa, checked against the slab's rating
    slab_rating: Value | None = None                 # kPa; none: slab_capacity_kpa
    source: str = Field(min_length=1)
    assumption: str = ""


class Wall(Strict):
    """A wall that isn't the default thickness: between two rooms, or a room and one outside edge."""
    between: tuple[str, str]
    thickness: Value                                 # finished face to finished face
    source: str = Field(min_length=1)
    assumption: str = ""


class RoomRule(Strict):
    """How far apart two rooms must be, measured between their inside faces."""
    room: str
    near: str | None = None                          # no farther than `distance` from this room
    away_from: str | None = None                     # at least `distance` from this room
    distance: Value
    reason: str = Field(min_length=1)
    source: str = Field(min_length=1)

    @model_validator(mode="after")
    def _one(self):
        """Near one room or away from one room."""
        if (self.near is None) == (self.away_from is None):
            raise ValueError(f"{self.room}: give near or away_from, not both or neither")
        return self


class Layout:
    """The room lists of the one rule file that has them, checked against each other.

    Attributes:
        rooms: The Room entries, by name, in file order.
        rules: The RoomRule entries.
        walls: {(room, other): node name} for the walls: entries; other is a room or an outside edge.
    """

    def __init__(self, rooms, walls, rules):
        """Check that every name used is a room, and that nothing is listed twice.

        Raises:
            ValueError: Naming the entry that is wrong.
        """
        self.rooms, self.rules, self.wall_list, self.walls = {}, rules, walls, {}
        for r in rooms:
            if r.name in self.rooms or r.name == OUTSIDE or r.name in SIDES:
                raise ValueError(f"room '{r.name}': the name is used twice or reserved")
            self.rooms[r.name] = r
        for r in rooms:
            for other in r.x.rooms() + r.y.rooms():
                self._known(other, f"room '{r.name}'")
        for w in walls:
            a, b = w.between
            if a in SIDES:
                a, b = b, a
            self._known(a, "walls")
            if b not in SIDES:
                self._known(b, "walls", f", or an outside edge ({', '.join(SIDES)})")
            if a == b or (a, b) in self.walls or (b, a) in self.walls:
                raise ValueError(f"walls: {a} and {b} listed twice, or a room with itself")
            self.walls[a, b] = f"wall_{a}_{b}_m"
        seen = set()
        for rule in rules:
            other = rule.near or rule.away_from
            self._known(rule.room, "room_rules")
            self._known(other, "room_rules")
            key = (frozenset((rule.room, other)), rule.near is None)
            if rule.room == other or key in seen:
                raise ValueError(f"room_rules: {rule.room} and {other} listed twice, or a room with itself")
            seen.add(key)

    def _known(self, name, where, also=""):
        """Raise unless `name` is a room."""
        if name not in self.rooms:
            raise ValueError(f"{where}: '{name}' is not a room{also}")

    def top(self, name):
        """The node holding how high a room's finished space goes: its false ceiling, or the trusses."""
        return f"{name}_{'height' if self.rooms[name].ceiling is None else 'ceiling'}_m"

    def wall(self, a, b):
        """The node holding the thickness of the wall between a room and another room or outside edge."""
        default = EXTERIOR if b in SIDES else PARTITION
        return self.walls.get((a, b)) or self.walls.get((b, a)) or default


def rect(name):
    """A room's position and size as formula text: the four arguments room_gap() takes per room."""
    return f"{name}_x_m, {name}_y_m, {name}_length_m, {name}_width_m"


START = 60.0                                         # m: a size to start from where nothing says the most; the engines' needs take its place
NEED = re.compile(r"\b([a-z][a-z0-9_]*?)_needs_(length|width)_m\b")


def adjusting(layout):
    """The sizes the layout leaves to what stands in the rooms, as in `width: electrical_needs_width_m`: [(room, "length" or "width"), ...].

    Raises:
        ValueError: If one names something that isn't a room.
    """
    found = {}
    for r in layout.rooms.values():
        for room, size in [m for text in (r.length, r.width) if isinstance(text, str) for m in NEED.findall(text)]:
            if room not in layout.rooms:
                raise ValueError(f"room '{r.name}': {room}_needs_{size}_m: '{room}' is not a room")
            found[room, size] = True
    return list(found)


def _is_formula(value):
    """True for text naming other nodes ("hall_length_m"); False for a number or "20 ft"."""
    if not isinstance(value, str):
        return False
    try:
        return bool(names_in(value))
    except SyntaxError:                              # "20 ft" isn't an expression
        return False


def most(terms):
    """max(...) of formula terms, or the term itself when there is one."""
    return terms[0] if len(terms) == 1 else f"max({', '.join(terms)})"


def least(terms):
    """min(...) of formula terms, or the term itself when there is one."""
    return terms[0] if len(terms) == 1 else f"min({', '.join(terms)})"


def item_node(name, value, units="", **info):
    """Keyword arguments for Graph.add(): an input for a number, a calculation for a formula.

    Args:
        name: The node's name.
        value: A number, "20 ft" or a formula of other nodes; ignored when `formula` is given.
        units: The declared unit.
        **info: Other Node fields.
    """
    check_declared(name, units)
    if "formula" in info:
        return {"name": name, "units": units, **info}
    if _is_formula(value):
        return {"name": name, "formula": value, "units": units, **info}
    return {"name": name, "value": to_internal(value, units), "units": units, "category": "criterion", **info}


def layout_nodes(layout):
    """Every node the room lists make, as keyword arguments for Graph.add().

    Args:
        layout: A checked Layout.

    Returns:
        A list of dicts. For each room R: R_x_m, R_y_m, R_length_m, R_width_m,
        R_height_m, R_x_end_m, R_y_end_m and R_area_m2 (plus R_ceiling_m for a false ceiling,
        and R_floor_load_kpa and its check). For the layout: rooms_length_m and rooms_width_m, the slab the rooms
        need, and the checks. Numbers become inputs and formulas calculations.
    """
    made = []

    def node(name, value, units="", source="", assumption=""):
        """Add one node: an input for a number, a calculation for a formula."""
        made.append(item_node(name, value, units, source=source, assumption=assumption, schedule=SECTION))

    def check(name, rule, message, detail=None):
        """Add one pass/fail check."""
        made.append({"name": name, "formula": rule, "category": "check", "message": message,
                     "detail": detail, "schedule": SECTION})

    def start(room, axis):
        """The formula or value for where a room starts along one axis."""
        place = getattr(room, axis)
        if place.at is not None:
            return place.at
        if place.align:
            return f"{place.align}_{axis}_m"
        after = [place.after] if isinstance(place.after, str) else place.after
        return most([layout.wall(room.name, f"outside_{axis}0") if a == OUTSIDE
                      else f"{a}_{axis}_end_m + {layout.wall(room.name, a)}" for a in after])

    names = list(layout.rooms)
    for w, wall_node in zip(layout.wall_list, layout.walls.values()):
        node(wall_node, w.thickness, "m", w.source, w.assumption)

    for room, size in adjusting(layout):
        node(f"{room}_needs_{size}_m", START, "m", "what its equipment needs", "worked out by fitting.py from the engines' designs")

    for i, r in enumerate(layout.rooms.values()):
        n, about = r.name, {"source": r.source, "assumption": r.assumption}
        node(f"{n}_x_m", start(r, "x"), "m", **about)
        node(f"{n}_y_m", start(r, "y"), "m", **about)
        node(f"{n}_length_m", r.length, "m", **about)
        node(f"{n}_width_m", r.width, "m", **about)
        for size, limit in r.at_most.items():
            node(f"{n}_most_{size}_m", limit, "m", **about)
        node(f"{n}_height_m", r.height if r.height is not None else "clear_height_m", "m", **about)
        if r.ceiling is not None:
            node(f"{n}_ceiling_m", r.ceiling, "m", **about)
        node(f"{n}_x_end_m", f"{n}_x_m + {n}_length_m", "m")
        node(f"{n}_y_end_m", f"{n}_y_m + {n}_width_m", "m")
        node(f"{n}_area_m2", f"{n}_length_m * {n}_width_m", "m²")
        later = names[i + 1:]
        if later:                                    # what is left of each gap once the wall is in it
            node(f"{n}_spare_m", least([f"room_gap({rect(n)}, {rect(o)}) - {layout.wall(n, o)}" for o in later]), "m")
        if r.floor_load is not None:
            node(f"{n}_floor_load_kpa", r.floor_load, "kPa", **about)
            rating = "slab_capacity_kpa"
            if r.slab_rating is not None:
                rating = f"{n}_slab_rating_kpa"
                node(rating, r.slab_rating, "kPa", **about)
            check(f"{n}_floor_load_ok", f"{n}_floor_load_kpa <= {rating}", f"{r.label}: floor load exceeds the slab rating")

    for size, axis in (("length", "x"), ("width", "y")):
        node(f"rooms_{size}_m", most([f"{n}_{axis}_end_m + {layout.wall(n, f'outside_{axis}1')}" for n in names]), "m",
             assumption=f"the slab {size} the rooms and their exterior walls need")

    sizes = [f"{n}_{side}_m" for n in names for side in ("length", "width", "height")]
    check("rooms_size_ok", f"{least(sizes)} > {TOLERANCE}", "A room has no length, width or height left", _no_size)
    under = [f"{n}_height_m - {n}_ceiling_m" for n, r in layout.rooms.items() if r.ceiling is not None]
    if under:
        check("ceilings_fit_ok", f"{least(under)} >= -{TOLERANCE}", "A false ceiling is higher than the trusses", _ceiling_too_high)
    if len(names) > 1:
        check("rooms_apart_ok", f"{least([f'{n}_spare_m' for n in names[:-1]])} >= -{TOLERANCE}",
              "Rooms overlap, or leave less than the wall between them", _too_close)
    starts = [f"{n}_{axis}_m - {layout.wall(n, f'outside_{axis}0')}" for n in names for axis in "xy"]
    check("rooms_start_ok", f"{least(starts)} >= -{TOLERANCE}", "A room starts outside the exterior wall", _outside)

    gaps = set()
    for rule in layout.rules:
        a, b = rule.room, rule.near or rule.away_from
        la, lb = layout.rooms[a].label, layout.rooms[b].label
        gap = next((f"{p}_to_{q}_m" for p, q in ((b, a), (a, b)) if f"{p}_to_{q}_m" in gaps), f"{a}_to_{b}_m")
        if gap not in gaps:
            gaps.add(gap)
            node(gap, f"room_gap({rect(a)}, {rect(b)})", "m")
        about = {"source": rule.source, "assumption": rule.reason}
        if rule.near:
            node(f"{a}_to_{b}_max_m", rule.distance, "m", **about)
            check(f"{a}_near_{b}_ok", f"{gap} <= {a}_to_{b}_max_m", f"{la} is too far from {lb} ({rule.reason})")
        else:
            node(f"{a}_to_{b}_min_m", rule.distance, "m", **about)
            check(f"{a}_away_from_{b}_ok", f"{gap} >= {a}_to_{b}_min_m", f"{la} is too close to {lb} ({rule.reason})")
    return made


# ---------------------------------------------------------------- reading a built layout

def room_rect(g, name):
    """A room's (x, y, length, width) in m."""
    return tuple(g.get(f"{name}_{part}_m") for part in ("x", "y", "length", "width"))


def close_pairs(g):
    """Pairs of rooms that overlap or leave too little wall: [(room, room, gap in m, wall in m), ...]."""
    names, tol, found = list(g.layout.rooms), g.get(TOLERANCE), []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            gap, wall = room_gap(*room_rect(g, a), *room_rect(g, b)), g.get(g.layout.wall(a, b))
            if gap - wall < -tol:
                found.append((a, b, gap, wall))
    return found


def _label(g, name):
    """A room's label."""
    return g.layout.rooms[name].label


def _too_close(g):
    """Which rooms fail rooms_apart_ok, in words."""
    return "; ".join(f"{_label(g, a)} and {_label(g, b)} " + (f"overlap by {g.shown(-gap, 'm')}" if gap < 0 else
                     f"are {g.shown(gap, 'm')} apart, the wall needs {g.shown(wall, 'm')}")
                     for a, b, gap, wall in close_pairs(g))


def _no_size(g):
    """Which rooms fail rooms_size_ok."""
    return ", ".join(r.label for n, r in g.layout.rooms.items()
                     if min(g.get(f"{n}_{s}_m") for s in ("length", "width", "height")) <= g.get(TOLERANCE))


def _ceiling_too_high(g):
    """Which rooms fail ceilings_fit_ok."""
    return ", ".join(r.label for n, r in g.layout.rooms.items()
                     if r.ceiling is not None and g.get(f"{n}_ceiling_m") - g.get(f"{n}_height_m") > g.get(TOLERANCE))


def _outside(g):
    """Which rooms fail rooms_start_ok."""
    return ", ".join(r.label for n, r in g.layout.rooms.items()
                     if min(g.get(f"{n}_{a}_m") - g.get(g.layout.wall(n, f"outside_{a}0")) for a in "xy") < -g.get(TOLERANCE))


def unassigned_m2(g):
    """Floor area in no room and no wall: a shaft, or a layout that isn't finished.

    Every room gets its own partition all round, so a gap of up to two partitions
    counts as a thick wall. A wall listed in `walls:` counts at its own thickness.

    Args:
        g: The design graph, from load_rules(), with a layout.

    Returns:
        The area in m².
    """
    tol, part, ext = g.get(TOLERANCE), g.get(PARTITION), g.get(EXTERIOR)
    L, W = g.get("slab_length_m"), g.get("slab_width_m")
    rects = {n: room_rect(g, n) for n in g.layout.rooms}
    used = [(x - part, y - part, x + l + part, y + w + part) for x, y, l, w in rects.values()]
    for (a, b), thickness in g.layout.walls.items():     # walls thicker than two partitions
        t, (x, y, l, w) = g.get(thickness), rects[a]
        if b in SIDES:
            axis, far = SIDES[b]
            gap = [x, y, L - x - l, W - y - w][(axis == "y") + 2 * far]
        else:
            gap = room_gap(*rects[a], *rects[b])
        if gap > t + tol:
            continue                                     # a real gap: only the default walls count
        if b in SIDES:
            used.append({"outside_x0": (0, y, x, y + w), "outside_x1": (x + l, y, L, y + w),
                         "outside_y0": (x, 0, x + l, y), "outside_y1": (x, y + w, x + l, W)}[b])
        else:                                            # where the two rooms, each grown by the wall, meet
            p, q, m, n = rects[b]
            used.append((max(x, p) - t, max(y, q) - t, min(x + l, p + m) + t, min(y + w, q + n) + t))
    x0, y0, x1, y1 = ext, ext, L - ext, W - ext           # inside the exterior walls
    clip = lambda v, lo, hi: min(max(v, lo), hi)
    xs = sorted({x0, x1, *(clip(v, x0, x1) for u in used for v in (u[0], u[2]))})
    ys = sorted({y0, y1, *(clip(v, y0, y1) for u in used for v in (u[1], u[3]))})
    area = 0.0
    for xa, xb in zip(xs, xs[1:]):
        for ya, yb in zip(ys, ys[1:]):
            xm, ym = (xa + xb) / 2, (ya + yb) / 2
            thin = xb - xa <= tol or yb - ya <= tol
            if not thin and not any(u[0] <= xm <= u[2] and u[1] <= ym <= u[3] for u in used):
                area += (xb - xa) * (yb - ya)
    return area


def rooms_section(g):
    """The rooms for the calculation package: ("Rooms", Markdown lines), in display units."""
    def cell(name):
        """A node's value, with its formula when it has one."""
        n = g.nodes[name]
        return g.shown(g.get(name), n.units) + (f" = `{n.formula}`" if n.formula else "")

    lines = ["Clear inside sizes, between finished wall faces. x runs along the rack rows and y across them, "
             "from the slab's corner to the room's near inside face. A formula shows after a value the engine worked out.", "",
             "| Room | x | y | Length (x) | Width (y) | To the trusses | False ceiling | Area | Floor load | Assumption | Source |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n, r in g.layout.rooms.items():
        ceiling = "open" if r.ceiling is None else cell(f"{n}_ceiling_m")
        load = "" if r.floor_load is None else cell(f"{n}_floor_load_kpa")
        lines.append(f"| {r.label} (`{n}`) | " + " | ".join(cell(f"{n}_{p}_m") for p in ("x", "y", "length", "width", "height"))
                     + f" | {ceiling} | {g.shown(g.get(f'{n}_area_m2'), 'm²')} | {load} | {r.assumption} | {r.source} |")
    need = " x ".join(g.shown(g.get(f"rooms_{s}_m"), "m") for s in ("length", "width"))
    lines += ["", f"**Slab the rooms need, with their exterior walls:** {need}.", "",
              f"**Unassigned floor area** (in no room and no wall): {g.shown(unassigned_m2(g), 'm²')}.", "",
              f"**Walls:** {g.shown(g.get(EXTERIOR), 'm')} exterior and {g.shown(g.get(PARTITION), 'm')} partition"
              + ("." if not g.layout.walls else ", except:"), ""]
    if g.layout.walls:
        lines += ["| Wall between | Thickness | Assumption | Source |", "| --- | --- | --- | --- |"]
        lines += [f"| {_label(g, a)} and {b if b in SIDES else _label(g, b)} | {cell(node)} | {w.assumption} | {w.source} |"
                  for ((a, b), node), w in zip(g.layout.walls.items(), g.layout.wall_list)] + [""]
    if g.layout.rules:
        lines += ["| Location rule | Distance | Limit | Result | Reason | Source |", "| --- | --- | --- | --- | --- | --- |"]
        for rule in g.layout.rules:
            a, b = rule.room, rule.near or rule.away_from
            word, end, name = ("near", "max", f"{a}_near_{b}_ok") if rule.near else ("away from", "min", f"{a}_away_from_{b}_ok")
            gap = room_gap(*room_rect(g, a), *room_rect(g, b))
            limit = f"{'at most' if rule.near else 'at least'} {g.shown(g.get(f'{a}_to_{b}_{end}_m'), 'm')}"
            lines.append(f"| {_label(g, a)} {word} {_label(g, b)} | {g.shown(gap, 'm')} | {limit} | "
                         f"{'PASS' if g.get(name) else 'FAIL'} | {rule.reason} | {rule.source} |")
    return SECTION, lines
