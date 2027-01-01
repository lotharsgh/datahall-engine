"""Pipes and ducts with a path of their own: doors, ways through, racks, walls, and whether they arrive."""
import pytest

from coordination import Joined, read_design
from project import load_schedules
from run_space import openings, pieces
from sample_design import sample_graph
from site_plan import SitePlan
from test_engines import both, building, this  # noqa: F401  (both is a fixture)
from view import design_values, layout_boxes
from workflow import schedule_rows

RACKS = "data_hall"                                  # the frozen layout's room for the racks

FT = 0.3048


@pytest.fixture
def hall():
    """The frozen building."""
    return sample_graph()


def pipe(*points, start="outside_x0", end="outside_x1", bottom=0.1, size=0.3, name="X-1", kind="chilled water supply"):
    """One pipe as a file writes it, from points in plan, all at one height above the floor."""
    return {"id": name, "type": kind, "from": start, "to": end, "diameter": size,
            "bottom": f"{abs(bottom):.4f} m {'below' if bottom < 0 else 'above'} floor", "path": [{"x": x, "y": y} for x, y in points]}


def joined(g, *runs, items=(), **more):
    """The model of a mechanical design with these runs."""
    return Joined([read_design({"discipline": "mechanical", "source": "test", "runs": list(runs), "items": list(items)} | more, "test.yaml")], g, this())


def found(g, *runs, **more):
    """{check: [message, ...]}, leaving out that nothing feeds the racks."""
    out = {}
    for f in joined(g, *runs, **more).findings():
        if f.ids != (RACKS,):
            out.setdefault(f.check, []).append(f.message)
    return out


def room(g, name):
    """A room's (x, y, length, width)."""
    return tuple(g.get(f"{name}_{k}_m") for k in ("x", "y", "length", "width"))


# ---------------------------------------------------------------- doors and deliveries

def test_a_low_pipe_through_a_doorway_is_named_once(hall):
    x, y, long, wide = room(hall, "electrical")
    through = lambda bottom: found(hall, pipe((x + long - 1.5, y + wide / 2), (x + long + 1.5, y + wide / 2), bottom=bottom))
    assert through(0.1)["blocks a door"] == ["X-1 (chilled water supply) runs across the door High bay to Electrical"]
    assert "blocks a door" not in through(hall.get("door_high_bay_electrical_height_m"))                    # over the door is fine
    assert "blocks a door" not in through(-0.5)                                                             # and so is under the floor


def test_a_low_pipe_across_a_room_stops_a_delivery(hall):
    x, y, long, _ = room(hall, "corridor")
    at = hall.get("ups_battery_y_m") + 1
    across = lambda bottom: found(hall, pipe((x + 0.2, at), (x + long - 0.2, at), bottom=bottom))
    assert "UPS gear" in across(0.1)["no way through"][0]
    assert "no way through" not in across(hall.get("route_ups_gear_height_m"))
    assert "no way through" not in found(hall, pipe((x + 0.2, at), (x + long / 3, at)))                    # there is room past it


def test_a_pipe_overhead_may_cross_working_space_but_not_the_unit(tmp_path):
    g = building(tmp_path)
    yard = SitePlan(g).yards["chillers"]
    x, y = yard.x + 10, yard.y + 10
    unit = {"id": "CH-1", "type": "chiller", "room": "chillers", "position": {"x": x, "y": y}, "size": {"length": 4, "width": 2, "height": 2}, "clearance": 2}
    past = lambda off, bottom: found(g, pipe((x - 3, y + off), (x + 7, y + off), start="chillers", end="chillers", bottom=bottom), items=[unit])
    assert "too close" in past(-1, 1) and past(-1, 10 * FT) == {}
    assert "too close" in past(1, 10 * FT) and past(1, 4.1) == {}                                          # over it, until it is 2 m above


def test_a_buried_pipe_under_equipment_in_a_yard_is_named(tmp_path):
    g = building(tmp_path)
    yard = SitePlan(g).yards["chillers"]
    x, y = yard.x + 10, yard.y + 10
    unit = {"id": "CH-1", "type": "chiller", "room": "chillers", "position": {"x": x, "y": y}, "size": {"length": 4, "width": 2, "height": 2}, "clearance": 2}
    past = lambda off, **more: found(g, pipe((x - 3, y + off), (x + 7, y + off), **{"start": "chillers", "end": "chillers", "bottom": -1.8} | more), items=[unit])
    assert past(1)["under equipment"] == ["X-1 (chilled water supply) passes 11 3/4\" under CH-1 (chiller)"]
    assert past(-0.2) == {}                                                                                # beside it, under its working space
    into = pipe((x - 3, y + 1), (x + 1, y + 1), start="chillers", end="CH-1", bottom=-1.8)
    assert "under equipment" not in found(g, into, items=[unit])                                           # it comes up under what it serves


def test_the_part_of_a_pipe_that_is_in_the_ground_needs_its_cover(tmp_path):
    g = building(tmp_path)
    yard = SitePlan(g).yards["chillers"]
    def riser(depth):
        at = lambda dx, z: {"x": yard.x + dx, "y": yard.y + 5, "bottom": f"{abs(z)} m {'below' if z < 0 else 'above'} ground"}
        return {"id": "X-1", "type": "chilled water supply", "from": "chillers", "to": "chillers", "diameter": 0.3, "path": [at(5, 1), at(5, -depth), at(9, -depth)]}
    assert "too shallow" in found(g, riser(1.0)) and "too shallow" not in found(g, riser(1.6))


def test_equipment_hung_over_a_door_is_not_in_front_of_it(hall):
    x, y, long, wide = room(hall, "electrical")
    unit = lambda bottom: {"id": "CU-1", "type": "cooling unit", "room": "electrical", "position": {"x": x + long - 1, "y": y + wide / 2},
                           "size": {"length": 0.5, "width": 0.5, "height": 0.4}, "bottom": f"{bottom} m above floor"}
    assert "blocks a door" in found(hall, items=[unit(1)]) and "blocks a door" not in found(hall, items=[unit(3)])


def test_nothing_low_crosses_where_trucks_go(tmp_path):
    g = building(tmp_path)
    pad = next(iter(SitePlan(g).clear.values()))
    over = lambda bottom: found(g, pipe((pad.x + pad.dx / 2, pad.y - 2), (pad.x + pad.dx / 2, pad.y + pad.dy + 2), bottom=bottom)).get("in the way")
    assert "above ground and lower than 14'-0\"" in over(3)[0]
    assert over(14 * FT) is None and over(-3) is None


# ---------------------------------------------------------------- racks

def test_a_pipe_through_the_racks_is_a_clash_and_one_over_them_is_not(hall):
    x, y, _, dx, dy, dz = layout_boxes(design_values(hall))["racks"][0]
    along = lambda bottom: joined(hall, pipe((x, y + dy / 2), (x + 5 * dx, y + dy / 2), bottom=bottom)).findings()
    clash, = (f for f in along(1) if f.check == "clash")                                                    # one finding, not one for each rack
    assert clash.ids == ("X-1", RACKS) and "runs into the racks" in clash.message
    assert "clash" not in {f.check for f in along(dz + 0.1)}


def test_a_shortage_in_the_data_hall_is_found(both):  # noqa: F811
    _, m, e, model = both
    assert not [f for f in model.findings() if f.ids == (RACKS,)]
    feed = next(f for f in m.feeds if f.end == RACKS and f.start == "WWS-1")
    less = m.model_copy(update={"feeds": [f.model_copy(update={"cooling": f.cooling / 2}) if f is feed else f for f in m.feeds]})
    short, = (f for f in Joined([less, e], model.g, this()).findings() if f.ids == (RACKS,))
    assert short.check == "not supplied" and "the racks need 10,000 kW of cooling and get" in short.message
    none = m.model_copy(update={"feeds": [f for f in m.feeds if f.end != RACKS]})
    assert "nothing brings them any" in next(f for f in Joined([none, e], model.g, this()).findings() if f.ids == (RACKS,)).message


# ---------------------------------------------------------------- holes

def holes(g, *points):
    """What a run along these points goes through: [(what, from, to), ...]."""
    return [(o.through, o.start, o.end) for o in openings(g, "X-1", list(points))]


def test_a_pipe_through_a_wall_needs_a_hole_and_is_no_fault(hall):
    x, y, long, wide = room(hall, "electrical")
    over = hall.get("door_high_bay_electrical_height_m") + 0.3
    a, b = (x + long - 2, y + wide / 2), (x + long + 2, y + wide / 2)
    assert holes(hall, (*a, over), (*b, over)) == [("wall", "electrical", "high_bay")]
    assert holes(hall, (*a, 1.0), (*b, 1.0)) == []                                                          # through the doorway: see the door check
    assert holes(hall, (*a, over), (a[0] + 1, a[1], over)) == []                                            # stays in the room
    assert found(hall, pipe(a, b, bottom=over)) == {}
    assert holes(hall, (x + 1, y - 3, 2.0), (x + 1, y + 1, 2.0)) == [("wall", "outside", "electrical")]
    assert holes(hall, (x + 1, y + 1, 2.0), (x + 1, y - 3, 2.0)) == [("wall", "electrical", "outside")]


def test_a_riser_goes_through_the_floor_and_the_ceiling(hall):
    x, y, _, _ = room(hall, "electrical")
    top = hall.get("electrical_height_m")
    assert holes(hall, (x - 3, y + 1, -1.0), (x + 1, y + 1, -1.0), (x + 1, y + 1, top + 1)) == [
        ("floor", "below the floor", "electrical"), ("roof", "electrical", "above the trusses")]
    assert holes(hall, (x + 1, y + 1, 1.0), (x + 1, y + 1, -1.0)) == [("floor", "electrical", "below the floor")]
    assert holes(hall, (x + 1, y + 1, -1.0), (x + 1, y + 1, 1.0), (x + 2, y + 1, 1.0)) == [("floor", "below the floor", "electrical")]


def test_the_holes_are_a_schedule(both):  # noqa: F811
    model = both[-1]
    rows = schedule_rows(load_schedules()["openings"], model)
    assert {(r["id"][:3], r["through"]) for r in rows if model.entries[r["id"]].type == "busway"} == {("IN-", "wall"), ("OUT", "wall")}
    rows = [r for r in rows if model.entries[r["id"]].type != "busway"]
    assert {r["id"] for r in rows} == {r.id for r in model.runs if r.rises} | {f"{r.id}-F" for r in model.runs if r.route and not r.comes_up}      # the returns, from their pumps
    assert {r["through"] for r in rows} == {"floor"}


# ---------------------------------------------------------------- whether it arrives

def test_a_run_has_to_reach_what_it_serves(hall):
    x, y, _, _ = room(hall, "electrical")
    pump = {"id": "P-1", "type": "pump", "room": "electrical", "position": {"x": x + 2, "y": y + 1}, "size": {"length": 1, "width": 1, "height": 1}}
    to = lambda far, **more: found(hall, pipe((x + 1, y + 1.5), (x + far, y + 1.5), start="electrical", end="P-1", **more), items=[pump])
    assert "doesn't reach" not in to(2) and "doesn't reach" not in to(1.9)
    assert to(1.5)["doesn't reach"] == ["X-1 (chilled water supply) ends 1'-7 5/8\" from P-1 (pump)"]
    assert "doesn't reach" not in to(2, bottom=-1.5)                                                        # it comes up under it
    assert "ends" in found(hall, pipe((x + 1, y + 1), (x - 4, y + 1), start="electrical", end="electrical"))["doesn't reach"][0]


def test_a_branch_reaches_its_header(hall):
    x, y, _, _ = room(hall, "electrical")
    header = pipe((x + 1, y + 1), (x + 4, y + 1), start="electrical", end="electrical", bottom=3)
    branch = lambda at: pipe((x + 2, y + at), (x + 2, y + 3), start="X-1", end="electrical", name="X-2", size=0.1, bottom=3.1)
    assert found(hall, header, branch(1)) == {}
    assert list(found(hall, header, branch(2))) == ["doesn't reach"]


# ---------------------------------------------------------------- crossings, and boxes round slanting legs

def test_pipes_may_cross_at_different_depths(hall):
    x, y = -6, 6
    cross = lambda deeper: found(hall, pipe((x - 2, y), (x + 2, y), bottom=-1.8),
                                 pipe((x, y - 2), (x, y + 2), bottom=-1.8 - deeper, name="X-2", kind="warm water supply"))
    assert cross(0.32) == {} and list(cross(0.2)) == ["clash"]


def test_a_slanting_leg_is_cut_up_and_a_straight_one_is_not():
    assert len(pieces([(0, 0, 1), (10, 0, 1)], 0.5, 0.5)) == 1
    slanting = pieces([(0, 0, 1), (10, 10, 1)], 0.5, 0.5)
    assert len(slanting) > 20 and max(r.dx for r, _, _ in slanting) < 1.1
    assert len(pieces([(0, 0, 1), (1e6, 1e6, 1)], 0.1, 0.1)) == 500
    (_, low, high), = pieces([(0, 0, -1), (0, 0, 0.3)], 0.5, 0.5)
    assert (low, high) == pytest.approx((-1, 0.3))


def test_equipment_needs_its_front_clear():
    """What was wrong with batteries behind their UPS units: against the wall, with something in front of them."""
    g = sample_graph()
    x, y = (g.get(f"ups_battery_{k}_m") for k in "xy")
    def cabinet(key, at, side, **more):
        return {"id": key, "type": "battery", "room": "ups_battery", "position": {"x": x + at, "y": y + 3}, "size": {"length": 0.75, "width": 3, "height": 2},
                "front": {"side": side, "space": 1.2}} | more
    def told(*items):
        design = read_design({"discipline": "electrical", "source": "t", "items": list(items)}, "e")
        return [(f.ids, f.message) for f in Joined([design], g, this()).findings() if f.check == "no access"]
    assert told(cabinet("B-1", 0, "x1"), cabinet("B-2", 3, "x0")) == []                                       # an aisle between them
    blocked = told(cabinet("B-1", 0, "x1"), cabinet("B-2", 0.8, "x1"))
    assert [ids for ids, _ in blocked] == [("B-1", "B-2")] and "to work on it; B-2 (battery) is 2" in blocked[0][1]
    assert "the wall is" in told(cabinet("B-1", 0.2, "x0"))[0][1]
    assert told(cabinet("B-1", 0, "x1"), cabinet("B-2", 0.8, "x1", bottom="3 m above floor")) == []            # overhead, out of the way
