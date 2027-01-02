"""Join the disciplines' designs and check them against each other.

Each discipline's engine sends one YAML file in the same form: items (equipment, as boxes) and
runs (pipes, conduit and the like, along a path). This module reads and validates the files,
joins them, and finds what no single discipline can see in its own: a pipe through a duct bank,
equipment that nothing feeds, a run to something that isn't there.

A file holds plain measurements only, never a formula, because a file may come from someone
else: formulas run as code. x runs along the rack rows, y across them, both from the building's
corner. Equipment stands on the floor. A run gives the height of its top or its bottom in words,
such as "36 in below ground" or "10 ft above floor".

Run with:  python workflow.py [folder of designs]
"""
import math
import re
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator

import solids
from doorways import fronts, way_through
from pads import pads
from project import first_problem, load_project, load_schedules, load_template
from rooms import SIDES
from run_space import openings, pieces
from site_plan import Rect, SitePlan
from units import amount, read_amount, read_yaml
from view import design_values, footing_boxes, layout_boxes

DESIGNS_DIR = Path(__file__).parent / "designs"
BIGGEST = 512_000                                    # bytes in a design file
MOST = 3000                                          # items and runs in all: a public page shouldn't stall on one file
LEEWAY = 0.01                                        # kW: less than this short or over is rounding in someone's file
REACH = 0.15                                         # m: a run that stops further than this from what it serves doesn't reach it
TOUCH = 1e-3                                         # m: closer than this counts as touching, not as a clash


Length, Weight = amount("length"), amount("weight")
Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,39}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Supply(Strict):
    """What equipment gives or needs, or what a run carries."""
    power: amount("power") | None = Field(default=None, ge=0)
    cooling: amount("cooling") | None = Field(default=None, ge=0)

    def amounts(self):
        """{"power": kW, ...} for what is stated."""
        return {k: v for k, v in self.model_dump().items() if v is not None}


class Entry(Strict):
    """What items and runs share."""
    id: Name
    type: str
    source: str | None = Field(default=None, min_length=1)     # none: the file's
    assumption: str = ""
    note: Annotated[str, Field(max_length=200)] = ""   # for the schedules, such as "on vibration isolators"


@dataclass(frozen=True)
class Level:
    """A height as a design writes it: so far above or below the finished floor or the ground outside."""
    metres: float                                    # up is positive
    of: Literal["floor", "ground"]

    def written(self):
        """The height in words, as a design gives it."""
        return f"{abs(self.metres):.6f} m {'below' if self.metres < 0 else 'above'} {self.of}"

    def z(self, ground):
        """Its height above the finished floor, in m, with the ground at `ground`."""
        return self.metres + (ground if self.of == "ground" else 0.0)


def _level(value):
    """Read "36 in below ground", "10 ft above floor" or "0 in above floor" as a Level."""
    found = re.fullmatch(r"\s*(\S+\s*[A-Za-z]+)\s+(above|below)\s+(floor|ground)\s*", value) if isinstance(value, str) else None
    if not found:
        raise ValueError(f"can't read '{str(value)[:40]}' as a height; write it like 36 in below ground, or 10 ft above floor")
    metres = read_amount(found[1], "length")
    if metres < 0:
        raise ValueError(f"'{str(value)[:40]}': leave out the minus sign; above or below says which way")
    return Level(-metres if found[2] == "below" else metres, found[3])


Height = Annotated[Level, BeforeValidator(lambda v: v if isinstance(v, Level) else _level(v))]


class Position(Strict):
    """Where an item's low corner is."""
    x: Length                                        # along the rack rows, from the building's corner
    y: Length                                        # across them


class Size(Strict):
    """An item's size."""
    length: Length = Field(gt=0)                     # along x
    width: Length = Field(gt=0)                      # along y
    height: Length = Field(gt=0)


class Front(Strict):
    """The side equipment is worked on from, and the clear floor that takes."""
    side: Literal["x0", "x1", "y0", "y1"]            # its low or high side along x or y
    space: Length = Field(gt=0)


class Item(Entry):
    """One piece of equipment, as an upright box."""
    position: Position
    size: Size
    bottom: Height = Level(0.0, "floor")             # its underside: on the floor unless it says otherwise
    room: str | None = None                          # the room or yard it must stand in
    weight: Weight | None = Field(default=None, ge=0)
    clearance: Length = Field(default=0.0, ge=0)     # working space on every side
    front: Front | None = None                       # nothing else may stand here, and no wall
    headroom: Length = Field(default=0.0, ge=0)      # clear above it, but for its own pipes and cables
    gives: Supply = Supply()
    needs: Supply = Supply()
    model: Annotated[str, Field(max_length=100)] = ""  # its maker's name for it, such as "Trane TCAA220"
    keeps_running: bool = False                      # may not stop when the utility is lost, so it is fed from a UPS
    count: int = Field(default=1, ge=1, le=100)      # how many units this box holds side by side, such as a lineup of cabinets
    lasts: Annotated[float, Field(gt=0)] | None = None                # minutes: how long a battery carries its load
    ready_in: Annotated[float, Field(gt=0)] | None = None             # minutes: how long the batteries wait for a generator, with every try it makes to start
    part_of: str | None = None                       # the unit this belongs to, such as the tank under a generator: it may be in that one's working space
    spare: bool = False                              # stands by: there in case another one fails, and not part of the load

    def corner(self, ground=0.0):
        """Its low corner (x, y, z) in m."""
        return self.position.x, self.position.y, self.bottom.z(ground)

    def sides(self):
        """Its (length, width, height) in m."""
        return self.size.length, self.size.width, self.size.height

    def solids(self, ground=0.0):
        """Its box."""
        return [solids.box(*self.corner(ground), *self.sides())]


class PathPoint(Strict):
    """A point on a run's centerline in plan, with a height of its own where the run rises or falls."""
    x: Length
    y: Length
    top: Height | None = None
    bottom: Height | None = None


class Run(Entry):
    """A pipe, conduit or the like along a path."""
    start: Name = Field(alias="from")                # an item, another run or a room
    end: Name = Field(alias="to")
    diameter: Length | None = Field(default=None, gt=0)          # outside, for a round one
    width: Length | None = Field(default=None, gt=0)             # for a rectangular one, with its height
    height: Length | None = Field(default=None, gt=0)
    route: str | None = None                         # a route in the site layout, which gives the path and the depth; top puts it deeper
    comes_up: bool = True                            # one on a route comes up through the floor; False leaves it there, for another run to go on
    top: Height | None = None                        # of the whole run, except where a point gives its own
    bottom: Height | None = None
    path: list[PathPoint] = Field(default=[], max_length=200)
    carries: Supply = Supply()

    @model_validator(mode="after")
    def _real(self):
        """It has one size, one height everywhere, and every leg goes somewhere."""
        given = [n for n in ("diameter", "width", "height") if getattr(self, n) is not None]
        if given not in (["diameter"], ["width", "height"]):
            raise ValueError("give diameter for a round one, or width and height")
        if self.route:
            if self.path or self.bottom is not None:
                raise ValueError("route gives the path and the least depth, so leave out path and bottom; give top to go deeper")
            return self
        if not self.comes_up:
            raise ValueError("comes_up is for a run on a route of the site layout")
        if len(self.path) < 2:
            raise ValueError("give a route from the site layout, or a path of two points or more")
        if self.top is not None and self.bottom is not None:
            raise ValueError("give top or bottom, not both; the other follows from the size")
        for i, p in enumerate(self.path, 1):
            if p.top is not None and p.bottom is not None:
                raise ValueError(f"point {i} of the path has both top and bottom; give one")
            if all(h is None for h in (p.top, p.bottom, self.top, self.bottom)):
                raise ValueError("say how high it runs: top or bottom, such as 36 in below ground")
        points = self.points()
        if any(sum((a - b) ** 2 for a, b in zip(p, q)) < 1e-6 for p, q in zip(points, points[1:])):
            raise ValueError("the path has the same point twice in a row")
        return self

    @property
    def rises(self):
        """True when its last leg is a route's, up through the floor."""
        return self.route is not None and self.comes_up

    @property
    def high(self):
        """Its size from bottom to top, in m."""
        return self.diameter or self.height

    @property
    def wide(self):
        """Its size across, in m."""
        return self.diameter or self.width

    def points(self, ground=0.0):
        """Its centerline as the design writes it: [(x, y, z), ...] in m; empty when a route gives it."""
        found = []
        for p in self.path:
            top, bottom = (p.top, p.bottom) if p.top or p.bottom else (self.top, self.bottom)
            found.append((p.x, p.y, top.z(ground) - self.high / 2 if top else bottom.z(ground) + self.high / 2))
        return found

    def solids(self, points):
        """Its legs along a centerline, one after the other."""
        legs = list(zip(points, points[1:]))
        if self.diameter:
            return [solids.pipe(p, q, self.diameter) for p, q in legs]
        ways = [tuple(b - a for a, b in zip(p, q)) for p, q in legs]
        up = [math.hypot(w[0], w[1]) < 1e-9 for w in ways]
        corner = lambda i: (self.height if up[i] or up[i + 1] else self.width) / 2 if 0 <= i < len(legs) - 1 else 0.0      # what fills the bend after leg i
        beside = lambda i: next((ways[k] for k in (i - 1, i + 1) if 0 <= k < len(legs) and not up[k]), None) if up[i] else None
        return [solids.duct(p, q, self.width, self.height, before=corner(i - 1), after=corner(i), turned=beside(i)) for i, (p, q) in enumerate(legs)]


class Feed(Strict):
    """What feeds what, as on a one-line diagram, whether or not its path is drawn yet."""
    start: Name = Field(alias="from")                # an item or a run
    end: Name = Field(alias="to")                    # an item or a room
    power: amount("power") | None = Field(default=None, ge=0)
    cooling: amount("cooling") | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _something(self):
        """It carries one thing or the other."""
        if (self.power is None) == (self.cooling is None):
            raise ValueError("give power or cooling")
        return self


class Space(Strict):
    """The least room a discipline's equipment needs in a yard or a room."""
    place: str = Field(min_length=1, max_length=100)
    length: Length = Field(gt=0)                     # as the layout and the site give them: a room's along x, a yard's along the building
    width: Length = Field(gt=0)                      # along y, or away from the building
    height: Length | None = Field(default=None, gt=0)
    later_length: Length | None = Field(default=None, gt=0)      # when the project has grown
    later_width: Length | None = Field(default=None, gt=0)
    runs_leave: Length | None = Field(default=None, gt=0)          # of a yard: how far along it, from its low end, the middle of its buried runs leaves it
    why: Annotated[str, Field(max_length=300)] = ""


class Later(Strict):
    """More buried runs a grown project will need, which could go in the ground now."""
    kind: Literal["pipes", "duct banks"]
    more: int = Field(gt=0)
    like: Annotated[list[str], Field(max_length=200)] = []           # today's runs that these will lie under, on a route of the site layout
    note: Annotated[str, Field(max_length=200)] = ""


class Design(Strict):
    """One discipline's file."""
    discipline: Name
    source: str = Field(min_length=1)                # who or what made it, for every number that doesn't say otherwise
    assumption: str = ""
    status: Literal["preliminary", "confirmed"] = "preliminary"
    made_from: Annotated[str, Field(max_length=300)] | None = None      # the `version` of the inputs file it was made from
    problems: Annotated[list[Annotated[str, Field(min_length=1, max_length=400)]], Field(max_length=50)] = []      # what its engine could not work out, and why
    left_out: Annotated[list[Annotated[str, Field(min_length=1, max_length=400)]], Field(max_length=50)] = []      # what it didn't draw because it doesn't fit, and why: a failure
    unsettled: Annotated[list[Annotated[str, Field(min_length=1, max_length=400)]], Field(max_length=50)] = []     # what it leaves open, and what that waits for
    space: Annotated[list[Space], Field(max_length=50)] = []         # what it needs of each place
    later: Annotated[list[Later], Field(max_length=10)] = []         # what growth adds to what is buried
    not_needed: dict[str, str] = {}                  # {something the template says it sends: why this project has none}
    items: list[Item] = []
    runs: list[Run] = []
    feeds: Annotated[list[Feed], Field(max_length=2 * MOST)] = []
    schedules: dict[str, list[dict]] = {}            # {schedule: its rows}, for the schedules whose rows it sends

    def as_sent(self):
        """The design as plain data in the shared form, as a file holds it; what it doesn't say is left out."""
        def plain(x):
            """Lists, dicts and values, with a height in words again."""
            if isinstance(x, dict):
                return Level(**x).written() if x.keys() == {"metres", "of"} else {k: plain(v) for k, v in x.items()}
            return [plain(v) for v in x] if isinstance(x, (list, tuple)) else x
        return plain(self.model_dump(by_alias=True, exclude_unset=True))


def _rows(rows, template):
    """A sent schedule's rows with every value read as its column says; raises ValueError for the first that is wrong."""
    columns, read = {c.name: c for c in template.columns}, []
    for i, row in enumerate(rows, 1):
        for name in row:
            if name not in columns:
                raise ValueError(f"row {i}: '{str(name)[:40]}' is not one of its columns ({', '.join(columns)})")
        missing = [n for n, c in columns.items() if c.required and row.get(n) is None]
        if missing:
            raise ValueError(f"row {i}: still needed: {', '.join(missing)}")
        try:
            read.append({n: read_amount(v, columns[n].is_) for n, v in row.items() if v is not None})
        except ValueError as e:
            raise ValueError(f"row {i}: {e}") from e
    return read


def read_design(data, name, template=None, schedules=None):
    """Validate one discipline's design against the template.

    Args:
        data: The file as plain data, as units.read_yaml() gives it.
        name: What to call the file in an error.
        template: The project.Template it follows; None for the one in templates/.
        schedules: {name: ScheduleTemplate}; None for the ones in templates/schedules/.

    Returns:
        A Design.

    Raises:
        ValueError: Naming the file, the entry and what is wrong with it.
    """
    if not isinstance(data, dict):
        raise ValueError(f"{name}: not a design; it needs discipline, source, items and runs")
    try:
        design = Design.model_validate(data)
    except ValidationError as e:
        loc, entry = e.errors()[0]["loc"], ""
        if len(loc) > 1 and loc[0] in ("items", "runs") and isinstance(data[loc[0]][loc[1]], dict):
            entry = f"{str(data[loc[0]][loc[1]].get('id', ''))[:40]}: "
        raise ValueError(f"{name}: {entry}{first_problem(e)}") from e
    template = template or load_template()
    schedules = load_schedules() if schedules is None else schedules
    if design.discipline not in template.disciplines:
        raise ValueError(f"{name}: '{design.discipline}' is not a discipline in the template ({', '.join(template.disciplines)})")
    does = template.disciplines[design.discipline]
    kinds = [k for output in does.sends for k in template.made_of.get(output, [])]
    for entry in [*design.items, *design.runs]:
        if entry.type not in kinds:
            raise ValueError(f"{name}: {entry.id}: '{entry.type[:40]}' is not something {design.discipline} sends ({', '.join(kinds)})")
    for output in design.not_needed:
        if output not in does.sends and output not in does.schedules:
            raise ValueError(f"{name}: not_needed: '{output[:40]}' is not something {design.discipline} sends")
    for what, rows in design.schedules.items():
        if what not in does.schedules:
            raise ValueError(f"{name}: '{what[:40]}' is not a schedule {design.discipline} sends ({', '.join(does.schedules) or 'none'})")
        try:
            design.schedules[what] = _rows(rows, schedules[what])
        except ValueError as e:
            raise ValueError(f"{name}: {what} schedule: {e}") from e
    return design


def parse_design(data, name, template=None):
    """Read a design file that came from someone else, such as one uploaded to the studio.

    Args:
        data: The file's bytes.
        name: What to call it in an error.
        template: The project.Template it follows; None for the one in templates/.

    Returns:
        A Design.

    Raises:
        ValueError: If it is too big, isn't plain YAML, or isn't a design. Anchors and aliases are refused:
            a small file can use them to stand for an enormous one.
    """
    if len(data) > BIGGEST:
        raise ValueError(f"{name}: the file is over {BIGGEST // 1000} kB")
    try:
        text = data.decode("utf-8")
        if any(isinstance(t, (yaml.AnchorToken, yaml.AliasToken)) for t in yaml.scan(text)):
            raise ValueError(f"{name}: it uses YAML anchors (& and *); write each value out")
        plain = yaml.safe_load(text)
    except (yaml.YAMLError, UnicodeDecodeError, RecursionError) as e:
        raise ValueError(f"{name}: not a YAML file: {str(e).splitlines()[0] if str(e) else 'nested too deeply'}") from e
    return read_design(plain, name, template)


def load_designs(folder=DESIGNS_DIR, template=None):
    """Read every design in a folder: {file name: Design}, in name order; empty when there is no folder."""
    return {p.name: read_design(read_yaml(p), p.name, template) for p in sorted(Path(folder).glob("*.yaml"))}


@dataclass(frozen=True)
class Finding:
    """One thing wrong with the joined designs."""
    check: Literal["clash", "too close", "too shallow", "too high", "out of its layer", "no room to turn", "through a ceiling", "below the ceiling", "outside its room", "in the way", "under equipment", "blocks a door", "no way through", "outside its yard", "no such end", "doesn't reach", "not supplied", "overloaded", "not worked out", "no access", "no room to grow", "no cooling", "no backup power", "too many bends", "needless bends", "not drawn"]
    ids: tuple                                       # what is involved, most to blame first
    disciplines: tuple                               # whose they are
    message: str
    at: tuple | None = None                          # where, in m


class Joined:
    """Every discipline's design in one model, with the building when there is one.

    Attributes:
        designs: The designs joined.
        entries: {id: Item or Run} from all the files.
        owner: {id: the discipline it came from}.
        stubs: {id} of the runs laid now for later, which the platform draws from what the engines say growth adds.
    """

    def __init__(self, designs, g=None, project=None):
        """Join designs.

        Args:
            designs: Design objects.
            g: The building's Graph, for its rooms and footings; None checks the designs alone.
            project: The Project whose ground level and distances they keep to; None for the building's own.

        Raises:
            ValueError: If two entries have the same id, or there are too many.
        """
        self.g, self.entries, self.owner = g, {}, {}
        self.project = project or (g.project if g else None) or load_project()
        self.ground = self.project.value("ground_level")
        self.designs = list(designs)
        for d in self.designs:
            for entry in [*d.items, *d.runs]:
                if entry.id in self.entries:
                    raise ValueError(f"{entry.id} is in the {self.owner[entry.id]} design and again in the {d.discipline} one: "
                                     "give each its own id")
                self.entries[entry.id], self.owner[entry.id] = entry, d.discipline
        if len(self.entries) > MOST:
            raise ValueError(f"the designs hold {len(self.entries)} items and runs; the most is {MOST}")
        self.items = [e for e in self.entries.values() if isinstance(e, Item)]
        self.runs = [e for e in self.entries.values() if isinstance(e, Run)]
        self.feeds = [f for d in self.designs for f in d.feeds]
        self.rooms = dict(g.layout.rooms) if g is not None and g.layout else {}
        self.racks = next((n for n, r in self.rooms.items() if r.purpose == "racks"), None)      # the room the racks stand in
        self.plan = SitePlan(g, self.project) if g is not None and g.site else None
        senders = {d.discipline for d in self.designs}
        self._serving = {}                           # {unit: the runs that serve it}, as _piping() finds them
        self.settled = {kind for output, kinds in self.project.template.made_of.items() for kind in kinds      # what isn't here now isn't coming, so
                        if self.project.template.sender(output) in senders}                                    # its place in a route isn't kept
        self.points = {r.id: self._points(r) for r in self.runs}
        self.stubs = set()
        self._stub_in()
        if len(self.entries) > MOST or sum(len(p) for p in self.points.values()) > 2 * MOST:
            raise ValueError(f"there are more than {MOST} items and runs, those laid for later included, or more than {2 * MOST} points along the runs")
        self.room_of = {room: Rect(*(g.get(f"{room}_{k}_m") for k in ("x", "y", "length", "width"))) for room in self.rooms}
        foot = lambda i: Rect(i.position.x, i.position.y, i.size.length, i.size.width)
        self.pads = pads([(i.id, i.room, foot(i), i.bottom.z(self.ground)) for i in self.items], self.room_of,
                         self.project.value("pad_edge"), self.project.value("pad_join"))
        self.pieces = {r.id: pieces(self.points[r.id], r.wide, r.high) for r in self.runs}
        self.solids = {k: e.solids(self.points[k]) if isinstance(e, Run) else e.solids(self.ground) for k, e in self.entries.items()}

    def _stub_in(self):
        """Lay the runs a project puts in the ground now for its growth: under today's on the same route, one tier for each time it takes them all, and capped below the floor."""
        for d in self.designs:
            for l in d.later:
                like = [self.entries[k] for k in l.like if k in self.entries and getattr(self.entries[k], "route", None) and k in self.points]
                if l.kind not in self.project.future.stubbed_in or not like:
                    continue
                for n in range(min(l.more, MOST)):
                    r, tier = like[n % len(like)], n // len(like) + 1
                    route = next(x for x in self.plan.site.routes if x.name == r.route)
                    down = tier * (max(o.high for o in like) + max(self.buried_rule(r.type, "apart") or 0.0, route.working_space or 0.0))
                    points = [(x, y, z - down) for x, y, z in (self.points[r.id][:-1] if r.rises else self.points[r.id])]
                    stub = r.model_copy(update={"id": f"{r.id}-LATER{f'-{tier}' if tier > 1 else ''}", "route": None, "start": route.start, "end": route.end, "carries": Supply(),
                                                "note": "laid now for later, and capped", "assumption": ""})
                    if stub.id not in self.entries:
                        self.entries[stub.id], self.owner[stub.id], self.points[stub.id] = stub, d.discipline, points
                        self.runs.append(stub)
                        self.stubs.add(stub.id)

    def _points(self, run):
        """A run's centerline in m, from its own path or worked out from its route.

        Raises:
            ValueError: If the site layout has no such route, or no place in it for this run.
        """
        if run.route is None:
            return run.points(self.ground)
        routes = {r.name: r for r in self.plan.site.routes} if self.plan else {}
        if run.route not in routes:
            raise ValueError(f"{run.id}: there is no route '{run.route[:40]}' in the site layout ({', '.join(routes) or 'it has none'})")
        if run.type not in routes[run.route].side_by_side:
            raise ValueError(f"{run.id}: the {run.route} route has no place for a {run.type} ({', '.join(routes[run.route].side_by_side)})")
        # Each discipline's runs lie together in the order it sent them; a kind still to come keeps the assumed width.
        kinds, lie = routes[run.route].side_by_side, []
        sent = [r for r in self.runs if r.route == run.route and r.type in kinds]
        for kind in kinds:
            whose = {self.owner[r.id] for r in sent if r.type == kind} - {self.owner[r.id] for r in lie if isinstance(r, Run)}
            lie += [r for r in sent if self.owner[r.id] in whose]
            if kind not in self.settled and not any(r.type == kind for r in sent):
                lie.append(kind)
        which = next(n for n, r in enumerate([r for r in lie if isinstance(r, Run) and r.type == run.type]) if r is run)
        return self.plan.path(run.route, run.type, run.high, [(r.type, r.wide) if isinstance(r, Run) else (r, routes[run.route].assumed_width) for r in lie], which,
                              run.top.z(self.ground) if run.top else None, run.comes_up)

    def shown(self, metres):
        """A length as the settings show it, or in metres without a building."""
        return self.g.shown(metres, "m") if self.g is not None else f"{metres:.2f} m"

    def label(self, key):
        """What something is called in words, such as "DB-1 (duct bank)"."""
        if key in self.entries:
            return f"{key} ({self.entries[key].type})"
        yards = {y.name: y.label for y in self.plan.site.yards} if self.plan else {}
        return self.rooms[key].label if key in self.rooms else yards.get(key, key)

    def finding(self, check, ids, message, at=None):
        """A Finding with its disciplines filled in."""
        owners = dict.fromkeys(self.owner.get(i, "structural" if i == FOOTING else "architectural") for i in ids)
        return Finding(check, tuple(ids), tuple(owners), message, at)

    def findings(self):
        """Everything wrong, clashes first: [Finding, ...]. Worked out once, for the building as it is the first time."""
        return list(self._findings)

    @cached_property
    def _findings(self):
        return [*self._left_out(), *self._told(), *self._space(), *self._racks(), *self._cover(), *self._under(), *self._rooms(), *self._access(), *self._overhead(), *self._doors(), *self._site(), *self._ends(), *self._reaches(), *self._supply(), *self._future(), *self._outage()[0], *self._bends(), *self._sidesteps()]

    def to_settle(self):
        """What may be wrong, and can't be judged until someone gives a number: [Finding, ...]."""
        return [*(Finding("not worked out", (), (d.discipline,), text) for d in self.designs for text in d.unsettled), *self._outage()[1]]

    def bends(self, run):
        """A run's bends added up, in quarters of a turn."""
        legs, total = [tuple(b - a for a, b in zip(p, q)) for p, q in zip(self.points[run.id], self.points[run.id][1:])], 0.0
        for one, other in zip(legs, legs[1:]):
            whole = math.hypot(*one) * math.hypot(*other)
            total += math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(one, other)) / whole))) if whole else 0.0
        return total / (math.pi / 2)

    def _bends(self):
        """The runs with more bends than wire can be pulled through."""
        pulled = self.project.template.pulled
        if not pulled.kinds:
            return []
        most = self.project.value(pulled.most)
        return [self.finding("too many bends", (r.id,), f"{self.label(r.id)} has {360 * n / 4:.0f} degrees of bends and may have {360 * most / 4:.0f} between places to pull wire from: put a pull box in it", self.points[r.id][0])
                for r in self.runs if r.type in pulled.kinds for n in [self.bends(r)] if n > most + 0.01]

    def _sidesteps(self):
        """The buried runs that move over a little with two square turns, where lining up what they join would save both."""
        straight, found = self.project.template.straight, []
        if not straight.kinds:
            return found
        least = self.project.value(straight.less_than)
        for r in (r for r in self.runs if r.type in straight.kinds):
            points = self.points[r.id]
            legs = [tuple(b - a for a, b in zip(p, q)) for p, q in zip(points, points[1:])]
            for n, (into, over, on) in enumerate(zip(legs, legs[1:], legs[2:])):
                wide, before, after = (math.hypot(*leg) for leg in (over, into, on))
                if max(p[2] for p in points[n:n + 4]) > self.ground or not TOUCH < wide < least or min(before, after) < TOUCH or any(abs(leg[2]) > 0.1 * math.hypot(*leg) for leg in (into, over, on)):
                    continue
                dot = lambda a, b: sum(x * y for x, y in zip(a, b))
                if dot(into, on) > 0.99 * before * after and abs(dot(into, over)) < 0.1 * before * wide:
                    found.append(self.finding("needless bends", (r.id,), f"{self.label(r.id)} moves over {self.shown(wide)} with two 90s; line up what it joins and it runs straight", points[n + 1]))
        return found

    def _outage(self):
        """Whether the racks are cooled while the batteries carry them: (what is wrong, what can't be judged yet)."""
        given, kinds = self.project.given, self.project.template.outage
        if self.g is None or self.racks is None or self.waiting_for("power") or self.waiting_for("cooling"):
            return [], []
        on, new = set(), {i.id for i in self.items if i.type in kinds.on_batteries}
        if not any(f.start in new and f.end == self.racks for f in self.feeds):
            return [], []                            # nothing carries the racks either
        while new:                                   # all that is fed from a battery, at any remove
            on |= new
            new = {f.end for f in self.feeds if f.power and f.start in on} - on
        stops = [self.finding("no backup power", (i.id,), f"{self.label(i.id)} may not stop when the utility is lost, and no UPS feeds it") for i in self.items if i.keeps_running and i.id not in on]
        off = [i for i in self.items if i.type in kinds.cools and not i.spare and i.needs.power and i.id not in on]
        minutes = lambda t: f"{float(f'{t:.2g}') if t < 10 else round(t):g} minute{'s' * (t != 1)}"
        carried, waited = [i.lasts for i in self.items if i.lasts], [(i.ready_in, i.id) for i in self.items if i.ready_in]
        if carried and waited and min(carried) < max(waited)[0] - 0.01:
            stops.append(self.finding("no backup power", (max(waited)[1],), f"batteries carry the racks for {minutes(min(carried))}, and {self.label(max(waited)[1])} may take {minutes(max(waited)[0])} to start and take over"))
        if not off:
            return stops, []
        lasts, bear, why = min(carried, default=self.g.get("battery_run_time")), given.get("racks_without_cooling"), given.get("battery_for")
        gap = lasts if why == "controlled shutdown" else given.get("cooling_back")
        counts = {}
        for i in off:
            counts[i.type] = counts.get(i.type, 0) + 1
        many = ", ".join(f"{n} {kind}{'s' * (n > 1)}" for kind, n in counts.items())
        told = f"when the utility is lost, batteries carry the racks for {minutes(lasts)}, but {many} aren't on batteries and stop"
        ids = [*(i.id for i in off), next(i.id for i in self.items if i.type in kinds.on_batteries)]
        if gap is not None and bear is not None:
            return stops + ([self.finding("no cooling", ids, f"{told}: no cooling for {minutes(gap)}, and the racks can go {minutes(bear)} without")] if gap > bear else []), []
        wants = ["what the battery time is for (battery_for)"] if why is None else []
        wants += ["how long until the cooling is back (cooling_back)"] if gap is None and why != "controlled shutdown" else []
        wants += ["how long the racks can run without cooling (racks_without_cooling)"] if bear is None else []
        return stops, [self.finding("no cooling", ids, f"{told}. The project has yet to say {' and '.join(wants)}")]

    def grown_yards(self):
        """{yard: the Rect it takes when it has grown, away from the building and along it} for the yards whose engines say."""
        if not self.plan:
            return {}
        found, yards = {}, {y.name: y for y in self.plan.site.yards}
        for d in self.designs:
            for s in d.space:
                if s.place in yards:
                    r, (axis, far) = self.plan.yards[s.place], SIDES[yards[s.place].side]
                    long, out = (r.dy, r.dx) if axis == "x" else (r.dx, r.dy)
                    along, away = max(long, s.later_length or 0.0), max(out, s.later_width or 0.0)
                    x, y = (r.x, r.y) if far else (r.x - (away - out), r.y) if axis == "x" else (r.x, r.y - (away - out))
                    found[s.place] = Rect(x, y, away, along) if axis == "x" else Rect(x, y, along, away)
        return found

    def _future(self):
        """What stops the project growing the way it says it will."""
        future, found = self.project.future, []
        if not future.power_and_cooling:
            return []
        times = f"{future.power:g} times the power"
        if future.power_and_cooling.how == "built now":
            places = {n: (self.g.get(f"{n}_length_m"), self.g.get(f"{n}_width_m")) for n in self.rooms}
            places |= {y.name: (y.length, y.width) for y in self.plan.site.yards} if self.plan else {}
            for d in self.designs:
                for s in d.space:
                    has, need = places.get(s.place), (s.later_length or s.length, s.later_width or s.width)
                    if has and any(n > h + ENOUGH for h, n in zip(has, need)):
                        found.append(self.finding("no room to grow", (s.place,), f"{self.label(s.place)} is to be full size now: {times} needs {self.shown(need[0])} x "
                                                                                f"{self.shown(need[1])} and it is {self.shown(has[0])} x {self.shown(has[1])}"))
            return found
        grown = self.grown_yards()
        others = {"the building": self.plan.building} | {k.label: self.plan.clear[k.name] for k in self.plan.site.keep_clear} if grown else {}
        for n, (a, r) in enumerate(grown.items()):
            near = others | {self.label(b): s for b, s in [*grown.items()][n + 1:]} | {self.label(b): s for b, s in self.plan.yards.items() if b not in grown}
            for what, s in near.items():
                if r.overlap(s) > TOUCH:
                    found.append(self.finding("no room to grow", (a,), f"{self.label(a)} grows into {what} by {self.shown(r.overlap(s))} at {times}", (r.x, r.y, self.ground)))
        return found

    def _left_out(self):
        """What the drawing leaves out: phases of the Master Plan, and what an engine had no room or height for."""
        plan = self.project.plan
        missing = plan.not_drawn(self.g.get("it_load_kw") if self.g is not None else self.project.given["it_load"]) if plan else ""
        return ([Finding("not drawn", (), ("project",), missing)] if missing else []) + [
            Finding("not drawn", (), (d.discipline,), text) for d in self.designs for text in d.left_out]

    def _told(self):
        """What the disciplines' own engines say they could not do."""
        return [Finding("not worked out", (), (d.discipline,), f"{d.discipline}: {text}") for d in self.designs for text in d.problems]

    def fronts(self):
        """The clear floor in front of what is worked on from one side: {id: ([x, y] of its low corner, [x, y] of its high one)}."""
        found = {}
        for item in (i for i in self.items if i.front):
            (x, y, _), (dx, dy, _), space = item.corner(self.ground), item.sides(), item.front.space
            low, high = [x, y], [x + dx, y + dy]
            axis, far = "xy".index(item.front.side[0]), item.front.side[1] == "1"
            low[axis], high[axis] = (high[axis], high[axis] + space) if far else (low[axis] - space, low[axis])
            found[item.id] = low, high
        return found

    def _access(self):
        """Equipment that can't be worked on: something stands in front of it, or a wall does."""
        found = []
        for key, (low, high) in self.fronts().items():
            item = self.entries[key]
            (x, y, _), space, axis, far = item.corner(self.ground), item.front.space, "xy".index(item.front.side[0]), item.front.side[1] == "1"
            wants = f"{self.label(item.id)} needs {self.shown(space)} clear in front of it, to work on it"
            for other in self.items:
                if other is item or other.room != item.room or other.bottom.z(self.ground) > HEAD:
                    continue
                (a, b, _), (da, db, _) = other.corner(self.ground), other.sides()
                if min(high[0], a + da) - max(low[0], a) > TOUCH and min(high[1], b + db) - max(low[1], b) > TOUCH:
                    gap = a - low[0] if (axis, far) == (0, True) else high[0] - a - da if axis == 0 else b - low[1] if far else high[1] - b - db
                    found.append(self.finding("no access", (item.id, other.id), f"{wants}; {self.label(other.id)} is {self.shown(max(gap, 0.0))} away", (x, y, 0.0)))
            if item.room in self.rooms:
                start, size = (self.g.get(f"{item.room}_{k}_m") for k in (("x", "length") if axis == 0 else ("y", "width")))
                short = high[axis] - start - size if far else start - low[axis]
                if TOUCH < short:
                    found.append(self.finding("no access", (item.id,), f"{wants}; the wall is {self.shown(max(space - short, 0.0))} away", (x, y, 0.0)))
        for item in (i for i in self.items if i.headroom):
            (x, y, z), (dx, dy, dz) = item.corner(self.ground), item.sides()
            over, top = Rect(x, y, dx, dy), z + dz
            wants, least = f"{self.label(item.id)} needs {self.shown(item.headroom)} clear above it", {}
            for r in (r for r in self.runs if item.id not in (r.start, r.end)):
                for rect, low, high in self.pieces[r.id]:
                    if rect.overlap(over) > TOUCH and high > top and low < top + item.headroom - TOUCH:
                        least[r.id] = min(least.get(r.id, item.headroom), max(low - top, 0.0))
            found += [self.finding("no access", (item.id, r), f"{wants}; {self.label(r)} is {self.shown(gap)} above", (x, y, top)) for r, gap in least.items()]
            if item.room in self.rooms:
                ceiling = self.g.get(f"{item.room}_{'height' if self.rooms[item.room].ceiling is None else 'ceiling'}_m")
                if top <= ceiling + TOUCH and ceiling - top < item.headroom - TOUCH:
                    found.append(self.finding("no access", (item.id,), f"{wants}; {self.label(item.room)} leaves {self.shown(max(ceiling - top, 0.0))}", (x, y, top)))
        return found

    def _joined_up(self, a, b):
        """True when one is a run that starts or ends at the other."""
        return any(isinstance(self.entries.get(p), Run) and q in (self.entries[p].start, self.entries[p].end) for p, q in ((a, b), (b, a)))

    def buried_rule(self, kind, what):
        """The least cover, or the least space apart, for a kind of run when buried, in m; None when there is none."""
        rule = self.project.template.buried.get(kind)
        name = getattr(rule, what) if rule else None
        return self.project.value(name) if name else None

    def buried(self, key):
        """True when it is all below the ground outside."""
        return max(s.bounds()[1][2] for s in self.solids[key]) <= self.ground + TOUCH

    def _wanted(self, a, b):
        """The least space two entries need between them, and why: (m, reason)."""
        p, q = self.entries[a], self.entries[b]
        if isinstance(p, Run) and isinstance(q, Run):
            if self.buried(a) and self.buried(b):
                far = max((self.buried_rule(r.type, "apart") or 0.0, r.type) for r in (p, q))
                return far[0], f"a buried {far[1]} needs"
            return 0.0, ""
        if isinstance(p, Item) and isinstance(q, Item) and p.room != q.room and {p.room, q.room} <= set(self.rooms):
            return 0.0, ""                           # there is a wall between them
        clear = max((e.clearance, e.id) for e in (p, q) if isinstance(e, Item))
        if isinstance(p, Item) and isinstance(q, Item) and (p.part_of or p.id) == (q.part_of or q.id):
            return 0.0, ""                           # parts of one unit
        if self.buried(a) != self.buried(b):
            return 0.0, ""                           # working space is above ground: a pipe may pass below it
        return clear[0], f"{clear[1]} needs"

    def _piping(self, item):
        """The runs that serve a unit: its own, the ones they join, and the ones those join."""
        if item not in self._serving:
            found = {r.id for r in self.runs if item in (r.start, r.end)}
            for _ in range(2):
                found |= {n for key in found for n in self._joins[key]}
            self._serving[item] = found
        return self._serving[item]

    @cached_property
    def _joins(self):
        """{run: the runs that start or end at it, and the ones it starts or ends at}."""
        found = {r.id: set() for r in self.runs}
        for r in self.runs:
            for end in (r.start, r.end):
                if end in found:
                    found[end].add(r.id)
                    found[r.id].add(end)
        return found

    def _nearest(self, a, b, want):
        """The least space between two entries and where it is. Working space a run may be in counts as clear.

        A run may be in a unit's working space where it passes overhead, though not over the unit, and when a
        it is part of the unit's own piping.
        """
        item, run = (a, b) if isinstance(self.entries[a], Item) else (b, a)
        if not want or not isinstance(self.entries[item], Item) or not isinstance(self.entries[run], Run):
            return _closest(self.solids[a], self.solids[b], want)
        unit, over = self.solids[item], self.ground + self.project.value("pipe_headroom")
        served = run in self._piping(item)
        (x0, y0, _), (x1, y1, _) = unit[0].bounds()
        found = []
        for leg in self.solids[run]:
            low, high = leg.bounds()
            above = min(x1, high[0]) - max(x0, low[0]) > TOUCH and min(y1, high[1]) - max(y0, low[1]) > TOUCH
            below = high[2] <= self.ground + TOUCH          # a pipe may pass under working space; see _under() for under the unit
            keeps = 0.0 if below else want if above or (low[2] < over - TOUCH and not served) else 0.0
            gap, where = _closest(unit, [leg], keeps)
            found.append((gap if keeps or gap < 0 else float("inf"), where))
        return min(found, key=lambda f: f[0])

    def _space(self):
        """Things in each other's way, or closer than they may be."""
        found, footings = [], _footings(self.g)
        for a, b in combinations(self.entries, 2):
            if self._joined_up(a, b):
                continue
            want, why = self._wanted(a, b)
            least, where = self._nearest(a, b, want)
            if least < -TOUCH:
                found.append(self.finding("clash", (a, b), f"{self.label(a)} runs into {self.label(b)} by {self.shown(-least)}", where))
            elif least < want - TOUCH:
                found.append(self.finding("too close", (a, b), f"{self.label(a)} is {self.shown(max(least, 0))} from {self.label(b)}; "
                                                               f"{why} {self.shown(want)}", where))
        for key in self.entries:
            least, where = _closest(self.solids[key], footings, 0.0)
            if least < -TOUCH:
                found.append(self.finding("clash", (key, FOOTING), f"{self.label(key)} runs into the building's footing by "
                                                                   f"{self.shown(-least)}", where))
        return found

    def _racks(self):
        """Equipment and runs that go through the racks: one finding each, with how many."""
        if self.g is None or self.racks is None:
            return []
        found, boxes = [], layout_boxes(design_values(self.g))["racks"]
        if not boxes:
            return []
        low, high = [min(b[i] for b in boxes) for i in range(3)], [max(b[i] + b[i + 3] for b in boxes) for i in range(3)]
        around, racks = solids.box(*low, *(b - a for a, b in zip(low, high))), [solids.box(*b) for b in boxes]
        for key in self.entries:
            close = [s for s in self.solids[key] if solids.near(s, around)]      # most are nowhere near: don't try them on every rack
            hit = [(gap, solids.meeting(s, r)) for r in racks for s in close if solids.near(s, r) and (gap := solids.gap(s, r)) < -TOUCH]
            if hit:
                deep, where = min(hit)
                found.append(self.finding("clash", (key, self.racks), f"{self.label(key)} runs into the racks by {self.shown(-deep)}", where))
        return found

    def openings(self):
        """The holes the runs need in walls, floors and ceilings: [run_space.Opening, ...]. A list to act on, not a fault."""
        return [o for r in self.runs for o in openings(self.g, r.id, self.points[r.id])]

    def _above_floor(self, run, below):
        """The floor a run takes from anyone or anything so high: [Rect, ...]. What is under the floor or passes overhead takes none."""
        return [r for r, low, high in self.pieces[run.id] if high > TOUCH and low < below - TOUCH]

    def _cover(self):
        """Buried runs that aren't deep enough."""
        found = []
        for r in self.runs:
            cover = self.buried_rule(r.type, "cover")
            trucks = self._truck_cover(r)
            if trucks is not None and (cover is None or trucks > cover):
                cover = trucks
            if cover is None:
                continue
            legs = self.solids[r.id][:-1] if r.rises else self.solids[r.id]       # a route's last leg comes up through the floor
            if not r.route and not self.buried(r.id):                             # one that comes up: its level legs in the ground
                points = self.points[r.id]
                legs = [s for s, p, q in zip(legs, points, points[1:]) if abs(p[2] - q[2]) < TOUCH and s.bounds()[1][2] <= self.ground + TOUCH]
            if not legs:
                continue
            tops = [(self.ground - s.bounds()[1][2], s.centre) for s in legs]
            least, where = min(tops)
            if least < cover - TOUCH:
                found.append(self.finding("too shallow", (r.id,), f"{self.label(r.id)} has {self.shown(least)} of cover; it needs "
                                                                  f"{self.shown(cover)}", where))
        return found

    def _under(self):
        """Buried runs that pass under equipment in a yard, where nobody can dig down to them."""
        if self.plan is None:
            return []
        found, yard = [], [i for i in self.items if i.room in self.plan.yards]
        for r in self.runs:
            for i in yard:
                if i.id in (r.start, r.end):
                    continue                         # it comes up under what it serves
                foot = Rect(i.position.x, i.position.y, i.size.length, i.size.width)
                deep = max((rect.overlap(foot) for rect, _, high in self.pieces[r.id] if high <= self.ground + TOUCH), default=0.0)
                if deep > TOUCH:
                    found.append(self.finding("under equipment", (r.id, i.id), f"{self.label(r.id)} passes {self.shown(deep)} under {self.label(i.id)}",
                                              i.corner(self.ground)))
        return found

    def _rooms(self):
        """Items that aren't inside the room they say they are in."""
        found = []
        for item in self.items:
            if item.room is None or self.g is None:
                continue
            if self.plan and item.room in self.plan.yards:
                continue                             # see _site()
            if item.room not in self.rooms:
                found.append(self.finding("no such end", (item.id,), f"{self.label(item.id)} stands in '{item.room}', which is not a room or a yard"))
                continue
            low = [self.g.get(f"{item.room}_{a}_m") for a in "xy"] + [0.0]
            size = [self.g.get(f"{item.room}_{s}_m") for s in ("length", "width", "height")]
            out = max(max(l - a, a + d - l - s) for l, s, a, d in zip(low, size, item.corner(self.ground), item.sides()))
            if out > TOUCH:
                found.append(self.finding("outside its room", (item.id, item.room), f"{self.label(item.id)} reaches {self.shown(out)} "
                                                                                    f"outside {self.label(item.room)}", item.corner(self.ground)))
        return found

    def _overhead(self):
        """What goes up into the trusses, through a false ceiling, hangs in sight below one, or hangs where others do."""
        found = []
        if self.g is None:
            return found
        tops = {room: (self.g.get(f"{room}_height_m"), None if r.ceiling is None else self.g.get(f"{room}_ceiling_m")) for room, r in self.rooms.items()}
        for i in self.items:
            ceiling = tops.get(i.room, (0, None))[1]
            low = i.bottom.z(self.ground)
            if ceiling is not None and low < ceiling - TOUCH < ceiling + TOUCH < low + i.size.height:
                found.append(self.finding("through a ceiling", (i.id, i.room), f"{self.label(i.id)} reaches {self.shown(low + i.size.height - ceiling)} "
                                                                               f"above the false ceiling in {self.label(i.room)}", i.corner(self.ground)))
        overhead = self.project.template.overhead
        deep = self.project.value(overhead.depth) if overhead.depth else 0.0
        turns = overhead.turns and (self.project.value(overhead.turns.elbow), self.project.value(overhead.turns.straight))
        for r in self.runs:
            for room, area in self.room_of.items():
                top, ceiling = tops[room]
                on_top, split = r.type in overhead.on_top, top - deep          # where the top layer ends
                serves = room in (r.start, r.end) or any(end in self.entries and getattr(self.entries[end], "room", None) == room for end in (r.start, r.end))
                worst = {}                           # {check: (how far, where)}
                for p, q in zip(self.points[r.id], self.points[r.id][1:]):
                    if math.dist(p[:2], q[:2]) < TOUCH:
                        continue                     # straight up or down: it goes through on purpose, and the openings list has it
                    for rect, low, high in pieces([p, q], r.wide, r.high):
                        if high <= TOUCH or rect.overlap(area) <= TOUCH:
                            continue
                        needs = turns[0] * r.diameter + turns[1] if turns and r.diameter and ceiling is not None and serves and low > ceiling - TOUCH else 0.0
                        if needs and (low + high) / 2 - ceiling < needs - TOUCH:
                            worst["no room to turn"] = max(worst.get("no room to turn", (0,)), (needs - (low + high) / 2 + ceiling, (rect.x, rect.y, low)))
                        if high > top + TOUCH:
                            worst["too high"] = max(worst.get("too high", (0,)), (high - top, (rect.x, rect.y, high)))
                        elif deep and not on_top and high > split + TOUCH:
                            worst["out of its layer"] = max(worst.get("out of its layer", (0,)), (high - split, (rect.x, rect.y, high)))
                        elif deep and on_top and ceiling is not None and ceiling - TOUCH < low < split - TOUCH:
                            worst["out of its layer"] = max(worst.get("out of its layer", (0,)), (split - low, (rect.x, rect.y, low)))
                        elif ceiling is not None and low < ceiling - TOUCH and not serves:
                            worst["below the ceiling"] = max(worst.get("below the ceiling", (0,)), (ceiling - low, (rect.x, rect.y, low)))
                for check, (far, where) in worst.items():
                    says = {"too high": "goes {} into the trusses over {}", "below the ceiling": "hangs {} below the false ceiling in {}",
                            "no room to turn": "hangs {} too low to turn down and go straight through the false ceiling in {}",
                            "out of its layer": "hangs {} into the space for pipes over {}" if on_top else "is {} up in the space for busway and conduit over {}"}[check]
                    found.append(self.finding(check, (r.id, room), f"{self.label(r.id)} " + says.format(self.shown(far), self.label(room)), where))
        return found

    def _doors(self):
        """Things standing in front of a door, and rooms a delivery can no longer get through."""
        if self.g is None or not self.g.access:
            return []
        found, named = [], set()
        room_of, pad_of = self.room_of, {key: p.area for p in self.pads for key in p.under}

        def standing(room, below):
            """What takes up the floor of a room for something so high: [(id, Rect), ...]."""
            items = [(i.id, pad_of.get(i.id) or Rect(i.position.x, i.position.y, i.size.length, i.size.width)) for i in self.items
                     if i.room == room and i.bottom.z(self.ground) < below - TOUCH]
            return items + [(r.id, rect) for r in self.runs for rect in self._above_floor(r, below) if rect.overlap(room_of[room]) > TOUCH]

        clear = fronts(self.g, self.project.value("door_clear"))
        for key, sides in clear.items():
            for room, front in sides.items():
                for entry, rect in standing(room, self.g.get(f"{key}_height_m")):
                    if rect.overlap(front) > TOUCH and (entry, key) not in named:
                        named.add((entry, key))
                        does = "stands in front of" if isinstance(self.entries[entry], Item) or self.entries[entry].route else "runs across"
                        found.append(self.finding("blocks a door", (entry, room), f"{self.label(entry)} {does} the door "
                                                  f"{self.g.access.door_label(key)}", (rect.x, rect.y, 0.0)))
        for load in self.g.access.routes.values():
            doors = self.g.access.steps(load.name)
            for room, a, b in zip(load.through[1:], doors, doors[1:]):
                there = standing(room, self.g.get(f"route_{load.name}_height_m"))
                if there and room in clear.get(a, {}) and room in clear.get(b, {}):
                    wide, box = self.g.get(f"route_{load.name}_width_m"), room_of[room]
                    if not way_through(box, clear[a][room], clear[b][room], wide, [rect for _, rect in there]):
                        found.append(self.finding("no way through", (room,), f"{load.label} ({self.shown(wide)} wide) can't get through "
                                                  f"{self.label(room)} past what stands in it", (box.x, box.y, 0.0)))
        return found

    def _truck_cover(self, run):
        """The cover a buried run needs because trucks may drive over it, in m; None without a site layout."""
        if self.plan is None:
            return None
        flat = [s.bounds() for s in (self.solids[run.id][:-1] if run.rises else self.solids[run.id])]
        return self.plan.cover_outside([Rect(low[0], low[1], high[0] - low[0], high[1] - low[1]) for low, high in flat])

    def _site(self):
        """Items outside that aren't in a yard, or are too near its edge, or stand where it has to stay clear."""
        if self.plan is None:
            return []
        found, yards = [], {y.name: y for y in self.plan.site.yards}
        ends = {r.name: r.end for r in self.plan.site.routes}
        for r in self.runs:
            if r.route:
                room, (x, y, z), half = self.plan.room(ends[r.route]), self.points[r.id][-1], r.wide / 2
                out = max(room.x - x, x - room.x - room.dx, room.y - y, y - room.y - room.dy) + half
                if out > TOUCH:
                    found.append(self.finding("outside its room", (r.id, ends[r.route]), f"{self.label(r.id)} comes up {self.shown(out)} "
                                                                                         f"outside {self.label(ends[r.route])}", (x, y, z)))
        trucks = self.project.value("truck_headroom")
        for k in self.plan.site.keep_clear:
            for r in self.runs:
                low = [rect for rect, bottom, top in self.pieces[r.id] if top > self.ground + TOUCH and bottom < self.ground + trucks - TOUCH]
                across = [rect for rect in low if rect.overlap(self.plan.clear[k.name]) > TOUCH]
                if across:
                    found.append(self.finding("in the way", (r.id,), f"{self.label(r.id)} crosses {k.label} above ground and lower than "
                                                                     f"{self.shown(trucks)}", (across[0].x, across[0].y, self.ground)))
        for item in self.items:
            foot = Rect(item.position.x, item.position.y, item.size.length, item.size.width)
            where = item.corner(self.ground)
            if item.room is None:
                found.append(self.finding("in the way", (item.id,), f"{self.label(item.id)} isn't in a room or a yard", where))
            for k in self.plan.site.keep_clear:
                deep = foot.overlap(self.plan.clear[k.name])
                if deep > TOUCH and item.room not in self.rooms:
                    found.append(self.finding("in the way", (item.id,), f"{self.label(item.id)} stands {self.shown(deep)} into {k.label}", where))
            if item.room in yards:
                yard, r = yards[item.room], self.plan.yards[item.room]
                left = min(foot.x - r.x, foot.y - r.y, r.x + r.dx - foot.x - foot.dx, r.y + r.dy - foot.y - foot.dy)
                if left < yard.clear_around - TOUCH:
                    has = f"is {self.shown(left)} from the edge of" if left >= 0 else f"reaches {self.shown(-left)} outside"
                    found.append(self.finding("outside its yard", (item.id,), f"{self.label(item.id)} {has} {yard.label}; it needs "
                                                                              f"{self.shown(yard.clear_around)} round it", where))
        return found

    def _ends(self):
        """Runs that start or end at something no design has."""
        known = {*self.entries, *self.rooms, *SIDES, *(self.plan.yards if self.plan else ())}
        return [self.finding("no such end", (r.id,), f"{self.label(r.id)} {way} '{end}', which no design has")
                for r in self.runs for way, end in (("starts at", r.start), ("ends at", r.end))
                if end not in known and (self.g is not None or end in self.owner)] + [
            self.finding("no such end", (f.start,), f"{f.start} feeds {f.end}, and no design has '{end}'")
            for f in self.feeds for end in (f.start, f.end) if end not in known and self.g is not None]

    def _reaches(self):
        """Runs with a path of their own that stop short of what they say they start or end at."""
        if self.g is None:
            return []
        found, yards = [], self.plan.yards if self.plan else {}
        for r in self.runs:
            if r.route:
                continue                             # the site layout places it, from the yard to the room
            for way, end, (x, y, z) in (("starts", r.start, self.points[r.id][0]), ("ends", r.end, self.points[r.id][-1])):
                if end in self.entries:
                    served = self.entries[end]       # a buried run needn't draw how it comes up under the equipment
                    level = max(z, served.bottom.z(self.ground)) if isinstance(served, Item) and self.buried(r.id) else z
                    tip = solids.box(x - TOUCH, y - TOUCH, level - TOUCH, 2 * TOUCH, 2 * TOUCH, 2 * TOUCH)
                    short = min(solids.gap(tip, s) for s in self.solids[end])
                elif end in self.rooms or end in yards:
                    p = yards[end] if end in yards else Rect(*(self.g.get(f"{end}_{k}_m") for k in ("x", "y", "length", "width")))
                    short = max(p.x - x, x - p.x - p.dx, p.y - y, y - p.y - p.dy)
                else:
                    continue                         # a side of the building, or see _ends()
                if short > REACH:
                    found.append(self.finding("doesn't reach", (r.id,), f"{self.label(r.id)} {way} {self.shown(short)} from {self.label(end)}", (x, y, z)))
        return found

    def _carried(self, kind, start=None, end=None):
        """The kW of power or cooling in every run and feed from one thing, or to one: [kW, ...]."""
        found = [(r.start, r.end, r.carries.amounts().get(kind)) for r in self.runs] + [(f.start, f.end, getattr(f, kind)) for f in self.feeds]
        return [kw for a, b, kw in found if kw and (a == start if start else b == end)]

    def waiting_for(self, kind):
        """The discipline that brings power or cooling, while it hasn't sent a design; None once it has."""
        who = self.project.template.brings.get(kind)
        return who if who and who not in {d.discipline for d in self.designs} else None

    def waiting(self):
        """What equipment needs from a discipline that hasn't sent a design yet: [(discipline, kind, items, kW), ...]."""
        found = []
        for kind in ("power", "cooling"):
            needs = [n for i in self.items if (n := i.needs.amounts().get(kind))]
            if needs and self.waiting_for(kind):
                found.append((self.waiting_for(kind), kind, len(needs), sum(needs)))
        return found

    def most_loaded(self, item):
        """The share of its rating the project lets be drawn from an item."""
        name = self.project.template.most_loaded.get(item.type)
        return self.project.value(name) if name else 1.0

    def _supply(self):
        """Equipment that gets less than it needs, or is asked for more than it gives."""
        found = []
        for item in self.items:
            for kind, need in item.needs.amounts().items():
                if self.waiting_for(kind):
                    continue
                got = sum(self._carried(kind, end=item.id))
                if got < need - LEEWAY:
                    found.append(self.finding("not supplied", (item.id,), f"{self.label(item.id)} needs {need:,.0f} kW of {kind} and "
                                              + (f"gets {got:,.0f} kW" if got else "nothing brings it any")))
            for kind, most in item.gives.amounts().items():
                asked, share = sum(self._carried(kind, start=item.id)), self.most_loaded(item) if kind == "power" else 1.0
                if most * share + LEEWAY < asked <= most + LEEWAY:
                    found.append(self.finding("overloaded", (item.id,), f"{self.label(item.id)} gives {most:,.0f} kW of {kind} and {asked:,.0f} kW is drawn from it: "
                                                                        f"{asked / most:.0%}, and the project allows {share:.0%}"))
                elif asked > most + LEEWAY:
                    found.append(self.finding("overloaded", (item.id,), f"{self.label(item.id)} gives {most:,.0f} kW of {kind} and "
                                                                        f"{asked:,.0f} kW is drawn from it"))
        idle = {i.id for i in self.items if i.spare}
        for run in self.runs:
            for kind, most in run.carries.amounts().items():
                brought = self._carried(kind, end=run.id)
                asked = sum(kw for f in self.feeds if f.start == run.id and f.end not in idle and (kw := getattr(f, kind)))
                if brought and sum(brought) < most - LEEWAY:
                    found.append(self.finding("not supplied", (run.id,), f"{self.label(run.id)} is to carry {most:,.0f} kW of {kind} and "
                                                                         f"{sum(brought):,.0f} kW is brought to it"))
                if asked > most + LEEWAY:
                    found.append(self.finding("overloaded", (run.id,), f"{self.label(run.id)} carries {most:,.0f} kW of {kind} and "
                                                                       f"{asked:,.0f} kW is drawn from it"))
        if self.g is not None and self.racks is not None:
            heat = self.g.get("liquid_load_kw") + self.g.get("air_load_kw")
            for kind, need in (("power", self.g.get("it_load_kw")), ("cooling", heat)):
                got = sum(self._carried(kind, end=self.racks))
                if not self.waiting_for(kind) and got < need - LEEWAY:
                    found.append(self.finding("not supplied", (self.racks,), f"{self.label(self.racks)}: the racks need {need:,.0f} kW of {kind} and "
                                              + (f"get {got:,.0f} kW" if got else "nothing brings them any")))
        return found


FOOTING = "footing"
ENOUGH = 0.002                                       # m: how much a size may fall short and still be called enough
HEAD = 2.0                                           # m above the floor: what hangs higher is out of the way of someone working


def _footings(g):
    """The building's footings as solids; none without a building."""
    if g is None:
        return []
    names = ("slab_length_m", "slab_width_m", "slab_thickness_m", "footing_width_m", "footing_depth_m")
    return [solids.box(*b) for b in footing_boxes({n: g.get(n) for n in names})]


def _closest(these, those, want):
    """The least gap between two lists of solids and where it is; (inf, None) when nothing is near enough to matter."""
    found = [(solids.gap(a, b), solids.meeting(a, b)) for a in these for b in those if solids.near(a, b, want)]
    return min(found, default=(float("inf"), None))

