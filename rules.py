"""Load the design rules from YAML files in rules/ into a Graph.

Each discipline keeps its rules in its own file. Every file is checked against
the schema below before anything is added to the graph, so a missing source,
a misspelled field or a bad formula is reported with the file and rule name.
"""
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from graph_engine import Graph
from units import check_declared, load_settings, shower, to_internal

RULES_DIR = Path(__file__).parent / "rules"
REBAR_CATALOG = Path(__file__).parent / "catalog" / "rebar_us.yaml"

# Node names: lowercase letters, digits and underscores, starting with a letter.
NAME = Field(pattern=r"^[a-z][a-z0-9_]*$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Input(Strict):
    name: str = NAME
    value: int | float | str                         # a number in `units`, or a value with its own unit: "20 ft"
    units: str = ""
    category: Literal["requirement", "criterion", "constant"]
    source: str = Field(min_length=1)                # every input must say where it came from
    assumption: str = ""

    @model_validator(mode="after")
    def _units(self):
        """Declared unit must be the internal one; a value written with a unit is converted to it."""
        check_declared(self.name, self.units)
        self.value = to_internal(self.value, self.units)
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
    examples: list[Example] = []


def load_rule_files(folder=RULES_DIR):
    """Read and validate every rules/*.yaml file. Returns [(path, RuleFile), ...]."""
    files = []
    for path in sorted(Path(folder).glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        try:
            files.append((path, RuleFile.model_validate(data)))
        except ValidationError as e:
            raise ValueError(f"{path.name}: invalid rule file\n{e}") from e
    return files


def load_rebar_catalog(path=REBAR_CATALOG):
    """Read the bar-size catalog: {size: (diameter in m, weight in kg/m)}."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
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


def load_rules(folder=RULES_DIR):
    """Build the design graph from the rule files."""
    g = Graph()
    catalog = load_rebar_catalog()
    defined = {}                                     # node name -> file that defined it
    for path, rf in load_rule_files(folder):
        inputs = [*rf.inputs] + [i for b in rf.bars for i in bar_inputs(b, catalog)]
        g.bars |= {b.name: {"rule": b, "size": b.size} for b in rf.bars}
        for item in [*inputs, *rf.calculations, *rf.checks]:
            if item.name in defined:
                raise ValueError(f"'{item.name}' is defined in both "
                                 f"{defined[item.name]} and {path.name}")
            defined[item.name] = path.name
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
        except SyntaxError as e:
            raise ValueError(f"{path.name}: formula syntax error: {e.text}") from e
    g.order()        # fails now, naming the formula, if any rule uses an unknown node
    g.show = shower(load_settings().display)         # display units, from settings.yaml
    return g
