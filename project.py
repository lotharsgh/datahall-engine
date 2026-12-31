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

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from units import read_amount, read_yaml

ROOT = Path(__file__).parent
TEMPLATE_FILE = ROOT / "templates" / "template.yaml"
SCHEDULE_TEMPLATES = ROOT / "templates" / "schedules"
PROJECTS_DIR = ROOT / "projects"                    # one folder for each project; everything else is shared by all of them
PROJECT_DIR = PROJECTS_DIR / "sample_10mw"           # the one that opens when none is named
PROJECT_FILE = "project.yaml"                        # in its folder, beside layout, doors, windows and site
PROJECT = "project_inputs"                           # what the project file itself sends

Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Kind = Literal["text", "length", "weight", "power", "cooling", "share", "factor", "minutes", "count", "current", "voltage", "flow", "speed"]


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


class Template(Strict):
    """templates/template.yaml."""
    project_inputs: dict[Name, list[ProjectInput]]
    disciplines: dict[Name, Discipline]
    from_the_building_model: list[Name] = []
    made_of: dict[Name, list[str]] = {}
    brings: dict[Literal["power", "cooling"], Name] = {}
    buried: dict[str, Buried] = {}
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


class Project:
    """One project: its own values, and the template's where it says nothing.

    Attributes:
        name, source: As the project file gives them.
        template: The Template it follows.
        inputs: {input name: ProjectInput}, everything the template asks for.
        given: {input name: value}, in the engine's internal units.
        changes: {default name: Change}.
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
        self.inputs = inputs = {i.name: i for group in template.project_inputs.values() for i in group}
        for name in data:
            if name not in inputs:
                raise ValueError(f"{file}: '{name}' is not one of the project_inputs in the template ({', '.join(inputs)})")
        missing = [n for n, i in inputs.items() if data.get(n) is None and not i.optional]
        if missing:
            raise ValueError(f"{file}: still needed: {', '.join(missing)}")
        for name, value in data.items():
            self.given[name] = self._read(file, name, inputs[name].is_, value)
        self.changes = {}
        for c in listed:
            if c.name not in template.defaults:
                raise ValueError(f"{file}: changes: '{c.name}' is not one of the template's defaults ({', '.join(template.defaults)})")
            if c.name in self.changes:
                raise ValueError(f"{file}: changes: '{c.name}' is there twice")
            self._read(file, c.name, template.defaults[c.name].is_, c.value)
            self.changes[c.name] = c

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
    return Project(read_yaml(path), template or load_template(), Path(path).name)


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
