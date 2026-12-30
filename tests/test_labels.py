"""Dimension text placement: placeLabels() from web/index.html, run in node."""
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).parent.parent / "web" / "index.html"
ORDER = ["parallel", "perpendicular", "stagger", "outside"]


def place(items, order=ORDER, gap=4, offset=3):
    """Run placeLabels() from the viewer page on these items and return its result."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = PAGE.read_text(encoding="utf-8")
    js = re.search(r"^function placeLabels\(items, opts\) \{.*?^\}", page, re.S | re.M).group(0)
    opts = {"gap": gap, "offset": offset, "order": order}
    script = f"{js}\nconsole.log(JSON.stringify(placeLabels({json.dumps(items)}, {json.dumps(opts)})));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def label(a, b, out, w=70, h=14):
    return {"a": a, "b": b, "out": out, "w": w, "h": h}


def corners(p, item):
    """The four corners of a placed label, for overlap checks."""
    u = (math.cos(p["angle"]), math.sin(p["angle"]))
    v = (-u[1], u[0])
    return [(p["x"] + su * item["w"] / 2 * u[0] + sv * item["h"] / 2 * v[0],
             p["y"] + su * item["w"] / 2 * u[1] + sv * item["h"] / 2 * v[1])
            for su, sv in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]


def overlap(p, q, ip, iq):
    """Separating-axis test, written independently of the JavaScript."""
    A, B = corners(p, ip), corners(q, iq)
    for poly in (A, B):
        for k in range(4):
            ex, ey = poly[(k + 1) % 4][0] - poly[k][0], poly[(k + 1) % 4][1] - poly[k][1]
            axis = (-ey, ex)
            pa = [x * axis[0] + y * axis[1] for x, y in A]
            pb = [x * axis[0] + y * axis[1] for x, y in B]
            if max(pa) < min(pb) or max(pb) < min(pa):
                return False
    return True


@pytest.mark.parametrize("p, q", [((0, 0, 0), (5, 0, 0)), ((1, 2, 3), (1, 2, 9)), ((1, 2, 3), (4, 6, 3))])
def test_a_round_pipes_wireframe_lies_on_its_surface(p, q):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    js = re.search(r"^function tubeEdges\(tubes, sides\) \{.*?^\}", PAGE.read_text(encoding="utf-8"), re.S | re.M).group(0)
    out = subprocess.run([node, "-e", f"{js}\nconsole.log(JSON.stringify(tubeEdges([{json.dumps([*p, *q, 0.4])}], 20)));"],
                         capture_output=True, text=True, check=True).stdout
    flat = json.loads(out)
    points, long = [flat[n:n + 3] for n in range(0, len(flat), 3)], math.dist(p, q)
    assert len(points) == 2 * (20 * 2 + 4)                                                                  # two rings and four lines
    for r in points:
        along = sum((c - a) * (b - a) for a, b, c in zip(p, q, r)) / long
        assert min(along, long - along) == pytest.approx(0, abs=1e-9)                                       # at one end or the other
        assert math.dist(r, [a + (b - a) * along / long for a, b in zip(p, q)]) == pytest.approx(0.2)       # half its diameter out


def test_text_runs_along_close_parallel_lines():
    # The left side of the plan: two vertical dimension lines 20 px apart.
    items = [label([100, 400], [100, 100], [-1, 0]), label([80, 400], [80, 100], [-1, 0])]
    r = place(items)
    assert all(p["shown"] and p["how"] == "parallel" for p in r)
    assert all(p["angle"] == pytest.approx(-math.pi / 2) for p in r)   # reads bottom to top
    assert not overlap(r[0], r[1], *items)


def test_narrow_spaces_turn_the_text_perpendicular():
    # A chain along the top: 30 px spaces, too short for 70 px text, wide enough for 14 px.
    items = [label([100 + 30 * k, 50], [130 + 30 * k, 50], [0, -1]) for k in range(5)]
    r = place(items)
    assert [p["how"] for p in r] == ["perpendicular"] * 5
    assert all(p["angle"] == pytest.approx(-math.pi / 2) for p in r)


def test_text_is_never_upside_down():
    r = place([label([300, 100], [100, 100], [0, -1])])               # drawn right to left
    assert r[0]["angle"] == pytest.approx(0)


def test_order_comes_from_the_standard():
    r = place([label([100, 100], [400, 100], [0, -1])], order=["perpendicular", "parallel"])
    assert r[0]["how"] == "perpendicular"                              # parallel fits, but comes second


def test_crowded_labels_are_hidden_rather_than_overlapped():
    items = [label([100 + 6 * k, 50], [106 + 6 * k, 50], [0, -1]) for k in range(10)]
    r = place(items)
    shown = [(p, it) for p, it in zip(r, items) if p["shown"]]
    assert 0 < len(shown) < len(items)
    for i in range(len(shown)):
        for j in range(i + 1, len(shown)):
            assert not overlap(shown[i][0], shown[j][0], shown[i][1], shown[j][1])


def test_text_stays_off_other_dimension_lines():
    # A perpendicular label would cross the overall dimension line 20 px further out.
    items = [label([100, 100], [130, 100], [0, -1]),                  # short chain piece
             label([0, 80], [600, 80], [0, -1])]                      # overall line above it
    r = place(items)
    assert r[0]["how"] != "perpendicular"


def test_longest_line_is_placed_first():
    # Two labels competing for the same space: the overall (longer) one wins.
    items = [label([100, 100], [180, 100], [0, -1]), label([100, 100], [500, 100], [0, -1])]
    r = place(items, order=["parallel"])
    assert r[1]["shown"]


def test_outside_only_at_the_free_ends_of_a_chain():
    # Three spaces in a chain: text past an inner end would sit over the next space.
    items = [label([100 + 30 * k, 50], [130 + 30 * k, 50], [0, -1]) for k in range(3)]
    r = place(items, order=["outside"])
    assert r[1]["how"] == "hidden"                                    # the middle has no free end
    assert r[0]["x"] < 100 and r[2]["x"] > 190                        # the ends go past the chain's ends


# ---------------------------------------------------------------- wireframe ground grid

def grid(outer, clear, spacing):
    """Run gridSegments() from the viewer page."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = PAGE.read_text(encoding="utf-8")
    js = re.search(r"^function gridSegments\(outer, clear, spacing\) \{.*?^\}", page, re.S | re.M).group(0)
    script = f"{js}\nconsole.log(JSON.stringify(gridSegments({outer}, {clear}, {spacing})));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_ground_grid_stays_clear_of_the_building_and_its_dimensions():
    clear = [-3, -3, 18, 38]
    segs = grid([-40, -40, 55, 75], clear, 3)
    assert segs
    for x0, y0, x1, y1 in segs:
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        inside = clear[0] < mx < clear[2] and clear[1] < my < clear[3]
        assert not inside, (x0, y0, x1, y1)                         # no line through the clear band
    assert all(x0 % 3 == 0 for x0, _, x1, _ in segs if x0 == x1)   # lines on multiples of the spacing


def test_ground_grid_lines_beside_the_building_are_split_not_dropped():
    segs = grid([-10, -10, 20, 20], [0, 0, 10, 10], 5)
    across_y5 = [s for s in segs if s[1] == s[3] == 5]
    assert across_y5 == [[-10, 5, 0, 5], [10, 5, 20, 5]]            # stops at the clear band, carries on past it


# ---------------------------------------------------------------- zoom box

def zoom_box(*args):
    """Run zoomBox() from the viewer page."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = PAGE.read_text(encoding="utf-8")
    js = re.search(r"^function zoomBox\(x0, y0, x1, y1, w, h\) \{.*?^\}", page, re.S | re.M).group(0)
    script = f"{js}\nconsole.log(JSON.stringify(zoomBox({', '.join(map(str, args))})));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_zoom_box_centres_on_the_box_and_scales_to_fill():
    box = zoom_box(100, 100, 300, 200, 800, 400)        # 200 x 100 px in an 800 x 400 view
    assert (box["cx"], box["cy"]) == (200, 150)
    assert box["ndc"] == pytest.approx([-0.5, 0.25])     # left of centre, above it
    assert box["fill"] == pytest.approx(0.25)            # the wider way decides: zoom in 4 times


def test_zoom_box_works_dragged_in_any_direction():
    assert zoom_box(300, 200, 100, 100, 800, 400) == zoom_box(100, 100, 300, 200, 800, 400)


def test_a_click_without_a_drag_does_not_zoom():
    assert zoom_box(100, 100, 103, 104, 800, 400) is None


def narrowed_fov(*args):
    """Run narrowedFov() from the viewer page."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = PAGE.read_text(encoding="utf-8")
    js = re.search(r"^function narrowedFov\(fovDeg, fill, minDeg\) \{.*?^\}", page, re.S | re.M).group(0)
    script = f"{js}\nconsole.log(JSON.stringify(narrowedFov({', '.join(map(str, args))})));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_3d_zoom_box_narrows_the_view_to_the_box():
    # A box a quarter of the view's height: the new view's half-angle has a quarter of the tangent.
    expected = 2 * math.degrees(math.atan(math.tan(math.radians(22.5)) * 0.25))
    assert narrowed_fov(45, 0.25, 0.5) == pytest.approx(expected)             # about 11.8 degrees
    assert narrowed_fov(45, 1.0, 0.5) == pytest.approx(45)                    # the whole view: no change
    assert narrowed_fov(1, 0.01, 0.5) == pytest.approx(0.5)                   # never narrower than the floor


def group_state(flags):
    """Run groupState() from the viewer page: what a layer panel section's checkbox shows."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = PAGE.read_text(encoding="utf-8")
    js = re.search(r"^function groupState\(flags\) \{.*?^\}", page, re.S | re.M).group(0)
    script = f"{js}\nconsole.log(JSON.stringify(groupState({json.dumps(flags)})));"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_a_sections_checkbox_shows_all_none_or_some_of_its_layers():
    assert group_state([True, True, True]) == "all"
    assert group_state([False, False]) == "none"
    assert group_state([True, False, True]) == "some"         # shown as a dash
    assert group_state([True]) == "all"


@pytest.mark.parametrize("w, h", [(1354, 750), (700, 900), (2400, 600)])
def test_the_plan_opens_clear_of_the_title_and_the_layer_panel(w, h):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    js = re.search(r"^function planFrame\(w, h, cover, box\) \{.*?^\}", PAGE.read_text(encoding="utf-8"), re.S | re.M).group(0)
    cover, box = {"top": 60, "right": 210, "bottom": 40, "left": 10}, {"x0": -4.5, "x1": 33, "y0": -1.5, "y1": 48.8}
    out = subprocess.run([node, "-e", f"{js}\nconsole.log(JSON.stringify(planFrame({w}, {h}, {json.dumps(cover)}, {json.dumps(box)})));"],
                         capture_output=True, text=True, check=True).stdout
    view = json.loads(out)
    scale = 2 * view["half"] / h                                     # metres in a pixel; x runs down the screen, y across it
    left, right = (w / 2 + (box[k] - view["y"]) / scale for k in ("y0", "y1"))
    top, bottom = (h / 2 + (box[k] - view["x"]) / scale for k in ("x0", "x1"))
    assert left >= cover["left"] - 1e-6 and right <= w - cover["right"] + 1e-6
    assert top >= cover["top"] - 1e-6 and bottom <= h - cover["bottom"] + 1e-6
    assert right - left == pytest.approx(w - 220) or bottom - top == pytest.approx(h - 100)           # and as big as fits
