"""Load the design rules from YAML files in rules/ into a Graph.

Each discipline keeps its rules in its own file. Every file is checked against
the schema below before anything is added to the graph, so a missing source,
a misspelled field or a bad formula is reported with the file and rule name.
"""
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from graph_engine import Graph

RULES_DIR = Path(__file__).parent / "rules"

# Node names: lowercase letters, digits and underscores, starting with a letter.
NAME = Field(pattern=r"^[a-z][a-z0-9_]*$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Input(Strict):
    name: str = NAME
    value: int | float
    units: str = ""
    category: Literal["requirement", "criterion", "constant"]
    source: str = Field(min_length=1)                # every input must say where it came from
    assumption: str = ""


class Calculation(Strict):
    name: str = NAME
    formula: str
    units: str = ""
    assumption: str = ""
    source: str = ""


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


def load_rules(folder=RULES_DIR):
    """Build the design graph from the rule files."""
    g = Graph()
    defined = {}                                     # node name -> file that defined it
    for path, rf in load_rule_files(folder):
        for item in [*rf.inputs, *rf.calculations, *rf.checks]:
            if item.name in defined:
                raise ValueError(f"'{item.name}' is defined in both "
                                 f"{defined[item.name]} and {path.name}")
            defined[item.name] = path.name
        try:
            for i in rf.inputs:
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
    return g
