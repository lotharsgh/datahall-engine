"""Footings and rebar: drawn where the structural rules put them."""
import math

import pytest

from graph_engine import build_graph
from sample_design import sample_graph
from view import DRAWING, VIEW_NODES, _footing_paths, layout_boxes, layout_lines, layout_tubes, scene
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
        assert 0 <= x and x + dx <= v["slab_length_m"] + 1e-9
        assert 0 <= y and y + dy <= v["slab_width_m"] + 1e-9
    ring_area = sum(dx * dy for _, _, _, dx, dy, _ in footings)
    L, W, fw = v["slab_length_m"], v["slab_width_m"], v["footing_width_m"]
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


def test_scene_carries_solid_bars_when_the_standard_asks_for_them():
    s = scene(build_graph())
    layers = {l["name"]: l for l in s["layers"]}
    assert s["rebar_style"]["draw"] == DRAWING.rebar.draw == "tubes"
    assert len(layers["slab_rebar"]["tubes"]) == len(layers["slab_rebar"]["lines"])
    assert "tubes" not in layers["racks"]


# ---------------------------------------------------------------- footing bars, corner details and ties

def south_bars(v, z):
    """Paths of the footing bars on the south side (an x side) at height z, west end first."""
    return sorted((pts for pts, _ in _footing_paths(v)["footing_rebar"]
                   if all(p[2] == pytest.approx(z) for p in pts)
                   and any(p[1] < v["footing_width_m"] and q[1] == pytest.approx(p[1]) and abs(q[0] - p[0]) > 1
                           for p, q in zip(pts, pts[1:]))), key=lambda pts: min(p[1] for p in pts))


def bottom_z(v):
    return -v["footing_depth_m"] + v["footing_bottom_cover_m"]


def test_top_bar_sits_on_the_anchor_bolt_line():
    v = values(footing_top_bar_offset_m=0.12)
    (bar,) = south_bars(v, -v["footing_top_bar_depth_used_m"])
    assert [p[1] for p in bar] == pytest.approx([0.12, 0.12])           # a single bar: straight, no turned legs


def test_two_top_bars_start_on_the_bolt_line_and_spread_inward():
    v = values(footing_bars_top=2, footing_top_bar_offset_m=0.12)
    bars = south_bars(v, -v["footing_top_bar_depth_used_m"])
    assert [b[1][1] for b in bars] == pytest.approx([0.12, v["footing_width_m"] - v["footing_side_cover_m"]])


def test_one_bottom_bar_sits_mid_width():
    v = values(footing_bars_bottom=1)
    (bar,) = south_bars(v, bottom_z(v))
    assert bar[0][1] == pytest.approx(v["footing_width_m"] / 2)


def test_three_bottom_bars_keep_the_middle_one_in_the_middle():
    v = values(footing_bars_bottom=3, corner_detail=3)
    bars = south_bars(v, bottom_z(v))
    c, fw = v["footing_side_cover_m"], v["footing_width_m"]
    assert [b[0][1] for b in bars] == pytest.approx([c, fw / 2, fw - c])


def test_bars_along_y_rest_on_the_bars_along_x():
    v = values()
    d, z = v["footing_bottom_bar_dia_m"], bottom_z(v)
    heights = {round(p[2], 9) for pts, _ in _footing_paths(v)["footing_rebar"] for p in pts if p[2] < z + 3 * d}
    assert heights == {round(z, 9), round(z + d, 9)}                    # they cross in the corner square


def test_l_clamp_stops_the_outer_bars_and_turns_the_inner_ones():
    v = values(corner_detail=1)
    c, d, lap = v["footing_side_cover_m"], v["footing_bottom_bar_dia_m"], v["footing_bottom_corner_lap_m"]
    outer, inner = south_bars(v, bottom_z(v))
    assert outer[0][:2] == pytest.approx((c, c))                         # outer bar stops at cover
    assert inner[0][:2] == pytest.approx((c + 2 * d, inner[1][1] + lap))  # inner bar turns up the west side ...
    assert inner[1][:2] == pytest.approx((c + 2 * d, inner[2][1]))        # ... beside the west outer bar


def test_l_clamp_adds_one_l_bar_per_layer_lapping_both_outer_bars():
    v = values(corner_detail=1)
    c, d, lap = v["footing_side_cover_m"], v["footing_bottom_bar_dia_m"], v["footing_bottom_corner_lap_m"]
    sw = [pts for pts, _ in _footing_paths(v)["corner_bars"]
          if pts[1][:2] == pytest.approx((c + d, c + d)) and pts[1][2] == pytest.approx(bottom_z(v))]
    assert len(sw) == 1
    leg_a, leg_b = math.dist(sw[0][0], sw[0][1]), math.dist(sw[0][1], sw[0][2])
    assert (leg_a, leg_b) == pytest.approx((lap, lap))


def test_overlap_clamp_turns_one_outer_bar_and_stops_the_other():
    v = values(corner_detail=2)
    c, d, lap = v["footing_side_cover_m"], v["footing_bottom_bar_dia_m"], v["footing_bottom_corner_lap_m"]
    outer, _ = south_bars(v, bottom_z(v))
    assert outer[0][:2] == pytest.approx((c + d, c + lap))               # the x side's outer bar turns
    west_outer = [pts for pts, _ in _footing_paths(v)["footing_rebar"]
                  if all(p[0] == pytest.approx(c) for p in pts) and pts[0][2] == pytest.approx(bottom_z(v) + d)]
    assert len(west_outer) == 1 and min(p[1] for p in west_outer[0]) == pytest.approx(c)   # the y side's stops at cover
    assert not _footing_paths(v)["corner_bars"]                           # nothing added


def test_u_clamp_runs_every_bar_to_cover_and_adds_two_u_bars():
    v = values(corner_detail=3)
    c = v["footing_side_cover_m"]
    for bar in south_bars(v, bottom_z(v)):
        assert len(bar) == 2 and bar[0][0] == pytest.approx(c)           # straight, to cover
    bottom_u = [pts for pts, _ in _footing_paths(v)["corner_bars"] if len(pts) == 4]
    assert len(bottom_u) == 4 * 2                                        # two per corner


@pytest.mark.parametrize("detail", [1, 2, 3])
def test_drawn_corner_bars_and_ties_match_the_rules(detail):
    g = build_graph()
    g.set("corner_detail", detail)
    paths = _footing_paths({n: g.get(n) for n in VIEW_NODES})
    assert len(paths["corner_bars"]) == g.get("footing_corner_bars")
    loops = [pts for pts, _ in paths["footing_ties"] if pts[0] == pts[-1]]
    assert len(loops) == g.get("tie_loops") == g.get("footing_ties")       # one loop per tie position


def test_ties_sit_where_the_rules_put_them_and_wrap_every_bar():
    v = values()
    fw, d, dt = v["footing_width_m"], v["footing_bottom_bar_dia_m"], v["tie_bar_dia_m"]
    sw = [pts for pts, _ in _footing_paths(v)["footing_ties"]
          if pts[0] == pts[-1] and max(p[0] for p in pts) < 2 and max(p[1] for p in pts) < 2]   # the loops
    across_x = sorted(pts[0][0] for pts in sw if len({round(p[0], 9) for p in pts}) == 1)
    across_y = sorted(pts[0][1] for pts in sw if len({round(p[1], 9) for p in pts}) == 1)
    assert across_x == pytest.approx([0.1524 + j * 0.254 for j in range(5)])     # 2 inside the corner square, 3 past it
    assert across_y == pytest.approx([0.6604 + j * 0.254 for j in range(3)])     # mirroring the 3 past it
    loop = sw[0]
    assert loop[0] == loop[-1] and len(loop) == 5                                 # a closed loop
    assert min(p[2] for p in loop) < bottom_z(v) - d / 2                          # under the bottom bars


def test_solid_footing_steel_bends_round_on_the_bend_diameter():
    v = values(corner_detail=1)
    t = layout_tubes(v)
    dt = v["tie_bar_dia_m"]
    assert {b[6] for b in t["footing_ties"]["tubes"]} == {dt}
    l_bars = t["corner_bars"]["tubes"]
    d = v["footing_bottom_bar_dia_m"]
    radius = v["bend_diameters"] * d / 2 + d / 2
    c = v["footing_side_cover_m"]
    centre = (c + d + radius, c + d + radius)                                     # the south-west L bar's bend
    arc = [b for b in l_bars if b[6] == d and b[2] == pytest.approx(bottom_z(v))
           and (b[0] + b[3]) / 2 < centre[0] and (b[1] + b[4]) / 2 < centre[1]]
    assert arc
    for x0, y0, _, x1, y1, _, _ in arc:
        assert math.dist((x0, y0), centre) == pytest.approx(radius)
        assert math.dist((x1, y1), centre) == pytest.approx(radius)


@pytest.mark.parametrize("levels", [1, 2])
def test_straight_ties_cross_the_footing_at_each_level_as_the_rules_say(levels):
    g = build_graph()
    g.set("corner_tie_type", 2)
    g.set("corner_tie_levels", levels)
    g.set("footing_bars_top", 2)                                       # two top bars to hold a top tie
    paths = _footing_paths({n: g.get(n) for n in VIEW_NODES})["footing_ties"]
    assert len(paths) == levels * g.get("footing_ties")                 # one straight bar per level
    drawn = sum(math.dist(pts[0], pts[1]) for pts, _ in paths[:levels])
    assert drawn == pytest.approx(g.get("footing_tie_length_m"))        # the rule's length at one position


@pytest.mark.parametrize("tie", ["#3", "#8"])
def test_drawn_loop_is_the_rules_tie_length(tie):
    from rules import set_bar
    g = build_graph()
    set_bar(g, "tie_bar", tie)                                          # #8 also drops the top steel
    ties = _footing_paths({n: g.get(n) for n in VIEW_NODES})["footing_ties"]
    loop, tail = ties[0][0], ties[1][0]
    drawn = sum(math.dist(p, q) for p, q in zip(loop, loop[1:]))        # centreline, before the bends round off
    assert drawn == pytest.approx(2 * (g.get("footing_tie_width_m") + g.get("footing_tie_height_m")))
    assert drawn + 2 * g.get("tie_hook_135_m") == pytest.approx(g.get("tie_loop_m"))   # plus two hooks
    assert math.dist(*tail) == pytest.approx(g.get("tie_hook_135_ext_m"))            # a hook's straight tail


def test_two_piece_tie_is_an_open_u_and_a_cap_tie_with_their_hooks():
    g = sample_graph()
    g.set("corner_tie_type", 3)
    ties = _footing_paths({n: g.get(n) for n in VIEW_NODES})["footing_ties"]
    assert len(ties) == 6 * g.get("footing_ties")                       # U, 2 tails, cap, 2 tails per position
    u, u_tail, _, cap, cap_135, cap_90 = (pts for pts, _ in ties[:6])
    length = lambda pts: sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
    assert u[0] != u[-1]                                                # open at the top
    assert length(u) + 2 * g.get("tie_hook_135_m") == pytest.approx(g.get("tie_u_m"))
    assert length(cap) + g.get("tie_hook_135_m") + g.get("tie_hook_90_m") == pytest.approx(g.get("tie_cap_m"))
    assert u[0][2] == cap[0][2] and cap[0][2] == cap[-1][2]             # the cap closes the U across its top
    assert math.dist(*u_tail) == pytest.approx(g.get("tie_hook_135_ext_m"))
    assert math.dist(*cap_135) == pytest.approx(g.get("tie_hook_135_ext_m"))
    assert math.dist(*cap_90) == pytest.approx(g.get("tie_hook_90_ext_m"))
    assert g.violations() == []


def test_no_straight_tie_across_a_single_top_bar():
    g = build_graph()
    g.set("corner_tie_type", 2)
    g.set("corner_tie_levels", 2)
    assert g.get("footing_bars_top") == 1
    paths = _footing_paths({n: g.get(n) for n in VIEW_NODES})["footing_ties"]
    assert len(paths) == g.get("footing_ties")                          # the bottom level only
    assert not g.get("corner_tie_over_top_flag")


@pytest.mark.parametrize("flag, side", [(1, 1), (0, -1)])
def test_straight_ties_rest_on_top_of_or_under_the_bars(flag, side):
    v = values(corner_tie_type=2, corner_tie_levels_used=1, corner_tie_on_top_flag=flag)
    d, dt = v["footing_bottom_bar_dia_m"], v["tie_bar_dia_m"]
    tie = _footing_paths(v)["footing_ties"][0][0]                       # the first, across an x side
    assert tie[0][2] == pytest.approx(bottom_z(v) + side * (d / 2 + dt / 2))   # touching the bars it crosses


def test_solid_slab_bars_and_laps_stay_inside_the_cover_on_every_edge():
    v = values()
    L, W, c = v["slab_length_m"], v["slab_width_m"], v["slab_cover_m"]
    t = layout_tubes(v)
    for x0, y0, _, x1, y1, _, _ in t["slab_rebar"]["tubes"] + t["rebar_laps"]["tubes"]:
        for x, y in ((x0, y0), (x1, y1)):
            assert c - 1e-9 <= x <= L - c + 1e-9 and c - 1e-9 <= y <= W - c + 1e-9   # lapped pieces move inward



@pytest.mark.parametrize("tie_type, levels, on_top", [(1, 2, 1), (2, 2, 1), (2, 2, 0), (2, 1, 1)])
def test_highest_drawn_footing_steel_is_where_the_rule_says(tie_type, levels, on_top):
    g = build_graph()
    for name, value in (("corner_tie_type", tie_type), ("corner_tie_levels", levels), ("corner_tie_on_top_flag", on_top)):
        g.set(name, value)
    t = layout_tubes({n: g.get(n) for n in VIEW_NODES})
    tops = [max(z0, z1) + dia / 2 for layer in ("footing_rebar", "corner_bars", "footing_ties")
            for _, _, z0, _, _, z1, dia in t[layer]["tubes"]]
    assert -max(tops) == pytest.approx(g.get("footing_steel_top_depth_m"))


@pytest.mark.parametrize("bar, size", [("tie_bar", "#8"), ("slab_bar", "#6"), ("footing_top_bar", "#8")])
def test_bigger_bars_drop_the_footing_top_steel_to_sit_on_the_slab_mat(bar, size):
    from rules import set_bar
    g = build_graph()
    set_bar(g, bar, size)
    assert g.get("footing_top_bar_depth_used_m") > g.get("footing_top_bar_depth_m")        # dropped below the set depth
    t = layout_tubes({n: g.get(n) for n in VIEW_NODES})
    mat_bottom = min(min(z0, z1) - dia / 2 for _, _, z0, _, _, z1, dia in t["slab_rebar"]["tubes"])
    footing_top = max(max(z0, z1) + dia / 2 for layer in ("footing_rebar", "corner_bars", "footing_ties")
                      for _, _, z0, _, _, z1, dia in t[layer]["tubes"])
    assert footing_top == pytest.approx(mat_bottom)                     # touching the mat, not running through it
    assert -mat_bottom == pytest.approx(g.get("slab_bar_depth_m") + g.get("slab_bar_dia_m"))


def test_a_slab_bigger_than_the_hall_moves_the_concrete_and_steel_but_not_the_racks():
    v = values()
    before = layout_boxes(v)
    v.update(slab_length_m=v["hall_length_m"] + 6.0, slab_width_m=v["hall_width_m"] + 2.0)
    after = layout_boxes(v)
    for layer in ("slab", "shell"):
        _, _, _, dx, dy, _ = after[layer][0]
        assert (dx, dy) == pytest.approx((v["slab_length_m"], v["slab_width_m"]))
    assert max(x + dx for x, _, _, dx, _, _ in after["footings"]) == pytest.approx(v["slab_length_m"])
    assert max(y + dy for _, y, _, _, dy, _ in after["footings"]) == pytest.approx(v["slab_width_m"])
    for layer in ("racks", "cold_aisles", "hot_aisles"):
        assert after[layer] == before[layer]


def test_a_slab_bigger_than_the_hall_adds_concrete_and_steel_but_not_floor_area_for_the_racks():
    base, big = build_graph(), build_graph()
    for name, value in (("slab_fixed_flag", 1), ("slab_fixed_length_m", base.get("slab_length_m") + 8),
                        ("slab_fixed_width_m", base.get("slab_width_m") + 6)):           # bigger than whatever the architect has
        big.set(name, value)
    for name in ("slab_bars_x", "slab_bars_y", "slab_pieces_x", "slab_pieces_y", "footing_concrete_m3",
                 "footing_bottom_pieces", "footing_top_pieces", "rebar_total_kg"):
        assert big.get(name) > base.get(name), name
    for name in ("hall_length_m", "hall_width_m", "hall_area_m2", "floor_load_kpa"):
        assert big.get(name) == base.get(name), name    # rack weight stays spread over the hall alone
    layers = {l["name"]: l for l in scene(big)["layers"]}
    assert len(layers["slab_rebar"]["lines"]) == big.get("slab_pieces_x") + big.get("slab_pieces_y")
    ends = [x for l in layers["footing_rebar"]["lines"] for x in (l[0], l[3])]
    assert max(ends) > big.get("hall_length_m")         # footing bars reach the slab's far edge
