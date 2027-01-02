"""The Master Plan, and a campus laid out with power on the west, water on the east and the racks between.

The layout is a frozen copy, tests/data/campus/, so the architect can change the real one.
"""
import shutil
from pathlib import Path

import pytest

import design_agent
from coordination import Joined, read_design
from engines import run
from equipment import named
from graph_engine import build_graph
from master_plan import MasterPlan
from project import load_project, project_folders
from rules import RULES_DIR, load_rules

CAMPUS = Path(__file__).parent / "data" / "campus"
GALLON, FT = 0.003785411784, 0.3048
PLAN = {"source": "test", "utility_side": "west", "fuel_hours": 48,
        "phases": [{"name": "one", "building": 1, "compute": "10 MW"}, {"name": "two", "building": 1, "duplicate_of": "one"}, {"name": "three", "building": 2, "compute": "27 MW"}, {"name": "four", "building": 2, "duplicate_of": "three"}]}


def campus(folder, mw=10, **changed):
    """(its Graph, everything joined) at a load, with text replaced in its files: {file name without .yaml: [(old, new), ...]}."""
    place = folder / "campus"
    shutil.copytree(CAMPUS, place, dirs_exist_ok=True)
    for name, pairs in changed.items():
        text = (place / f"{name}.yaml").read_text(encoding="utf-8")
        for old, new in pairs:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        (place / f"{name}.yaml").write_text(text, encoding="utf-8")
    g = load_rules(RULES_DIR, place=place)
    g.set("it_load_kw", mw * 1000)
    g.project.given["it_load"] = mw * 1000
    return g, Joined(run(g.project, g), g, g.project)


def wrong(g, model):
    """Everything that fails, but for the phases that aren't drawn yet."""
    return [f.message for f in model.findings() if "Master Plan" not in f.message] + [n.name for n in g.violations()] + model.plan.problems()


def test_a_plan_adds_up_and_a_duplicate_is_as_big_as_what_it_copies():
    plan = MasterPlan.model_validate(PLAN)
    assert plan.total == 74000 and [plan.load(p) for p in plan.phases] == [10000, 10000, 27000, 27000]          # 10 + 10 + 27 + 27


@pytest.mark.parametrize("phase, says", [
    ({"name": "two", "building": 1}, "give compute, or duplicate_of"),
    ({"name": "two", "building": 1, "compute": "5 MW", "duplicate_of": "one"}, "not both"),
    ({"name": "two", "building": 1, "duplicate_of": "nine"}, "'nine' is not a phase before it"),
    ({"name": "one", "building": 1, "compute": "5 MW"}, "'one' is there twice"),
    ({"name": "two", "building": 3, "compute": "5 MW"}, "number the buildings")])
def test_a_plan_that_leaves_something_unsaid_is_refused(phase, says):
    with pytest.raises(ValueError, match=says):
        MasterPlan.model_validate(PLAN | {"phases": [PLAN["phases"][0], phase]})


def test_what_the_plan_asks_for_and_is_not_drawn_is_a_failure_at_the_top(tmp_path):
    _, model = campus(tmp_path)
    first = model.findings()[0]
    assert first.check == "not drawn" and "74 MW of compute in 4 phases, and 10 MW is drawn" in first.message and "phase 4 (27 MW, building 2)" in first.message
    _, other = campus(tmp_path, 13)
    assert "13 MW is drawn, in place of the 10 MW of phase 1" in other.findings()[0].message


def test_the_plan_and_the_project_may_not_both_give_the_load(tmp_path):
    with pytest.raises(ValueError, match="it_load: the Master Plan gives it"):
        campus(tmp_path, project=[("location: New Mexico", "location: New Mexico\nit_load: 10 MW")])


def test_white_space_chooses_the_rack_by_name(tmp_path):
    g, _ = campus(tmp_path)
    rack = named("racks", "GB300 NVL72")
    assert g.get("density_kw") == rack.rating == 132 and g.get("racks") == 76                                    # 10000 / 132 = 75.8
    with pytest.raises(ValueError, match="white_space.yaml: 'Abacus' is not in catalog"):
        campus(tmp_path, white_space=[("rack: GB300 NVL72", "rack: Abacus")])


@pytest.mark.parametrize("mw", [6, 10, 13, 13.5, pytest.param(20, marks=pytest.mark.slow)])
def test_power_goes_straight_from_the_west_to_the_racks(tmp_path, mw):
    """Nothing is wrong, every rack is fed, and no busway from the duct banks crosses another."""
    from engines.wiring import crossings
    g, model = campus(tmp_path, mw)
    assert wrong(g, model) == []
    fed = sum(int(r.note.split()[0]) for r in model.runs if r.id.startswith("ROW-"))
    ways_in = [[dict(zip("xyz", p)) for p in model.points[r.id]] for r in model.runs if r.id.startswith("IN-")]
    assert fed == g.get("racks") and ways_in and crossings(ways_in) == 0


def test_the_busways_turn_in_the_power_way_and_not_over_the_racks(tmp_path):
    g, model = campus(tmp_path)
    low, high = g.get("power_way_y_m"), g.get("power_way_y_end_m")
    turns = [p[1] for r in model.runs if r.id.startswith("OUT-") for p, q in zip(model.points[r.id], model.points[r.id][1:]) if abs(p[0] - q[0]) > 0.01 and abs(p[1] - q[1]) < 1e-6]
    assert turns and all(low < y < high for y in turns)


def test_the_yards_are_west_and_east_and_every_strip_is_as_long_as_the_hall(tmp_path):
    g, model = campus(tmp_path)
    west, east, slab = model.plan.yards["generator_yard"], model.plan.yards["chiller_yard"], g.get("slab_width_m")
    assert west.y + west.dy < 0 and east.y > slab
    assert len({round(g.get(f"{room}_length_m"), 6) for room in ("electrical", "ups_battery", "power_way", "data_hall", "mechanical")}) == 1


def test_the_batteries_last_until_the_generators_take_over(tmp_path):
    """Three tries of 15 s with 30 s between, 15 s to be ready and 5 s to take over: 2 x 45 + 20 = 110 s."""
    _, model = campus(tmp_path)
    assert {round(i.lasts, 3) for i in model.items if i.type == "battery"} == {round(110 / 60, 3)}
    slow = next(d for d in model.designs if d.discipline == "electrical").as_sent()
    for i in slow["items"]:
        if i["type"] == "generator":
            i["ready_in"] = 6
    told = Joined([read_design(slow, "slow.yaml"), *(d for d in model.designs if d.discipline != "electrical")], model.g, model.project).findings()
    assert any(f.check == "no backup power" and "may take 6 minutes to start" in f.message for f in told)


def test_a_longer_time_asked_for_wins_over_the_generators(tmp_path):
    _, model = campus(tmp_path, project=[("battery_time: 1 ", "battery_time: 10 ")])
    assert {i.lasts for i in model.items if i.type == "battery"} == {10}


def test_every_generator_has_fuel_for_the_hours_the_plan_asks_for(tmp_path):
    """The busiest one burns between 103 gallons an hour at half load and 188 at full; its tank holds 48 hours of that, 85% of it usable."""
    _, model = campus(tmp_path)
    generators, tanks = ([i for i in model.items if i.type == kind] for kind in ("generator", "fuel tank"))
    assert len(tanks) == len(generators) == 7 and sum(t.spare for t in tanks) == 1
    share = max(sum(f.power for f in model.feeds if f.start == i.id) for i in generators) / 2800
    burns = 103 + (share - 0.5) / 0.25 * (146 - 103)
    assert 0.5 < share < 0.75 and float(tanks[0].note.split(" gallons")[0].replace(",", "")) == pytest.approx(burns * 48 / 0.85, abs=1)
    assert all(i.bottom.metres == pytest.approx(t.size.height) for i, t in zip(generators, tanks))               # each stands on its own


def test_a_tank_twice_as_big_lifts_its_generator_higher(tmp_path):
    _, two = campus(tmp_path / "a")
    _, four = campus(tmp_path / "b", project=[("fuel_hours: 48", "fuel_hours: 96")])
    high = lambda model: next(i.size.height for i in model.items if i.type == "fuel tank") - 4 * 0.0254          # less its walls, 2 in top and bottom
    assert high(four) == pytest.approx(2 * high(two))


def test_a_single_walled_tank_stands_inside_walls_that_hold_all_of_it(tmp_path):
    g, model = campus(tmp_path, project=[("  # fuel_tank_wall: double ", "  fuel_tank_wall: single ")])
    assert wrong(g, model) == []
    walls, tank = {i.id: i for i in model.items if i.type == "containment wall" and i.part_of == "GEN-1"}, model.entries["TANK-1"]
    a, b, c = walls["WALLA-1"], walls["WALLB-1"], walls["WALLC-1"]
    inside = (b.position.y - a.position.y - a.size.width) * (a.size.length - 2 * c.size.length)
    holds = inside * (a.size.height - 6 * 0.0254)                                                                # with 6 in left for rain
    assert len(walls) == 4 and holds == pytest.approx(float(tank.note.split(" gallons")[0].replace(",", "")) * GALLON, rel=1e-3)


def test_a_truck_can_draw_up_to_every_fill_point(tmp_path):
    _, model = campus(tmp_path)
    fills = [i for i in model.items if i.type == "fill point"]
    assert len(fills) == 7 and all(i.front.space == pytest.approx(12 * FT) and i.front.side == "y0" for i in fills)
    design = next(d for d in model.designs if d.discipline == "electrical").as_sent()
    fill = next(i for i in design["items"] if i["id"] == "FILL-1")
    design["items"].append({"id": "BOX-1", "type": "pull box", "room": "generator_yard", "position": {"x": fill["position"]["x"], "y": fill["position"]["y"] - 2.0}, "size": {"length": 1, "width": 1, "height": 1}})
    told = Joined([read_design(design, "blocked.yaml"), *(d for d in model.designs if d.discipline != "electrical")], model.g, model.project).findings()
    assert any(f.check == "no access" and f.ids == ("FILL-1", "BOX-1") for f in told)


@pytest.mark.parametrize("old, new, says", [
    ("sides: [outside_x0, outside_x1, outside_y0, outside_y1]", "sides: [outside_x1]", "a fire engine can't come within"),
    ("width: 26 ft ", "width: 15 ft ", "Fire road is 15'-0\" wide"),
    ("from_building: 12 ft", "from_building: 40 ft", "into Fire road")])
def test_a_fire_engine_can_come_near_every_wall(tmp_path, old, new, says):
    _, model = campus(tmp_path, site=[(old, new)])
    assert any(says in p for p in model.plan.problems())


def test_the_way_round_to_the_farthest_wall_is_measured_round_the_building(tmp_path):
    """With a road on the south only: from it up one side, and along half of the north wall."""
    g, model = campus(tmp_path, site=[("sides: [outside_x0, outside_x1, outside_y0, outside_y1]", "sides: [outside_x1]")])
    far, side = model.plan.farthest_wall()
    assert side == "outside_x0" and far == pytest.approx(12 * FT + g.get("slab_length_m") + g.get("slab_width_m") / 2)


def test_every_project_in_the_repo_opens():
    for folder in project_folders().values():
        assert load_project(folder / "project.yaml").name


def test_the_agent_sees_what_the_engines_could_not_draw():
    """Regression: its only check read the rule files, so at 20 MW it was told that nothing was wrong while the racks had no power."""
    design_agent.open_project()
    design_agent.run_tool("set_param", {"name": "it_load_kw", "value": "20 MW"})
    told = design_agent.run_tool("check_design", {})
    assert design_agent.run_tool("list_violations", {}) == []
    assert told["compute"] == "20 MW" and told["works"] is False and told["failures"][0].startswith("not drawn: the busway")
    design_agent.open_project()
    assert design_agent.run_tool("check_design", {})["works"] is True


def test_the_agent_without_its_eyes_is_offered_what_it_had_before():
    rules, tools = design_agent.offered(blind=True)
    assert "check_design" not in rules and "check_design" not in {t["name"] for t in tools}
    assert "check_design" in {t["name"] for t in design_agent.offered()[1]} and "check_design" in design_agent.offered()[0]


def test_the_sample_is_as_it_was():
    """A project with no Master Plan has no tanks, no roads and nothing left undrawn."""
    g = build_graph()
    model = Joined(run(g.project, g), g, g.project)
    assert model.findings() == [] and not {"fuel tank", "fill point"} & {i.type for i in model.items} and model.plan.roads == {}


@pytest.mark.slow
def test_the_studio_opens_it_and_says_at_the_top_what_is_not_drawn():
    from streamlit.testing.v1 import AppTest
    page = AppTest.from_file(str(Path(design_agent.__file__).parent / "app.py"), default_timeout=120).run()
    page.selectbox(key="project").set_value("campus_74mw").run()
    failed = [m.value for m in page.markdown if "**FAIL**" in m.value]
    assert not page.exception and len(failed) == 1 and "74 MW of compute in 4 phases" in failed[0]
