"""The site: the ground outside, the yards for outdoor equipment, areas to keep clear, and buried routes.

A project's site.yaml says where each goes, by the building's edges and rooms, so everything here
moves when the building does. A route gives its two ends and what runs in it, side by side; this
module works out the path. Each service keeps its place and its space through every turn, so the
services in one route can't cross.

Files hold measurements only, never formulas. x, y and z are the building's (see coordination.py).
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

import solids
from project import first_problem, load_project
from rooms import SIDES, START
from units import amount, read_yaml

SITE_FILE = "site.yaml"                              # in the schedules folder
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Length = amount("length")
RISER = 0.3                                          # m a route stands up out of the floor
TOUCH = 1e-3                                         # m: closer than this counts as touching


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Gravel(Strict):
    """The ground everywhere outside, which trucks may drive on. It has no edge."""
    cover_under: Length = Field(ge=0)
    assumption: str = ""


class Area(Strict):
    """A rectangle beside the building: length along it, width away from it."""
    name: Name
    label: str = Field(min_length=1)
    side: str
    beside: str | None = None                        # a room it is centered on
    next_to: Name | None = None                      # or a yard on the same side
    toward: str | None = None                        # and which way from it
    apart: Length = Field(default=0.0, ge=0)         # the least space from it to any other yard, to drive between them
    length: Length = Field(gt=0)
    width: Length = Field(gt=0)
    assumption: str = ""

    @model_validator(mode="after")
    def _placed(self):
        """It is on one side, beside a room or next to a yard."""
        for name in (self.side, self.toward):
            if name is not None and name not in SIDES:
                raise ValueError(f"{self.name}: '{name}' is not an edge of the building ({', '.join(SIDES)})")
        if (self.beside is None) == (self.next_to is None):
            raise ValueError(f"{self.name}: give beside with a room, or next_to with a yard")
        if (self.next_to is None) != (self.toward is None):
            raise ValueError(f"{self.name}: next_to and toward go together")
        if self.toward and SIDES[self.toward][0] == SIDES[self.side][0]:
            raise ValueError(f"{self.name}: toward must run along {self.side}, not away from it")
        return self


NEEDED = "needed"                                    # a yard's length or width left to what stands in it


class Yard(Area):
    """Where outdoor equipment stands."""
    line_up: Length | None = None                    # how far along it the middle of its runs leaves it, filled in by fitting.py; none: halfway
    needed: list[str] = []                           # which of its sizes are, filled in here
    at_most: dict[Literal["length", "width"], Length] = {}     # how far it may go before another row goes behind the first
    from_building: Length = Field(ge=0)              # to its near edge
    clear_around: Length = Field(default=0.0, ge=0)
    walls: int = Field(default=0, ge=0, le=4)

    @model_validator(mode="before")
    @classmethod
    def _left_open(cls, data):
        """Give a size that says `needed` one to start from; fitting.py works out the real one."""
        if not isinstance(data, dict):
            return data
        sizes = [s for s in ("length", "width") if data.get(s) == NEEDED]
        return data | {s: START for s in sizes} | ({"needed": sizes} if sizes else {})


class KeepClear(Area):
    """Where nothing may stand, against the building."""


class Road(Strict):
    """A road round the building, for fire engines, along the sides it names."""
    name: Name
    label: str = Field(min_length=1)
    sides: list[Literal["outside_x0", "outside_x1", "outside_y0", "outside_y1"]] = Field(min_length=1, max_length=4)
    from_building: Length = Field(ge=0)              # to its near edge
    width: Length = Field(gt=0)
    assumption: str = ""


class Route(Strict):
    """Services buried side by side from a yard to a room."""
    name: Name
    start: Name = Field(alias="from")
    end: Name = Field(alias="to")
    enters: str
    from_building: Length = Field(ge=0)              # the least distance it keeps when it runs along the building
    inside: Length = Field(gt=0)
    side_by_side: list[str] = Field(min_length=1)
    working_space: Length = Field(default=0.0, ge=0)
    assumed_width: Length = Field(gt=0)
    assumption: str = ""


class Site(Strict):
    """site.yaml."""
    source: str = Field(min_length=1)
    gravel: Gravel | None = None
    yards: list[Yard] = []
    roads: list[Road] = []
    keep_clear: list[KeepClear] = []
    routes: list[Route] = []

    @model_validator(mode="after")
    def _names_agree(self):
        """Each name once, and every yard named is there, above the one that names it."""
        names = [a.name for a in [*self.yards, *self.roads, *self.keep_clear, *self.routes]]
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            raise ValueError(f"'{twice[0]}' is there twice")
        sides = {}
        for a in [*self.yards, *self.keep_clear]:
            if a.next_to and sides.get(a.next_to) != a.side:
                raise ValueError(f"{a.name}: next_to '{a.next_to}' must be a yard on {a.side}, listed above it")
            sides[a.name] = a.side
        for r in self.routes:
            yard = next((y for y in self.yards if y.name == r.start), None)
            if yard is None:
                raise ValueError(f"{r.name}: it starts from '{r.start}', which is not a yard")
            if r.enters not in SIDES:
                raise ValueError(f"{r.name}: '{r.enters}' is not an edge of the building ({', '.join(SIDES)})")
            if r.enters != yard.side and SIDES[r.enters][0] == SIDES[yard.side][0]:
                raise ValueError(f"{r.name}: {r.enters} is on the far side of the building from {r.start}; "
                                 f"enter by {yard.side} or an edge next to it")
            if len(set(r.side_by_side)) < len(r.side_by_side):
                raise ValueError(f"{r.name}: side_by_side has the same thing twice")
        return self


def load_site(path, rooms, template):
    """Read and check a site layout.

    Args:
        path: The file; None is returned when there isn't one.
        rooms: The building's room names.
        template: The project.Template, for the kinds of run a route can hold.

    Raises:
        ValueError: Naming the file and what is wrong with it.
    """
    if not Path(path).exists():
        return None
    try:
        site = Site.model_validate(read_yaml(path) or {})
    except ValidationError as e:
        raise ValueError(f"{Path(path).name}: {first_problem(e)}") from e
    for a, room in [*((a.name, a.beside) for a in [*site.yards, *site.keep_clear] if a.beside), *((r.name, r.end) for r in site.routes)]:
        if room not in rooms:
            raise ValueError(f"{Path(path).name}: {a}: '{room}' is not a room")
    for r in site.routes:
        for kind in r.side_by_side:
            if template.output_of(kind) is None:
                raise ValueError(f"{Path(path).name}: {r.name}: '{kind}' is not a kind under made_of in the template")
    return site


FUTURE_HALL = "future_data_hall"                     # the ground kept clear for the data hall to grow over
BEHIND_A_WALL = 1.0                                  # m: a room no farther than this from the building's edge has only its wall there


@dataclass(frozen=True)
class Rect:
    """A rectangle on the ground, in m."""
    x: float
    y: float
    dx: float
    dy: float

    def overlap(self, other):
        """How deep two rectangles overlap; 0 or less when they only touch or are apart."""
        return min(min(self.x + self.dx, other.x + other.dx) - max(self.x, other.x),
                   min(self.y + self.dy, other.y + other.dy) - max(self.y, other.y))

    def box(self, z, height):
        """As a box (x0, y0, z0, dx, dy, dz)."""
        return self.x, self.y, z, self.dx, self.dy, height


@dataclass(frozen=True)
class Lane:
    """One service in a route, with its path worked out."""
    kind: str
    wide: float
    points: list                                     # its centerline in plan: [(x, y), ...]


class SitePlan:
    """The site laid out round one building.

    Attributes:
        site: The Site.
        yards, clear: {name: Rect}.
        roads: {name: [Rect, ...]}, a strip for each side it runs along, each long enough to meet the next.
        building: The building's Rect.
    """

    def __init__(self, g, project=None):
        """Lay the site out.

        Args:
            g: The building's Graph, with its `site`.
            project: The Project whose ground level and cover to use; None for the graph's own.
        """
        self.site, self.g, self.project = g.site, g, project or g.project or load_project()
        self.hall = next((n for n, r in g.layout.rooms.items() if r.purpose == "racks"), None)
        grows = self.project.future.data_hall
        self.ground = self.project.value("ground_level")
        L, W = g.get("slab_length_m"), g.get("slab_width_m")
        self.building, self._extent = Rect(0.0, 0.0, L, W), {"x": L, "y": W}
        self.in_the_way = []                         # the rooms between the hall and the ground it is to grow over
        if self.hall and grows and grows.open_ground > 1:
            self._keep_ground(grows)
        self._spans = {}                             # {area: (its start along the building, its length)}
        self.yards = {}
        for y in self.site.yards:
            self.yards[y.name] = self._area(y, y.from_building)
        self.clear = {k.name: self._area(k, 0.0) for k in self.site.keep_clear}
        self.roads = {r.name: [self._strip(r, side) for side in r.sides] for r in self.site.roads}

    def _strip(self, road, side):
        """A road along one side of the building, as far as the corners of the ring it makes."""
        L, W, near, far = self._extent["x"], self._extent["y"], road.from_building, road.from_building + road.width
        axis, end = SIDES[side]
        at = (L + near if end else -far) if axis == "x" else (W + near if end else -far)
        if axis == "x":
            return Rect(at, -far, road.width, W + 2 * far)
        low, high = (near if f"outside_x{k}" in road.sides else far for k in (0, 1))                # the corners are the other strips'
        return Rect(-low, at, L + low + high, road.width)

    def farthest_wall(self):
        """The part of the outside walls farthest from a road, as a hose goes round the building: (how far in m, the side it is on); None without roads."""
        if not self.site.roads:
            return None
        L, W = self._extent["x"], self._extent["y"]
        ring = [("outside_y0", L), ("outside_x1", W), ("outside_y1", L), ("outside_x0", W)]                # the sides in the order they go round
        here = {side: min((r.from_building for r in self.site.roads if side in r.sides), default=None) for side, _ in ring}
        found = []
        for n, (side, long) in enumerate(ring):
            if here[side] is not None:
                found.append((here[side], side))
                continue
            def round_to(step):
                """From this side's end to the nearest side with a road, going one way."""
                far, k = 0.0, (n + step) % 4
                while here[ring[k][0]] is None:
                    far, k = far + ring[k][1], (k + step) % 4
                return far + here[ring[k][0]]
            a, b = round_to(-1), round_to(1)
            found.append(((a + b + long) / 2 if abs(a - b) <= long else min(a, b) + long, side))
        return max(found)

    def _keep_ground(self, grows):
        """Keep the ground clear that the hall is to grow over. Free floor on the way there is used first, so there may be none to keep.

        Args:
            grows: The project's HallGrowth.
        """
        g, (axis, end), hall = self.g, SIDES[grows.toward], self.room(self.hall)
        along, out = ("width", "length") if axis == "x" else ("length", "width")
        near, far = (hall.x, hall.x + hall.dx) if axis == "x" else (hall.y, hall.y + hall.dy)
        free = self._extent[axis] - far if end else near
        strip = Rect(far if end else 0.0, hall.y, free, hall.dy) if axis == "x" else Rect(hall.x, far if end else 0.0, hall.dx, free)
        self.in_the_way = [r.label for n, r in g.layout.rooms.items() if n != self.hall and self.room(n).overlap(strip) > TOUCH]
        more = (grows.open_ground - 1) * g.get(f"{self.hall}_{out}_m") - (0.0 if self.in_the_way or free <= BEHIND_A_WALL else free)
        if more > TOUCH:
            self.site = self.site.model_copy(update={"keep_clear": [*self.site.keep_clear, KeepClear.model_construct(
                name=FUTURE_HALL, label=f"Open ground for {g.layout.rooms[self.hall].label.lower()}", side=grows.toward, beside=self.hall, next_to=None, toward=None, apart=0.0,
                length=g.get(f"{self.hall}_{along}_m"), width=more)]})

    def _room_span(self, room, side):
        """Where a room starts and ends along one side of the building."""
        along = "y" if SIDES[side][0] == "x" else "x"
        return self.g.get(f"{room}_{along}_m"), self.g.get(f"{room}_{along}_end_m")

    def room(self, name):
        """A room's clear floor as a Rect."""
        return Rect(*(self.g.get(f"{name}_{k}_m") for k in ("x", "y", "length", "width")))

    def _point(self, side, out, along):
        """(x, y) of a point so far out from a side of the building, and so far along it."""
        axis, end = SIDES[side]
        across = self._extent[axis] + out if end else -out
        return (across, along) if axis == "x" else (along, across)

    def _area(self, a, out):
        """An area's Rect, its near edge `out` from the building."""
        if a.beside:
            lo, hi = self._room_span(a.beside, a.side)
            middle = getattr(a, "line_up", None)
            start = self._clear_of_others(a, (lo + hi) / 2 - (a.length / 2 if middle is None else middle))          # its runs go straight in, with no step sideways
        else:
            start, length = self._spans[a.next_to]
            start = start + length + a.apart if SIDES[a.toward][1] else start - a.apart - a.length
        self._spans[a.name] = (start, a.length)
        p, q = self._point(a.side, out, start), self._point(a.side, out + a.width, start + a.length)
        return Rect(min(p[0], q[0]), min(p[1], q[1]), abs(p[0] - q[0]), abs(p[1] - q[1]))

    def _clear_of_others(self, a, start):
        """Where an area beside a room starts along its side, slid along so a yard round the corner can grow without closing the gap."""
        axis = "y" if SIDES[a.side][0] == "x" else "x"
        for name, r in self.yards.items():
            other = next(y for y in self.site.yards if y.name == name)
            if SIDES[other.side][0] != axis or not a.apart:
                continue                             # on the same side or across the building
            edge = r.x if axis == "x" else r.y
            start = min(start, edge - a.apart - a.length) if SIDES[other.side][1] else max(start, edge + (r.dx if axis == "x" else r.dy) + a.apart)
        return start

    def _middle(self, route, half):
        """The middle of a route's trench in plan, from the yard's edge to where it comes up in the room."""
        yard = next(y for y in self.site.yards if y.name == route.start)
        start, length = self._spans[yard.name]
        lo, hi = self._room_span(route.end, route.enters)
        target = (lo + hi) / 2
        margin = min(half, length / 2)
        leave = lambda want: min(max(want, start + margin), start + length - margin)     # as near to it as the yard's edge allows
        between = route.from_building
        if route.enters == yard.side:
            at = leave(target)
            turns = [] if abs(at - target) < TOUCH else [self._point(yard.side, between, at), self._point(yard.side, between, target)]
            return [self._point(yard.side, yard.from_building, at), *turns, self._point(yard.side, -route.inside, target)]
        axis, end = SIDES[route.enters]
        level = leave(self._extent[axis] + between if end else -between)                  # it runs straight out, then turns in once
        out = -level if not end else level - self._extent[axis]
        return [self._point(yard.side, yard.from_building, level), self._point(route.enters, out, target),
                self._point(route.enters, -route.inside, target)]

    def lands(self, name):
        """The middle of where a route comes up through its room's floor: (x, y)."""
        return self._middle(next(r for r in self.site.routes if r.name == name), 0.0)[-1]

    def leaves(self, name):
        """Where a route leaves its yard, and the edge of the building its first service is nearer to: ((x, y), side).

        The middle of its services leaves there, or as near to it as they all fit along the yard's edge.
        """
        points = self._middle(next(r for r in self.site.routes if r.name == name), 0.0)[:2]
        (x, y), (u, v) = points[0], _beside(points, 1.0)[0]
        axis = "x" if abs(u - x) > 0.5 else "y"
        return points[0], f"outside_{axis}{int((u - x if axis == 'x' else v - y) > 0)}"

    def lanes(self, name, sent=None):
        """Each service in a route and its path: [Lane, ...].

        Args:
            name: The route's name.
            sent: [(kind, width in m), ...] as they lie, from the left going from the yard to the room. None for
                one of each kind the route may hold, at the assumed width.
        """
        route = next(r for r in self.site.routes if r.name == name)
        wide = [(k, route.assumed_width) for k in route.side_by_side] if sent is None else sent
        spaces = [max(route.working_space, self._apart(a), self._apart(b)) for (a, _), (b, _) in zip(wide, wide[1:])] + [0.0]
        whole = sum(w for _, w in wide) + sum(spaces)
        middle, lanes, edge = self._middle(route, whole / 2), [], whole / 2
        for (kind, w), space in zip(wide, spaces):
            lanes.append(Lane(kind, w, _beside(middle, edge - w / 2)))
            edge -= w + space
        return lanes

    def _apart(self, kind):
        """The least space a kind of buried run needs to any other, in m."""
        rule = self.project.template.buried.get(kind)
        return self.project.value(rule.apart) if rule and rule.apart else 0.0

    def cover_outside(self, rects):
        """The cover a buried run needs because trucks may drive over it, in m: 0 when it stays under the building."""
        inside = lambda r: min(r.x, r.y, self.building.dx - r.x - r.dx, self.building.dy - r.y - r.dy) >= -TOUCH
        return self.site.gravel.cover_under if self.site.gravel and not all(inside(r) for r in rects) else 0.0

    def depth(self, kind, points):
        """How deep a service's top has to be below the ground: its own cover, enough for trucks, and clear of the footing."""
        rule = self.project.template.buried.get(kind)
        own = self.project.value(rule.cover) if rule and rule.cover else 0.0
        legs = [Rect(min(a[0], b[0]), min(a[1], b[1]), abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in zip(points, points[1:])]
        return max(own, self.g.get("footing_depth_m") + self.ground, self.cover_outside(legs))

    def path(self, name, kind, high, sent=None, which=0, top=None, rises=True):
        """A service's centerline: along the trench, then up through the room's floor: [(x, y, z), ...].

        Args:
            name, sent: As for lanes().
            kind: The service.
            high: Its height in m.
            which: Which one, when there are several of the kind: 0 for the first.
            top: The height of its top, when its engineer gives it; None for as deep as it has to be.
            rises: False for one that stays under the floor, for a run of its own to go on from there.
        """
        lane = [l for l in self.lanes(name, sent) if l.kind == kind][which]
        z = (self.ground - self.depth(kind, lane.points) if top is None else top) - high / 2
        return [*((x, y, z) for x, y in lane.points), *([(*lane.points[-1], RISER)] if rises else [])]

    def boxes(self, sent=()):
        """What the drawing shows: {layer: [(x0, y0, z0, dx, dy, dz), ...]}.

        Args:
            sent: Kinds of run a design has sent, drawn from the design and so left out of the routes.
        """
        thin, z = 0.02, self.ground - 0.02
        routes = []
        for r in self.site.routes:
            for lane in self.lanes(r.name):
                if lane.kind not in sent:
                    routes += path_boxes(self.path(r.name, lane.kind, lane.wide), lane.wide, lane.wide)
        return {"yards": [r.box(z, thin) for r in self.yards.values()],
                "keep_clear": [r.box(z, thin * 1.5) for r in self.clear.values()], "routes": routes,
                "roads": [r.box(z, thin * 0.75) for strips in self.roads.values() for r in strips]}

    def problems(self):
        """What doesn't work about the layout itself, before anyone's equipment is in it: [text, ...]."""
        label = {a.name: a.label for a in [*self.site.yards, *self.site.keep_clear]}
        shown = lambda m: self.g.shown(m, "m")
        found = []
        if self.in_the_way:
            found.append(f"{self.g.layout.rooms[self.hall].label} can't grow toward {self.project.future.data_hall.toward}: {', '.join(self.in_the_way)} "
                         f"{'is' if len(self.in_the_way) == 1 else 'are'} in the way")
        areas = [*self.yards.items(), *self.clear.items()]
        for i, (a, r) in enumerate(areas):
            for b, s in areas[i + 1:]:
                if r.overlap(s) > TOUCH:
                    found.append(f"{label[a]} and {label[b]} overlap by {shown(r.overlap(s))}")
        for i, y in enumerate(self.site.yards):
            for z in self.site.yards[i + 1:]:
                r, s, want = self.yards[y.name], self.yards[z.name], max(y.apart, z.apart)
                gap = max(-min(r.x + r.dx, s.x + s.dx) + max(r.x, s.x), -min(r.y + r.dy, s.y + s.dy) + max(r.y, s.y))
                if 0 <= gap < want - TOUCH:
                    found.append(f"{y.label} and {z.label} are {shown(gap)} apart; they need {shown(want)} to drive between them")
            if min(y.length, y.width) <= 2 * y.clear_around:
                found.append(f"{y.label} has no room for equipment inside its {shown(y.clear_around)} of clear space")
        for road in self.site.roads:
            for name, r in self.yards.items():
                deep = max(r.overlap(s) for s in self.roads[road.name])
                if deep > TOUCH:
                    found.append(f"{label[name]} reaches {shown(deep)} into {road.label}")
            if road.width < self.project.value("fire_road_width") - TOUCH:
                found.append(f"{road.label} is {shown(road.width)} wide; it needs {shown(self.project.value('fire_road_width'))}")
        far = self.farthest_wall()
        if far and far[0] > self.project.value("fire_reach") + TOUCH:
            found.append(f"a fire engine can't come within {shown(self.project.value('fire_reach'))} of every outside wall: the one at {far[1]} is up to {shown(far[0])} away round the building")
        trenches = {}
        for r in self.site.routes:
            lanes = self.lanes(r.name)
            trenches[r.name] = [(l, _solids(self.path(r.name, l.kind, l.wide), l.wide)) for l in lanes]
            room = self.room(r.end)
            for l in lanes:
                x, y = l.points[-1]
                foot = Rect(x - l.wide / 2, y - l.wide / 2, l.wide, l.wide)
                if min(foot.x - room.x, foot.y - room.y, room.x + room.dx - foot.x - foot.dx, room.y + room.dy - foot.y - foot.dy) < -TOUCH:
                    found.append(f"{r.name}: {l.kind} comes up outside {self.g.layout.rooms[r.end].label}")
        names = list(trenches)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if any(solids.gap(p, q) < -TOUCH for _, ps in trenches[a] for _, qs in trenches[b] for p in ps for q in qs):
                    found.append(f"The {a} and {b} routes run into each other")
        return found


def path_boxes(points, wide, high):
    """A run's legs as upright boxes (x0, y0, z0, dx, dy, dz) for the drawing; each leg must be level or straight up."""
    found = []
    for a, b in zip(points, points[1:]):
        up = high / 2 if abs(a[2] - b[2]) < TOUCH else 0.0
        low = min(a[2], b[2]) - up
        found.append((min(a[0], b[0]) - wide / 2, min(a[1], b[1]) - wide / 2, low,
                      abs(a[0] - b[0]) + wide, abs(a[1] - b[1]) + wide, abs(a[2] - b[2]) + 2 * up))
    return found


def _solids(points, wide):
    """A square run's legs as solids."""
    legs = list(zip(points, points[1:]))
    return [solids.duct(p, q, wide, wide, before=wide / 2 * (i > 0), after=wide / 2 * (i < len(legs) - 1)) for i, (p, q) in enumerate(legs)]


def _beside(points, off):
    """A path beside another, `off` to its left, whose turns are all square: it stays the same distance away round every turn."""
    left = []
    for (x, y), (u, v) in zip(points, points[1:]):
        far = abs(u - x) + abs(v - y)
        left.append(((y - v) / far, (u - x) / far))
    shift = [left[0], *((a[0] + b[0], a[1] + b[1]) for a, b in zip(left, left[1:])), left[-1]]
    return [(x + off * n, y + off * m) for (x, y), (n, m) in zip(points, shift)]
