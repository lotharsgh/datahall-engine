"""Doors, ways out and delivery routes, on a small layout worked out by hand."""
import pytest

from doors import access_section, door_boxes, door_hand, door_problem, is_double, open_boxes, swing_lines
from graph_engine import shared_wall, turn_spare, wall_axis
from rules import load_rules
from sample_design import sample_graph
from view import DRAWING, scene

HEAD = """
discipline: architectural
inputs:
  - {name: exterior_wall_m, value: 0.1, units: m, category: criterion, source: test}
  - {name: partition_wall_m, value: 0.2, units: m, category: criterion, source: test}
  - {name: layout_tolerance_m, value: 0.001, units: m, category: constant, source: test}
  - {name: door_side_margin_m, value: 0, units: m, category: criterion, source: test}
  - {name: clear_height_m, value: 3.0, units: m, category: criterion, source: test}
  - {name: slab_capacity_kpa, value: 12.0, units: kPa, category: criterion, source: test}
  - {name: double_door_over_m, value: 1.2, units: m, category: criterion, source: test}
calculations:
  - {name: slab_length_m, formula: rooms_length_m, units: m}
  - {name: slab_width_m, formula: rooms_width_m, units: m}
rooms:
  - {name: a, label: Room A, x: {after: outside}, y: {after: outside}, length: 6, width: 4, source: test}
  - {name: b, label: Room B, x: {after: a}, y: {align: a}, length: 3, width: 4, source: test}
  - {name: c, label: Room C, x: {align: a}, y: {after: a}, length: 6, width: 2, source: test}
"""
# a is 6 x 4 m in the corner, b past it along x, c past it along y


def door(a, b, width=1.0, height=2.0, more=""):
    return f"  - {{between: [{a}, {b}], width: {width}, height: {height}, source: test{more}}}\n"


IN, AB, AC = door("outside_x0", "a", 2.0), door("a", "b", 1.5), door("a", "c")


def build(tmp_path, doors, more=""):
    (tmp_path / "a.yaml").write_text(HEAD + "doors:\n" + doors + more, encoding="utf-8")
    return load_rules(tmp_path)


def failed(g):
    return {n.name: g.failure(n.name) for n in g.violations()}


# ---------------------------------------------------------------- where a door is

def test_a_door_is_centred_on_the_wall_two_rooms_share(tmp_path):
    g = build(tmp_path, IN + AB + AC)
    assert g.get("door_a_b_axis") == 0                                        # you walk through it along x
    assert g.get("door_a_b_wall_m") == pytest.approx(4)
    assert (g.get("door_a_b_x_m"), g.get("door_a_b_y_m")) == pytest.approx((6.2, 2.1))   # mid-wall, mid-room
    assert g.get("door_a_c_axis") == 1
    assert (g.get("door_a_c_x_m"), g.get("door_a_c_y_m")) == pytest.approx((3.1, 4.2))
    assert (g.get("door_outside_x0_a_x_m"), g.get("door_outside_x0_a_y_m")) == pytest.approx((0.05, 2.1))
    assert failed(g) == {}


@pytest.mark.parametrize("a, b", [("a", "b"), ("b", "a")])
def test_the_order_of_the_two_rooms_does_not_move_the_door(tmp_path, a, b):
    g = build(tmp_path, IN + door(a, b, more=", offset: 0.5") + AC)
    assert (g.get(f"door_{a}_{b}_x_m"), g.get(f"door_{a}_{b}_y_m")) == pytest.approx((6.2, 1.1))   # 0.1 + 0.5 + half of 1.0


@pytest.mark.parametrize("side, room, x, y", [
    ("outside_x1", "b", 9.35, 2.1), ("outside_y0", "a", 3.1, 0.05), ("outside_y1", "c", 3.1, 6.35)])
def test_doors_in_every_outside_edge(tmp_path, side, room, x, y):
    g = build(tmp_path, IN + AB + AC + door(room, side))
    assert (g.get(f"door_{room}_{side}_x_m"), g.get(f"door_{room}_{side}_y_m")) == pytest.approx((x, y))
    assert failed(g) == {}


def test_a_door_follows_its_rooms(tmp_path):
    g = build(tmp_path, IN + AB + AC)
    g.set("a_length_m", 8)
    assert g.get("door_a_b_x_m") == pytest.approx(8.2)
    assert g.get("door_a_c_x_m") == pytest.approx(3.1)                        # c is still 6 m long


def test_shared_wall_and_axis():
    a = (0, 0, 6, 4)
    assert (wall_axis(*a, 7, 1, 2, 9), shared_wall(*a, 7, 1, 2, 9)) == (0, 3)     # y from 1 to 4
    assert (wall_axis(*a, 5, 5, 4, 1), shared_wall(*a, 5, 5, 4, 1)) == (1, 1)     # x from 5 to 6
    assert shared_wall(*a, 9, 5, 1, 1) < 0                                        # corner to corner: no wall


# ---------------------------------------------------------------- doors that don't work

def test_a_door_wider_than_its_wall_fails(tmp_path):
    g = build(tmp_path, IN + door("a", "b", 4.5) + AC)
    assert failed(g).pop("doors_fit_ok") == "A door doesn't fit in its wall: Room A to Room B"
    assert set(failed(g)) == {"doors_fit_ok", "doors_side_ok"}                # past both ends is also too close to them


def test_a_door_taller_than_its_room_or_past_the_wall_end_fails(tmp_path):
    assert set(failed(build(tmp_path, IN + door("a", "b", 1, 3.5) + AC))) == {"doors_fit_ok"}
    assert set(failed(build(tmp_path, IN + door("a", "b", 1, more=", offset: 3.5") + AC))) == {"doors_fit_ok", "doors_side_ok"}


def test_a_door_keeps_its_distance_from_the_side_walls(tmp_path):
    g = build(tmp_path, IN + AB + AC + door("b", "outside_x1", 1, more=", offset: 0.3"))
    assert failed(g) == {}
    g.set("door_side_margin_m", 0.3)
    assert failed(g) == {}                                                    # exactly enough
    g.set("door_side_margin_m", 0.4)
    assert set(failed(g)) == {"doors_side_ok"} and "Room B to outside (x1 side), " in failed(g)["doors_side_ok"]
    assert "too close to a side wall" in door_problem(g, "door_b_outside_x1") and door_problem(g, "door_a_c") == ""


def test_a_door_between_rooms_that_do_not_touch_fails(tmp_path):
    g = build(tmp_path, IN + AB + AC + door("b", "outside_x0"))               # a is in the way
    assert "Room B to outside (x0 side)" in failed(g)["doors_join_ok"]
    g = build(tmp_path, IN + AB + AC + door("b", "c"))                        # corner to corner
    assert "Room B to Room C" in failed(g)["doors_fit_ok"]


def test_door_problem_says_why_one_door_cannot_be_built(tmp_path):
    g = build(tmp_path, IN + AB + door("a", "c", 7) + door("b", "outside_x0") + door("b", "c"))
    assert door_problem(g, "door_a_b") == ""
    assert "Room A to Room C doesn't fit" in door_problem(g, "door_a_c")
    assert door_problem(g, "door_b_outside_x0") == "Room B and outside (x0 side) don't share a wall"
    assert door_problem(g, "door_b_c") == "Room B and Room C don't share a wall"           # corner to corner


def test_a_door_with_no_wall_is_not_drawn(tmp_path):
    good = door_boxes(build(tmp_path, IN + AB + AC))
    assert door_boxes(build(tmp_path, IN + AB + AC + door("b", "outside_x0"))) == good


# ---------------------------------------------------------------- ways out

def test_a_way_out_must_lead_outside_without_coming_back(tmp_path):
    g = build(tmp_path, IN + AB + AC)
    assert g.access.ways_out("a") == ["door_outside_x0_a"]                    # b and c are dead ends
    assert g.access.ways_out("b") == ["door_a_b"]                             # through a
    g = build(tmp_path, IN + AB + AC + door("b", "outside_x1"))
    assert g.access.ways_out("a") == ["door_outside_x0_a", "door_a_b"]
    assert g.access.ways_out("b") == ["door_a_b", "door_b_outside_x1"]


def test_one_way_and_no_egress_doors(tmp_path):
    out_only = door("a", "outside_x0", more=", one_way: true")
    assert build(tmp_path, out_only + AB + AC).access.ways_out("b") == ["door_a_b"]
    in_only = door("outside_x0", "a", more=", one_way: true")
    g = build(tmp_path, in_only + AB + AC)
    assert failed(g) == {"rooms_way_out_ok": "A room has no door that leads outside: Room A, Room B, Room C"}
    roll_up = door("outside_x0", "a", more=", egress: false")
    assert "rooms_way_out_ok" in failed(build(tmp_path, roll_up + AB + AC))


def test_a_room_with_no_door_is_named(tmp_path):
    assert failed(build(tmp_path, IN + AB)) == {"rooms_way_out_ok": "A room has no door that leads outside: Room C"}


def test_required_exits_are_counted_and_their_spacing_measured(tmp_path):
    need = "exits:\n  - {room: a, at_least: 2, apart: 0.5, source: test}\n"
    assert set(failed(build(tmp_path, IN + AB + AC, need))) == {"a_exits_ok"}  # only one leads outside
    g = build(tmp_path, IN + AB + AC + door("b", "outside_x1"), need)
    assert g.get("a_exits") == 2
    assert g.get("a_exits_apart_m") == pytest.approx(6.15)                    # x 0.05 to 6.2, same y
    assert failed(g) == {}                                                    # half of the 7.21 m diagonal is 3.61
    near = door("a", "outside_y0", more=", offset: 0")                        # (0.6, 0.05) against (0.05, 2.1): 2.12 m
    g = build(tmp_path, IN + AB + AC + near, need)
    assert g.get("a_exits_apart_m") == pytest.approx(2.1225, abs=1e-3)
    assert failed(g) == {"a_exits_apart_ok": "Room A: its ways out are too close together"}


def test_two_doors_between_the_same_rooms_need_names(tmp_path):
    with pytest.raises(ValueError, match="give one a name"):
        build(tmp_path, IN + AB + AC + AB)
    g = build(tmp_path, IN + AB + AC + door("b", "a", more=", name: b_side, offset: 0.1"))
    assert "door_b_side" in g.access.doors and g.access.between("a", "b") == ["door_a_b", "door_b_side"]


# ---------------------------------------------------------------- delivery routes

def route(through, width=1.2, length=2.0, height=1.8):
    return (f"routes:\n  - {{name: r, label: Load, through: [{', '.join(through)}], "
            f"width: {width}, length: {length}, height: {height}, source: test}}\n")


def test_turn_spare():
    into, straight, side = (0, 0, 2, 2), (0, 6, 2, 1.5), (1, 3, 4, 1.5)       # axis, x, y, clear width
    assert turn_spare(*into, *straight, 6, 4, 1.2, 2.0) == pytest.approx(2.8)             # straight through: 4 - 1.2
    assert turn_spare(*into, *side, 6, 4, 3, 4) == pytest.approx(-1)                      # spins: 4 less the 5 m diagonal
    assert turn_spare(*into, 0, 6, 3.5, 1.5, 6, 4, 0.8, 0.6) == pytest.approx(3)          # opposite but not lined up: spins
    assert turn_spare(*into, 0, 0, 2.2, 2, 6, 4, 0.8, 0.6) == pytest.approx(3)            # both in one wall: spins
    assert turn_spare(1, 3, 0, 2, 1, 3, 4, 2, 6, 4, 1.0, 9) == pytest.approx(5)           # straight along y: 6 - 1


def test_a_load_that_fits_passes_and_one_too_wide_names_the_door(tmp_path):
    g = build(tmp_path, IN + AB + AC, route(["outside_x0", "a", "b"]))
    assert g.get("route_r_spare_m") == pytest.approx(0.2)                     # 2.0 m door height less 1.8
    assert failed(g) == {}
    g = build(tmp_path, IN + AB + AC, route(["outside_x0", "a", "b"], width=1.6))
    assert failed(g) == {"route_r_fits_ok": "Route 'Load': the load doesn't fit: door Room A to Room B"}


def test_a_load_too_tall_for_a_room_names_the_room(tmp_path):
    g = build(tmp_path, door("outside_x0", "a", 2, 3) + door("a", "b", 1.5, 3) + AC, route(["outside_x0", "a", "b"], height=2.9))
    assert failed(g) == {}
    g.set("clear_height_m", 2.8)
    assert "Room A (height); Room B (height)" in failed(g)["route_r_fits_ok"]


def test_a_load_that_cannot_turn_names_the_room(tmp_path):
    doors = IN + AB + door("a", "c", 1.5)
    assert failed(build(tmp_path, doors, route(["outside_x0", "a", "c"], length=3.5))) == {}    # 3.7 m diagonal in 4 m
    g = build(tmp_path, doors, route(["outside_x0", "a", "c"], length=4.0))                     # 4.18 m
    assert "no room to turn the load: Room A (the load is" in failed(g)["route_r_turns_ok"]


def test_a_route_of_one_step_has_nothing_to_turn_in(tmp_path):
    g = build(tmp_path, IN + AB + AC, route(["outside_x0", "a"]))
    assert "route_r_turns_ok" not in g.nodes and failed(g) == {}
    assert any("| Load |" in line for line in access_section(g)[1])


# ---------------------------------------------------------------- mistakes in the lists

@pytest.mark.parametrize("doors, more, why", [
    (door("a", "zz"), "", "'zz' is not a room or an outside edge"),
    (door("a", "a"), "", "isn't a door between two places"),
    (door("outside_x0", "outside_y0"), "", "isn't a door between two places"),
    (IN, "exits:\n  - {room: zz, at_least: 1, source: test}\n", "'zz' is not a room"),
    (IN, "exits:\n  - {room: a, at_least: 0, source: test}\n", "greater than or equal to 1"),
    (IN, "exits:\n" + "  - {room: a, at_least: 1, source: test}\n" * 2, "listed twice"),
    (IN, route(["outside_x0", "b"]), "door from outside_x0 to b isn't in the doors list"),
    (door("a", "outside_x0", more=", one_way: true"), route(["outside_x0", "a"]), "only opens the other way"),
    (IN, route(["outside_x0", "zz"]), "'zz' is not a room"),
    (IN, route(["outside_x0", "a"]) + route(["outside_x0", "a"]).removeprefix("routes:\n"), "'r' is listed twice"),
])
def test_mistakes_are_rejected_with_a_reason(tmp_path, doors, more, why):
    with pytest.raises(ValueError, match=why):
        build(tmp_path, doors, more)


def test_doors_go_with_the_rooms(tmp_path):
    (tmp_path / "b.yaml").write_text("discipline: b\ndoors:\n" + IN, encoding="utf-8")
    with pytest.raises(ValueError, match="b.yaml: .*go in the file that has the rooms"):
        build(tmp_path, IN)


# ---------------------------------------------------------------- a whole building: the frozen layout in tests/data/

@pytest.mark.parametrize("density", [10, 20, 40, 80, 150])
def test_doors_and_routes_work_at_every_rack_density(density):
    g = sample_graph()
    g.set("density_kw", density)
    assert [n for n in failed(g) if n.startswith(("doors_", "route_", "rooms_")) or "_exits" in n] == []


def test_the_rack_route_follows_the_rack_size():
    g = sample_graph()
    assert g.get("route_racks_length_m") == pytest.approx(g.get("rack_depth_m") + g.get("crate_allowance_m"))
    g.set("rack_height_m", 2.6)                                               # crated: 2.9 m, over the 9 ft doors
    assert "door High bay to Corridor" in failed(g)["route_racks_fits_ok"]


def test_the_corridor_must_be_wide_enough_for_the_turn():
    g = sample_graph()
    g.set("corridor_length_m", 3.048)                                         # 10 ft; the load's diagonal is 10.8 ft
    assert set(failed(g)) == {"route_ups_gear_turns_ok"}
    assert "Corridor" in failed(g)["route_ups_gear_turns_ok"]


def test_a_door_wider_than_the_setting_is_drawn_as_two_leaves():
    g = sample_graph()
    doubles = sum(is_double(g, k) for k in g.access.doors)
    assert 0 < doubles < len(g.access.doors)
    boxes = next(l for l in scene(g)["layers"] if l["name"] == "doors")["boxes"]
    assert len(boxes) == len(g.access.doors) + doubles
    g.set("double_door_over_m", 10)
    assert len(door_boxes(g)) == len(g.access.doors)


def test_doors_are_drawn_in_the_walls_between_their_rooms(tmp_path):
    g = build(tmp_path, IN + AB + AC)
    outside, left, right, side = [tuple(round(v, 6) for v in b) for b in (door_boxes(g)[1], *door_boxes(g)[2:])]
    assert left == (6.1, 1.35, 0, 0.2, 0.75, 2)                               # a 1.5 m double door, two leaves
    assert right == (6.1, 2.1, 0, 0.2, 0.75, 2)
    assert side == (2.6, 4.1, 0, 1.0, 0.2, 2)                                 # across y: the wall is 0.2 deep in y


def test_a_door_that_does_not_fit_is_drawn_in_the_fail_style():
    g = sample_graph()
    g.set("door_corridor_janitor_width_m", 2.0)
    layer = next(l for l in scene(g)["layers"] if l["name"] == "doors")
    assert layer["failed"] and layer["color"] == DRAWING.fail.color


def test_the_report_lists_doors_exits_and_routes(tmp_path):
    g = sample_graph()
    g.report(str(tmp_path / "r.md"))
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    heading, lines = access_section(g)
    assert f"## {heading}" in text and "`door_corridor_lobby_x_m` =" not in text
    assert sum(line.startswith(f"| {g.access.door_label(k)} |") for line in lines for k in g.access.doors) == len(g.access.doors)
    assert any("Data hall to outside" in line and "single, one way" in line for line in lines)
    assert any(line.startswith("| Data hall | 2: ") for line in lines)
    assert any(line.startswith("| UPS gear |") and "PASS | PASS" in line for line in lines)


# ---------------------------------------------------------------- swings

def test_doors_open_away_from_the_entrance_and_outside_doors_open_out():
    a = sample_graph().access
    into = {a.door_label(k): a.label(a.into[k]) for k in a.swinging()}
    assert into["Corridor to Mechanical"] == "Mechanical" and into["Hall entry to Data hall"] == "Data hall"
    assert into["Corridor to Lobby"] == "Corridor"                             # you come from the lobby
    assert into["Lobby to outside (x1 side)"] == "outside (x1 side)"
    assert "outside (x1 side) to High bay" not in into                         # a roll-up door doesn't swing


def test_a_door_can_say_otherwise(tmp_path):
    g = build(tmp_path, IN + AB + door("a", "c", more=", swing_into: a, hinge: far"), "entrance: a\n")
    assert g.access.into["door_a_c"] == "a" and g.get("door_a_c_hinge") == 1 and g.access.into["door_a_b"] == "b"


@pytest.mark.parametrize("more, why", [
    (", swing_into: c", "not one of the two places"), (", kind: roll_up, hinge: near", "only a swing door"),
    (", kind: sliding", "kind"), (", hinge: left", "hinge")])
def test_a_wrong_swing_is_rejected(tmp_path, more, why):
    with pytest.raises(ValueError, match=why):
        build(tmp_path, IN + door("a", "b", more=more))


@pytest.mark.parametrize("a, b, more, hand", [
    # b is past a along x. From a you face +x, so the near end (small y) is on your right.
    ("a", "b", "hinge: near", "RH"), ("a", "b", "hinge: far", "LH"),
    ("a", "b", "hinge: near, swing_into: a", "RHR"), ("a", "b", "hinge: far, swing_into: a", "LHR"),
    ("b", "a", "hinge: near", "RH"),                                           # the order they are listed in doesn't matter
    # c is past a along y. From a you face +y, so the near end (small x) is on your left.
    ("a", "c", "hinge: near", "LH"), ("a", "c", "hinge: far, swing_into: a", "RHR"),
    # from outside x1 you face -x, so the near end is on your left; it opens toward you
    ("b", "outside_x1", "hinge: near", "LHR"), ("b", "outside_x1", "hinge: far, swing_into: b", "RH")])
def test_the_hand_is_read_from_the_side_you_come_from(tmp_path, a, b, more, hand):
    g = build(tmp_path, IN + door(a, b, more=", " + more), "entrance: a\n")
    assert door_hand(g, f"door_{a}_{b}") == hand


def test_a_pair_is_named_for_its_active_leaf(tmp_path):
    hand = lambda more: door_hand(build(tmp_path, IN + door("a", "b", 1.5, more=more), "entrance: a\n"), "door_a_b")
    assert (hand(""), hand(", swing_into: a"), hand(", hinge: far")) == ("RHA", "RHRA", "LHA")


def test_hinges_go_on_the_side_nearer_a_side_wall(tmp_path):
    hinge = lambda offset: build(tmp_path, IN + door("a", "b", more=f", offset: {offset}")).get("door_a_b_hinge")
    assert (hinge(0.5), hinge(1.5), hinge(2.0)) == (0, 0, 1)                    # a 4 m wall and a 1 m door: 1.5 is centred


def test_doors_that_hit_each_other_fail_by_name(tmp_path):
    # both open into a: b's door is in a's far wall in x, c's in its far wall in y, so they share a corner
    both = lambda offset: build(tmp_path, IN + door("a", "b", more=f", swing_into: a, hinge: far, offset: {offset}")
                                + door("a", "c", more=", swing_into: a, hinge: far, offset: 5"), "entrance: b\n")
    assert failed(both(3.0)) == {"doors_swing_ok": "A door can't open all the way: Room A to Room B hits Room A to Room C"}
    assert failed(both(0.5)) == {}
    apart = build(tmp_path, IN + door("a", "b", more=", hinge: far, offset: 3.0") + door("a", "c", more=", hinge: far, offset: 5"), "entrance: a\n")
    assert failed(apart) == {}                                                 # in different rooms, so a wall is between them


def test_a_door_wider_than_its_room_is_deep_cannot_open(tmp_path):
    g = build(tmp_path, IN + AB + door("a", "c", 1.1))
    assert failed(g) == {}
    g.set("c_width_m", 1.0)
    assert "Room A to Room C hits the far wall of Room C" in failed(g)["doors_swing_ok"]


def _kitchen_open():
    """The frozen doors, with the kitchen open to the corridor."""
    return [d if "kitchen" not in d.between else type(d)(between=d.between, kind="open", source="test") for d in sample_graph().access.doors.values()]


def test_an_open_side_has_no_door_and_still_leads_out(tmp_path):
    g = build(tmp_path, IN + AB + "  - {between: [a, c], kind: open, source: test}\n")
    g.set("door_side_margin_m", 0.2)
    assert failed(g) == {}                                                     # c is not shut in, and nothing to keep clear
    assert (g.get("door_a_c_width_m"), g.get("door_a_c_height_m"), g.get("door_a_c_offset_m")) == pytest.approx((6, 3, 0))
    assert door_hand(g, "door_a_c") == "" and "door_a_c_hinge" not in g.nodes and len(door_boxes(g)) == 4        # two pairs, and nothing for c
    wall, mat = open_boxes(g)                                                  # the wall's whole length and thickness, and a mat
    assert wall[2:] == pytest.approx((0, 6, 0.2, 3)) and mat[2:] == pytest.approx((0, 6, 1.4, 0.03))
    assert mat[1] + 0.6 == pytest.approx(wall[1])                              # as far into both rooms
    assert next(l for l in scene(sample_graph(doors=_kitchen_open()))["layers"] if l["name"] == "open_sides")["boxes"]
    assert "| Room A to Room C |" in "\n".join(access_section(g)[1])
    with pytest.raises(ValueError, match="needs a width and a height"):
        build(tmp_path, "  - {between: [a, c], source: test}\n")


def test_the_swing_is_drawn_from_the_hinge(tmp_path):
    lines = swing_lines(build(tmp_path, IN + door("a", "b", more=", hinge: near"), "entrance: a\n"))
    *arc, leaf = lines[-17:]                                                   # the last door listed
    # a ends at x 6.1, the wall is 0.2 thick, and the 1 m opening is y 1.6 to 2.6; it opens into b
    assert leaf[3:5] == pytest.approx((6.3, 1.6)) and leaf[:2] == pytest.approx((7.3, 1.6))
    assert arc[0][:2] == pytest.approx((6.3, 2.6))                             # shut: the leaf fills the opening
    layer = next(l for l in scene(sample_graph())["layers"] if l["name"] == "door_swings")
    assert layer["group"] == "Architectural" and not layer["failed"]
