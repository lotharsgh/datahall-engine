"""Units at the edges: conversion on load, internal-unit enforcement, bar sizes, formula units."""
import pytest

import graph_engine
import rules
import units


def test_values_written_in_us_units_convert_to_metres():
    assert units.to_internal("20 ft", "m") == pytest.approx(6.096)
    assert units.to_internal("2 in", "m") == pytest.approx(0.0508)
    assert units.to_internal(1.5, "m") == 1.5                     # plain numbers are already internal


def test_a_value_in_the_wrong_kind_of_unit_is_rejected():
    with pytest.raises(ValueError, match="can't be converted"):
        units.to_internal("20 kg", "m")
    with pytest.raises(ValueError, match="can't read"):
        units.to_internal("twenty feet", "m")


def test_unknown_unit_is_rejected():
    with pytest.raises(ValueError, match="unknown unit"):
        units.pint_units("blorps")


def test_declared_unit_must_be_the_internal_one():
    with pytest.raises(ValueError, match="internal unit is m"):
        units.check_declared("hall_width_m", "ft")
    with pytest.raises(ValueError, match="not an internal unit"):
        units.check_declared("odd_value", "candela")              # no internal unit for light at all


def test_name_suffix_must_match_the_declared_unit():
    with pytest.raises(ValueError, match="ends in _m"):
        units.check_declared("hall_width_m", "kg")
    units.check_declared("density_kw", "kW/rack")                 # per-rack still satisfies _kw
    units.check_declared("rack_weight_kg_per_m", "kg/m")          # longest suffix wins over _m
    units.check_declared("racks", "racks")


def test_a_name_ending_in_another_unit_is_rejected():
    with pytest.raises(ValueError, match=r"not ft \(use _m and write the value as 'value: 20 ft'\)"):
        units.check_declared("rebar_stock_length_ft", "m")
    with pytest.raises(ValueError, match="not psf"):
        units.check_declared("slab_capacity_psf", "kPa")
    with pytest.raises(ValueError, match=r"not s$"):           # a unit with no internal unit: no hint
        units.check_declared("pump_runtime_s", "")
    units.check_declared("footing_corner_bars", "bars")         # a count, not the pressure unit "bar"
    units.check_declared("newtons_per_kilonewton", "N/kN")      # a conversion constant
    units.check_declared("corner_detail", "")                   # an ordinary word


def test_an_input_written_in_feet_loads_in_metres():
    i = rules.Input(name="x_m", value="10 ft", units="m", category="criterion", source="test")
    assert i.value == pytest.approx(3.048)


def test_an_input_declared_in_feet_is_rejected():
    with pytest.raises(ValueError, match="not an internal unit"):
        rules.Input(name="x_m", value=10, units="ft", category="criterion", source="test")


def test_bar_sizes_come_from_the_catalog():
    catalog = rules.load_rebar_catalog()
    dia, weight = catalog["#5"]
    assert dia == pytest.approx(0.015875)                         # 5/8 in
    assert weight == pytest.approx(1.043 * 0.45359237 / 0.3048)   # 1.043 lb/ft in kg/m
    made = rules.bar_inputs(rules.Bar(name="slab_bar", size="#4", source="test"), catalog)
    assert [i.name for i in made] == ["slab_bar_dia_m", "slab_bar_weight_kg_per_m"]
    assert made[0].value == pytest.approx(0.0127)


def test_unknown_bar_size_is_rejected():
    with pytest.raises(ValueError, match="unknown bar size '#14'"):
        rules.bar_inputs(rules.Bar(name="slab_bar", size="#14", source="test"), rules.load_rebar_catalog())


def test_every_formula_agrees_with_its_units():
    """Each formula, run with pint quantities, gives the same number in its declared unit."""
    assert units.check_formula_units(graph_engine.build_graph()) == []


def test_formula_unit_check_catches_a_hidden_conversion():
    g = graph_engine.build_graph()
    n = g.nodes["floor_load_kpa"]
    n.formula = "racks * rack_weight_kg * g_accel / 1000 / hall_area_m2"   # bare 1000 for N -> kN
    n.dirty = True
    assert any("floor_load_kpa" in p and "hidden conversion" in p for p in units.check_formula_units(g))


def test_formula_unit_check_catches_mixed_dimensions():
    g = graph_engine.build_graph()
    n = g.nodes["hall_length_m"]
    n.formula = n.formula + " + rack_weight_kg"
    n.deps = [*n.deps, "rack_weight_kg"]
    n.dirty = True
    assert any("hall_length_m" in p and "don't fit" in p for p in units.check_formula_units(g))


def test_formula_unit_check_catches_a_check_that_flips():
    g = graph_engine.build_graph()
    n = g.nodes["slab_ok"]
    n.formula = "floor_load_kpa * newtons_per_kilonewton <= slab_capacity_kpa"   # a stray conversion
    n.deps = [*n.deps, "newtons_per_kilonewton"]
    n.dirty = True
    assert any(p.startswith("slab_ok: gives") for p in units.check_formula_units(g))


def test_formula_functions_work_with_and_without_units():
    assert units.QFUNCS["ceil"](2.1) == 3
    assert units.QFUNCS["ceil"](units.UREG.Quantity(2.1, "m") / units.UREG.Quantity(1, "m")) == 3
    assert units.QFUNCS["sqrt"](units.UREG.Quantity(4.0, "m**2")) == units.UREG.Quantity(2.0, "m")
