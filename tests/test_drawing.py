import pytest

from graph_engine import build_graph
from standards import load_drawing
from view import DRAWING, layout_boxes, layout_lines
from test_view import layout_values

GOOD = """
standard: drawing
source: project choice
groups: [White space]
layers:
  racks: {label: Racks, group: White space, color: "#444441"}
dimensions: {color: "#2C2C2A", text_px: 12, offset_m: 1.0, extension_gap_m: 0.15, extension_overshoot_m: 0.25, min_extension_m: 0.3, label_gap_px: 4, label_offset_px: 3, label_placement: [parallel, perpendicular]}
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
    ("[parallel, perpendicular]", "[parallel, sideways]"),           # not a placement
    ("[parallel, perpendicular]", "[parallel, parallel]"),           # listed twice
    ("[parallel, perpendicular]", "[]"),                             # nothing to try
    ("group: White space,", ""),                                     # a layer with no group
    ("group: White space,", "group: Electrical,"),                   # a group not in groups
    ("groups: [White space]", "groups: [White space, Electrical]"),  # a group with no layers
    ("groups: [White space]", "groups: [White space, White space]"), # listed twice
])
def test_bad_style_is_rejected(tmp_path, bad, why):
    with pytest.raises(ValueError, match="invalid drawing standard"):
        load_drawing(write(tmp_path, GOOD.replace(bad, why)))


WIRE = """
default_theme: wireframe
wireframe:
  background: "#040D08"
  text: "#B9F5CC"
  panel: "#0A1A10"
  edges: "#46E07F"
  accent: "#FFB020"
  fill_opacity: 0.12
  dimension_color: "#CFEFD9"
  label_background: "#06160D"
  label_border: "#2F7A4A"
  grid: {color: "#14532D", spacing_m: 3.0, clear_m: 1.5, extent_m: 40}
  bloom: {strength: 0.6, radius: 0.35, threshold: 0.25}
"""


def test_wireframe_theme_is_optional_and_validated(tmp_path):
    assert load_drawing(write(tmp_path, GOOD)).wireframe is None          # no theme: drawing only
    d = load_drawing(write(tmp_path, GOOD + WIRE))
    assert d.default_theme == "wireframe" and d.wireframe.grid.spacing_m == 3.0
    for bad, why in [('accent: "#FFB020"', 'accent: amber'),              # not #RRGGBB
                     ("fill_opacity: 0.12", "fill_opacity: 2"),            # opacity above 1
                     ("default_theme: wireframe", "default_theme: neon")]:  # unknown theme
        with pytest.raises(ValueError, match="invalid drawing standard"):
            load_drawing(write(tmp_path, (GOOD + WIRE).replace(bad, why)))


def test_scene_carries_the_theme():
    from view import scene
    s = scene(build_graph())
    assert s["default_theme"] == DRAWING.default_theme
    assert s["wireframe"]["accent"] == DRAWING.wireframe.accent


def test_every_drawn_layer_has_a_style_and_every_style_is_drawn():
    v = layout_values(250, 20, 13, 7)
    boxes, lines = layout_boxes(v), layout_lines(v)
    assert set(boxes) | set(lines) == set(DRAWING.layers)
    for name, style in DRAWING.layers.items():           # each layer is drawn as the kind it says
        assert name in (lines if style.kind == "lines" else boxes), name


def test_layer_checks_name_real_checks():
    g = build_graph()
    for name, style in DRAWING.layers.items():
        if style.check and (name not in ("doors", "door_swings", "windows") or style.check in g.nodes):   # no check without any
            assert g.nodes[style.check].category == "check", f"{name}: '{style.check}' is not a check"


def test_aisle_markings_take_their_thickness_from_the_standard():
    b = layout_boxes(layout_values(250, 20, 13, 7))
    assert b["cold_aisles"][0][5] == DRAWING.layers["cold_aisles"].thickness_m
    assert b["hot_aisles"][0][5] == DRAWING.layers["hot_aisles"].thickness_m


def test_scene_uses_the_standard():
    from view import scene
    layers = scene(build_graph())["layers"]
    drawn = [l["name"] for l in layers if "boxes" in l]
    assert drawn == [n for n, s in DRAWING.layers.items() if s.kind == "boxes" and n in drawn]         # YAML order
    shell = next(l for l in layers if l["name"] == "shell")
    assert shell["opacity"] == DRAWING.layers["shell"].opacity


def test_failing_check_draws_its_layer_in_the_fail_style():
    from view import scene
    g = build_graph()
    g.set("rack_weight_kg", 3000)                    # 13.86 kPa > 12 kPa: slab_ok fails
    slab = next(l for l in scene(g)["layers"] if l["name"] == "slab")
    assert slab["color"] == DRAWING.fail.color
    assert slab["label"] == DRAWING.layers["slab"].label + DRAWING.fail.label_suffix


def test_empty_layer_is_not_drawn():
    from sample_design import sample_graph
    from view import scene
    names = [l["name"] for l in scene(sample_graph())["layers"]]      # the frozen layout has no open side
    assert "open_sides" not in names and "hot_aisles" in names


def test_layer_panel_groups_are_the_studios_sections():
    from studio import load_studio
    sections = [s.title for s in load_studio().sections]
    assert all(g in sections for g in DRAWING.groups)                  # same disciplines on both sides
    assert DRAWING.groups == [s for s in sections if s in DRAWING.groups]   # and in the same order
