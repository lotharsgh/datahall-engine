import math

import pytest

import graph_engine
from graph_engine import Graph, build_graph, fmt, names_in, evaluate
from sample_design import sample_graph


# ---------------------------------------------------------------- fixtures

@pytest.fixture
def g():
    """The data hall graph, fresh for every test. Tests set the inputs they rely on."""
    graph = build_graph()
    for name, value in {"end_clearance_m": 1.5, "door_end_clearance_m": 1.5, "side_clearance_m": 1.5, "cold_aisle_m": 1.2, "hot_aisle_m": 1.2}.items():
        graph.set(name, value)                       # so the hall is 15 m x 35.4 m = 531 m²
    return graph


def toy_graph():
    """A tiny made-up graph for testing engine behavior, independent of the design.

        x ──> a ──> c
        y ──> b
    """
    t = Graph()
    t.add("x", value=1)
    t.add("y", value=2)
    t.add("a", "x * 10")
    t.add("b", "y * 10")
    t.add("c", "a + 1")
    return t


# ---------------------------------------------------------------- formula helpers

def test_names_in_finds_names_in_formula_order_without_duplicates():
    assert names_in("ceil(b / a) + b") == ["b", "a"]


def test_names_in_skips_allowed_functions():
    assert "ceil" not in names_in("ceil(x)")


def test_formula_syntax_error_fails_when_added():
    t = Graph()
    with pytest.raises(SyntaxError):
        t.add("bad", "x +")


def test_evaluate_binds_inputs_by_name():
    assert evaluate("a - b", {"b": 1, "a": 10}) == 9


def test_evaluate_blocks_python_builtins():
    with pytest.raises(NameError):
        evaluate("open('secrets.txt')", {})


# ---------------------------------------------------------------- data hall worked examples

def test_racks_from_load_and_density(g):
    g.set("it_load_kw", 10_000)
    g.set("density_kw", 40)
    assert g.get("racks") == 250                      # ceil(10000 / 40)


def test_racks_round_up(g):
    g.set("it_load_kw", 10_001)
    g.set("density_kw", 40)
    assert g.get("racks") == 251                      # a partial rack is still a rack


def test_floor_load(g):
    g.set("it_load_kw", 10_000)
    g.set("density_kw", 40)
    g.set("rack_weight_kg", 1200)
    # 250 racks * 1200 kg * 9.81 / 1000 / 531 m² = 2943 / 531 ~= 5.542 kPa
    assert g.get("floor_load_kpa") == pytest.approx(2943 / 531)


# ---------------------------------------------------------------- dirty marking, caching, laziness

def test_change_marks_only_downstream_dirty():
    t = toy_graph()
    for name in ["a", "b", "c"]:
        t.get(name)                                   # everything computed and clean
    t.set("x", 5)
    assert t.nodes["a"].dirty                         # direct dependent
    assert t.nodes["c"].dirty                         # propagated two levels
    assert not t.nodes["b"].dirty                     # not downstream of x
    assert t.get("c") == 51


def test_clean_node_is_not_recomputed(monkeypatch):
    calls = []
    real = graph_engine.evaluate
    def counting(formula, inputs):
        calls.append(formula)
        return real(formula, inputs)
    monkeypatch.setattr(graph_engine, "evaluate", counting)

    t = toy_graph()
    t.get("a")
    t.get("a")
    assert calls == ["x * 10"]                        # computed once, then cached


def test_nothing_computes_until_asked(monkeypatch):
    calls = []
    monkeypatch.setattr(graph_engine, "evaluate", lambda f, i: calls.append(f))
    toy_graph()
    assert calls == []                                # lazy: building the graph computes nothing


# ---------------------------------------------------------------- dependency order

def test_order_puts_dependencies_first_in_a_diamond():
    t = Graph()
    t.add("d", "b + c")                               # added in scrambled order on purpose
    t.add("b", "a * 2")
    t.add("c", "a * 3")
    t.add("a", value=1)
    order = t.order()
    assert order.index("a") < order.index("b") < order.index("d")
    assert order.index("a") < order.index("c") < order.index("d")
    assert t.get("d") == 5


# ---------------------------------------------------------------- errors and guardrails

def test_cycle_is_reported_with_path():
    t = Graph()
    t.add("a", "b + 1")
    t.add("b", "a + 1")
    with pytest.raises(ValueError, match="a -> b -> a"):
        t.get("a")


def test_self_cycle_is_reported():
    t = Graph()
    t.add("s", "s + 1")
    with pytest.raises(ValueError, match="cycle"):
        t.get("s")


def test_unknown_node_is_reported(g):
    g.add("oops", "racks * rack_wieght_kg")
    with pytest.raises(ValueError, match="unknown node 'rack_wieght_kg'"):
        g.get("oops")


def test_report_with_unknown_node_gives_clear_error(tmp_path):
    # Regression: order() would raise a bare KeyError here.
    t = toy_graph()
    t.add("bad", "a + missing")
    with pytest.raises(ValueError, match="unknown node 'missing'"):
        t.report(str(tmp_path / "r.md"))


def test_graph_works_after_an_error(g):
    g.set("density_kw", 0)
    with pytest.raises(ZeroDivisionError):
        g.get("hall_area_m2")
    g.set("it_load_kw", 10_000)
    g.set("density_kw", 40)
    assert g.get("hall_area_m2") == pytest.approx(531)   # no false cycle


def test_cannot_set_calculated_node(g):
    with pytest.raises(ValueError, match="calculated"):
        g.set("racks", 100)


def test_cannot_set_constant(g):
    with pytest.raises(ValueError, match="constant"):
        g.set("g_accel", 3.71)


# ---------------------------------------------------------------- checks

def test_slab_check_passes_for_normal_racks():
    g = sample_graph()                            # every other check passes here, whatever the layout is today
    g.set("it_load_kw", 10_000)
    g.set("density_kw", 40)
    g.set("rack_weight_kg", 1200)
    g.set("slab_capacity_kpa", 12.0)
    assert g.get("slab_ok") is True               # 3.924 kPa <= 12 kPa
    assert g.violations() == []


def test_heavy_racks_fail_slab_check():
    g = sample_graph()
    g.set("it_load_kw", 10_000)
    g.set("density_kw", 40)
    g.set("rack_weight_kg", 10_000)
    g.set("slab_capacity_kpa", 12.0)
    # 250 racks * 10000 kg * 9.81 / 1000 / 750 m² = 32.7 kPa > 12 kPa
    assert g.get("slab_ok") is False
    assert [n.name for n in g.violations()] == ["slab_ok"]


# ---------------------------------------------------------------- traceability and output

def test_inputs_record_values_actually_used():
    t = toy_graph()
    t.get("a")
    assert t.nodes["a"].inputs == {"x": 1}


def test_explain_shows_formula_and_inputs():
    t = toy_graph()
    text = t.explain("c")
    assert "a + 1" in text
    assert "a = 10" in text


def test_explain_input_shows_assumption_and_source(g):
    text = g.explain("pue")
    assert "(input)" in text
    assert "assumption: design PUE" in text
    assert "source:     TBD: OCP Open Data Center Spec" in text


@pytest.mark.parametrize("value, expected", [
    (13000.0, "13,000"),
    (3.924, "3.924"),
    (10_000, "10,000"),
    (1.3, "1.3"),
    ("text", "text"),
    (True, "True"),
])
def test_fmt(value, expected):
    assert fmt(value) == expected


def test_report_has_sections(g, tmp_path):
    path = tmp_path / "report.md"
    g.report(str(path))
    text = path.read_text(encoding="utf-8")
    assert "## Inputs" in text
    assert "## Calculations" in text
    assert "`racks`" in text
    assert "Changes from baseline" not in text        # baseline report: no changes section


def test_scenario_report_lists_changes(g, tmp_path):
    path = tmp_path / "scenario.md"
    g.report(str(path), changes=[("density_kw", 40, 80, "kW/rack")])
    text = path.read_text(encoding="utf-8")
    assert "## Changes from baseline" in text
    assert "| `density_kw` | 40 kW/rack | 80 kW/rack |" in text


def test_scenario_report_with_no_changes_says_so(g, tmp_path):
    path = tmp_path / "same.md"
    g.report(str(path), changes=[])
    assert "None: this is the baseline design." in path.read_text(encoding="utf-8")


def test_report_shows_category_and_source_for_calculations(tmp_path):
    t = toy_graph()
    t.add("d", "a * 2", units="kW", category="criterion", source="hand calc, sheet 3")
    path = tmp_path / "calc.md"
    t.report(str(path))
    text = path.read_text(encoding="utf-8")
    assert "- **Category:** criterion" in text
    assert "- **Source:** hand calc, sheet 3" in text


# ---------------------------------------------------------------- hall geometry

def set_layout(g, it_load_kw, density_kw):
    """Set every input the layout depends on, so tests don't rely on baseline values."""
    for name, value in [("it_load_kw", it_load_kw), ("density_kw", density_kw),
                        ("rack_width_m", 0.6), ("rack_depth_m", 1.2),
                        ("cold_aisle_m", 1.2), ("hot_aisle_m", 1.2),
                        ("max_racks_per_row", 20),
                        ("end_clearance_m", 1.5), ("door_end_clearance_m", 1.5), ("side_clearance_m", 1.5),
                        ("rack_gap_m", 0.0)]:
        g.set(name, value)


def test_layout_for_250_racks(g):
    set_layout(g, 10_000, 40)                         # 250 racks
    assert g.get("racks_per_row") == 20
    assert g.get("rows") == 13                        # ceil(250 / 20)
    assert g.get("row_pairs") == 7                    # ceil(13 / 2)
    assert g.get("hall_length_m") == pytest.approx(15.0)    # 20 * 0.6 + 2 * 1.5
    assert g.get("hall_width_m") == pytest.approx(35.4)     # 7 * 3.6 + 6 * 1.2 + 3.0
    assert g.get("hall_area_m2") == pytest.approx(531.0)


def test_layout_for_125_racks(g):
    set_layout(g, 10_000, 80)                         # 125 racks
    assert g.get("rows") == 7                         # ceil(125 / 20)
    assert g.get("row_pairs") == 4
    assert g.get("hall_width_m") == pytest.approx(21.0)     # 4 * 3.6 + 3 * 1.2 + 3.0
    assert g.get("hall_area_m2") == pytest.approx(315.0)


def test_short_row_when_fewer_racks_than_row_length(g):
    set_layout(g, 400, 40)                            # 10 racks, fewer than 20 per row
    assert g.get("racks_per_row") == 10               # min() caps the row
    assert g.get("rows") == 1
    assert g.get("row_pairs") == 1
    assert g.get("hall_length_m") == pytest.approx(9.0)     # 10 * 0.6 + 3.0
    assert g.get("hall_width_m") == pytest.approx(6.6)      # 1 * 3.6 + 0 + 3.0


def test_rack_gap_lengthens_the_hall(g):
    set_layout(g, 10_000, 40)                         # 20 racks per row
    g.set("rack_gap_m", 0.05)
    assert g.get("row_length_m") == pytest.approx(12.95)    # 20 * 0.6 + 19 * 0.05
    assert g.get("hall_length_m") == pytest.approx(15.95)   # 12.95 + 3.0


def test_report_shows_failing_check(g, tmp_path):
    # Regression: the Checks table showed PASS and a literal "{n.message}" for a failing check.
    g.set("rack_weight_kg", 4000)                  # over 12 kPa
    path = tmp_path / "r.md"
    g.report(str(path))
    text = path.read_text(encoding="utf-8")
    assert "| FAIL | Floor load exceeds the slab rating |" in text


def test_explain_hides_float_noise(g):
    text = g.explain("hall_area_m2")
    assert "(531 m²)" in text                        # stored as 530.9999999999999
    assert "(35.4 m)" in text


def test_toy_graph_shows_internal_units():
    t = toy_graph()
    assert t.shown(0.2032, "m") == "0.203 m"
    assert t.text(0.2032, "m") == "0.203 m"           # no display set: no second value


def test_design_shows_display_units_with_internal_value(g):
    assert g.shown(0.2032, "m") == '8"'
    assert g.text(0.2032, "m") == '8" (0.203 m)'
    assert g.text(250, "racks") == "250 racks"        # counts look the same either way
    assert "slab_thickness_m = 8\" (0.203 m)" in g.explain("slab_thickness_m")


def test_report_shows_display_and_internal_values(g, tmp_path):
    path = tmp_path / "r.md"
    g.report(str(path))
    text = path.read_text(encoding="utf-8")
    assert '| `slab_thickness_m` | 8" | 0.203 m |' in text
    assert "= 5,715.636 ft² (531 m²)" in text


def test_grid_gap_is_the_closest_pair_between_two_rows_of_points():
    from graph_engine import grid_gap, evaluate
    assert grid_gap(4, 11, 2, 3, 18, 2) == 1                  # 4, 15 against 3, 21: 4 - 3
    assert grid_gap(4, 8, 3, 3, 9, 3) == 0                    # 4, 12, 20 against 3, 12, 21
    assert grid_gap(4, 8, 0, 3, 9, 3) == math.inf             # an empty row: nothing to clash
    assert evaluate("grid_gap(a, 1, 2, b, 1, 1)", {"a": 0, "b": 5}) == 4   # formulas may use it
