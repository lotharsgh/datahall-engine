"""Load the design rules from YAML files in rules/ into a Graph.

Each discipline keeps its rules in its own file. Every file is checked against
the schema below before anything is added to the graph, so a missing source,
a misspelled field or a bad formula is reported with the file and rule name.
"""
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from graph_engine import Graph
from doors import Access, Door, Exit, Route, access_nodes, access_section
from openings import clash_nodes
from project import PROJECT_DIR, PROJECT_FILE, load_project, load_template
from rooms import SECTION as ROOMS, Layout, Room, RoomRule, Wall, item_node, layout_nodes, rooms_section
from site_plan import SITE_FILE, load_site
from units import COUNTS, check_declared, load_settings, read_yaml, shower, to_internal
from windows import Glazing, Window, WindowCatalog, window_nodes, windows_section

RULES_DIR = Path(__file__).parent / "rules"
WINDOW_CATALOG = Path(__file__).parent / "catalog" / "windows.yaml"
REBAR_CATALOG = Path(__file__).parent / "catalog" / "rebar_us.yaml"
LAYOUT_FILE = "layout.yaml"                          # in a project's folder
PLACED = ("rooms", "walls", "room_rules", "doors", "entrance", "exits", "routes")     # what a layout holds

# Node names: lowercase letters, digits and underscores, starting with a letter.
NAME = Field(pattern=r"^[a-z][a-z0-9_]*$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Input(Strict):
    name: str = NAME
    value: int | float | str | None = None           # a number in `units`, or a value with its own unit: "20 ft"
    from_project: str | None = None                  # the project input that sets it, over any value here
    units: str = ""
    category: Literal["requirement", "criterion", "constant"]
    source: str | None = Field(default=None, min_length=1)     # required with a value: it must say where it came from
    assumption: str = ""

    @model_validator(mode="after")
    def _units(self):
        """Declared unit must be the internal one; a value written with a unit is converted to it."""
        if self.value is None and self.from_project is None:
            raise ValueError(f"'{self.name}' needs a value, or from_project with the project input that sets it")
        if self.value is not None and self.source is None:
            raise ValueError(f"'{self.name}' has a value, so it needs a source")
        check_declared(self.name, self.units)
        self.value = to_internal(self.value, self.units)
        return self

    def for_project(self, project):
        """This input as one project has it: the project's own value when it gives one."""
        if self.from_project is None:
            return self
        if self.from_project in project.worked_out:
            return self.model_copy(update={"value": project.worked_out[self.from_project], "source": project.source})
        if self.from_project not in project.inputs:
            raise ValueError(f"'{self.name}': '{self.from_project}' is not one of the project_inputs in the template")
        if self.from_project in project.given:
            return self.model_copy(update={"value": project.given[self.from_project], "source": project.source, "assumption": ""})
        if self.value is None:
            raise ValueError(f"'{self.name}': the project must give {self.from_project}")
        return self


class Calculation(Strict):
    name: str = NAME
    formula: str
    units: str = ""
    assumption: str = ""
    source: str = ""

    @model_validator(mode="after")
    def _units(self):
        """Declared unit must be the internal one, and match the name's suffix."""
        check_declared(self.name, self.units)
        return self


class Bar(Strict):
    """A reinforcing bar chosen by size for one area, such as the slab mat."""
    name: str = NAME                                 # becomes <name>_dia_m and <name>_weight_kg_per_m
    size: str                                        # a size in the catalog, such as "#4"
    source: str = Field(min_length=1)
    assumption: str = ""


class BarListItem(Strict):
    """One line of the bar list (bending schedule): a bar mark, its shape and where its numbers come from."""
    mark: str = Field(min_length=1)                  # the fabricator's tag, such as "T1"
    bar: str = NAME                                  # a bar from a bars: list; its size and weight
    shape: str = Field(min_length=1)                 # in words, such as "closed stirrup, two 135° hooks"
    length: str = NAME                               # node: cut length of one piece, m
    count: str = NAME                                # node: how many pieces
    note: str = ""


class Check(Strict):
    name: str = NAME
    rule: str                                        # a comparison, e.g. a <= b
    message: str = Field(min_length=1)               # shown when the check fails


class Example(Strict):
    """A worked example for one calculation or check: its direct inputs and the hand-calculated result."""
    node: str
    given: dict[str, int | float]
    expect: bool | int | float
    note: str = Field(min_length=1)                  # the hand calculation
    rel: float = 1e-6                                # relative tolerance for numbers


class RuleFile(Strict):
    discipline: str
    inputs: list[Input] = []
    bars: list[Bar] = []
    calculations: list[Calculation] = []
    checks: list[Check] = []
    bar_list: list[BarListItem] = []
    rooms: list[Room] = []                           # rooms, walls and location rules: see rooms.py
    walls: list[Wall] = []
    room_rules: list[RoomRule] = []
    doors: list[Door] = []                           # doors, ways out and delivery routes: see doors.py
    entrance: str | None = None                      # the room inside doors open away from
    exits: list[Exit] = []
    routes: list[Route] = []
    examples: list[Example] = []


def load_rule_files(folder=RULES_DIR):
    """Read and validate every rules/*.yaml file. Returns [(path, RuleFile), ...]."""
    files = []
    for path in sorted(Path(folder).glob("*.yaml")):
        data = read_yaml(path) or {}
        try:
            files.append((path, RuleFile.model_validate(data)))
        except ValidationError as e:
            raise ValueError(f"{path.name}: invalid rule file\n{e}") from e
    return files


class DoorSchedule(Strict):
    """doors.yaml: the doors, in a file of their own so the studio can save them."""
    doors: list[Door] = []


class WindowSchedule(Strict):
    """windows.yaml: the windows."""
    windows: list[Window] = []


def load_layout(folder):
    """A project's layout.yaml, its rooms and what goes with them, as a RuleFile; None when there is no such file."""
    path = Path(folder) / LAYOUT_FILE
    if not path.exists():
        return None
    try:
        rf = RuleFile.model_validate(read_yaml(path) or {})
    except ValidationError as e:
        raise ValueError(f"{Path(folder).name}/{path.name}: invalid layout\n{e}") from e
    extra = sorted(rf.model_fields_set - {"discipline", *PLACED})
    if extra:
        raise ValueError(f"{Path(folder).name}/{path.name}: {', '.join(extra)} go in rules/, which every project shares")
    return rf


def _load_schedule(folder, name, schema):
    """One schedule file's list, validated; None when there is no such file."""
    path = Path(folder) / f"{name}s.yaml"
    if not path.exists():
        return None
    try:
        return getattr(schema.model_validate(read_yaml(path) or {}), f"{name}s")
    except ValidationError as e:
        raise ValueError(f"{path.name}: invalid {name} schedule\n{e}") from e


def load_door_schedule(folder=PROJECT_DIR):
    """Read and validate a folder's doors.yaml: a list of Door, or None when there is no such file."""
    return _load_schedule(folder, "door", DoorSchedule)


def load_window_schedule(folder=PROJECT_DIR):
    """Read and validate a folder's windows.yaml: a list of Window, or None when there is no such file."""
    return _load_schedule(folder, "window", WindowSchedule)


def load_window_catalog(path=WINDOW_CATALOG):
    """Read and validate the window sizes there are to choose from: a WindowCatalog."""
    try:
        return WindowCatalog.model_validate(read_yaml(path) or {})
    except ValidationError as e:
        raise ValueError(f"catalog/{Path(path).name}: invalid window catalog\n{e}") from e


def load_rebar_catalog(path=REBAR_CATALOG):
    """Read the bar-size catalog: {size: (diameter in m, weight in kg/m)}."""
    data = read_yaml(path)
    return {size: (to_internal(d["diameter"], "m"), to_internal(d["weight"], "kg/m"))
            for size, d in data["sizes"].items()}


def bar_inputs(bar, catalog):
    """The two input nodes a bar choice makes: its diameter and its weight per length."""
    if bar.size not in catalog:
        raise ValueError(f"'{bar.name}': unknown bar size '{bar.size}' "
                         f"(the catalog has {', '.join(catalog)})")
    dia, weight = catalog[bar.size]
    source = f"{bar.source}; {bar.size} per catalog/rebar_us.yaml (ASTM A615 nominal)"
    note = f"{bar.size} bar" + (f"; {bar.assumption}" if bar.assumption else "")
    return [Input(name=f"{bar.name}_dia_m", value=dia, units="m", category="criterion",
                  source=source, assumption=note),
            Input(name=f"{bar.name}_weight_kg_per_m", value=weight, units="kg/m",
                  category="criterion", source=source, assumption=note)]


def set_bar(g, name, size, catalog=None):
    """Pick another catalog size for a bar: its diameter and weight nodes change.

    The nodes' source names the pick and the rule file's size, so the calculation
    package shows the size isn't the one in the rule file. Picking the rule
    file's size again restores its source.

    Args:
        g: The design graph, from load_rules().
        name: A bar's name from a `bars:` list, such as "slab_bar".
        size: A size in the catalog, such as "#6".
        catalog: {size: (diameter, weight)}; read from the catalog file when None.

    Raises:
        ValueError: If the bar or the size isn't known.
    """
    if name not in g.bars:
        raise ValueError(f"'{name}': not a bar in the rule files (bars: {', '.join(g.bars)})")
    rule = g.bars[name]["rule"]                        # the rule file's Bar
    pick = rule if size == rule.size else rule.model_copy(
        update={"size": size, "source": f"studio pick, rule file has {rule.size} ({rule.source})"})
    for made in bar_inputs(pick, catalog or load_rebar_catalog()):
        g.set(made.name, made.value)
        g.nodes[made.name].source, g.nodes[made.name].assumption = made.source, made.assumption
    g.bars[name]["size"] = size


def load_rules(folder=RULES_DIR, doors=None, place=None, windows=None, catalog=None, project=None):
    """Build the design graph from the rule files.

    Args:
        folder: The folder of rule files.
        doors: A list of doors.Door to use in place of the listed ones, such as the
            studio's edited table; None for the ones in the files.
        place: The project's folder, with its layout, doors, windows and site; None for the
            sample project with the repo's own rules, and for none with any other folder.
        windows: A list of windows.Window to use in place of the listed ones, or None.
        catalog: A windows.WindowCatalog to use in place of catalog/windows.yaml, or None.
        project: The project.Project whose values the rules run on; None for the one in `place`,
            or the sample project's.

    Returns:
        The Graph.

    Raises:
        ValueError: If a rule file is invalid, or the lists don't fit each other.
    """
    g = Graph()
    rebar = load_rebar_catalog()
    defined = {}                                     # node name -> file that defined it
    files = load_rule_files(folder)
    if place is None and Path(folder) == RULES_DIR:
        place = PROJECT_DIR
    placed = load_layout(place) if place else None
    if placed and placed.discipline not in {rf.discipline for _, rf in files}:
        raise ValueError(f"{LAYOUT_FILE}: no rule file is for '{placed.discipline}'")
    if placed:                                       # the rooms join the rules of the discipline that places them
        if any(rf.rooms for _, rf in files):
            raise ValueError(f"rooms are listed in rules/ and in {LAYOUT_FILE}; keep one")
        files = [(path, rf.model_copy(update={k: getattr(placed, k) for k in PLACED}) if rf.discipline == placed.discipline else rf) for path, rf in files]
    if project is None and place and (Path(place) / PROJECT_FILE).exists():
        project = load_project(Path(place) / PROJECT_FILE)
    listed = load_door_schedule(place) if place else None
    if windows is None:
        windows = load_window_schedule(place) if place else None
    for path, rf in files:
        if rf.rooms:
            if rf.doors and listed is not None:
                raise ValueError(f"{path.name}: doors are listed here and in doors.yaml; keep one")
            use = doors if doors is not None else listed
            rf = rf if use is None else rf.model_copy(update={"doors": use})
        try:
            if any(i.from_project for i in rf.inputs):
                project = project or load_project()
            given = [i.for_project(project) for i in rf.inputs]
        except ValueError as e:
            raise ValueError(f"{path.name}: {e}") from e
        inputs = given + [i for b in rf.bars for i in bar_inputs(b, rebar)]
        g.bars |= {b.name: {"rule": b, "size": b.size} for b in rf.bars}
        try:
            layout, access, glazing, made = _layout(g, rf, windows, catalog)
        except SyntaxError as e:
            raise ValueError(f"{path.name}: formula syntax error: {e.text}") from e
        except ValueError as e:
            raise ValueError(f"{path.name}: {e}") from e
        for name in [*(item.name for item in [*inputs, *rf.calculations, *rf.checks]), *(m["name"] for m in made)]:
            if name in defined:
                raise ValueError(f"'{name}' is defined in both "
                                 f"{defined[name]} and {path.name}")
            defined[name] = path.name
        try:
            for i in inputs:
                g.add(i.name, value=i.value, units=i.units, category=i.category,
                      source=i.source, assumption=i.assumption, discipline=rf.discipline)
            for c in rf.calculations:
                g.add(c.name, c.formula, units=c.units, assumption=c.assumption,
                      source=c.source, discipline=rf.discipline)
            for k in rf.checks:
                g.add(k.name, k.rule, category="check", message=k.message,
                      discipline=rf.discipline)
            for m in made:
                g.add(**m, discipline=rf.discipline)
            if layout:
                g.layout, g.access, g.glazing = layout, access, glazing
                g.openings = _openings(access, glazing)
        except SyntaxError as e:
            raise ValueError(f"{path.name}: formula syntax error: {e.text}") from e
    g.project = project
    g.place = Path(place) if place else None
    if place and g.layout:
        g.site = load_site(Path(place) / SITE_FILE, g.layout.rooms, project.template if project else load_template())
    g.order()        # fails now, naming the formula, if any rule uses an unknown node
    g.bar_list = _checked_bar_list(g, [(path.name, item) for path, rf in files for item in rf.bar_list])
    if g.bar_list:
        g.schedules.append(bar_list_section)
    if g.layout:
        g.schedules.append(rooms_section)
    if g.access:
        g.schedules.append(access_section)
    if g.glazing:
        g.schedules.append(windows_section)
    g.show = shower(load_settings().display)         # display units, from settings.yaml
    return g


def _openings(access, glazing):
    """Every door and window: {prefix: (between, True when it has a sill)}."""
    doors = {k: (d.between, False) for k, d in access.doors.items()} if access else {}
    return doors | ({k: (w.between, True) for k, w in glazing.windows.items()} if glazing else {})


def _layout(g, rf, windows, catalog):
    """A rule file's rooms: (Layout, Access or None, Glazing or None, the nodes they make); nothing without rooms."""
    if not rf.rooms:
        if rf.walls or rf.room_rules or rf.doors or rf.exits or rf.routes:
            raise ValueError("walls, room_rules, doors, exits and routes go in the file that has the rooms")
        return None, None, None, []
    if g.layout:
        raise ValueError("another rule file already has rooms; one discipline places every room")
    layout = Layout(rf.rooms, rf.walls, rf.room_rules)
    access = Access(layout, rf.doors, rf.exits, rf.routes, rf.entrance) if rf.doors or rf.exits or rf.routes else None
    glazing = Glazing(layout, windows, catalog or load_window_catalog(WINDOW_CATALOG)) if windows else None
    made = layout_nodes(layout) + (access_nodes(access) if access else []) + (window_nodes(glazing) if glazing else [])

    def node(name, formula, units):
        """Add one calculation."""
        made.append(item_node(name, formula, units, schedule=ROOMS))

    def check(name, rule, message, detail):
        """Add one pass/fail check."""
        made.append({"name": name, "formula": rule, "category": "check", "message": message, "detail": detail, "schedule": ROOMS})

    clash_nodes(_openings(access, glazing), node, check)
    return layout, access, glazing, made


def _checked_bar_list(g, items):
    """The bar list's lines, each checked against the graph: known bar, nodes and units, unique marks."""
    marks = set()
    for file, item in items:
        where = f"{file}: bar list {item.mark}"
        if item.mark in marks:
            raise ValueError(f"{where}: the mark is used twice")
        marks.add(item.mark)
        if item.bar not in g.bars:
            raise ValueError(f"{where}: '{item.bar}' is not in a bars: list")
        for field, units in (("length", {"m"}), ("count", COUNTS)):
            name = getattr(item, field)
            if name not in g.nodes:
                raise ValueError(f"{where}: {field} '{name}' is not a node")
            if g.nodes[name].units not in units:
                raise ValueError(f"{where}: {field} '{name}' is in '{g.nodes[name].units}', not {' or '.join(sorted(units))}")
    return [item for _, item in items]


def bar_list_rows(g):
    """The bar list as it stands: one row per mark that has pieces in this design.

    Args:
        g: The design graph, from load_rules().

    Returns:
        Dicts with mark, size, shape, length_m (one piece), count, total_m,
        weight_kg and note; marks with no pieces (another tie type, say) are left out.
    """
    rows = []
    for item in g.bar_list:
        count = round(g.get(item.count))
        if count <= 0:
            continue
        length = g.get(item.length)
        total = count * length
        rows.append({"mark": item.mark, "size": g.bars[item.bar]["size"], "shape": item.shape,
                     "length_m": length, "count": count, "total_m": total,
                     "weight_kg": total * g.get(f"{item.bar}_weight_kg_per_m"), "note": item.note})
    return rows


def bar_list_section(g):
    """The bar list for the calculation package: ("Bar list", Markdown lines), in display units."""
    rows = bar_list_rows(g)
    lines = ["Pieces to order and bend, by mark. Straight bars are ordered in stock lengths and cut "
             "to fit, so this is more steel than the bars in place (`rebar_total_kg`).", "",
             "| Mark | Size | Shape | Length | Count | Total length | Weight | Note |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        lines.append(f"| {r['mark']} | {r['size']} | {r['shape']} | {g.shown(r['length_m'], 'm')} | {r['count']} "
                     f"| {g.shown(r['total_m'], 'm')} | {g.shown(r['weight_kg'], 'kg')} | {r['note']} |")
    total = sum(r["weight_kg"] for r in rows)
    lines.append(f"| **Total** | | | | {sum(r['count'] for r in rows)} | | **{g.shown(total, 'kg')}** | |")
    return "Bar list", lines


def bar_list_csv(g):
    """The bar list as CSV text for a fabricator: lengths in display units and in metres."""
    import csv
    import io
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["mark", "size", "shape", "length", "length_m", "count", "total_m", "weight_kg", "note"])
    for r in bar_list_rows(g):
        w.writerow([r["mark"], r["size"], r["shape"], g.shown(r["length_m"], "m"), round(r["length_m"], 4),
                    r["count"], round(r["total_m"], 3), round(r["weight_kg"], 2), r["note"]])
    return out.getvalue()
