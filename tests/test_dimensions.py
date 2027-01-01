import math

import pytest

from graph_engine import build_graph
from view import DRAWING, layout_dimensions, scene
from test_view import layout_values


def test_each_dimension_measures_the_value_it_labels():
    v = layout_values(250, 20, 13, 7, gap=0.05)
    for dim in layout_dimensions(v):
        assert math.dist(dim["start"], dim["end"]) == pytest.approx(v[dim["name"]]), dim["name"]


def test_chains_add_up_to_the_overall_dimension():
    v = layout_values(40, 20, 2, 1)                   # one pair: no hot aisle in the chain
    dims = layout_dimensions(v)
    along = [d for d in dims if d["start"][1] == d["end"][1] == v["slab_width_m"] + DRAWING.dimensions.offset_m]
    assert sum(math.dist(d["start"], d["end"]) for d in along) == pytest.approx(v["hall_length_m"])
    assert "hot_aisle_m" not in [d["name"] for d in dims]


def test_dimensions_sit_outside_the_hall():
    v = layout_values(250, 20, 13, 7)
    for dim in layout_dimensions(v):
        x, y, _ = dim["start"]
        assert x < 0 or y > v["slab_width_m"], dim["name"]     # above or to the right, in the studio's plan


def test_extension_lines_run_from_the_features_past_the_dimension_line():
    st = DRAWING.dimensions
    slab_width = next(d for d in layout_dimensions(layout_values(250, 20, 13, 7))
                      if d["name"] == "slab_width_m")
    (fx, _, _), (tx, _, _) = slab_width["extensions"][0]
    assert fx == pytest.approx(-st.extension_gap_m)              # starts just off the wall
    assert tx == pytest.approx(-3 * st.offset_m - st.extension_overshoot_m)   # outer tier, plus a bit


def test_scene_shows_values_and_keeps_node_names_for_hover():
    s = scene(build_graph())
    hl = next(d for d in s["dimensions"] if d["name"] == "hall_length_m")
    assert hl["text"] == "61'-4 1/2\""                    # 18.7056 m in US display
    assert hl["label"] == "hall_length_m = 61'-4 1/2\" (18.706 m)"
    assert s["length_display"] == {"ft_in": True, "fraction": 8}
    assert s["dimension_style"]["extension_gap_m"] == DRAWING.dimensions.extension_gap_m


def all_extensions(dims):
    return [e for d in dims for e in d["extensions"]]


def test_shared_boundaries_get_one_extension_line():
    exts = all_extensions(layout_dimensions(layout_values(250, 20, 13, 7)))
    starts = [tuple(a) for a, b in exts]
    assert len(starts) == len(set(starts))           # no feature has two lines
    assert len(exts) == 7 + 4                        # 7 boundaries across the hall, 4 along it


def test_shared_boundary_keeps_the_longer_line():
    exts = all_extensions(layout_dimensions(layout_values(250, 20, 13, 7)))
    wall = next(b for a, b in exts if a[1] == 0 and a[0] < 0)   # from the y = 0 wall, outward
    st = DRAWING.dimensions
    assert wall[0] == pytest.approx(-3 * st.offset_m - st.extension_overshoot_m)   # reaches the outer tier


def test_short_extensions_are_left_out():
    from view import tidy_extensions
    dims = [{"name": "a", "extensions": [((0, 0, 0), (0, -0.1, 0)),     # 0.1 m: a stub
                                         ((1, 0, 0), (1, -2.0, 0))]}]  # 2 m: kept
    kept = tidy_extensions(dims, min_len=0.3)[0]["extensions"]
    assert kept == [((1, 0, 0), (1, -2.0, 0))]
