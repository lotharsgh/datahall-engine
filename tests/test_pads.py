"""Heights, false ceilings and the raised pads under equipment."""
import pytest

from coordination import Joined, read_design
from pads import pads
from project import load_schedules
from sample_design import sample_graph
from site_plan import Rect
from test_engines import both, this  # noqa: F401  (both is a fixture)
from test_rooms import failed, layout
from test_run_space import found, pipe, room
from view import scene
from workflow import schedule_rows

FT, IN = 0.3048, 0.0254
ROOMS = {"mechanical": Rect(0, 0, 10, 8), "electrical": Rect(10.2, 0, 5, 8)}


def under(*standing, edge=0.15, join=0.3):
    """The pads for (id, Rect) in the mechanical room, 4 in high: [(ids, Rect), ...]."""
    return [(p.under, p.area) for p in pads([(k, "mechanical", r, 4 * IN) for k, r in standing], ROOMS, edge, join)]


def test_a_pad_reaches_past_its_equipment_and_stops_at_the_wall():
    (_, free), = under(("P-1", Rect(4, 4, 2, 1)))
    assert (free.x, free.y, free.dx, free.dy) == pytest.approx((3.85, 3.85, 2.3, 1.3))
    (_, corner), = under(("P-1", Rect(0.05, 7, 2, 1)))
    assert (corner.x, corner.y, corner.dx, corner.dy) == pytest.approx((0, 6.85, 2.2, 1.15))


def test_neighbors_share_a_pad_and_ones_apart_do_not():
    row = lambda gap: under(*((f"P-{n}", Rect(1, 1 + n * (1 + gap), 2, 1)) for n in range(3)))
    assert [ids for ids, _ in row(0.55)] == [("P-0", "P-1", "P-2")]                                        # 0.25 m between their pads
    assert len(row(0.65)) == 3
    assert len(under(("A", Rect(1, 1, 6, 0.5)), ("B", Rect(1, 1.9, 0.5, 5)))) == 2                          # an L: one pad would cover the whole corner


def test_only_what_stands_low_in_a_room_gets_a_pad():
    r = Rect(1, 1, 1, 1)
    assert pads([("floor", "mechanical", r, 0.0), ("hung", "mechanical", r, 3.0), ("yard", "chillers", r, 0.1), ("none", None, r, 0.1)], ROOMS, 0.15, 0.3) == []
    assert len(pads([("a", "mechanical", Rect(9, 1, 0.8, 1), 0.1), ("b", "electrical", Rect(10.3, 1, 1, 1), 0.1)], ROOMS, 0.15, 0.3)) == 2     # a wall between


def test_the_stand_ins_equipment_inside_is_on_pads(both):  # noqa: F811
    _, m, e, model = both
    inside = {i.id for d in (m, e) for i in d.items if i.room in model.rooms and i.type != "pump drive"}        # drives hang on the wall
    assert {key for p in model.pads for key in p.under} == inside
    rows = schedule_rows(load_schedules()["pads"], model)
    assert len(rows) == len(model.pads) and all(r["height"] == pytest.approx(4 * IN) for r in rows)
    assert len(next(l for l in scene(model.g, model)["layers"] if l["name"] == "pads")["boxes"]) == len(model.pads)
    assert all(i.note == "on vibration isolators" for i in m.items if i.type == "pump")


def test_a_pad_in_front_of_a_door_counts_as_in_the_way():
    g = sample_graph()
    x, y, long, wide = room(g, "electrical")
    door = y + g.get("door_high_bay_electrical_offset_m")                                                            # where the opening starts
    unit = lambda bottom: {"id": "P-1", "type": "pump", "room": "electrical", "position": {"x": x + long - 1.5, "y": door - 1.1},
                           "size": {"length": 1, "width": 1, "height": 1}, "bottom": bottom}
    assert "blocks a door" not in found(g, items=[unit("0 in above floor")])                                # 4 in clear of it
    assert "blocks a door" in found(g, items=[unit("4 in above floor")])                                    # but its pad isn't


# ---------------------------------------------------------------- false ceilings

def with_ceiling(height=3.0, room_name="electrical"):
    """The frozen building with a false ceiling in one room."""
    g = sample_graph()
    g.layout.rooms[room_name] = g.layout.rooms[room_name].model_copy(update={"ceiling": height})
    g.add(f"{room_name}_ceiling_m", value=height, units="m", category="criterion", source="test")
    return g


def test_a_pipe_runs_above_a_false_ceiling_unless_it_serves_the_room():
    g = with_ceiling()
    x, y, long, _ = room(g, "electrical")
    across = lambda bottom, **more: found(g, pipe((x + 0.5, y + 1), (x + long - 0.5, y + 1), bottom=bottom, **more))
    assert across(2.8)["below the ceiling"] == ["X-1 (chilled water supply) hangs 7 7/8\" below the false ceiling in Electrical"]
    assert "below the ceiling" not in across(3.1)
    assert "below the ceiling" not in found(sample_graph(), pipe((x + 0.5, y + 1), (x + long - 0.5, y + 1), bottom=2.8))      # open to the trusses
    cooler = {"id": "CU-1", "type": "cooling unit", "room": "electrical", "position": {"x": x + long - 1, "y": y + 0.5}, "size": {"length": 1, "width": 1, "height": 2.9}}
    drop = pipe((x + 0.5, y + 1), (x + long - 1, y + 1), bottom=2.5, end="CU-1")
    assert "below the ceiling" not in found(g, drop, items=[cooler])


def test_nothing_goes_up_into_the_trusses():
    g = sample_graph()
    x, y, long, _ = room(g, "electrical")
    top = g.get("electrical_height_m")
    across = lambda bottom: found(g, pipe((x + 0.5, y + 1), (x + long - 0.5, y + 1), bottom=bottom))
    assert across(top - 0.7) == {} and "too high" not in across(top - 0.3)
    assert across(top - 0.2)["too high"] == ["X-1 (chilled water supply) goes 3 7/8\" into the trusses over Electrical"]


def test_equipment_through_a_false_ceiling_is_named():
    g = with_ceiling()
    x, y, _, _ = room(g, "electrical")
    unit = lambda bottom, high: found(g, items=[{"id": "P-1", "type": "pump", "room": "electrical", "position": {"x": x + 1, "y": y + 1}, "bottom": f"{bottom} m above floor",
                                                 "size": {"length": 1, "width": 1, "height": high}}])
    assert "through a ceiling" in unit(0, 3.2) and "through a ceiling" not in unit(0, 2.9) and "through a ceiling" not in unit(3.1, 0.5)


ROOM = """  - {{name: a, label: Room A, x: {{after: outside}}, y: {{after: outside}}, length: 4, width: 4, ceiling: {ceiling}, source: test}}
  - {{name: b, label: Room B, x: {{after: a}}, y: {{after: outside}}, length: 4, width: 4, source: test}}
"""


def test_a_rooms_false_ceiling_is_a_node_under_the_trusses(tmp_path):
    for n, (ceiling, wrong) in enumerate(((2.7, {}), (4.2, {"ceilings_fit_ok": "A false ceiling is higher than the trusses: Room A"}))):
        (tmp_path / str(n)).mkdir()
        g = layout(tmp_path / str(n), ROOM.format(ceiling=ceiling))
        assert g.get("a_ceiling_m") == ceiling and "b_ceiling_m" not in g.nodes and failed(g) == wrong
        assert (g.layout.top("a"), g.layout.top("b")) == ("a_ceiling_m", "b_height_m")
