"""Units at the edges: convert what people write into the engine's internal units.

Inside, the engine is SI and every node keeps the unit its rule declares (m, kPa,
kW, ...). Formulas are written against those units, so the declared unit of a
node can't be changed; what can change is how a value is written. A rule file
may say `value: 20 ft`, and the loader converts it to the node's declared unit
before the engine sees it.
"""
import ast
import math
import re
from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import pint
import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from graph_engine import door_x, door_y, grid_gap, room_gap, shared_wall, turn_spare, wall_axis
from swings import swing_gap, wall_side

UREG = pint.UnitRegistry()
UREG.define("psf = pound_force / foot ** 2")      # pressure, as US structural drawings give it

SETTINGS_FILE = Path(__file__).parent / "settings.yaml"

# Count labels in the rules: not physical units, so they count as dimensionless.
COUNTS = {"", "racks", "bars", "pieces", "ties", "bar diameters", "rooms", "doors"}

# Per-count units: "kW/rack" behaves as kW in a formula.
PER_COUNT = {"kW/rack": "kW"}

# Unit-conversion constants, such as 1000 N per kN: dimensionless ratios a
# formula may divide by, named so no bare 1000 hides in a formula.
RATIOS = {"N/kN", "W/kW"}

# The one internal unit allowed for each physical quantity.
INTERNAL = ["m", "m²", "m³", "kg", "kg/m", "kPa", "kW", "m/s²", "kN", "m/s", "m³/s", "K", "kJ/m³/K", "A", "V"]

# Name suffixes that promise a unit: a node named *_m must be declared in m.
SUFFIXES = {"_m": "m", "_m2": "m²", "_m3": "m³", "_kg": "kg", "_kg_per_m": "kg/m",
            "_kpa": "kPa", "_kw": "kW", "_kn": "kN", "_m_per_s": "m/s", "_m3_per_s": "m³/s", "_k": "K",
            "_kj_per_m3_k": "kJ/m³/K", "_a": "A", "_v": "V"}


@lru_cache(maxsize=1000)
def pint_units(declared):
    """The pint unit for a declared unit string; counts become dimensionless.

    Args:
        declared: A unit as written in a rule file, such as "m", "kPa" or "racks".

    Returns:
        A pint Unit.

    Raises:
        ValueError: If pint doesn't know the unit.
    """
    declared = PER_COUNT.get(declared, declared)
    if declared in COUNTS:
        return UREG.dimensionless
    try:
        return UREG.Unit(declared)
    except (pint.UndefinedUnitError, AssertionError, ValueError) as e:
        raise ValueError(f"unknown unit '{declared}'") from e


@lru_cache(maxsize=20_000)                          # only a name that passes is kept: an error is raised every time
def check_declared(name, declared):
    """Check a node's declared unit: an internal unit, a count, or a ratio, and matching its name.

    Args:
        name: The node's name, such as "rack_width_m".
        declared: Its declared unit, such as "m".

    Raises:
        ValueError: If the unit isn't the internal one for its quantity (say "ft"
            for a length), or the name's suffix promises a different unit.
    """
    if declared not in COUNTS and declared not in PER_COUNT and declared not in RATIOS:
        unit = pint_units(declared)
        internal = next((u for u in INTERNAL if UREG.Unit(u).dimensionality == unit.dimensionality), None)
        if internal is None or UREG.Unit(internal) != unit:
            hint = f" (the internal unit is {internal}; write the value as 'value: 2 {declared}' instead)" \
                if internal else ""
            raise ValueError(f"'{name}': {declared} is not an internal unit{hint}")
    for suffix, unit in sorted(SUFFIXES.items(), key=lambda s: -len(s[0])):   # longest suffix first
        if name.endswith(suffix):
            if pint_units(declared) != pint_units(unit):       # kW/rack still satisfies _kw
                raise ValueError(f"'{name}': the name ends in {suffix}, so its unit must be {unit}, not '{declared}'")
            return
    last = name.rsplit("_", 1)[-1]
    counted = declared in COUNTS and declared != ""   # a count may be named anything: corner_ties_x_count, in ties
    if "_" in name and last not in COUNTS and declared not in RATIOS and not counted:   # "bars": a count, not a pressure
        try:
            foreign = UREG.Unit(last)
        except Exception:
            return                                            # an ordinary word, not a unit
        internal = next((u for u in INTERNAL if UREG.Unit(u).dimensionality == foreign.dimensionality), None)
        hint = f" (use _{next(k for k, v in SUFFIXES.items() if v == internal)[1:]} and write the value " \
               f"as 'value: 20 {last}')" if internal in SUFFIXES.values() else ""
        raise ValueError(f"'{name}': names end in the internal unit, not {last}{hint}")


def to_internal(value, declared):
    """Convert a value as written ("20 ft", "2 in", or a plain number) to the declared unit.

    Args:
        value: A number, already in the declared unit, or a string with its own
            unit, such as "20 ft".
        declared: The node's declared unit, such as "m".

    Returns:
        The value as a number in the declared unit.

    Raises:
        ValueError: If the string can't be read, or its unit doesn't fit (say
            "20 kg" for a length).
    """
    return _read_quantity(value, declared) if isinstance(value, str) else value


@lru_cache(maxsize=5000)
def _read_quantity(value, declared):
    """Text such as "20 ft" as a number in the declared unit."""
    try:
        q = UREG.Quantity(value)
    except Exception as e:
        raise ValueError(f"can't read '{value}' as a value with a unit") from e
    try:
        return float(q.to(pint_units(declared)).magnitude)
    except pint.DimensionalityError as e:
        raise ValueError(f"'{value}' can't be converted to {declared}") from e


TON = 3.51685                                        # kW in a ton of cooling
AMOUNTS = {"length": ("m", {"ft", "in", "m", "cm", "mm"}), "weight": ("kg", {"lb", "kg"}),
           "power": ("kW", {"kW", "MW"}), "cooling": ("kW", {"kW", "MW", "tons"}),
           "current": ("A", {"A"}), "voltage": ("V", {"V", "kV"}),
           "flow": ("m³/s", {"gpm"}), "speed": ("m/s", set())}
GPM = 6.30902e-5                                     # m³/s in a US gallon a minute


def read_amount(value, kind):
    """A plain value from a file that may be someone else's: a measurement, never a formula.

    Args:
        value: A number in the internal unit, or text such as "12 in".
        kind: A key of AMOUNTS, "share" (0 to 1), "factor" (1 to 10), "minutes" (up to 240), "hours" (up to 1000), "count" (a whole number) or "text".

    Returns:
        A number in the internal unit, or the text itself.

    Raises:
        ValueError: If it can't be read as that kind.
    """
    if kind == "text":
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise ValueError("write some text, up to 200 characters")
        return value.strip()
    number = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if kind in ("share", "count"):
        if not number or value < 0 or (kind == "share" and value > 1) or (kind == "count" and value != int(value)):
            wanted = "a number from 0 to 1" if kind == "share" else "a whole number, 0 or more"
            raise ValueError(f"can't read '{str(value)[:40]}'; write {wanted}")
        return value
    if kind == "factor":
        if not number or not 1 <= value <= 10:
            raise ValueError(f"can't read '{str(value)[:40]}'; write a number from 1 to 10")
        return value
    if kind == "hours":
        if not number or not 0 < value <= 1000:
            raise ValueError(f"can't read '{str(value)[:40]}'; write a number of hours, up to 1000")
        return value
    if kind == "minutes":
        if not number or not 0 < value <= 240:
            raise ValueError(f"can't read '{str(value)[:40]}'; write a number of minutes, up to 240")
        return value
    if number and abs(value) < 1e9:
        return float(value)
    internal, known = AMOUNTS[kind]
    found = re.fullmatch(r"\s*(-?\d{1,9}(?:\.\d{1,6})?)\s*([A-Za-z]+)\s*", value) if isinstance(value, str) else None
    if not found or found[2] not in known:
        raise ValueError(f"can't read '{str(value)[:40]}' as a {kind}; write a number and one of {', '.join(sorted(known))}")
    counted = {"tons": TON, "gpm": GPM}
    return float(found[1]) * counted[found[2]] if found[2] in counted else to_internal(f"{found[1]} {found[2]}", internal)


def in_mw(kw):
    """Power or cooling in words: MW from 1 MW up, to three figures, and kW below that."""
    return f"{kw:,.0f} kW" if abs(kw) < 999.5 else f"{float(f'{kw / 1000:.3g}'):g} MW"


def amount(kind):
    """A pydantic field type for a plain measurement: a number in the internal unit, or text such as "12 in"."""
    return Annotated[float, BeforeValidator(lambda value: read_amount(value, kind)), Field(allow_inf_nan=False)]


def _q_ceil(x):
    """ceil() for formulas evaluated with units: only a pure number can be rounded."""
    if isinstance(x, UREG.Quantity):
        return math.ceil(x.to(UREG.dimensionless).magnitude)
    return math.ceil(x)


def _q_grid_gap(a0, da, na, b0, db, nb):
    """grid_gap() for formulas evaluated with units: the counts must be pure numbers."""
    count = lambda n: n.to(UREG.dimensionless).magnitude if isinstance(n, UREG.Quantity) else n
    return grid_gap(a0, da, count(na), b0, db, count(nb))


def _q_swing_gap(*numbers):
    """swing_gap() on quantities: the centre, width and wall of each door are lengths, the rest plain numbers."""
    plain = [v.to("m").magnitude if i % 8 in (1, 2, 3, 4) else getattr(v, "magnitude", v) for i, v in enumerate(numbers)]
    return UREG.Quantity(swing_gap(*plain), "m")


QFUNCS = {"ceil": _q_ceil, "sqrt": lambda x: x ** 0.5, "min": min, "max": max, "grid_gap": _q_grid_gap, "room_gap": room_gap,
          "wall_axis": wall_axis, "shared_wall": shared_wall, "door_x": door_x, "door_y": door_y, "turn_spare": turn_spare,
          "swing_gap": _q_swing_gap, "wall_side": wall_side}


class _Switches(ast.NodeTransformer):
    """Turn each comparison inside arithmetic into 0 or 1, as plain Python does with True and False."""
    def visit_BinOp(self, node):
        self.generic_visit(node)
        for side in ("left", "right"):
            part = getattr(node, side)
            if isinstance(part, ast.Compare):
                setattr(node, side, ast.Call(ast.Name("int", ast.Load()), [part], []))
        return node


def _numeric_switches(formula):
    """A formula with (corner_detail == 1) * length written as int(corner_detail == 1) * length:
    pint won't multiply a quantity by True, though plain Python treats True as 1."""
    tree = _Switches().visit(ast.parse(formula, mode="eval"))
    return ast.unparse(ast.fix_missing_locations(tree))


def check_formula_units(g):
    """Evaluate every formula with units attached and compare with the plain result.

    Each input becomes a pint quantity in its declared unit. A formula that mixes
    dimensions (adds metres to kilograms, compares kPa with metres) fails
    outright; one with the right dimension but a hidden conversion (a bare
    1000 turning N into kN) gives a different number once pint does the
    conversion itself, so it fails too.

    Args:
        g: A built Graph, with values computed or computable.

    Returns:
        A list of "node: problem" strings; empty when every formula agrees.
    """
    problems = []
    for name in g.order():
        n = g.nodes[name]
        if not n.formula:
            continue
        plain = g.get(name)
        inputs = {d: g.get(d) if g.nodes[d].units in COUNTS            # counts stay plain numbers
                  else UREG.Quantity(g.get(d), pint_units(g.nodes[d].units)) for d in n.deps}
        try:
            result = eval(_numeric_switches(n.formula), {"__builtins__": {}, "int": int, **QFUNCS}, inputs)
            if n.category == "check":
                if bool(result) != bool(plain):
                    problems.append(f"{name}: gives {result} with units, {plain} without")
                continue
            if not isinstance(result, UREG.Quantity):
                result = UREG.Quantity(result, UREG.dimensionless)
            value = result.to(pint_units(n.units)).magnitude
        except pint.DimensionalityError as e:
            problems.append(f"{name}: units don't fit ({e})")
            continue
        if not math.isclose(value, plain, rel_tol=1e-9, abs_tol=1e-12):
            problems.append(f"{name}: {plain} as computed, but {value} {n.units} with units "
                            f"(a hidden conversion factor?)")
    return problems


# ---------------------------------------------------------------- display units

class Display(BaseModel):
    """How values are shown: the system, inch rounding and the US unit for each internal unit.

    Attributes:
        system: "us" shows values in the `us` units; "si" shows the internal units.
        fraction: Inches are rounded to 1/fraction of an inch (8 gives 1/8").
        us: Internal unit -> US display unit, such as "kPa": "psf". "ft-in" is
            feet and inches for lengths: under 12" in inches (8", 5/8"), 12" and
            up in feet and inches (1'-0", 35'-4").
    """
    model_config = ConfigDict(extra="forbid")
    system: Literal["us", "si"]
    fraction: Literal[1, 2, 4, 8, 16, 32, 64] = 8
    us: dict[str, str]

    @field_validator("us")
    @classmethod
    def _units_convert(cls, us):
        """Each key is an internal unit and each value a unit it converts to."""
        for internal, shown in us.items():
            if internal not in INTERNAL:
                raise ValueError(f"'{internal}' is not an internal unit ({', '.join(INTERNAL)})")
            if shown == "ft-in":
                if internal != "m":
                    raise ValueError(f"ft-in is for lengths (m), not {internal}")
                continue
            if UREG.Unit(internal).dimensionality != pint_units(shown).dimensionality:
                raise ValueError(f"{internal} can't be shown in {shown}")
        return us


class Settings(BaseModel):
    """The settings file: user choices that change what is shown, never what is computed."""
    model_config = ConfigDict(extra="forbid")
    display: Display


@lru_cache(maxsize=64)
def _parsed(text):
    """YAML text as plain data. Kept, because the studio and the tests read the same files again and again."""
    return yaml.load(text, Loader=yaml.SafeLoader)


def read_yaml(path):
    """Read a YAML file as plain data (safe: no Python objects).

    The file is read every time, and parsed again only when its text has changed.

    Args:
        path: The file, in UTF-8.

    Returns:
        Dicts, lists, strings and numbers, yours to change; None for an empty file.
    """
    return deepcopy(_parsed(Path(path).read_text(encoding="utf-8")))


def load_settings(path=SETTINGS_FILE):
    """Read and validate settings.yaml.

    Args:
        path: The settings file; defaults to settings.yaml beside this module.

    Returns:
        A validated Settings.

    Raises:
        pydantic.ValidationError: If a field is missing, misspelled or out of range,
            or a display unit doesn't fit its internal unit.
    """
    return Settings.model_validate(read_yaml(path))


def _inches(inches):
    """Inches as drawings write them: 8", 5/8", 3 1/2" (no feet)."""
    whole, part = divmod(Fraction(inches), 1)
    if part == 0:
        return f'{whole}"'
    return f'{part}"' if whole == 0 else f'{whole} {part}"'


def ft_in(metres, fraction=8):
    """A length in feet and inches: under 12" in inches, 12" and up as feet-inches.

    Args:
        metres: The length in m.
        fraction: Round to 1/fraction of an inch.

    Returns:
        Text such as '8"', '5/8"', "1'-0\"", "35'-4 1/2\"" or "-6\"".
    """
    inches = Fraction(round(abs(metres) / 0.0254 * fraction), fraction)   # rounded first, so 11.99" is 1'-0"
    sign = "-" if metres < 0 and inches else ""
    if inches < 12:
        return sign + _inches(inches)
    feet, rest = divmod(inches, 12)
    return f"{sign}{feet}'-{'0 ' if 0 < rest < 1 else ''}{_inches(rest)}"          # 5'-0 1/8", as drawings write it


def show(value, declared, display):
    """A value as the display settings show it, without the internal value.

    Args:
        value: The value in its declared (internal) unit.
        declared: Its declared unit, such as "m" or "racks".
        display: A Display, from load_settings().display.

    Returns:
        Text such as '8"', "115.754 psf", "250 racks" or "PASS"-style booleans as True/False.
    """
    from graph_engine import fmt                      # imported here: graph_engine stays free of units
    target = display.us.get(declared) if display.system == "us" else None
    if target is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return f"{fmt(value)} {declared}".rstrip()
    if target == "ft-in":
        return ft_in(value, display.fraction)
    return f"{fmt(UREG.Quantity(value, pint_units(declared)).to(pint_units(target)).magnitude)} {target}"


def shower(display):
    """A show(value, declared) function bound to these display settings, for Graph.show."""
    return lambda value, declared: show(value, declared, display)
