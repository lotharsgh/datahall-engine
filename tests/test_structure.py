"""Footings and rebar: drawn where the structural rules put them."""
import math

import pytest

from graph_engine import build_graph
from view import DRAWING, layout_boxes, layout_lines, layout_tubes, scene
from test_view import layout_values


def values(**changes):
    v = layout_values(250, 20, 13, 7)
    v.update(changes)
    return v


def test_footings_ring_the_slab_from_its_underside_to_the_footing_depth():
    v = values()
    footings = layout_boxes(v)["footings"]
    assert len(footings) == 4
    for x, y, z, dx, dy, dz in footings:
        assert z == pytest.approx(-v["footing_depth_m"])                 # bottom of footing
        assert z + dz == pytest.approx(-v["slab_thickness_m"])           # meets the slab's underside
        assert 0 <= x and x + dx <= v["hall_length_m"] + 1e-9
        assert 0 <= y and y + dy <= v["hall_width_m"] + 1e-9
    ring_area = sum(dx * dy for _, _, _, dx, dy, _ in footings)
    L, W, fw = v["hall_length_m"], v["hall_width_m"], v["footing_width_m"]
    assert ring_area == pytest.approx(L * W - (L - 2 * fw) * (W - 2 * fw))   # no overlap at corners


def test_slab_pieces_are_stock_length_at_most_and_lap_by_the_lap_length():
    v = values()
    lines = layout_lines(v)
    stock = v["slab_piece_reach_m"] + v["slab_lap_m"]
    for x0, y0, z0, x1, y1, z1 in lines["slab_rebar"]:
        assert math.dist((x0, y0), (x1, y1)) <= stock + 1e-9
        assert z0 == z1 == pytest.approx(-v["slab_bar_depth_m"])
    slab_laps = [l for l in lines["rebar_laps"] if l[2] == pytest.approx(-v["slab_bar_depth_m"])]
    for x0, y0, _, x1, y1, _ in slab_laps:
        assert math.dist((x0, y0), (x1, y1)) == pytest.approx(v["slab_lap_m"])


def test_staggered_bars_put_their_laps_somewhere_else():
    v = values()
    laps = layout_lines(v)["rebar_laps"]
    first_two_bars = sorted({round(y, 6) for _, y, *_ in laps})[:2]
    lap_x = {y: sorted(round(x0, 3) for x0, yy, *_ in laps if round(yy, 6) == y) for y in first_two_bars}
    a, b = lap_x.values()
    assert not set(a) & set(b)                          # neighbouring bars don't lap at the same place


def test_drawn_pieces_and_laps_match_the_rules():
    g = build_graph()
    layers = {l["name"]: l for l in scene(g)["layers"]}
    pieces = g.get("slab_pieces_x") + g.get("slab_pieces_y")
    bars = g.get("slab_bars_x") + g.get("slab_bars_y")
    assert len(layers["slab_rebar"]["lines"]) == pieces
    depth = -g.get("slab_bar_depth_m")
    slab_laps = [l for l in layers["rebar_laps"]["lines"] if l[2] == pytest.approx(depth)]
    assert len(slab_laps) == pieces - bars              # one lap between each pair of pieces
    assert "boxes" not in layers["slab_rebar"]          # a lines layer carries lines only


def test_detail_1_bars_swap_inner_and_outer_at_each_corner():
    v = values(corner_detail=1)
    c, fw, L = v["footing_side_cover_m"], v["footing_width_m"], v["hall_length_m"]
    bottom = [l for l in layout_lines(v)["footing_rebar"]
              if l[2] == pytest.approx(-v["footing_depth_m"] + v["footing_bottom_cover_m"])]
    outer_south = next(l for l in bottom if l[1] == l[4] == pytest.approx(c))   # runs along y = c
    assert outer_south[3] == pytest.approx(L - (fw - c))   # turns early: it becomes the inner bar on the east side
    assert len(bottom) == 4 * v["footing_bars_bottom"]


def test_detail_2_keeps_loops_concentric_and_adds_corner_bars():
    v = values(corner_detail=2)
    lines = layout_lines(v)
    c, L = v["footing_side_cover_m"], v["hall_length_m"]
    outer_south = next(l for l in lines["footing_rebar"]
                       if l[1] == l[4] == pytest.approx(c)
                       and l[2] == pytest.approx(-v["footing_depth_m"] + v["footing_bottom_cover_m"]))
    assert outer_south[3] == pytest.approx(L - c)          # outer stays outer
    corner_legs = [l for l in lines["rebar_laps"] if l[2] != pytest.approx(-v["slab_bar_depth_m"])]
    assert len(corner_legs) == 4 * 2 * (v["footing_bars_bottom"] + v["footing_bars_top"])
    for x0, y0, _, x1, y1, _ in corner_legs:
        assert math.dist((x0, y0), (x1, y1)) == pytest.approx(v["footing_bottom_lap_m"])   # both laps equal here


def test_top_bar_sits_on_the_anchor_bolt_line():
    v = values(footing_top_bar_offset_m=0.12)
    top = [l for l in layout_lines(v)["footing_rebar"] if l[2] == pytest.approx(-v["footing_top_bar_depth_m"])]
    assert len(top) == 4 * v["footing_bars_top"]
    assert top[0][1] == pytest.approx(0.12)           # 0.12 m in from the outer (south) edge


def test_two_top_bars_start_on_the_bolt_line_and_spread_inward():
    v = values(footing_bars_top=2, footing_top_bar_offset_m=0.12)
    top = [l for l in layout_lines(v)["footing_rebar"] if l[2] == pytest.approx(-v["footing_top_bar_depth_m"])]
    south = sorted(l[1] for l in top if l[1] == pytest.approx(l[4]) and l[1] < v["footing_width_m"])
    assert south == pytest.approx([0.12, v["footing_width_m"] - v["footing_side_cover_m"]])


def test_one_bottom_bar_sits_mid_width():
    v = values(footing_bars_bottom=1)
    c = v["footing_bottom_cover_m"]
    bottom = [l for l in layout_lines(v)["footing_rebar"] if l[2] == pytest.approx(-v["footing_depth_m"] + c)]
    assert bottom[0][1] == pytest.approx(v["footing_width_m"] / 2)


def test_three_bottom_bars_keep_the_middle_one_in_the_middle():
    v = values(footing_bars_bottom=3)
    c, fw = v["footing_bottom_cover_m"], v["footing_width_m"]
    bottom = [l for l in layout_lines(v)["footing_rebar"] if l[2] == pytest.approx(-v["footing_depth_m"] + c)]
    middle_south = next(l for l in bottom if l[1] == l[4] == pytest.approx(fw / 2))
    assert middle_south[3] == pytest.approx(v["hall_length_m"] - fw / 2)


def test_shallow_footing_fails_the_frost_check_and_turns_red():
    g = build_graph()
    g.set("footing_depth_m", 0.5)                                 # above the 0.61 m frost depth
    footings = next(l for l in scene(g)["layers"] if l["name"] == "footings")
    assert footings["failed"] is True
    assert footings["color"] == DRAWING.fail.color


# ---------------------------------------------------------------- bars at true size

def test_solid_bars_are_the_drawn_bars_at_their_catalog_diameter():
    v = values()
    t, lines = layout_tubes(v), layout_lines(v)
    assert len(t["slab_rebar"]["tubes"]) == len(lines["slab_rebar"])          # one solid bar per piece
    assert {b[6] for b in t["slab_rebar"]["tubes"]} == {v["slab_bar_dia_m"]}
    assert {b[6] for b in t["footing_rebar"]["tubes"]} == {v["footing_bottom_bar_dia_m"]}


def test_the_two_layers_of_the_slab_mat_touch():
    v = values()
    d, z = v["slab_bar_dia_m"], -v["slab_bar_depth_m"]
    heights = {round(b[2], 9) for b in layout_tubes(v)["slab_rebar"]["tubes"]}
    assert heights == {round(z + d / 2, 9), round(z - d / 2, 9)}               # one diameter apart, centred on the mat


def test_lapped_pieces_lie_side_by_side_in_contact():
    v = values()
    d, c = v["slab_bar_dia_m"], v["slab_cover_m"]
    first_bar = [b for b in layout_tubes(v)["slab_rebar"]["tubes"]
                 if b[1] == b[4] and b[1] < c + v["slab_bar_pitch_x_m"] / 2 and b[0] != b[3]]
    first_bar.sort(key=lambda b: b[0])
    assert [round(b[1] - c, 9) for b in first_bar] == [round((k % 2) * d, 9) for k in range(len(first_bar))]
    for a, b in zip(first_bar, first_bar[1:]):
        assert b[0] < a[3]                                                     # they overlap: that is the lap


def test_footing_bars_bend_round_their_corners_on_the_bend_diameter():
    v = values(footing_bars_bottom=1, footing_bars_top=1)
    db = v["footing_bottom_bar_dia_m"]
    radius = v["bend_diameters"] * db / 2 + db / 2                              # to the bar's centreline
    zb = -v["footing_depth_m"] + v["footing_bottom_cover_m"]
    loop = [b for b in layout_tubes(v)["footing_rebar"]["tubes"] if b[2] == pytest.approx(zb)]
    o = v["footing_width_m"] / 2
    centre = (o + radius, o + radius)                                          # the south-west bend
    arc = [b for b in loop if (b[0] + b[3]) / 2 < o + radius - 1e-9 and (b[1] + b[4]) / 2 < o + radius - 1e-9]
    assert arc
    for x0, y0, _, x1, y1, _, _ in arc:
        assert math.dist((x0, y0), centre) == pytest.approx(radius)
        assert math.dist((x1, y1), centre) == pytest.approx(radius)
    length = sum(math.dist(b[:2], b[3:5]) for b in loop)
    L, W = v["hall_length_m"], v["hall_width_m"]
    straight = 2 * (L - 2 * o) + 2 * (W - 2 * o)
    assert length == pytest.approx(straight - 4 * (2 - math.pi / 2) * radius, rel=1e-3)   # corners cut by the bends


def test_detail_2_corner_bars_lie_beside_the_straight_bars():
    v = values(corner_detail=2, footing_bars_bottom=1, footing_bars_top=1)
    db = v["footing_bottom_bar_dia_m"]
    zb = -v["footing_depth_m"] + v["footing_bottom_cover_m"]
    legs = [b for b in layout_tubes(v)["rebar_laps"]["tubes"] if b[2] == pytest.approx(zb)]
    o = v["footing_width_m"] / 2
    south_leg = [b for b in legs if b[1] == pytest.approx(b[4]) and b[1] == pytest.approx(o + db)]
    assert south_leg                                                           # one diameter in from the straight bar


def test_scene_carries_solid_bars_when_the_standard_asks_for_them():
    s = scene(build_graph())
    layers = {l["name"]: l for l in s["layers"]}
    assert s["rebar_style"]["draw"] == DRAWING.rebar.draw == "tubes"
    assert len(layers["slab_rebar"]["tubes"]) == len(layers["slab_rebar"]["lines"])
    assert "tubes" not in layers["racks"]



@pytest.mark.parametrize("detail", [1, 2])
def test_drawn_corner_bars_match_the_rules(detail):
    g = build_graph()
    g.set("corner_detail", detail)
    layers = {l["name"]: l for l in scene(g)["layers"]}
    slab_z = -g.get("slab_bar_depth_m")
    legs = [l for l in layers["rebar_laps"]["lines"] if l[2] != pytest.approx(slab_z)]
    assert len(legs) == 2 * g.get("footing_corner_bars")              # two legs per L bar


def test_detail_1_fills_the_empty_outer_corner_with_an_l_bar():
    v = values()                                                      # detail 1, 2 bottom bars, 1 top
    zb = -v["footing_depth_m"] + v["footing_bottom_cover_m"]
    c = v["footing_side_cover_m"]
    legs = [l for l in layout_lines(v)["rebar_laps"] if l[2] == pytest.approx(zb)]
    assert len(legs) == 8                                             # 4 corners x 2 legs
    assert any(l[3:5] == pytest.approx((c, c)) for l in legs)         # bent at the outermost corner


def test_detail_1_bars_that_cross_rest_on_each_other():
    v = values()
    db = v["footing_bottom_bar_dia_m"]
    zb = -v["footing_depth_m"] + v["footing_bottom_cover_m"]
    levels = {round(b[2], 9) for b in layout_tubes(v)["footing_rebar"]["tubes"] if b[2] < zb + 3 * db}
    assert levels == {round(zb, 9), round(zb + db, 9)}               # two bottom bars, one diameter apart
