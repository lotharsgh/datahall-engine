"""The site: the gravel round the building, the yards for outdoor equipment, areas to keep clear, and buried routes.

schedules/site.yaml says where each goes, by the building's edges and rooms, so everything here
moves when the building does. A route gives its two ends and what runs in it, side by side; this
module works out the path. Each service keeps its place and its space through every turn, so the
services in one route can't cross.

Files hold measurements only, never formulas. x, y and z are the building's (see coordination.py).
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

import solids
from project import first_problem, load_project
from rooms import SIDES
from units import amount, read_yaml

SITE_FILE = "site.yaml"                              # in the schedules folder
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Length = amount("length")
RISER = 0.3                                          # m a route stands up out of the floor
TOUCH = 1e-3                                         # m: closer than this counts as touching


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Gravel(Strict):
    """Ground trucks can drive on, all the way round the building."""
    width: Length = Field(gt=0)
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
    apart: Length = Field(default=0.0, ge=0)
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


class Yard(Area):
    """Where outdoor equipment stands, beyond the gravel."""
    clear_around: Length = Field(default=0.0, ge=0)
    walls: int = Field(default=0, ge=0, le=4)


class KeepClear(Area):
    """Where nothing may stand, against the building."""
    cover_under: Length | None = Field(default=None, ge=0)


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
    """schedules/site.yaml."""
    source: str = Field(min_length=1)
    gravel: Gravel | None = None
    yards: list[Yard] = []
    keep_clear: list[KeepClear] = []
    routes: list[Route] = []

    @model_validator(mode="after")
    def _names_agree(self):
        """Each name once, and every yard named is there, above the one that names it."""
        names = [a.name for a in [*self.yards, *self.keep_clear, *self.routes]]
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
        gravel: The gravel's four strips; empty without any.
        building: The building's Rect.
    """

    def __init__(self, g, project=None):
        """Lay the site out.

        Args:
            g: The building's Graph, with its `site`.
            project: The Project whose ground level and cover to use; None for the graph's own.
        """
        self.site, self.g, self.project = g.site, g, project or g.project or load_project()
        self.ground = self.project.value("ground_level")
        L, W = g.get("slab_length_m"), g.get("slab_width_m")
        self.building, self._extent = Rect(0.0, 0.0, L, W), {"x": L, "y": W}
        beyond = self.site.gravel.width if self.site.gravel else 0.0
        self.gravel = [Rect(-beyond, -beyond, L + 2 * beyond, beyond), Rect(-beyond, W, L + 2 * beyond, beyond),
                       Rect(-beyond, 0.0, beyond, W), Rect(L, 0.0, beyond, W)] if beyond else []
        self._spans, self._beyond = {}, beyond       # {area: (its start along the building, its length)}
        self.yards = {y.name: self._area(y, beyond) for y in self.site.yards}
        self.clear = {k.name: self._area(k, 0.0) for k in self.site.keep_clear}

    def _room_span(self, room, side):
        """Where a room starts and ends along one side of the building."""
        along = "y" if SIDES[side][0] == "x" else "x"
        return self.g.get(f"{room}_{along}_m"), self.g.get(f"{room}_{along}_end_m")

    def _point(self, side, out, along):
        """(x, y) of a point so far out from a side of the building, and so far along it."""
        axis, end = SIDES[side]
        across = self._extent[axis] + out if end else -out
        return (across, along) if axis == "x" else (along, across)

    def _area(self, a, out):
        """An area's Rect, its near edge `out` from the building."""
        if a.beside:
            lo, hi = self._room_span(a.beside, a.side)
            start = (lo + hi - a.length) / 2
        else:
            start, length = self._spans[a.next_to]
            start = start + length + a.apart if SIDES[a.toward][1] else start - a.apart - a.length
        self._spans[a.name] = (start, a.length)
        p, q = self._point(a.side, out, start), self._point(a.side, out + a.width, start + a.length)
        return Rect(min(p[0], q[0]), min(p[1], q[1]), abs(p[0] - q[0]), abs(p[1] - q[1]))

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
            return [self._point(yard.side, self._beyond, at), *turns, self._point(yard.side, -route.inside, target)]
        axis, end = SIDES[route.enters]
        level = leave(self._extent[axis] + between if end else -between)                  # it runs straight out, then turns in once
        out = -level if not end else level - self._extent[axis]
        return [self._point(yard.side, self._beyond, level), self._point(route.enters, out, target),
                self._point(route.enters, -route.inside, target)]

    def lanes(self, name, widths=None):
        """Each service in a route and its path: [Lane, ...].

        Args:
            name: The route's name.
            widths: {kind: its width in m} for the ones whose size is known; the rest use the assumed width.
        """
        route = next(r for r in self.site.routes if r.name == name)
        wide = [(widths or {}).get(k, route.assumed_width) for k in route.side_by_side]
        whole = sum(wide) + route.working_space * (len(wide) - 1)
        middle, lanes, edge = self._middle(route, whole / 2), [], whole / 2
        for kind, w in zip(route.side_by_side, wide):
            lanes.append(Lane(kind, w, _beside(middle, edge - w / 2)))
            edge -= w + route.working_space
        return lanes

    def paved(self):
        """What a buried run passes under, and the cover it needs there: [(Rect, m), ...]."""
        return [(r, self.site.gravel.cover_under) for r in self.gravel] + [(self.clear[k.name], k.cover_under) for k in self.site.keep_clear if k.cover_under is not None]

    def depth(self, kind, points):
        """How deep a service's top has to be below the ground: its own cover, the gravel's, and clear of the footing."""
        rule = self.project.template.buried.get(kind)
        own = self.project.value(rule.cover) if rule and rule.cover else 0.0
        legs = [Rect(min(a[0], b[0]), min(a[1], b[1]), abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in zip(points, points[1:])]
        under = [cover for r, cover in self.paved() if any(leg.overlap(r) >= 0 for leg in legs)]
        return max(own, self.g.get("footing_depth_m") + self.ground, *under)

    def path(self, name, kind, wide, high, widths=None):
        """A service's centerline: along the trench, then up through the room's floor: [(x, y, z), ...]."""
        lane = next(l for l in self.lanes(name, {**(widths or {}), kind: wide}) if l.kind == kind)
        z = self.ground - self.depth(kind, lane.points) - high / 2
        return [*((x, y, z) for x, y in lane.points), (*lane.points[-1], RISER)]

    def boxes(self):
        """What the drawing shows: {layer: [(x0, y0, z0, dx, dy, dz), ...]}."""
        thin, z = 0.02, self.ground - 0.02
        routes = []
        for r in self.site.routes:
            for lane in self.lanes(r.name):
                half, deep = lane.wide / 2, self.ground - self.depth(lane.kind, lane.points)
                for a, b in zip(lane.points, lane.points[1:]):
                    routes.append((min(a[0], b[0]) - half, min(a[1], b[1]) - half, deep - lane.wide,
                                   abs(a[0] - b[0]) + lane.wide, abs(a[1] - b[1]) + lane.wide, lane.wide))
                x, y = lane.points[-1]
                routes.append((x - half, y - half, deep, lane.wide, lane.wide, RISER - deep))
        return {"gravel": [r.box(z, thin) for r in self.gravel], "yards": [r.box(z, thin) for r in self.yards.values()],
                "keep_clear": [r.box(z, thin * 1.5) for r in self.clear.values()], "routes": routes}

    def problems(self):
        """What doesn't work about the layout itself, before anyone's equipment is in it: [text, ...]."""
        label = {a.name: a.label for a in [*self.site.yards, *self.site.keep_clear]}
        shown = lambda m: self.g.shown(m, "m")
        found, areas = [], [*self.yards.items(), *self.clear.items()]
        for i, (a, r) in enumerate(areas):
            for b, s in areas[i + 1:]:
                if r.overlap(s) > TOUCH:
                    found.append(f"{label[a]} and {label[b]} overlap by {shown(r.overlap(s))}")
        for y in self.site.yards:
            hit = max((self.yards[y.name].overlap(r) for r in [*self.gravel, self.building]), default=0.0)
            if hit > TOUCH:
                found.append(f"{y.label} reaches {shown(hit)} into the gravel or the building")
            if min(y.length, y.width) <= 2 * y.clear_around:
                found.append(f"{y.label} has no room for equipment inside its {shown(y.clear_around)} of clear space")
        trenches = {}
        for r in self.site.routes:
            lanes = self.lanes(r.name)
            trenches[r.name] = [(l, _solids(self.path(r.name, l.kind, l.wide, l.wide), l.wide)) for l in lanes]
            room = Rect(*(self.g.get(f"{r.end}_{k}_m") for k in ("x", "y", "length", "width")))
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
