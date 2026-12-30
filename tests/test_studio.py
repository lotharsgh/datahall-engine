"""Studio controls: standards/studio.yaml checked against the rule files."""
import pytest

from graph_engine import build_graph
from studio import Control, load_studio, picked_value, problems, slider_range, studio_title


@pytest.fixture(scope="module")
def g():
    return build_graph()


def write(tmp_path, text):
    path = tmp_path / "studio.yaml"
    path.write_text(text, encoding="utf-8")
    return path


GOOD = """
studio: controls
source: test
sections:
  - title: Structural
    expanded: true
    controls:
      - {node: rack_weight_kg, label: Rack weight, si: [500, 6000, 100, kg], us: [1000, 13000, 50, lb]}
      - {node: corner_detail, label: Corner detail, choices: {1: bent through, 2: corner bars}}
      - {bar: slab_bar, label: Slab bars}
"""


def test_the_real_controls_fit_the_rule_files(g):
    assert problems(load_studio(), g) == []


def test_a_good_file_loads(tmp_path):
    s = load_studio(write(tmp_path, GOOD))
    assert [c.node or c.bar for c in s.sections[0].controls] == ["rack_weight_kg", "corner_detail", "slab_bar"]
    assert s.sections[0].expanded


@pytest.mark.parametrize("bad, why", [
    ("us: [1000, 13000, 50, lb]}", "us: [1000, 13000, 50, lb], choices: {1: a}}"),   # slider and choices
    ("si: [500, 6000, 100, kg], ", ""),                                             # only one range
    ("[500, 6000, 100, kg]", "[6000, 500, 100, kg]"),                               # min above max
    ("[1000, 13000, 50, lb]", "[1000, 13000, 0, lb]"),                              # zero step
    ("choices: {1: bent through, 2: corner bars}", "choices: {}"),                  # nothing to pick
    ("label: Rack weight,", "label: Rack weight, colour: red,"),                    # misspelled field
    ("studio: controls", "studio: sliders"),                                        # wrong kind of file
    ("{bar: slab_bar,", "{bar: slab_bar, node: slab_bar_dia_m,"),                   # a bar and a node
    ("{bar: slab_bar, label: Slab bars}", "{bar: slab_bar, label: Slab bars, choices: {1: a}}"),  # bar sizes are the catalog's
    ("{bar: slab_bar, label: Slab bars}", "{label: Slab bars}"),                    # neither a bar nor a node
])
def test_bad_files_are_rejected(tmp_path, bad, why):
    assert bad in GOOD
    with pytest.raises(ValueError, match="invalid studio controls"):
        load_studio(write(tmp_path, GOOD.replace(bad, why)))


def test_a_control_that_does_not_fit_the_design_is_reported(g, tmp_path):
    text = GOOD + """
      - {node: no_such_node_m, label: Nothing, si: [0, 1, 0.1, m], us: [0, 3, 0.5, ft]}
      - {node: hall_length_m, label: Hall, si: [0, 1, 0.1, m], us: [0, 3, 0.5, ft]}
      - {node: g_accel, label: Gravity, si: [9, 10, 0.1, m/s²], us: [30, 33, 0.1, ft/s²]}
      - {node: slab_capacity_kpa, label: Slab, si: [5, 30, 0.5, kPa], us: [1, 10, 1, ft]}
      - {node: max_racks_per_row, label: Racks, si: [8, 40, 1, racks], us: [8, 40, 1, bars]}
      - {node: rack_weight_kg, label: Again, si: [500, 6000, 100, kg], us: [1000, 13000, 50, lb]}
      - {node: footing_bars_top, label: Top bars, choices: {2: two, 3: three}}
      - {bar: wall_bar, label: Wall bars}
      - {bar: slab_bar, label: Slab bars again}
"""
    found = problems(load_studio(write(tmp_path, text)), g)
    for expected in ["no_such_node_m: not a node", "hall_length_m: calculated",
                     "g_accel: a constant", "slab_capacity_kpa: us unit 'ft' doesn't fit 'kPa'",
                     "max_racks_per_row: us unit 'bars' must be 'racks'", "rack_weight_kg: has two controls",
                     "footing_bars_top: baseline value 1 isn't one of the choices",
                     "wall_bar: not a bar in the rule files", "slab_bar: has two controls"]:
        assert any(p.startswith(expected) for p in found), expected


def test_slider_starts_at_the_baseline_in_the_units_shown():
    c = Control(node="slab_capacity_kpa", label="Slab rating", si=(5.0, 30.0, 0.5, "kPa"), us=(100, 600, 5, "psf"))
    assert slider_range(c, "kPa", 12.0, "us") == (100, 600, 5, "psf", 250)        # 12 kPa = 250.6 psf
    assert slider_range(c, "kPa", 12.0, "si") == (5.0, 30.0, 0.5, "kPa", 12.0)
    assert slider_range(c, "kPa", 100.0, "si")[4] == 30.0                          # outside the range: its end


def test_a_share_is_shown_in_percent(g, tmp_path):
    c = next(c for s in load_studio().sections for c in s.controls if c.node == "liquid_cooled_share")
    assert c.label == "% Liquid Cooled" and "dry coolers" in c.help
    assert slider_range(c, "", 0.7, "us") == slider_range(c, "", 0.7, "si") == (0, 100, 5, "%", 70)
    assert picked_value(70, 70, 0.7, "%", "") == 0.7 and picked_value(100, 70, 0.7, "%", "") == 1.0 and picked_value(35, 70, 0.7, "%", "") == 0.35
    text = GOOD.replace("si: [500, 6000, 100, kg]", 'si: [0, 100, 5, "%"]')
    assert problems(load_studio(write(tmp_path, text)), g) == ["rack_weight_kg: si unit '%' is for a share from 0 to 1, not 'kg'"]


def test_an_untouched_slider_keeps_the_exact_baseline():
    assert picked_value(250, 250, 12.0, "psf", "kPa") == 12.0                     # not 11.97 from rounding
    assert picked_value(300, 250, 12.0, "psf", "kPa") == pytest.approx(14.364, rel=1e-3)
    assert picked_value(30, 40, 40, "kW/rack", "kW/rack") == 30                    # counts pass through


def test_a_labelled_deployment_says_so_in_its_title():
    assert studio_title() == "Data Hall 3"                                  # the live studio
    assert studio_title("") == studio_title("  ") == "Data Hall 3"
    assert studio_title("Development") == "Data Hall 3 · Development"
