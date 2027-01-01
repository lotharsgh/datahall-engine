"""Rooms: positions, walls, location rules and the slab, on small layouts worked out by hand."""
import math
import shutil
import subprocess

import pytest

from graph_engine import room_gap
from rooms import close_pairs, rooms_section, unassigned_m2
from rules import load_rules
from sample_design import sample_graph
from view import DRAWING, layout_boxes, layout_dimensions, scene

HEAD = """
discipline: architectural
inputs:
  - {name: exterior_wall_m, value: 0.1, units: m, category: criterion, source: test}
  - {name: partition_wall_m, value: 0.2, units: m, category: criterion, source: test}
  - {name: layout_tolerance_m, value: 0.001, units: m, category: constant, source: test}
  - {name: door_side_margin_m, value: 0, units: m, category: criterion, source: test}
  - {name: clear_height_m, value: 4.0, units: m, category: criterion, source: test}
  - {name: slab_capacity_kpa, value: 12.0, units: kPa, category: criterion, source: test}
  - {name: slab_length_m, value: 20.0, units: m, category: criterion, source: test}
  - {name: slab_width_m, value: 10.0, units: m, category: criterion, source: test}
"""
# a: 5 x 4 m in the corner; b: 3 x 4 m past it along x
A = "  - {name: a, label: Room A, x: {after: outside}, y: {after: outside}, length: 5, width: 4, source: test}\n"
B = "  - {name: b, label: Room B, x: {after: a}, y: {align: a}, length: 3, width: 4, source: test}\n"


def layout(tmp_path, rooms, more=""):
    (tmp_path / "a.yaml").write_text(HEAD + "rooms:\n" + rooms + more, encoding="utf-8")
    return load_rules(tmp_path)


def failed(g):
    return {n.name: g.failure(n.name) for n in g.violations()}


# ---------------------------------------------------------------- distance between rooms

@pytest.mark.parametrize("b, gap", [
    ((7, 0, 2, 4), 2),                               # side by side, 2 apart along x
    ((0, 5, 5, 1), 1),                               # 1 apart along y
    ((8, 8, 1, 1), 5),                               # corner to corner: 3 along x, 4 along y
    ((5, 0, 2, 4), 0),                               # touching
    ((4, 0, 5, 4), -1),                              # overlapping by 1 along x
    ((1, 1, 1, 1), -2),                              # inside: 2 to get out, whichever way is shorter
])
def test_room_gap(b, gap):
    a = (0, 0, 5, 4)
    assert room_gap(*a, *b) == pytest.approx(gap)
    assert room_gap(*b, *a) == pytest.approx(gap)


# ---------------------------------------------------------------- positions and walls

def test_a_room_starts_past_the_wall_of_the_room_before_it(tmp_path):
    g = layout(tmp_path, A + B)
    assert (g.get("a_x_m"), g.get("a_y_m")) == pytest.approx((0.1, 0.1))      # the exterior wall
    assert g.get("b_x_m") == pytest.approx(5.3)                               # 0.1 + 5 + 0.2 partition
    assert g.get("b_y_m") == pytest.approx(0.1)                               # aligned with a
    assert g.get("rooms_length_m") == pytest.approx(8.4)                      # 5.3 + 3 + 0.1
    assert g.get("rooms_width_m") == pytest.approx(4.2)                       # 0.1 + 4 + 0.1
    assert g.get("a_area_m2") == pytest.approx(20)
    assert g.get("a_height_m") == 4.0                                         # clear height unless it has its own
    assert failed(g) == {}


def test_a_longer_room_pushes_its_neighbour(tmp_path):
    g = layout(tmp_path, A + B)
    g.set("a_length_m", 7)
    assert g.get("b_x_m") == pytest.approx(7.3)
    assert g.get("rooms_length_m") == pytest.approx(10.4)


def test_every_wall_can_have_its_own_thickness(tmp_path):
    g = layout(tmp_path, A + B, """
walls:
  - {between: [b, a], thickness: 30 cm, source: test}
  - {between: [a, outside_x0], thickness: 0.5, source: test}
  - {between: [outside_x1, b], thickness: 0.4, source: test}
""")
    assert g.get("a_x_m") == pytest.approx(0.5)
    assert g.get("a_y_m") == pytest.approx(0.1)                               # the other outside edge keeps the default
    assert g.get("b_x_m") == pytest.approx(5.8)                               # 0.5 + 5 + 0.3
    assert g.get("rooms_length_m") == pytest.approx(9.2)                      # 5.8 + 3 + 0.4
    assert failed(g) == {}


def test_a_room_can_follow_the_farthest_of_several(tmp_path):
    c = "  - {name: c, label: Room C, x: {after: outside}, y: {after: [a, b]}, length: 2, width: 1, source: test}\n"
    g = layout(tmp_path, A + B + c)
    assert g.get("c_y_m") == pytest.approx(4.3)
    g.set("b_width_m", 6)
    assert g.get("c_y_m") == pytest.approx(6.3)                               # b now reaches farther than a


def test_two_rooms_that_follow_each_other_are_a_cycle(tmp_path):
    a = A.replace("x: {after: outside}", "x: {after: b}")
    with pytest.raises(ValueError, match="cycle"):
        layout(tmp_path, a + B).get("a_x_m")


# ---------------------------------------------------------------- bad layouts fail, and say which rooms

def test_overlapping_rooms_fail_and_are_named(tmp_path):
    g = layout(tmp_path, A + B.replace("{after: a}", "{at: 4.6}"))
    assert set(failed(g)) == {"rooms_apart_ok"}
    assert close_pairs(g)[0][:2] == ("a", "b")
    assert "Room A and Room B overlap by" in failed(g)["rooms_apart_ok"]


def test_too_little_space_for_the_wall_fails(tmp_path):
    g = layout(tmp_path, A + B.replace("{after: a}", "{at: 5.2}"))            # 0.1 left for a 0.2 wall
    assert "Room A and Room B are" in failed(g)["rooms_apart_ok"]
    assert "the wall needs" in failed(g)["rooms_apart_ok"]


def test_a_room_through_the_exterior_wall_fails(tmp_path):
    g = layout(tmp_path, A.replace("{after: outside}, y", "{at: 0}, y"))
    assert failed(g) == {"rooms_start_ok": "A room starts outside the exterior wall: Room A"}


def test_a_room_with_no_size_left_fails(tmp_path):
    g = layout(tmp_path, A + B.replace("length: 3", "length: a_length_m - 6"))
    assert "Room B" in failed(g)["rooms_size_ok"]


def test_location_rules_measure_between_inside_faces(tmp_path):
    rules = """
room_rules:
  - {room: b, near: a, distance: 0.3, reason: short feeders, source: test}
  - {room: a, away_from: b, distance: 0.1, reason: noise, source: test}
"""
    g = layout(tmp_path, A + B, rules)
    assert g.get("b_to_a_m") == pytest.approx(0.2)                            # one distance, used by both rules
    assert failed(g) == {}
    g.set("a_to_b_min_m", 1.0)
    assert failed(g) == {"a_away_from_b_ok": "Room A is too close to Room B (noise)"}
    g.set("a_to_b_min_m", 0.1)
    g.set("b_to_a_max_m", 0.15)
    assert failed(g) == {"b_near_a_ok": "Room B is too far from Room A (short feeders)"}


def test_floor_load_is_checked_room_by_room(tmp_path):
    a = A.replace("source: test", "floor_load: 13, source: test")
    b = B.replace("source: test", "floor_load: 13, slab_rating: 15, source: test")
    assert failed(layout(tmp_path, a + b)) == {"a_floor_load_ok": "Room A: floor load exceeds the slab rating"}


# ---------------------------------------------------------------- floor area in no room

def test_unassigned_area(tmp_path):
    both = A + B
    whole = HEAD.replace("value: 20.0", "value: 8.4").replace("value: 10.0", "value: 4.2")
    (tmp_path / "a.yaml").write_text(whole + "rooms:\n" + both, encoding="utf-8")
    assert unassigned_m2(load_rules(tmp_path)) == pytest.approx(0)            # rooms and walls fill the slab
    g = layout(tmp_path, both)                                                # a 20 x 10 m slab
    # Inside the exterior walls, 19.8 x 9.8 = 194.04; a, b and a partition round them reach
    # x = 8.5 and y = 4.3, so 8.4 x 4.2 = 35.28 of it is used.
    assert unassigned_m2(g) == pytest.approx(194.04 - 35.28)
    assert failed(g) == {}                                                    # reported, not failed


def test_a_thick_wall_between_rooms_is_not_unassigned(tmp_path):
    whole = HEAD.replace("value: 20.0", "value: 9.2").replace("value: 10.0", "value: 4.2")
    walls = "walls:\n  - {between: [a, b], thickness: 1.0, source: test}\n"
    (tmp_path / "a.yaml").write_text(whole + "rooms:\n" + A + B + walls, encoding="utf-8")
    assert unassigned_m2(load_rules(tmp_path)) == pytest.approx(0)
    gap = B.replace("{after: a}", "{at: 6.1}")                                # the same 1.0 m gap, no such wall
    (tmp_path / "a.yaml").write_text(whole + "rooms:\n" + A + gap, encoding="utf-8")
    assert unassigned_m2(load_rules(tmp_path)) == pytest.approx(0.6 * 4.0)    # 1.0 less two 0.2 partitions


def test_a_thick_exterior_wall_is_not_unassigned(tmp_path):
    whole = HEAD.replace("value: 20.0", "value: 6.1").replace("value: 10.0", "value: 4.2")
    walls = "walls:\n  - {between: [a, outside_x1], thickness: 1.0, source: test}\n"
    (tmp_path / "a.yaml").write_text(whole + "rooms:\n" + A + walls, encoding="utf-8")
    assert unassigned_m2(load_rules(tmp_path)) == pytest.approx(0)


# ---------------------------------------------------------------- mistakes in the lists

@pytest.mark.parametrize("rooms, more, why", [
    (A + A, "", "used twice"),
    (A.replace("name: a", "name: outside"), "", "reserved"),
    (A + B.replace("{after: a}", "{after: zz}"), "", "'zz' is not a room"),
    (A + B.replace("{after: a}", "{after: a, at: 3}"), "", "one of after, align or at"),
    (A + B.replace("{after: a}", "{after: []}"), "", "one of after, align or at"),
    (A.replace("source: test", "colour: red, source: test"), "", "colour"),
    (A.replace(", source: test", ""), "", "source"),
    (A.replace("length: 5", "length: 5 kg"), "", "can't be converted"),
    (A.replace("length: 5", "length: zz_m"), "", "unknown node 'zz_m'"),
    (A + B, "walls:\n  - {between: [a, zz], thickness: 1, source: test}\n", "'zz' is not a room"),
    (A + B, "walls:\n  - {between: [a, b], thickness: 1, source: test}\n  - {between: [b, a], thickness: 2, source: test}\n", "listed twice"),
    (A + B, "room_rules:\n  - {room: a, near: zz, distance: 1, reason: r, source: test}\n", "'zz' is not a room"),
    (A + B, "room_rules:\n  - {room: a, distance: 1, reason: r, source: test}\n", "near or away_from"),
    (A + B, "room_rules:\n  - {room: a, near: a, distance: 1, reason: r, source: test}\n", "with itself"),
    (A + B, "calculations:\n  - {name: a_x_end_m, formula: a_x_m, units: m}\n", "'a_x_end_m' is defined in both"),
])
def test_mistakes_are_rejected_with_a_reason(tmp_path, rooms, more, why):
    with pytest.raises(ValueError, match=why):
        layout(tmp_path, rooms, more)


def test_only_one_file_places_rooms(tmp_path):
    (tmp_path / "b.yaml").write_text("discipline: b\nrooms:\n" + B.replace("after: a", "after: outside").replace("align: a", "after: outside"), encoding="utf-8")
    with pytest.raises(ValueError, match="b.yaml: another rule file already has rooms"):
        layout(tmp_path, A)
    (tmp_path / "b.yaml").write_text("discipline: b\nwalls:\n  - {between: [a, b], thickness: 1, source: test}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="go in the file that has the rooms"):
        layout(tmp_path, A)


# ---------------------------------------------------------------- a whole building: the frozen layout in tests/data/

def test_the_slab_fits_the_rooms_and_follows_them_both_ways():
    g = sample_graph()
    assert g.violations() == []
    assert g.get("slab_length_m") == g.get("rooms_length_m")
    before = g.get("slab_length_m")
    g.set("mechanical_length_m", g.get("mechanical_length_m") + 3)
    assert g.get("slab_length_m") == pytest.approx(before + 3)                # grows
    g.set("mechanical_length_m", g.get("mechanical_length_m") - 3)
    assert g.get("slab_length_m") == pytest.approx(before)                    # and shrinks back


def test_a_fixed_slab_stays_put_and_fails_when_the_rooms_outgrow_it():
    g = sample_graph()
    g.set("slab_fixed_flag", 1)
    g.set("slab_fixed_length_m", g.get("rooms_length_m") + 1)
    g.set("slab_fixed_width_m", g.get("rooms_width_m"))
    assert g.get("slab_length_m") == g.get("slab_fixed_length_m")
    # The slab reaches past the lobby and the high bay, so their outside doors open onto floor in no room.
    assert [n.name for n in g.violations()] == ["doors_join_ok"]
    g.set("slab_fixed_length_m", g.get("rooms_length_m"))                    # exactly what the rooms need
    assert g.violations() == []
    g.set("mechanical_length_m", 10)
    assert g.get("slab_length_m") == g.get("slab_fixed_length_m")
    assert "slab_fits_rooms_ok" in failed(g)


@pytest.mark.parametrize("density", [10, 20, 80, 150])
def test_the_layout_holds_together_at_every_rack_density(density):
    g = sample_graph()
    g.set("density_kw", density)
    assert [n for n in failed(g) if n.startswith(("rooms_", "slab_fits"))] == []


def test_racks_and_aisles_stay_inside_the_data_hall():
    g = sample_graph()
    x, y, z, dx, dy, _ = scene(g)["rooms"][0]["box"]
    assert x == pytest.approx(g.get("exterior_wall_m"))
    for layer in scene(g)["layers"]:
        if layer["name"] in ("racks", "cold_aisles", "hot_aisles"):
            for bx, by, _, bdx, bdy, _ in layer["boxes"]:
                assert x - 1e-3 <= bx and bx + bdx <= x + dx + 1e-3
                assert y - 1e-3 <= by and by + bdy <= y + dy + 1e-3


def test_moving_the_hall_moves_its_racks_and_dimensions_by_the_same_distance():
    from test_view import layout_values
    v = layout_values(250, 20, 13, 7)
    moved = v | {"data_hall_x_m": 2.0, "data_hall_y_m": 3.0}
    a, b = layout_boxes(v), layout_boxes(moved)
    for layer in ("racks", "cold_aisles", "hot_aisles"):
        assert [(x + 2, y + 3) for x, y, *_ in a[layer]] == [pytest.approx((x, y)) for x, y, *_ in b[layer]]
    for dim in layout_dimensions(moved):
        assert math.dist(dim["start"], dim["end"]) == pytest.approx(moved[dim["name"]]), dim["name"]
    row = next(d for d in layout_dimensions(moved) if d["name"] == "row_length_m")
    assert row["start"][0] == pytest.approx(min(x for x, *_ in b["racks"]))   # starts at the first rack


def test_the_scene_names_every_room():
    g = sample_graph()
    s = scene(g)
    assert [r["label"] for r in s["rooms"]] == [r.label for r in g.layout.rooms.values()]
    assert s["rooms"][1]["size"] == "20'-0\" x 28'-0\""                       # electrical, in US display
    assert s["building"]["length_m"] == pytest.approx(g.get("slab_length_m"), abs=1e-4)
    assert s["building"]["height_m"] == pytest.approx(g.get("high_bay_height_m"), abs=1e-4)   # the tallest room


def test_overlapping_rooms_are_drawn_in_the_fail_style():
    g = sample_graph()
    g.set("partition_wall_m", 0.15)
    g.nodes["storage_y_m"].formula = "mechanical_y_m"                        # storage on top of mechanical
    g.nodes["storage_y_m"].deps = ["mechanical_y_m"]
    layer = next(l for l in scene(g)["layers"] if l["name"] == "rooms")
    assert layer["failed"] and layer["color"] == DRAWING.fail.color


def test_the_report_lists_rooms_in_one_section_not_one_entry_per_number(tmp_path):
    g = sample_graph()
    g.report(str(tmp_path / "r.md"))
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    heading, lines = rooms_section(g)
    assert f"## {heading}" in text and "`electrical_x_end_m` =" not in text
    for r in g.layout.rooms.values():
        assert any(line.startswith(f"| {r.label} (`") for line in lines), r.label
    assert any("Mechanical away from Data hall" in line and "PASS" in line for line in lines)
    assert any("Mechanical and Storage" in line for line in lines)            # the wall that isn't the default
    assert any("Unassigned floor area" in line for line in lines)


def test_a_failing_layout_check_names_the_rooms_in_the_report(tmp_path):
    g = sample_graph()
    g.set("mechanical_to_data_hall_min_m", 50)
    g.report(str(tmp_path / "r.md"))
    assert "Mechanical is too close to Data hall (pump vibration and leaks)" in (tmp_path / "r.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- room names in the viewer

@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_room_names_fit_their_rooms():
    from view import VIEWER_PAGE
    page = VIEWER_PAGE.read_text(encoding="utf-8")
    start = page.index("function nameSize(")
    code = page[start:page.index("\n}\n", start) + 3]
    code += """
for (const [aspect, dx, dy] of [[4, 6, 15], [4, 6, 1.2], [8, 3, 3], [2, 20, 30]]) {
  const { w, h, turned } = nameSize(aspect, dx, dy);
  const [alongX, alongY] = turned ? [w, h] : [h, w];
  if (alongX > dx || alongY > dy || Math.abs(w / h - aspect) > 1e-9) throw new Error(`${aspect} ${dx} ${dy}`);
}
"""
    done = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


# ---------------------------------------------------------------- the architect's own layout in rules/

def test_the_layout_in_rules_loads_draws_and_reports(tmp_path):
    """Whatever the architect lists must compute, draw and report; whether it passes its checks is the design's business."""
    from graph_engine import build_graph
    g = build_graph()
    assert len(scene(g)["rooms"]) == len(g.layout.rooms) > 0
    assert all(isinstance(g.failure(n.name), str) for n in g.violations())
    g.report(str(tmp_path / "r.md"))
    assert "## Rooms" in (tmp_path / "r.md").read_text(encoding="utf-8")
