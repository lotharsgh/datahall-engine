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
import re
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator

import solids
from project import first_problem, load_project, load_schedules, load_template
from rooms import SIDES
from units import read_amount, read_yaml
from view import footing_boxes

DESIGNS_DIR = Path(__file__).parent / "designs"
MOST = 2000                                          # items and runs in all: a public page shouldn't stall on one file
TOUCH = 1e-3                                         # m: closer than this counts as touching, not as a clash


def amount(kind):
    """A field type for a plain measurement: a number in the internal unit, or text such as "12 in"."""
    return Annotated[float, BeforeValidator(lambda value: read_amount(value, kind)), Field(allow_inf_nan=False)]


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


@dataclass(frozen=True)
class Level:
    """A height as a design writes it: so far above or below the finished floor or the ground outside."""
    metres: float                                    # up is positive
    of: Literal["floor", "ground"]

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


class Item(Entry):
    """One piece of equipment, as an upright box."""
    position: Position
    size: Size
    bottom: Height = Level(0.0, "floor")             # its underside: on the floor unless it says otherwise
    room: str | None = None                          # the room it must stand in; none: in the yard
    weight: Weight | None = Field(default=None, ge=0)
    clearance: Length = Field(default=0.0, ge=0)     # working space on every side
    gives: Supply = Supply()
    needs: Supply = Supply()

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
    top: Height | None = None                        # of the whole run, except where a point gives its own
    bottom: Height | None = None
    path: list[PathPoint] = Field(min_length=2, max_length=200)
    carries: Supply = Supply()

    @model_validator(mode="after")
    def _real(self):
        """It has one size, one height everywhere, and every leg goes somewhere."""
        given = [n for n in ("diameter", "width", "height") if getattr(self, n) is not None]
        if given not in (["diameter"], ["width", "height"]):
            raise ValueError("give diameter for a round one, or width and height")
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
    def high(self):
        """Its size from bottom to top, in m."""
        return self.diameter or self.height

    @property
    def wide(self):
        """Its size across, in m."""
        return self.diameter or self.width

    def points(self, ground=0.0):
        """Its centerline: [(x, y, z), ...] in m."""
        found = []
        for p in self.path:
            top, bottom = (p.top, p.bottom) if p.top or p.bottom else (self.top, self.bottom)
            found.append((p.x, p.y, top.z(ground) - self.high / 2 if top else bottom.z(ground) + self.high / 2))
        return found

    def solids(self, ground=0.0):
        """Its legs, one after the other."""
        points = self.points(ground)
        legs = list(zip(points, points[1:]))
        if self.diameter:
            return [solids.pipe(p, q, self.diameter) for p, q in legs]
        half = self.width / 2
        return [solids.duct(p, q, self.width, self.height, before=half * (i > 0), after=half * (i < len(legs) - 1))
                for i, (p, q) in enumerate(legs)]


class Design(Strict):
    """One discipline's file."""
    discipline: Name
    source: str = Field(min_length=1)                # who or what made it, for every number that doesn't say otherwise
    assumption: str = ""
    status: Literal["preliminary", "confirmed"] = "preliminary"
    used: dict[str, str] = {}                        # {what it read: its version, or "assumed"}, as workflow.py gives them
    not_needed: dict[str, str] = {}                  # {something the template says it sends: why this project has none}
    items: list[Item] = []
    runs: list[Run] = []
    schedules: dict[str, list[dict]] = {}            # {schedule: its rows}, for the schedules whose rows it sends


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


def load_designs(folder=DESIGNS_DIR, template=None):
    """Read every design in a folder: {file name: Design}, in name order; empty when there is no folder."""
    return {p.name: read_design(read_yaml(p), p.name, template) for p in sorted(Path(folder).glob("*.yaml"))}


@dataclass(frozen=True)
class Finding:
    """One thing wrong with the joined designs."""
    check: Literal["clash", "too close", "too shallow", "outside its room", "no such end", "not supplied", "overloaded"]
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
    """

    def __init__(self, designs, g=None, project=None):
        """Join designs.

        Args:
            designs: Design objects.
            g: The building's Graph, for its rooms and footings; None checks the designs alone.
            project: The Project whose ground level and distances they keep to; None for project.yaml.

        Raises:
            ValueError: If two entries have the same id, or there are too many.
        """
        self.g, self.entries, self.owner = g, {}, {}
        self.project = project or load_project()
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
        self.rooms = dict(g.layout.rooms) if g is not None and g.layout else {}
        self.solids = {k: e.solids(self.ground) for k, e in self.entries.items()}

    def shown(self, metres):
        """A length as the settings show it, or in metres without a building."""
        return self.g.shown(metres, "m") if self.g is not None else f"{metres:.2f} m"

    def label(self, key):
        """What something is called in words, such as "DB-1 (duct bank)"."""
        if key in self.entries:
            return f"{key} ({self.entries[key].type})"
        return self.rooms[key].label if key in self.rooms else key

    def finding(self, check, ids, message, at=None):
        """A Finding with its disciplines filled in."""
        owners = dict.fromkeys(self.owner.get(i, "structural" if i == FOOTING else "architectural") for i in ids)
        return Finding(check, tuple(ids), tuple(owners), message, at)

    def findings(self):
        """Everything wrong, clashes first: [Finding, ...]."""
        return [*self._space(), *self._cover(), *self._rooms(), *self._ends(), *self._supply()]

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
        clear = max((e.clearance, e.id) for e in (p, q) if isinstance(e, Item))
        if self.buried(a) != self.buried(b):
            return 0.0, ""                           # working space is above ground: a pipe may pass below it
        return clear[0], f"{clear[1]} needs"

    def _space(self):
        """Things in each other's way, or closer than they may be."""
        found, footings = [], _footings(self.g)
        for a, b in combinations(self.entries, 2):
            if self._joined_up(a, b):
                continue
            want, why = self._wanted(a, b)
            least, where = _closest(self.solids[a], self.solids[b], want)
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

    def _cover(self):
        """Buried runs that aren't deep enough."""
        found = []
        for r in self.runs:
            cover = self.buried_rule(r.type, "cover")
            if cover is None or not self.buried(r.id):
                continue
            tops = [(self.ground - s.bounds()[1][2], s.centre) for s in self.solids[r.id]]
            least, where = min(tops)
            if least < cover - TOUCH:
                found.append(self.finding("too shallow", (r.id,), f"{self.label(r.id)} has {self.shown(least)} of cover; it needs "
                                                                  f"{self.shown(cover)}", where))
        return found

    def _rooms(self):
        """Items that aren't inside the room they say they are in."""
        found = []
        for item in self.items:
            if item.room is None or self.g is None:
                continue
            if item.room not in self.rooms:
                found.append(self.finding("no such end", (item.id,), f"{self.label(item.id)} stands in '{item.room}', which is not a room"))
                continue
            low = [self.g.get(f"{item.room}_{a}_m") for a in "xy"] + [0.0]
            size = [self.g.get(f"{item.room}_{s}_m") for s in ("length", "width", "height")]
            out = max(max(l - a, a + d - l - s) for l, s, a, d in zip(low, size, item.corner(self.ground), item.sides()))
            if out > TOUCH:
                found.append(self.finding("outside its room", (item.id, item.room), f"{self.label(item.id)} reaches {self.shown(out)} "
                                                                                    f"outside {self.label(item.room)}", item.corner(self.ground)))
        return found

    def _ends(self):
        """Runs that start or end at something no design has."""
        known = {*self.entries, *self.rooms, *SIDES}
        return [self.finding("no such end", (r.id,), f"{self.label(r.id)} {way} '{end}', which no design has")
                for r in self.runs for way, end in (("starts at", r.start), ("ends at", r.end))
                if end not in known and (self.g is not None or end in self.owner)]

    def _supply(self):
        """Equipment that gets less than it needs, or is asked for more than it gives."""
        found = []
        for item in self.items:
            for kind, need in item.needs.amounts().items():
                got = sum(r.carries.amounts().get(kind, 0.0) for r in self.runs if r.end == item.id)
                if got < need - 1e-6:
                    found.append(self.finding("not supplied", (item.id,), f"{self.label(item.id)} needs {need:,.0f} kW of {kind} and "
                                              + (f"gets {got:,.0f} kW" if got else "nothing brings it any")))
            for kind, most in item.gives.amounts().items():
                asked = sum(r.carries.amounts().get(kind, 0.0) for r in self.runs if r.start == item.id)
                if asked > most + 1e-6:
                    found.append(self.finding("overloaded", (item.id,), f"{self.label(item.id)} gives {most:,.0f} kW of {kind} and "
                                                                        f"its runs carry {asked:,.0f} kW away"))
        return found


FOOTING = "footing"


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

