"""Room to use the doors: the floor in front of each, the way through a room, and engines that place around them."""
import pytest

from coordination import Joined, read_design
from doorways import fronts, way_through
from engines import run
from engines.common import along_walls, slots
from sample_design import sample_graph
from site_plan import Rect
from test_engines import both, building, this  # noqa: F401  (both is a fixture)
from workflow import Workflow

FT = 0.3048
ROOM = Rect(0, 0, 10, 8)
WEST, EAST = Rect(0, 3, 1, 2), Rect(9, 3, 1, 2)
AREA = {"x": 0.0, "y": 0.0, "length": 10.0, "width": 8.0}


def standing(g, *spots, kind="switchgear"):
    """Findings about doors for boxes standing in rooms: (room, x and y from its corner, length, width) each."""
    items = [{"id": f"B-{n}", "type": kind, "room": room, "position": {"x": g.get(f"{room}_x_m") + x, "y": g.get(f"{room}_y_m") + y},
              "size": {"length": dx, "width": dy, "height": 2}} for n, (room, x, y, dx, dy) in enumerate(spots, 1)]
    model = Joined([read_design({"discipline": "electrical", "source": "test", "items": items}, "test.yaml")], g, this())
    return {f.check: f.message for f in model.findings() if f.check in ("blocks a door", "no way through")}


def test_a_door_keeps_clear_the_floor_on_both_sides():
    g = sample_graph()
    sides = fronts(g, 3 * FT)["door_high_bay_electrical"]
    assert set(sides) == {"high_bay", "electrical"}
    leaf, into = g.get("door_high_bay_electrical_leaf_m"), g.access.into["door_high_bay_electrical"]
    other = ({"high_bay", "electrical"} - {into}).pop()
    assert sides[into].dx == pytest.approx(leaf) and sides[other].dx == pytest.approx(3 * FT)               # the swing needs more than 3 ft
    assert sides["high_bay"].dy == pytest.approx(90 * 0.0254)
    assert sides["electrical"].x + sides["electrical"].dx == pytest.approx(g.get("electrical_x_m") + g.get("electrical_length_m"))
    assert sides["high_bay"].x == pytest.approx(g.get("high_bay_x_m"))
    outside = fronts(g, 3 * FT)["door_electrical_outside_y0"]
    assert set(outside) == {"electrical"}                                                                  # only rooms have a front


def test_equipment_in_front_of_a_door_is_named():
    g = sample_graph()
    long, wide = g.get("electrical_length_m"), g.get("electrical_width_m")
    assert standing(g, ("electrical", long - 1, wide / 2, 0.9, 0.5))["blocks a door"] == (
        "B-1 (switchgear) stands in front of the door High bay to Electrical")
    assert standing(g, ("electrical", long - 1, 0.2, 0.9, 0.5)) == {}                                       # beside it is fine


def test_a_load_must_still_get_from_door_to_door():
    g = sample_graph()
    long, wide = g.get("corridor_length_m"), g.get("ups_battery_y_m") - g.get("corridor_y_m")
    across = standing(g, ("corridor", 0.1, wide + 1, long - 0.2, 0.5))
    assert "UPS gear" in across["no way through"] and "Corridor" in across["no way through"]
    assert "no way through" not in standing(g, ("corridor", 0.1, wide + 1, long / 2, 0.5))                  # there is room past it


@pytest.mark.parametrize("wide, blocks, clear", [
    (1.2, [], True),
    (1.2, [Rect(4, 0, 1, 8)], False),                # a wall of equipment
    (1.2, [Rect(4, 0, 1, 6.5)], True),               # round its end
    (1.6, [Rect(4, 0, 1, 6.5)], False),              # too wide for that
    (1.2, [Rect(3, 0, 1, 6), Rect(6, 2, 1, 6)], True),                                                      # an S bend
    (9.0, [], False)])
def test_a_way_through_goes_round_what_stands_there(wide, blocks, clear):
    assert way_through(ROOM, WEST, EAST, wide, blocks) is clear


def test_a_wall_between_two_units_is_space_enough():
    g = sample_graph()
    x, y = g.get("electrical_x_m") + 1, g.get("electrical_y_m") + g.get("electrical_width_m")
    one = lambda name, room, at: {"id": name, "type": "panel", "room": room, "position": {"x": x, "y": at}, "clearance": 1,
                                  "size": {"length": 0.5, "width": 0.5, "height": 2}}
    joined = lambda *items: {f.check for f in Joined([read_design({"discipline": "electrical", "source": "t", "items": list(items)}, "t")], g, this()).findings()}
    assert "too close" not in joined(one("A", "electrical", y - 0.5), one("B", "hall_entry", g.get("hall_entry_y_m")))
    assert "too close" in joined(one("A", "electrical", y - 0.5), one("B", "electrical", y - 1.2))


@pytest.mark.parametrize("blocked, count, want", [
    ([], 2, [3.5, 5.5]),                             # centered
    ([(4, 6)], 2, [0, 2]),                           # packed from the start, short of the door
    ([(4, 6)], 4, [0, 2, 6, 8]),                     # and on past it
    ([(4, 6)], 5, [0, 2, 6, 8, 10])])                # no room left: past the end, where the checks find it
def test_units_step_past_what_is_in_the_way(blocked, count, want):
    assert slots(0, 10, 1, 1, blocked, count) == pytest.approx(want)


def test_units_go_round_the_walls_and_keep_off_doors_and_each_other():
    door = {"x": 9.0, "y": 3.0, "length": 1.0, "width": 2.0}
    placed = along_walls(AREA, [("x", 1), ("y", 1), ("y", 0)], "P", "pump", 12, (1.0, 1.0, 2.0), 0.2, 0.1, 1.0, [door])
    boxes = [Rect(p["position"]["x"], p["position"]["y"], p["size"]["length"], p["size"]["width"]) for p in placed]
    assert len(boxes) == 12 and len({b.x for b in boxes}) > 2                                              # more than one wall
    assert not any(b.overlap(Rect(9, 3, 1, 2)) > 1e-6 for b in boxes)
    assert not any(a.overlap(b) > 1e-6 for n, a in enumerate(boxes) for b in boxes[n + 1:])
    assert all(b.x >= 0 and b.y >= 0 and b.x + b.dx <= 10 + 1e-6 and b.y + b.dy <= 8 + 1e-6 for b in boxes)


def test_an_engine_is_told_where_the_doors_and_pipes_are(tmp_path):
    g = building(tmp_path)
    content = Workflow(this(), [], g).content
    door = content["doors"]["door_high_bay_electrical"]
    assert set(door["keep_clear"]) == {"high_bay", "electrical"} and door["opens_into"] in door["between"]
    water = next(r for r in content["site_layout"]["routes"].values() if "chilled water supply" in r["side_by_side"])
    assert set(water["comes_up"]) == {"x", "y"}


def test_the_stand_ins_equipment_leaves_every_door_clear(both):  # noqa: F811
    model = both[-1]
    items = {i.id for i in model.items}
    assert not [f for f in model.findings() if f.check in ("blocks a door", "no way through") and f.ids[0] in items]
