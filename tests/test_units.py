"""Units at the edges: conversion on load, internal-unit enforcement, bar sizes, formula units."""
import pytest

import graph_engine
from project import PROJECT_DIR
import rules
import units
from units import in_mw, read_amount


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


def test_picking_another_bar_size_changes_everything_downstream():
    g = graph_engine.build_graph()
    assert g.bars["footing_bottom_bar"]["size"] == "#5"
    rules.set_bar(g, "footing_bottom_bar", "#6")
    assert g.get("footing_bottom_bar_dia_m") == pytest.approx(0.01905)                   # 3/4 in
    assert g.get("footing_bottom_bar_weight_kg_per_m") == pytest.approx(1.502 * 0.45359237 / 0.3048)
    assert g.get("footing_bottom_corner_lap_m") == pytest.approx(50 * 0.01905)          # 50 d = 0.9525 m
    assert g.bars["footing_bottom_bar"]["size"] == "#6"
    assert "studio pick, rule file has #5" in g.nodes["footing_bottom_bar_dia_m"].source


def test_picking_the_rule_file_size_again_restores_it():
    g = graph_engine.build_graph()
    before = (g.nodes["slab_bar_dia_m"].source, g.get("slab_lap_m"))
    rules.set_bar(g, "slab_bar", "#7")
    rules.set_bar(g, "slab_bar", "#4")
    assert (g.nodes["slab_bar_dia_m"].source, g.get("slab_lap_m")) == before


def test_picking_an_unknown_bar_or_size_is_rejected():
    g = graph_engine.build_graph()
    with pytest.raises(ValueError, match="unknown bar size '#14'"):
        rules.set_bar(g, "slab_bar", "#14")
    with pytest.raises(ValueError, match="'wall_bar': not a bar"):
        rules.set_bar(g, "wall_bar", "#4")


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


# ---------------------------------------------------------------- display units

@pytest.mark.parametrize("metres, text", [
    (0.2032, '8"'),                # under 12": inches
    (0.015875, '5/8"'),            # a #5 bar
    (0.0889, '3 1/2"'),
    (0.3048, "1'-0\""),            # 12" and up: feet and inches
    (0.3302, "1'-1\""),
    (0.762, "2'-6\""),
    (10.77, "35'-4\""),
    (35.4, "116'-1 3/4\""),        # 1393.70" rounds to 1393 3/4"
    (0.30479, "1'-0\""),           # 11.9996" rounds up to 12"
    (-0.1524, '-6"'),
    (1.527175, "5'-0 1/8\""),       # never 5'-1/8"
    (0, '0"'),
])
def test_feet_and_inches(metres, text):
    assert units.ft_in(metres) == text


def test_feet_and_inches_to_a_sixteenth():
    assert units.ft_in(0.0127 + 0.0254 / 16, 16) == '9/16"'


@pytest.mark.parametrize("value, declared, text", [
    (0.2032, "m", '8"'),
    (531, "m²", "5,715.636 ft²"),
    (32.472, "m³", "42.472 yd³"),
    (5.54, "kPa", "115.705 psf"),
    (1200, "kg", "2,645.547 lb"),
    (1.5522, "kg/m", "1.043 lb/ft"),
    (250, "racks", "250 racks"),        # counts aren't converted
    (40, "kW/rack", "40 kW/rack"),
    (True, "", "True"),
])
def test_us_display(value, declared, text):
    assert units.show(value, declared, units.load_settings().display) == text


def test_si_display_shows_internal_units():
    si = units.Display(system="si", us={"m": "ft-in"})
    assert units.show(0.2032, "m", si) == "0.203 m"


def test_settings_reject_bad_display_units():
    with pytest.raises(ValueError, match="can't be shown in lb"):
        units.Display(system="us", us={"m": "lb"})
    with pytest.raises(ValueError, match="ft-in is for lengths"):
        units.Display(system="us", us={"kPa": "ft-in"})
    with pytest.raises(ValueError, match="not an internal unit"):
        units.Display(system="us", us={"ft": "in"})
    with pytest.raises(ValueError):
        units.Display(system="metric", us={})               # only us or si
    with pytest.raises(ValueError):
        units.Display(system="us", fraction=10, us={})      # inches split in powers of two


def test_settings_file_loads(tmp_path):
    f = tmp_path / "settings.yaml"
    f.write_text("display:\n  system: si\n  us: {kPa: psf}\n", encoding="utf-8")
    assert units.load_settings(f).display.fraction == 8   # default 1/8"


def test_viewer_formats_lengths_like_python():
    """web/index.html's length() mirrors units.ft_in(); run it in node when node is installed."""
    import json, re, shutil, subprocess
    from pathlib import Path
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = (Path(__file__).parent.parent / "web" / "index.html").read_text(encoding="utf-8")
    js = re.search(r"^function length\(m\) \{.*?^\}", page, re.S | re.M).group(0)
    samples = [0.2032, 0.015875, 0.0889, 0.3048, 0.3302, 0.762, 10.77, 35.4, 0.30479, -0.1524, 0, 15, 1.527175, 31.51]
    script = (f"const data = {{length_display: {{ft_in: true, fraction: 8}}}};\n{js}\n"
              f"console.log(JSON.stringify({json.dumps(samples)}.map(length)));")
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [units.ft_in(m) for m in samples]


def test_readme_units_table_matches_the_code():
    """The Units table in README.md lists every internal unit, its suffix and its US display."""
    from pathlib import Path
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    rows = [[c.strip() for c in line.strip("|").split("|")]
            for line in readme.splitlines() if line.startswith("| ") and "Internal unit" not in line]
    us = units.load_settings().display.us
    table = {r[1]: r for r in rows if len(r) == 5 and r[1] in units.INTERNAL}
    assert set(table) == set(units.INTERNAL)
    for internal, (_, _, suffix, shown, _) in table.items():
        expected = next((f"`{k}`" for k, v in units.SUFFIXES.items() if v == internal), "-")
        assert suffix == expected, internal
        assert shown == us[internal], internal


def test_a_count_may_end_in_any_word():
    units.check_declared("corner_ties_x_count", "ties")         # pint knows "count", but this is a count of ties
    with pytest.raises(ValueError, match="not count"):
        units.check_declared("odd_count", "m")                  # a length named like a count still fails


def test_switches_in_formulas_become_numbers_for_the_unit_check():
    assert units._numeric_switches("(d == 1) * a_m + (d == 2) * b_m") == "int(d == 1) * a_m + int(d == 2) * b_m"
    assert units._numeric_switches("a_m >= b_m") == "a_m >= b_m"                  # a check stays a comparison


def test_bar_list_has_a_line_per_mark_in_use_with_totals_from_the_rules():
    g = graph_engine.build_graph()
    rows = {r["mark"]: r for r in rules.bar_list_rows(g)}
    assert set(rows) == {"S1", "F1", "F2", "C1", "C2", "E1", "T1"}               # loops, L clamp: no E2, T2-T4
    assert rows["S1"]["total_m"] == pytest.approx(g.get("slab_rebar_ordered_m"))
    corners = sum(rows[m]["total_m"] for m in ("C1", "E1"))
    assert corners == pytest.approx(g.get("footing_bottom_corner_steel_m"))
    assert rows["T1"]["count"] * rows["T1"]["length_m"] == pytest.approx(g.get("footing_ties") * g.get("footing_tie_length_m"))
    assert rows["T1"]["weight_kg"] == pytest.approx(g.get("footing_tie_weight_kg"))
    assert rows["T1"]["size"] == "#3"


def test_bar_list_follows_the_tie_type_and_bar_picks():
    g = graph_engine.build_graph()
    g.set("corner_tie_type", 3)
    rules.set_bar(g, "tie_bar", "#4")
    rows = {r["mark"]: r for r in rules.bar_list_rows(g)}
    assert "T1" not in rows and rows["T3"]["count"] == rows["T4"]["count"] == g.get("footing_ties")
    assert rows["T3"]["size"] == rows["T4"]["size"] == "#4"
    pair = rows["T3"]["length_m"] + rows["T4"]["length_m"]
    assert pair == pytest.approx(g.get("footing_tie_length_m"))                    # one position's steel


def test_the_report_and_the_csv_carry_the_bar_list(tmp_path):
    g = graph_engine.build_graph()
    g.report(str(tmp_path / "r.md"))
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "## Bar list" in text and "| T1 | #3 | closed stirrup, two 135° hooks |" in text
    csv_text = rules.bar_list_csv(g)
    assert csv_text.splitlines()[0].startswith("mark,size,shape,length,length_m,count")
    assert len(csv_text.strip().splitlines()) == 1 + len(rules.bar_list_rows(g))


@pytest.mark.parametrize("line, why", [
    ("{mark: S1, bar: slab_bar, shape: straight, length: rebar_stock_length_m, count: slab_pieces}", "used twice"),
    ("{mark: X1, bar: wall_bar, shape: straight, length: rebar_stock_length_m, count: slab_pieces}", "not in a bars: list"),
    ("{mark: X1, bar: slab_bar, shape: straight, length: no_such_node_m, count: slab_pieces}", "is not a node"),
    ("{mark: X1, bar: slab_bar, shape: straight, length: slab_pieces, count: slab_pieces}", "not m"),
    ("{mark: X1, bar: slab_bar, shape: straight, length: rebar_stock_length_m, count: slab_lap_m}", "is in 'm'"),
])
def test_a_bad_bar_list_line_is_rejected(tmp_path, line, why):
    import shutil
    folder = tmp_path / "rules"
    shutil.copytree(rules.RULES_DIR, folder)
    path = folder / "structural.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("\nexamples:\n", f"\n  - {line}\n\nexamples:\n", 1),
                    encoding="utf-8")
    with pytest.raises(ValueError, match=why):
        rules.load_rules(folder, place=PROJECT_DIR)


def test_reading_a_yaml_file_again_gives_a_fresh_copy_and_sees_changes(tmp_path):
    path = tmp_path / "a.yaml"
    path.write_text("a: [1, 2]\n", encoding="utf-8")
    first = units.read_yaml(path)
    first["a"].append(3)                                                                # one reader's change
    assert units.read_yaml(path) == {"a": [1, 2]}                                       # doesn't reach the next
    path.write_text("a: [1, 9]\n", encoding="utf-8")                                    # same length, new text
    assert units.read_yaml(path) == {"a": [1, 9]}


@pytest.mark.parametrize("kw, words", [(0, "0 kW"), (250.4, "250 kW"), (999.6, "1 MW"), (1768, "1.77 MW"), (2500, "2.5 MW"), (12203, "12.2 MW"), (200000, "200 MW")])
def test_big_loads_are_said_in_mw(kw, words):
    assert in_mw(kw) == words


def test_a_factor_is_from_1_to_10():
    assert read_amount(2.2, "factor") == 2.2
    for wrong in (0.5, 11, "2", True):
        with pytest.raises(ValueError, match="a number from 1 to 10"):
            read_amount(wrong, "factor")


def test_minutes_are_a_plain_number():
    assert read_amount(5, "minutes") == 5
    for wrong in (0, 241, "5 min"):
        with pytest.raises(ValueError, match="a number of minutes"):
            read_amount(wrong, "minutes")
