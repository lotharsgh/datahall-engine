import pytest

from view import layout_boxes


def layout_values(racks, per_row, rows, pairs):
    return dict(racks=racks, racks_per_row=per_row, rows=rows, row_pairs=pairs,
                rack_width_m=0.6, rack_depth_m=1.2, rack_height_m=2.2,
                cold_aisle_m=1.2, hot_aisle_m=1.2,
                end_clearance_m=1.5, side_clearance_m=1.5,
                hall_length_m=per_row * 0.6 + 3.0,
                hall_width_m=pairs * 3.6 + (pairs - 1) * 1.2 + 3.0)


def test_one_box_per_rack_and_aisle():
    b = layout_boxes(layout_values(250, 20, 13, 7))
    assert len(b["racks"]) == 250
    assert len(b["cold_aisles"]) == 7          # one per row pair
    assert len(b["hot_aisles"]) == 6           # between pairs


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
    assert b["hot_aisles"] == []               # a single pair has no hot aisle


def test_last_row_can_be_partial():
    b = layout_boxes(layout_values(25, 20, 2, 1))
    assert len(b["racks"]) == 25               # 20 in the first row, 5 in the second


def test_render_writes_html(tmp_path):
    from graph_engine import build_graph
    from view import render
    path = tmp_path / "view.html"
    render(build_graph(), str(path), open_browser=False)
    html = path.read_text(encoding="utf-8")
    assert "Racks" in html and "Cold aisles" in html


def test_render_opens_browser_when_asked(tmp_path, monkeypatch):
    import view
    from graph_engine import build_graph
    opened = []
    monkeypatch.setattr(view.webbrowser, "open", lambda url: opened.append(url))
    view.render(build_graph(), str(tmp_path / "view.html"), open_browser=True)
    assert len(opened) == 1
    assert opened[0].startswith("file:")       # a file URL to the written page
