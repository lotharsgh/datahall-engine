"""Units at the edges: convert what people write into the engine's internal units.

Inside, the engine is SI and every node keeps the unit its rule declares (m, kPa,
kW, ...). Formulas are written against those units, so the declared unit of a
node can't be changed; what can change is how a value is written. A rule file
may say `value: 20 ft`, and the loader converts it to the node's declared unit
before the engine sees it.
"""
import math

import pint

UREG = pint.UnitRegistry()
UREG.define("psf = pound_force / foot ** 2")      # pressure, as US structural drawings give it

# Count labels in the rules: not physical units, so they count as dimensionless.
COUNTS = {"", "racks", "bars", "pieces", "ties", "bar diameters"}

# Per-count units: "kW/rack" behaves as kW in a formula.
PER_COUNT = {"kW/rack": "kW"}

# Unit-conversion constants, such as 1000 N per kN: dimensionless ratios a
# formula may divide by, named so no bare 1000 hides in a formula.
RATIOS = {"N/kN"}

# The one internal unit allowed for each physical quantity.
INTERNAL = ["m", "m²", "m³", "kg", "kg/m", "kPa", "kW", "m/s²", "kN"]

# Name suffixes that promise a unit: a node named *_m must be declared in m.
SUFFIXES = {"_m": "m", "_m2": "m²", "_m3": "m³", "_kg": "kg", "_kg_per_m": "kg/m",
            "_kpa": "kPa", "_kw": "kW", "_kn": "kN"}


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
    if "_" in name and last not in COUNTS and declared not in RATIOS:   # "bars" is a count, not the pressure unit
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
    if not isinstance(value, str):
        return value
    try:
        q = UREG.Quantity(value)
    except Exception as e:
        raise ValueError(f"can't read '{value}' as a value with a unit") from e
    try:
        return float(q.to(pint_units(declared)).magnitude)
    except pint.DimensionalityError as e:
        raise ValueError(f"'{value}' can't be converted to {declared}") from e


def _q_ceil(x):
    """ceil() for formulas evaluated with units: only a pure number can be rounded."""
    if isinstance(x, UREG.Quantity):
        return math.ceil(x.to(UREG.dimensionless).magnitude)
    return math.ceil(x)


QFUNCS = {"ceil": _q_ceil, "sqrt": lambda x: x ** 0.5, "min": min, "max": max}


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
            result = eval(n.formula, {"__builtins__": {}, **QFUNCS}, inputs)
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
