"""Designing for the future: what a project has to say, and what follows from it."""
import pytest

from coordination import Joined
from engines import run
from graph_engine import build_graph
from plain_hall import hall
from project import Project, load_template
from site_plan import FUTURE_HALL, SitePlan
from view import design_values, layout_boxes
from workflow import future_words, space_table

GIVEN = {"project": "P", "source": "s", "it_load": 5000, "location": "here"}
GROUND = {"open_ground": 1.5, "toward": "outside_y1"}
POWER = {"times": 2.2, "how": "open ground"}


def project(future):
    """A project that says this about the future."""
    return Project(GIVEN | ({} if future is None else {"future": future}), load_template())


@pytest.mark.parametrize("future, says", [
    (None, "still needed: future .whether to design for growth"),
    ({"design_for_it": True}, "so say how: data_hall, power_and_cooling or both"),
    ({"design_for_it": False, "power_and_cooling": POWER}, "design_for_it is no, so leave out the rest"),
    ({"design_for_it": True, "data_hall": {}}, "say how the hall can grow"),
    ({"design_for_it": True, "data_hall": {"open_ground": 1.5}}, "open_ground and toward go together"),
    ({"design_for_it": True, "data_hall": GROUND, "stubbed_in": ["pipes"]}, "stubbed_in needs power_and_cooling"),
    ({"design_for_it": True, "power_and_cooling": {"times": 2.2, "how": "somehow"}}, "open ground"),
    ({"design_for_it": True, "power_and_cooling": {"times": 0.5, "how": "built now"}}, "a number from 1 to 10")])
def test_a_project_has_to_say_whether_and_how(future, says):
    with pytest.raises(ValueError, match=says):
        project(future)


def test_what_it_says_is_put_in_words():
    assert "Not designed for growth" in project({"design_for_it": False}).future.words()
    words = project({"design_for_it": True, "data_hall": GROUND | {"empty_space": 1.2}, "power_and_cooling": POWER, "stubbed_in": ["pipes"]}).future.words()
    assert all(w in words for w in ("1.2 times the racks", "a hall 1.5 times as big", "2.2 times the power", "Put in the ground now: pipes."))


def test_empty_space_is_floor_with_no_racks_on_it(tmp_path):
    _, full = hall(tmp_path / "full", 20000)
    _, roomy = hall(tmp_path / "roomy", 20000, future={"design_for_it": True, "data_hall": {"empty_space": 1.5}})
    assert roomy.get("racks") == full.get("racks") and roomy.get("rack_places") == 231                         # 154 x 1.5
    assert roomy.get("hall_width_m") > 1.3 * full.get("hall_width_m")
    now, later = (layout_boxes(design_values(g)) for g in (full, roomy))
    assert now["racks"] == later["racks"] and len(now["cold_aisles"]) == len(later["cold_aisles"])


def test_open_ground_is_kept_clear_beside_the_hall(tmp_path):
    future = {"design_for_it": True, "data_hall": GROUND | {"toward": "outside_x0"}}
    p, g = hall(tmp_path / "hall", 5000, future=future)
    plan = SitePlan(g, p)
    kept = plan.clear[FUTURE_HALL]
    assert (kept.dx, kept.dy) == pytest.approx((g.get("data_hall_length_m") / 2, g.get("data_hall_width_m"))) and kept.x + kept.dx == pytest.approx(0)
    assert not [t for t in plan.problems() if "can't grow" in t]
    p, g = hall(tmp_path / "blocked", 5000, future={"design_for_it": True, "data_hall": GROUND | {"toward": "outside_y0"}})
    assert "Data hall can't grow toward outside_y0" in " ".join(SitePlan(g, p).problems())


def test_free_floor_is_used_before_open_ground(tmp_path):
    g = build_graph()
    g.set("it_load_kw", 7000)                        # the sample with a hall shorter than the rooms beside it
    needs = lambda: g.get("data_hall_width_m") / 2
    plan = SitePlan(g)
    free = g.get("slab_width_m") - g.get("data_hall_y_end_m")
    assert free > 3 and plan.clear[FUTURE_HALL].dy == pytest.approx(needs() - free) and plan.problems() == []
    g.set("it_load_kw", 14000)                       # as long as the building
    assert SitePlan(g).clear[FUTURE_HALL].dy == pytest.approx(needs())
    g.set("it_load_kw", 3000)
    assert FUTURE_HALL not in SitePlan(g).clear and SitePlan(g).problems() == []                               # it all fits inside


def test_a_yard_must_have_ground_to_grow_over(tmp_path):
    ground = {"data_hall": GROUND | {"toward": "outside_x0"}}                                                 # where the power yard is too, and it is as long as both rooms
    p, g = hall(tmp_path / "hall", 10000, future={"design_for_it": True, "power_and_cooling": POWER} | ground)
    model = Joined(run(p, g), g, p)
    grown, yard = model.grown_yards()["engines"], model.plan.yards["engines"]
    assert grown.x + grown.dx == pytest.approx(yard.x + yard.dx) and grown.dx >= yard.dx                      # away from the building
    model.plan.clear[FUTURE_HALL] = yard
    assert "engines grows into Open ground for data hall" in " ".join(f.message for f in model.findings() if f.check == "no room to grow")
    p, g = hall(tmp_path / "tight", 10000, future={"design_for_it": True, "power_and_cooling": POWER | {"how": "built now"}}, ups=(9.5, 40), power_yard=(60, 35))
    model = Joined(run(p, g), g, p)
    blamed = {f.ids[0] for f in model.findings() if f.check == "no room to grow"}
    assert {"engines", "ups_hall"} <= blamed and "fits now, too small later" in space_table(model)


def test_future_runs_are_drawn_apart_from_todays():
    from view import equipment_layers
    g = build_graph()
    g.project.future.stubbed_in = ["pipes"]
    model = Joined(run(g.project, g), g, g.project)
    layers = {l["name"]: l for l in equipment_layers(model)[0]}
    now, later = layers["chilled_water_supply"], layers["chilled_water_supply_later"]
    assert later["label"].endswith("(future)") and later["opacity"] < 1 == now["opacity"] and later["color"] != now["color"]
    assert all("future" in tip[0] for tip in later["tube_tips"]) and not any("future" in tip[0] for tip in now["tube_tips"])


def test_what_growth_adds_underground_is_listed(tmp_path):
    p, g = hall(tmp_path / "hall", 10000, future={"design_for_it": True, "power_and_cooling": POWER, "stubbed_in": ["duct banks"]})
    words = future_words(Joined(run(p, g), g, p))
    assert "Lay now: " in words and "more duct banks" in words and "Not laid now, so to be dug in later: " in words and "more pipes" in words
    p, g = hall(tmp_path / "none", 10000, future={"design_for_it": False})
    model = Joined(run(p, g), g, p)
    assert future_words(model) == "Not designed for growth: the project says so." and "later" not in future_words(model)
    assert " - | fits | " in space_table(model)


def test_blocks_of_rows_have_a_cross_aisle_between_them(tmp_path):
    _, g = hall(tmp_path / "hall", 20000)
    g.set("row_blocks", 2)
    boxes = layout_boxes(design_values(g))
    xs = sorted({round(b[0], 4) for b in boxes["racks"]})
    gaps = [b - a for a, b in zip(xs, xs[1:])]
    assert max(gaps) == pytest.approx(g.get("cross_aisle_m") + g.get("rack_width_m")) and len(xs) == 40
    assert len(boxes["racks"]) == g.get("racks") == 154 and g.get("rows") == 4
    hx, long = g.get("data_hall_x_m"), g.get("data_hall_length_m")
    assert all(hx < b[0] and b[0] + b[3] < hx + long for b in boxes["racks"])
    g.set("max_racks_per_row", 60)
    assert "row_walk_ok" in {n.name for n in g.violations()}
