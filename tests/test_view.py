import math

import pytest

from view import layout_boxes


def layout_values(racks, per_row, rows, pairs, gap=0.0):
    row_len = per_row * 0.6 + (per_row - 1) * gap
    L, W, c, s = row_len + 3.0, pairs * 3.6 + (pairs - 1) * 1.2 + 3.0, 0.05, 0.3
    nx, ny = math.ceil((W - 2 * c) / s) + 1, math.ceil((L - 2 * c) / s) + 1
    return dict(footing_width_m=0.6, footing_depth_m=0.75, slab_cover_m=c,
                footing_bottom_cover_m=0.075, footing_side_cover_m=0.075,
                footing_bars_bottom=2, footing_bars_top=1, footing_top_bar_depth_used_m=0.15, footing_top_bar_offset_m=0.15,
                corner_detail=1, slab_lap_m=0.508, slab_piece_reach_m=5.592,
                footing_bottom_lap_m=0.636, footing_top_lap_m=0.636,
                slab_bar_dia_m=0.0127, footing_bottom_bar_dia_m=0.015875, footing_top_bar_dia_m=0.015875,
                bend_diameters=6,
                footing_bottom_corner_lap_m=0.79375, footing_top_corner_lap_m=0.79375, tie_bar_dia_m=0.009525,
                corner_ties_x_start_m=0.1524, corner_ties_x_spacing_m=0.254, corner_ties_x_count=5,
                corner_ties_y_start_used_m=0.6604, corner_ties_y_spacing_used_m=0.254, corner_ties_y_count_used=3,
                corner_tie_type=1, corner_tie_levels_used=2, corner_tie_on_top_flag=1,
                tie_hook_135_ext_m=0.0762, tie_hook_90_ext_m=0.05715,
                slab_bar_run_x_m=L - 2 * c, slab_bar_run_y_m=W - 2 * c,
                slab_bars_x=nx, slab_bars_y=ny, slab_bar_depth_m=0.1,
                slab_bar_pitch_x_m=(W - 2 * c) / (nx - 1), slab_bar_pitch_y_m=(L - 2 * c) / (ny - 1),
                racks=racks, racks_per_row=per_row, rows=rows, row_pairs=pairs,
                rack_width_m=0.6, rack_depth_m=1.2, rack_height_m=2.2,
                rack_gap_m=gap, row_length_m=row_len,
                cold_aisle_m=1.2, hot_aisle_m=1.2,
                end_clearance_m=1.5, door_end_clearance_m=1.5, side_clearance_m=1.5,
                clear_height_m=4.2, slab_thickness_m=0.2,
                hall_length_m=L, hall_width_m=W, slab_length_m=L, slab_width_m=W,
                data_hall_x_m=0.0, data_hall_y_m=0.0, rooms=[(0.0, 0.0, 0.0, L, W, 4.2)], doors=[(-0.1, 1.0, 0.0, 0.1, 0.9, 2.1)],
                windows=[(-0.1, 4.0, 0.9, 0.1, 0.9, 1.2)], open_sides=[(-0.1, 6.0, 0.0, 0.1, 2.0, 4.2)], door_swings=[(0.0, 1.0, 0.03, 0.9, 1.0, 0.03)])


def test_one_box_per_rack_and_aisle():
    b = layout_boxes(layout_values(250, 20, 13, 7))
    assert len(b["racks"]) == 250
    assert len(b["cold_aisles"]) == 7          # one per row pair
    assert len(b["hot_aisles"]) == 7           # between pairs, and behind row 1; row 13 has nothing behind it
    even = layout_boxes(layout_values(280, 20, 14, 7))["hot_aisles"]
    assert len(even) == 8 and even[-1][1] + even[-1][4] == pytest.approx(layout_values(280, 20, 14, 7)["hall_width_m"])


def test_racks_fit_inside_the_hall():
    v = layout_values(250, 20, 13, 7)
    b = layout_boxes(v)
    for x, y, z, dx, dy, dz in b["racks"]:
        assert 0 <= x and x + dx <= v["hall_length_m"]
        assert 0 <= y and y + dy <= v["hall_width_m"] + 1e-9


def test_paired_rows_face_across_the_cold_aisle():
    b = layout_boxes(layout_values(40, 20, 2, 1))
    row_y = sorted({round(y, 6) for _, y, *_ in b["racks"]})
    assert row_y == pytest.approx([1.5, 3.9])  # 1.5 + 1.2 deep + 1.2 cold aisle
    assert b["cold_aisles"][0][1] == pytest.approx(2.7)
    # a single pair has no hot aisle between pairs, but blows at both side walls
    assert [(a[1], a[4]) for a in b["hot_aisles"]] == [pytest.approx((0, 1.5)), pytest.approx((5.1, 1.5))]


def test_slab_and_shell_come_from_the_rules():
    v = layout_values(40, 20, 2, 1)
    v.update(slab_thickness_m=0.35, clear_height_m=5.0)
    b = layout_boxes(v)
    assert b["slab"][0][2] == pytest.approx(-0.35)    # slab top at floor level
    assert b["slab"][0][5] == pytest.approx(0.35)
    assert b["shell"][0][5] == pytest.approx(5.0)


def test_last_row_can_be_partial():
    b = layout_boxes(layout_values(25, 20, 2, 1))
    assert len(b["racks"]) == 25               # 20 in the first row, 5 in the second


def test_render_writes_html(tmp_path):
    from graph_engine import build_graph
    from view import render
    path = tmp_path / "view.html"
    render(build_graph(), str(path), open_browser=False)
    html = path.read_text(encoding="utf-8")
    assert "window.SCENE" in html                   # the three.js page, with the design built in
    assert "Racks" in html and "Cold aisles" in html


def test_render_opens_browser_when_asked(tmp_path, monkeypatch):
    import view
    from graph_engine import build_graph
    opened = []
    monkeypatch.setattr(view.webbrowser, "open", lambda url: opened.append(url))
    view.render(build_graph(), str(tmp_path / "view.html"), open_browser=True)
    assert len(opened) == 1
    assert opened[0].startswith("file:")       # a file URL to the written page


def test_bayed_racks_touch_and_gapped_racks_do_not():
    bayed = sorted(layout_boxes(layout_values(20, 20, 1, 1))["racks"])
    assert bayed[1][0] == pytest.approx(bayed[0][0] + 0.6)         # next rack starts where the last ends
    gapped = sorted(layout_boxes(layout_values(20, 20, 1, 1, gap=0.05))["racks"])
    assert gapped[1][0] == pytest.approx(gapped[0][0] + 0.65)      # 0.6 rack + 0.05 gap
    last = gapped[-1]
    assert last[0] + last[3] == pytest.approx(1.5 + 12.95)         # row ends at row_length_m
