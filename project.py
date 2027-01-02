"""The template every project follows, and one project's own file.

templates/template.yaml says what a project must give, who reads what from whom and what each
discipline sends, with the usual values. project.yaml gives one project's values and any change
to the usual ones, with a reason. This module reads and checks both, puts the disciplines in the
order they can work, and answers what a value is for this project and where it came from.
"""
import re
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator

from equipment import named
from master_plan import MasterPlan
from units import read_amount, read_yaml

ROOT = Path(__file__).parent
TEMPLATE_FILE = ROOT / "templates" / "template.yaml"
SCHEDULE_TEMPLATES = ROOT / "templates" / "schedules"
PROJECTS_DIR = ROOT / "projects"                    # one folder for each project; everything else is shared by all of them
PROJECT_DIR = PROJECTS_DIR / "sample_10mw"           # the one that opens when none is named
PROJECT_FILE = "project.yaml"                        # in its folder, beside layout, doors, windows and site
WHITE_SPACE_FILE = "white_space.yaml"                # there too, when white space has chosen a rack
BATTERY_FOR = ("generators", "controlled shutdown")   # why the batteries last as long as they do: until generators take over, or the computers are off
PROJECT = "project_inputs"                           # what the project file itself sends

Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Kind = Literal["text", "length", "weight", "power", "cooling", "share", "factor", "minutes", "count", "current", "voltage", "flow", "speed", "hours"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class ProjectInput(Strict):
    """Something a project tells us."""
    name: Name
    is_: Kind = Field(alias="is")
    optional: bool = False                           # true: the rule files have a value to use without it


class Default(Strict):
    """A usual value, which a project may change."""
    value: str | int | float
    is_: Kind = Field(alias="is")
    source: str = Field(min_length=1)
    assumption: str = ""


class Assumed(Strict):
    """What to work with until another discipline sends the real thing, as a share of the IT load."""
    power: str | None = Field(default=None, pattern=r"^\d+(\.\d+)?% of it_load$")
    cooling: str | None = Field(default=None, pattern=r"^\d+(\.\d+)?% of it_load$")
    source: str = Field(min_length=1)


class Discipline(Strict):
    """What one discipline reads and sends."""
    reads: list[Name]
    assume: dict[Name, Assumed] = {}
    sends: list[Name] = Field(min_length=1)
    schedules: list[Name] = []                       # the ones it owes, each with a template of its own


class Buried(Strict):
    """What one kind of run keeps to below ground: names under defaults."""
    cover: Name | None = None                        # least depth to its top
    apart: Name | None = None                        # least space to any other buried run


class Outage(Strict):
    """What keeps running when the utility is lost, by kind of item."""
    on_batteries: list[str] = []
    cools: list[str] = []


class Pulled(Strict):
    """What wire is pulled through, and how many quarter bends it may have from one pull point to the next."""
    kinds: list[str] = []
    most: Name | None = None                         # a count under defaults


class Straight(Strict):
    """What should run straight, and how far over it may move before two square turns are taken as needed."""
    kinds: list[str] = []
    less_than: Name | None = None                    # a length under defaults


class Turn(Strict):
    """What a pipe takes to turn down through a false ceiling, by the names under defaults."""
    elbow: Name                                      # its radius, in pipe diameters
    straight: Name                                   # the straight piece after it


class Overhead(Strict):
    """What hangs straight under the trusses, and how far down that goes; everything else hangs below."""
    depth: Name | None = None                        # a length under defaults
    on_top: list[str] = []
    turns: Turn | None = None


class Template(Strict):
    """templates/template.yaml."""
    project_inputs: dict[Name, list[ProjectInput]]
    disciplines: dict[Name, Discipline]
    from_the_building_model: list[Name] = []
    made_of: dict[Name, list[str]] = {}
    brings: dict[Literal["power", "cooling"], Name] = {}
    buried: dict[str, Buried] = {}
    outage: Outage = Outage()
    overhead: Overhead = Overhead()
    pulled: Pulled = Pulled()
    straight: Straight = Straight()
    most_loaded: dict[str, Name] = {}                # {kind of item: the share of its rating that may be drawn, under defaults}
    defaults: dict[Name, Default] = {}

    @model_validator(mode="after")
    def _names_agree(self):
        """Every name used is one something defines, so a misspelling is caught here."""
        inputs = [i.name for group in self.project_inputs.values() for i in group]
        sent = [s for d in self.disciplines.values() for s in d.sends]
        kinds = [k for listed in self.made_of.values() for k in listed]
        for what, names in (("project_inputs", inputs), ("sends", sent), ("made_of", kinds)):
            twice = sorted({n for n in names if names.count(n) > 1})
            if twice:
                raise ValueError(f"{what}: '{twice[0]}' is there twice")
        for name, d in self.disciplines.items():
            for r in d.reads:
                if r not in sent and r != PROJECT:
                    raise ValueError(f"{name} reads '{r}', which no discipline sends")
            for a in d.assume:
                if a not in d.reads:
                    raise ValueError(f"{name} assumes '{a}', which it doesn't read")
        for s in sent:
            if (s in self.made_of) == (s in self.from_the_building_model):
                raise ValueError(f"'{s}' must be under made_of or from_the_building_model, and not both")
        for s in [*self.made_of, *self.from_the_building_model]:
            if s not in sent:
                raise ValueError(f"'{s}' is not something a discipline sends")
        for what, who in self.brings.items():
            if who not in self.disciplines:
                raise ValueError(f"brings: {what}: '{who}' is not a discipline")
        for kind, rule in self.buried.items():
            if kind not in kinds:
                raise ValueError(f"buried: '{kind}' is not a kind under made_of")
            for n in (rule.cover, rule.apart):
                if n is not None and (n not in self.defaults or self.defaults[n].is_ != "length"):
                    raise ValueError(f"buried: {kind}: '{n}' is not a length under defaults")
        if self.straight.kinds and (self.straight.less_than not in self.defaults or self.defaults[self.straight.less_than].is_ != "length"):
            raise ValueError(f"straight: '{self.straight.less_than}' is not a length under defaults")
        for kind in self.straight.kinds:
            if self.output_of(kind) is None:
                raise ValueError(f"straight: '{kind}' is not a kind under made_of")
        for kind in self.pulled.kinds:
            if kind not in kinds:
                raise ValueError(f"pulled: '{kind}' is not a kind under made_of")
        if self.pulled.kinds and (self.pulled.most not in self.defaults or self.defaults[self.pulled.most].is_ != "count"):
            raise ValueError(f"pulled: '{self.pulled.most}' is not a count under defaults")
        deep = self.overhead.depth
        if deep is not None and (deep not in self.defaults or self.defaults[deep].is_ != "length"):
            raise ValueError(f"overhead: '{deep}' is not a length under defaults")
        for n, is_ in ((self.overhead.turns.elbow, "factor"), (self.overhead.turns.straight, "length")) if self.overhead.turns else ():
            if n not in self.defaults or self.defaults[n].is_ != is_:
                raise ValueError(f"overhead: turns: '{n}' is not a {is_} under defaults")
        for kind in self.overhead.on_top:
            if kind not in kinds:
                raise ValueError(f"overhead: '{kind}' is not a kind under made_of")
        for kind in [*self.outage.on_batteries, *self.outage.cools]:
            if kind not in kinds:
                raise ValueError(f"outage: '{kind}' is not a kind under made_of")
        for kind, n in self.most_loaded.items():
            if kind not in kinds:
                raise ValueError(f"most_loaded: '{kind}' is not a kind under made_of")
            if n not in self.defaults or self.defaults[n].is_ != "share":
                raise ValueError(f"most_loaded: {kind}: '{n}' is not a share under defaults")
        self.order()
        return self

    def sender(self, output):
        """The discipline that sends something."""
        return next(n for n, d in self.disciplines.items() if output in d.sends)

    def order(self):
        """The disciplines in the order they can work: each after those it reads from, unless it can assume that for now.

        Raises:
            ValueError: If some wait for each other with nothing to assume.
        """
        waits = {n: {self.sender(r) for r in d.reads if r != PROJECT and r not in d.assume} for n, d in self.disciplines.items()}
        try:
            return list(TopologicalSorter(waits).static_order())
        except CycleError as e:
            raise ValueError(f"these wait for each other, and none has something to assume: {' -> '.join(e.args[1])}") from e

    def output_of(self, kind):
        """Which output a kind of item or run belongs to; None for an unknown kind."""
        return next((output for output, kinds in self.made_of.items() if kind in kinds), None)


def first_problem(e):
    """The first thing pydantic found wrong, in few words."""
    problem = e.errors()[0]
    where = ".".join(str(p) for p in problem["loc"])
    return f"{where}: {problem['msg'].removeprefix('Value error, ')}".removeprefix(": ")


def load_template(path=TEMPLATE_FILE):
    """Read and check the template.

    Raises:
        ValueError: Naming the file and what is wrong with it.
    """
    try:
        return Template.model_validate(read_yaml(path) or {})
    except ValidationError as e:
        raise ValueError(f"{Path(path).name}: {first_problem(e)}") from e


class Change(Strict):
    """A usual value this project does differently."""
    name: Name
    value: str | int | float
    reason: str = Field(min_length=1)


def _times(value):
    """How many times bigger, from 1 to 10."""
    return read_amount(value, "factor")


Times = Annotated[float, BeforeValidator(_times)]


class HallGrowth(Strict):
    """How the data hall can take more racks later. Either way, or both."""
    empty_space: Times = 1                           # build the hall for so many times today's racks, and leave the rest of the floor empty
    open_ground: Times = 1                           # keep ground clear beside it, for a hall so many times the one built now
    toward: Literal["outside_x0", "outside_x1", "outside_y0", "outside_y1"] | None = None      # the edge of the building that ground is on

    @model_validator(mode="after")
    def _says_how(self):
        """One of them does something, and open ground has a side."""
        if self.empty_space == 1 and self.open_ground == 1:
            raise ValueError("say how the hall can grow: empty_space or open_ground, more than 1")
        if (self.open_ground > 1) != (self.toward is not None):
            raise ValueError("open_ground and toward go together: the edge of the building the hall grows past")
        return self


class PowerGrowth(Strict):
    """How the yards and the engineers' rooms can take more power and cooling later."""
    times: Times
    how: Literal["open ground", "built now"]         # yards grow over ground kept clear, or yards and rooms are full size from the start


class Future(Strict):
    """Whether a project designs for growth. With yes, it has to say how."""
    design_for_it: bool
    data_hall: HallGrowth | None = None
    power_and_cooling: PowerGrowth | None = None
    stubbed_in: list[Literal["pipes", "duct banks"]] = []       # what goes in the ground now for the growth to come

    @model_validator(mode="after")
    def _says_how(self):
        """Yes with how, or no with nothing."""
        how = self.data_hall or self.power_and_cooling
        if self.design_for_it and not how:
            raise ValueError("design_for_it is yes, so say how: data_hall, power_and_cooling or both")
        if not self.design_for_it and (how or self.stubbed_in):
            raise ValueError("design_for_it is no, so leave out the rest")
        if self.stubbed_in and not self.power_and_cooling:
            raise ValueError("stubbed_in needs power_and_cooling, which says how much there will be")
        return self

    @property
    def power(self):
        """How many times the power and cooling to plan for."""
        return self.power_and_cooling.times if self.power_and_cooling else 1

    def words(self):
        """What the project has chosen, in a sentence or two."""
        if not self.design_for_it:
            return "Not designed for growth: the project says so."
        hall, power, parts = self.data_hall, self.power_and_cooling, []
        if hall and hall.empty_space > 1:
            parts.append(f"a data hall built for {hall.empty_space:g} times the racks, part of it empty")
        if hall and hall.open_ground > 1:
            parts.append(f"open ground for a hall {hall.open_ground:g} times as big")
        if power:
            parts.append(f"{power.times:g} times the power and cooling, " + ("with the yards and rooms full size now" if power.how == "built now" else "with open ground for the yards to grow over"))
        return f"Designed for growth: {'; '.join(parts)}. Put in the ground now: {' and '.join(self.stubbed_in) or 'nothing extra'}."


class Project:
    """One project: its own values, and the template's where it says nothing.

    Attributes:
        name, source: As the project file gives them.
        template: The Template it follows.
        inputs: {input name: ProjectInput}, everything the template asks for.
        given: {input name: value}, in the engine's internal units.
        changes: {default name: Change}.
        future: The Future it designs for.
        plan: Its MasterPlan, or None for a project that is one load. Its first phase gives `it_load`.
        worked_out: {name: value} the rules can ask for with from_project, besides what is given.
        equipment: {kind of unit: its name in the catalog}, the ones this project has chosen.
    """

    def __init__(self, data, template, file="project.yaml"):
        """Check a project file against the template.

        Raises:
            ValueError: Naming every input that is missing, or the first thing that is wrong.
        """
        self.template, self.given = template, {}
        data = dict(data or {})
        self.name, self.source = (str(data.pop(k, "") or "") for k in ("project", "source"))
        if not self.name or not self.source:
            raise ValueError(f"{file}: give the project's name (project) and where its values come from (source)")
        try:
            listed = [Change.model_validate(c) for c in data.pop("changes", None) or []]
        except ValidationError as e:
            raise ValueError(f"{file}: changes: {first_problem(e)}") from e
        wants = data.pop("equipment", None) or {}
        if not isinstance(wants, dict) or not all(isinstance(t, str) for pair in wants.items() for t in pair):
            raise ValueError(f"{file}: equipment: give a kind of unit and its name in the catalog, such as chiller: TCAA220")
        self.equipment = dict(wants)
        try:
            self.future = Future.model_validate(data.pop("future")) if data.get("future") is not None else None
        except ValidationError as e:
            raise ValueError(f"{file}: future: {first_problem(e)}") from e
        self.plan = self._plan(file, data)
        self.costs, self.on_hand = data.pop("costs", None) or {}, data.pop("on_hand", None) or {}
        for field, held in (("costs", self.costs), ("on_hand", self.on_hand)):
            if not isinstance(held, dict) or not all(isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e12 for k, v in held.items()):
                raise ValueError(f"{file}: {field}: give a name and a number, 0 or more, for each")
        self.inputs = inputs = {i.name: i for group in template.project_inputs.values() for i in group}
        for name in data:
            if name not in inputs:
                raise ValueError(f"{file}: '{name}' is not one of the project_inputs in the template ({', '.join(inputs)})")
        missing = [n for n, i in inputs.items() if data.get(n) is None and not i.optional]
        missing += [] if self.future else ["future (whether to design for growth: design_for_it, yes or no, and with yes how)"]
        if missing:
            raise ValueError(f"{file}: still needed: {', '.join(missing)}")
        for name, value in data.items():
            self.given[name] = self._read(file, name, inputs[name].is_, value)
        why, lasts = self.given.get("battery_for"), self.given.get("battery_time")
        if why is not None and why not in BATTERY_FOR:
            raise ValueError(f"{file}: battery_for: '{str(why)[:40]}' is not one of {', '.join(BATTERY_FOR)}")
        if lasts is not None and why is None:
            raise ValueError(f"{file}: battery_time: say why that long, with battery_for: {' or '.join(BATTERY_FOR)}")
        if why == "controlled shutdown" and lasts is None:
            raise ValueError(f"{file}: battery_for: a controlled shutdown has no usual time; give battery_time, from the electrical engineer and the operator")
        self.worked_out = {"hall_space": self.future.data_hall.empty_space if self.future.data_hall else 1}
        self.changes = {}
        for c in listed:
            if c.name not in template.defaults:
                raise ValueError(f"{file}: changes: '{c.name}' is not one of the template's defaults ({', '.join(template.defaults)})")
            if c.name in self.changes:
                raise ValueError(f"{file}: changes: '{c.name}' is there twice")
            self._read(file, c.name, template.defaults[c.name].is_, c.value)
            self.changes[c.name] = c
        for name in sorted({*template.most_loaded.values()}):
            if self.value(name) <= 0:
                raise ValueError(f"{file}: changes: {name}: give more than 0, or nothing may be loaded at all")

    @staticmethod
    def _plan(file, data):
        """The Master Plan, with what it says about the load and the fuel put among the project's own values."""
        given = data.pop("master_plan", None)
        if given is None:
            return None
        try:
            plan = MasterPlan.model_validate(given)
        except ValidationError as e:
            raise ValueError(f"{file}: master_plan: {first_problem(e)}") from e
        for name, value in (("it_load", plan.load(plan.drawn)), ("fuel_hours", plan.fuel_hours), ("fuel_tank_wall", plan.fuel_tank_wall)):
            if data.get(name) is not None:
                raise ValueError(f"{file}: {name}: the Master Plan gives it, so leave it out here")
            if value is not None:
                data[name] = value
        return plan

    @staticmethod
    def _read(file, name, kind, value):
        """A value in its internal unit, with the file and its name in any error."""
        try:
            return read_amount(value, kind)
        except ValueError as e:
            raise ValueError(f"{file}: {name}: {e}") from e

    def value(self, name):
        """A usual value for this project, in its internal unit: the project's own when it changed it."""
        default = self.template.defaults[name]
        return read_amount(self.changes[name].value if name in self.changes else default.value, default.is_)

    def where_from(self, name):
        """Where a usual value comes from, in words."""
        if name in self.changes:
            return f"{self.name}: {self.changes[name].reason}"
        return self.template.defaults[name].source

    def assumed(self, discipline, output, what):
        """What a discipline works with until an output arrives, in kW; None when the template gives nothing."""
        assumed = self.template.disciplines[discipline].assume.get(output)
        words = getattr(assumed, what) if assumed else None
        return float(re.match(r"[\d.]+", words)[0]) / 100 * self.given["it_load"] if words else None


def project_folders():
    """Every project there is: {folder name: its Path}, in order."""
    return {p.parent.name: p.parent for p in sorted(PROJECTS_DIR.glob(f"*/{PROJECT_FILE}"))}


def project_folder(name):
    """One project's folder by its name; ValueError, naming the ones there are, for any other."""
    folders = project_folders()                      # looked up in the list, never joined to a path
    if name not in folders:
        raise ValueError(f"there is no project '{name}' in projects/ (there is {', '.join(folders)})")
    return folders[name]


def load_project(path=PROJECT_DIR / PROJECT_FILE, template=None):
    """Read one project's file.

    Args:
        path: The project file.
        template: The Template it follows; None for the one in templates/.

    Raises:
        ValueError: If either file is wrong, naming what.
    """
    data, rack = read_yaml(path), Path(path).with_name(WHITE_SPACE_FILE)
    if rack.exists():
        data = {**(data or {}), **_rack(read_yaml(rack), data or {})}
    return Project(data, template or load_template(), Path(path).name)


class RackChoice(Strict):
    """white_space.yaml: the rack white space asks for, by its name in catalog/equipment/racks.yaml."""
    source: str = Field(min_length=1)
    rack: str = Field(min_length=1)
    why: str = ""


def _rack(data, given):
    """What white space's choice of rack gives the project: {input name: value}.

    Raises:
        ValueError: If the file is wrong, or the project gives the same things itself.
    """
    try:
        unit = named("racks", RackChoice.model_validate(data or {}).rack)
    except ValidationError as e:
        raise ValueError(f"{WHITE_SPACE_FILE}: {first_problem(e)}") from e
    except ValueError as e:
        raise ValueError(f"{WHITE_SPACE_FILE}: {e}") from e
    found = {"kw_per_rack": unit.rating, "rack_weight": unit.values.get("weight_kg"), "liquid_cooled_share": unit.values.get("liquid_share"),
             "rack_width": unit.values["length_m"], "rack_depth": unit.values["width_m"], "rack_height": unit.values["height_m"]}
    twice = [name for name in found if given.get(name) is not None]
    if twice:
        raise ValueError(f"{WHITE_SPACE_FILE}: the project gives {', '.join(twice)} too; leave it to one of them")
    return {name: value for name, value in found.items() if value is not None}


class Column(Strict):
    """One column of a schedule."""
    name: Name
    label: str = Field(min_length=1)
    is_: Kind = Field(default="text", alias="is")
    required: bool = False


class ScheduleTemplate(Strict):
    """What one kind of schedule says: templates/schedules/<name>.yaml."""
    title: str = Field(min_length=1)
    made_from: Literal["items", "buried_runs", "openings", "pads", "rows"]     # rows: the discipline sends them in its design
    columns: list[Column] = Field(min_length=1)

    @model_validator(mode="after")
    def _once(self):
        """Each column once."""
        names = [c.name for c in self.columns]
        if len(set(names)) < len(names):
            raise ValueError("a column is there twice")
        return self


def load_schedules(folder=SCHEDULE_TEMPLATES):
    """Every schedule template: {name: ScheduleTemplate}.

    Raises:
        ValueError: Naming the file and what is wrong with it.
    """
    found = {}
    for path in sorted(Path(folder).glob("*.yaml")):
        try:
            found[path.stem] = ScheduleTemplate.model_validate(read_yaml(path) or {})
        except ValidationError as e:
            raise ValueError(f"schedules/{path.name}: {first_problem(e)}") from e
    return found
