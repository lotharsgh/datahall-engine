"""The design studio's controls, read from standards/studio.yaml.

The file says which inputs get a control in the studio's sidebar, grouped in
collapsible sections by discipline, with each slider's range in the units shown
for each display system. app.py only draws what this module gives it, so adding
a control is a line of YAML, and no input or range lives in the app's code.
"""
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from units import COUNTS, PER_COUNT, RATIOS, UREG, pint_units, read_yaml

STUDIO_FILE = Path(__file__).parent / "standards" / "studio.yaml"
NAME = "Data Hall 3"


def studio_title(label=""):
    """The studio's heading and tab title: its name, plus a label such as "Development".

    Args:
        label: Set per deployment (the STUDIO_LABEL secret), so a test copy of the
            studio can't be mistaken for the live one; "" for the live studio.

    Returns:
        "Data Hall 3", or "Data Hall 3 · Development" with a label.
    """
    label = (label or "").strip()
    return f"{NAME} · {label}" if label else NAME


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Control(Strict):
    """One control: a slider with a range per display system, a pick-one list, or a bar size.

    A slider or pick-one list changes an input `node`. A `bar` control picks a size
    for a bar from a rule file's `bars:` list, from the sizes in the rebar catalog.
    """
    node: str | None = None
    bar: str | None = None
    label: str = Field(min_length=1)
    help: str | None = None                                # a tip beside the label
    si: tuple[float, float, float, str] | None = None     # min, max, step, unit shown
    us: tuple[float, float, float, str] | None = None
    choices: dict[int, str] | None = None                  # value -> what it means

    @model_validator(mode="after")
    def _slider_or_choices(self):
        """A slider needs both ranges, a pick-one control needs choices; never both."""
        if (self.node is None) == (self.bar is None):
            raise ValueError(f"{self.node or self.bar}: give a node or a bar, not both or neither")
        if self.bar is not None:
            if self.si or self.us or self.choices:
                raise ValueError(f"{self.bar}: a bar control takes its sizes from the catalog: no ranges or choices")
            return self
        slider = self.si is not None or self.us is not None
        if slider == (self.choices is not None):
            raise ValueError(f"{self.node}: give si and us ranges for a slider, or choices, not both or neither")
        if slider:
            if self.si is None or self.us is None:
                raise ValueError(f"{self.node}: a slider needs both an si and a us range")
            for system, (lo, hi, step, _) in (("si", self.si), ("us", self.us)):
                if not lo < hi or step <= 0 or step > hi - lo:
                    raise ValueError(f"{self.node}: {system} range needs min < max and 0 < step <= max - min")
        elif not self.choices:
            raise ValueError(f"{self.node}: choices can't be empty")
        return self


class Section(Strict):
    title: str = Field(min_length=1)
    expanded: bool = False                         # open when the studio starts
    controls: list[Control] = Field(min_length=1)


class Studio(Strict):
    studio: Literal["controls"]
    source: str = Field(min_length=1)
    sections: list[Section] = Field(min_length=1)


def load_studio(path=STUDIO_FILE):
    """Read and validate the studio controls.

    Args:
        path: The controls file; defaults to standards/studio.yaml.

    Returns:
        A validated Studio.

    Raises:
        ValueError: If the file doesn't match the schema, naming the file and the field.
    """
    data = read_yaml(path) or {}
    try:
        return Studio.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"{Path(path).name}: invalid studio controls\n{e}") from e


def _plain(unit):
    """A count, a per-count unit or a ratio: shown as declared, never converted."""
    return unit in COUNTS or unit in PER_COUNT or unit in RATIOS


def problems(studio, g):
    """Every way the controls disagree with the design: checked against the built graph.

    Args:
        studio: A Studio, from load_studio().
        g: The design graph.

    Returns:
        A list of "node: problem" strings; empty when every control fits its input.
    """
    found, seen = [], set()
    for control in (c for s in studio.sections for c in s.controls):
        name = control.node or control.bar
        if name in seen:
            found.append(f"{name}: has two controls")
        seen.add(name)
        if control.bar is not None:
            if name not in g.bars:
                found.append(f"{name}: not a bar in the rule files")
            continue
        n = g.nodes.get(name)
        if n is None:
            found.append(f"{name}: not a node in the rule files")
            continue
        if n.formula:
            found.append(f"{name}: calculated, not an input")
        elif n.category == "constant":
            found.append(f"{name}: a constant can't be changed")
        if control.choices is not None:
            if n.value not in control.choices:
                found.append(f"{name}: baseline value {n.value} isn't one of the choices")
            continue
        for system, (_, _, _, unit) in (("si", control.si), ("us", control.us)):
            if unit == "%":
                if n.units != "":
                    found.append(f"{name}: {system} unit '%' is for a share from 0 to 1, not '{n.units}'")
            elif _plain(n.units) or _plain(unit):
                if unit != n.units:
                    found.append(f"{name}: {system} unit '{unit}' must be '{n.units}' (not converted)")
            elif pint_units(unit).dimensionality != pint_units(n.units).dimensionality:
                found.append(f"{name}: {system} unit '{unit}' doesn't fit '{n.units}'")
    return found


def _convert(value, frm, to):
    """A value from one unit to another; counts and ratios pass through. A share, such as 0.7, is 70 in %."""
    if "%" in (frm, to) and frm != to:
        return value * 100 if to == "%" else value / 100
    if frm == to or _plain(frm):
        return value
    return UREG.Quantity(value, pint_units(frm)).to(pint_units(to)).magnitude


def slider_range(control, declared, baseline, system):
    """A slider's range in the units shown, starting at the baseline rounded to a step.

    Args:
        control: A slider Control.
        declared: The input's declared (internal) unit.
        baseline: Its baseline value, in that unit.
        system: "us" or "si".

    Returns:
        (min, max, step, unit, start): whole numbers when the range is whole numbers,
        so the slider shows 250 psf, not 250.0.
    """
    lo, hi, step, unit = control.us if system == "us" else control.si
    whole = all(float(x).is_integer() for x in (lo, hi, step))
    kind = int if whole else float
    start = round(_convert(baseline, declared, unit) / step) * step
    start = min(max(start, lo), hi)                 # a baseline outside the range starts at its end
    return kind(lo), kind(hi), kind(step), unit, kind(round(start, 6))


def picked_value(picked, start, baseline, unit, declared):
    """The internal value for a slider position: the exact baseline while untouched."""
    return baseline if picked == start else _convert(picked, unit, declared)
