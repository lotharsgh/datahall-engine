import pytest

from graph_engine import build_graph
from standards import load_drawing
from view import DRAWING, layout_boxes, layout_lines
from test_view import layout_values

GOOD = """
standard: drawing
source: project choice
layers:
  racks: {label: Racks, color: "#444441"}
dimensions: {color: "#2C2C2A", text_px: 12, offset_m: 1.0, extension_gap_m: 0.15, extension_overshoot_m: 0.25, min_extension_m: 0.3}
fail: {color: "#E24B4A", label_suffix: " (fails check)"}
"""


def write(tmp_path, text):
    path = tmp_path / "drawing.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_good_file_loads(tmp_path):
    d = load_drawing(write(tmp_path, GOOD))
    assert d.layers["racks"].opacity == 1.0          # default when not given


@pytest.mark.parametrize("bad, why", [
    ('color: "#444441"', 'color: "grey"'),           # not #RRGGBB
    ("label: Racks,", "label: Racks, opacity: 1.5,"),  # opacity above 1
    ("label: Racks,", "label: Racks, colour: red,"),   # misspelled field
])
def test_bad_style_is_rejected(tmp_path, bad, why):
    with pytest.raises(ValueError, match="invalid drawing standard"):
        load_drawing(write(tmp_path, GOOD.replace(bad, why)))


def test_every_drawn_layer_has_a_style_and_every_style_is_drawn():
    v = layout_values(250, 20, 13, 7)
    boxes, lines = layout_boxes(v), layout_lines(v)
    assert set(boxes) | set(lines) == set(DRAWING.layers)
    for name, style in DRAWING.layers.items():           # each layer is drawn as the kind it says
        assert name in (lines if style.kind == "lines" else boxes), name


def test_layer_checks_name_real_checks():
    g = build_graph()
    for name, style in DRAWING.layers.items():
        if style.check:
            assert g.nodes[style.check].category == "check", f"{name}: '{style.check}' is not a check"


def test_aisle_markings_take_their_thickness_from_the_standard():
    b = layout_boxes(layout_values(250, 20, 13, 7))
    assert b["cold_aisles"][0][5] == DRAWING.layers["cold_aisles"].thickness_m
    assert b["hot_aisles"][0][5] == DRAWING.layers["hot_aisles"].thickness_m


def test_figure_uses_the_standard():
    from view import make_figure
    fig = make_figure(build_graph())
    meshes = [t for t in fig.data if t.type == "mesh3d"]
    assert [t.name for t in meshes] == [s.label for s in DRAWING.layers.values()
                                        if s.kind == "boxes"]                        # YAML order
    shell = next(t for t in meshes if t.name == DRAWING.layers["shell"].label)
    assert shell.opacity == DRAWING.layers["shell"].opacity


def test_failing_check_draws_its_layer_in_the_fail_style():
    from view import make_figure
    g = build_graph()
    g.set("rack_weight_kg", 3000)                    # 13.86 kPa > 12 kPa: slab_ok fails
    slab = next(t for t in make_figure(g).data
                if t.name == DRAWING.layers["slab"].label + DRAWING.fail.label_suffix)
    assert slab.color == DRAWING.fail.color


def test_empty_layer_is_not_drawn():
    from view import make_figure
    g = build_graph()
    g.set("it_load_kw", 400)                         # 10 racks: one row pair, no hot aisle
    names = [t.name for t in make_figure(g).data]
    assert DRAWING.layers["hot_aisles"].label not in names
