"""The template every project follows, and one project's file."""
import shutil
from copy import deepcopy

import pytest
import yaml

import project
from coordination import Joined
from graph_engine import build_graph
from project import PROJECT_DIR, Project, Template, load_project, load_schedules, load_template, project_folder, project_folders
from rules import RULES_DIR, load_rules
from sample_design import studio_page
from units import read_yaml

GIVEN = {"future": {"design_for_it": False}, "project": "Test hall", "source": "the client", "it_load": "8 MW", "kw_per_rack": 80, "liquid_cooled_share": 0.5,
         "location": "here"}


def template(change=lambda data: None):
    """The real template with a change made to it."""
    data = deepcopy(read_yaml(project.TEMPLATE_FILE))
    change(data)
    return Template.model_validate(data)


def test_the_files_in_the_repo_are_valid():
    this = load_project()
    assert this.given["it_load"] > 0 and all(d.source for d in this.template.defaults.values())
    schedules = load_schedules()
    assert {s for d in this.template.disciplines.values() for s in d.schedules} <= set(schedules)


def test_a_project_is_found_by_its_folders_name():
    assert "sample_10mw" in project_folders() and project_folder("sample_10mw") == PROJECT_DIR
    for name in ("nowhere", "../rules", ""):
        with pytest.raises(ValueError, match="there is no project .* \\(there is .*sample_10mw"):
            project_folder(name)


def another_project(tmp_path, monkeypatch, **more):
    """A second project beside the sample: the same building with its own project.yaml and longer kitchen."""
    folder = tmp_path / "projects" / "another"
    shutil.copytree(PROJECT_DIR, folder)
    (folder / "project.yaml").write_text(yaml.safe_dump({"project": "Another", "source": "the client", "it_load": "2 MW", "location": "there", "future": {"design_for_it": False}}), encoding="utf-8")
    layout = read_yaml(folder / "layout.yaml")
    next(r for r in layout["rooms"] if r["name"] == "data_hall")["label"] = "Hall A"
    (folder / "layout.yaml").write_text(yaml.safe_dump(layout | more, sort_keys=False), encoding="utf-8")
    monkeypatch.setattr(project, "PROJECTS_DIR", tmp_path / "projects")
    return folder


def test_a_second_project_shares_the_rules_and_keeps_its_own_values(tmp_path, monkeypatch):
    folder = another_project(tmp_path, monkeypatch)
    g, sample = build_graph(project="another"), build_graph()
    assert (g.project.name, g.get("it_load_kw"), g.place) == ("Another", 2000, folder)
    assert g.layout.rooms["data_hall"].label == "Hall A" != sample.layout.rooms["data_hall"].label
    assert set(g.nodes) == set(sample.nodes) and g.get("racks") < sample.get("racks")                         # the same rules, on other values
    assert Joined([], g).project is g.project


def test_a_layout_holds_only_what_is_the_projects_own(tmp_path, monkeypatch):
    another_project(tmp_path, monkeypatch, calculations=[])
    with pytest.raises(ValueError, match="another/layout.yaml: calculations go in rules/, which every project shares"):
        build_graph(project="another")
    shutil.rmtree(tmp_path / "projects")
    another_project(tmp_path, monkeypatch, discipline="plumbing")
    with pytest.raises(ValueError, match="layout.yaml: no rule file is for 'plumbing'"):
        build_graph(project="another")
    shutil.rmtree(tmp_path / "projects")
    another_project(tmp_path, monkeypatch, rooms="many")
    with pytest.raises(ValueError, match="(?s)another/layout.yaml: invalid layout.*rooms"):
        build_graph(project="another")


def test_the_studio_offers_the_projects_and_starts_afresh_on_another(tmp_path, monkeypatch):
    another_project(tmp_path, monkeypatch)
    shutil.copytree(PROJECT_DIR, tmp_path / "projects" / PROJECT_DIR.name)
    page = studio_page(monkeypatch, tmp_path)
    menu = next(s for s in page.selectbox if s.key == "project")
    assert list(menu.options) == ["Sample data hall", "Another"] and page.asked[-1] == PROJECT_DIR.name      # the sample opens first
    slider = page.slider[0]
    start = slider.value
    page.slider(key=slider.key).set_value(start * 1.1).run()
    page.session_state["door_rows"] = [{"From": "Kitchen"}]
    page.selectbox(key="project").select_index(1).run()
    assert not page.exception and page.asked[-1] == "another"
    assert page.slider[0].value == start and page.slider[0].key != slider.key and page.session_state["door_rows"] is None


def test_one_project_needs_no_menu(tmp_path, monkeypatch):
    another_project(tmp_path, monkeypatch)
    page = studio_page(monkeypatch, tmp_path)
    assert "project" not in [s.key for s in page.selectbox] and page.asked[-1] is None


def test_rooms_are_in_one_place(tmp_path):
    folder = tmp_path / "rules"
    shutil.copytree(RULES_DIR, folder)
    path = folder / "architectural.yaml"
    data = read_yaml(path) | {"rooms": read_yaml(PROJECT_DIR / "layout.yaml")["rooms"]}
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError, match="rooms are listed in rules/ and in layout.yaml; keep one"):
        load_rules(folder, place=PROJECT_DIR)


def test_each_discipline_comes_after_those_it_waits_for():
    t = load_template()
    order = t.order()
    assert order[0] == "white_space"
    for name, d in t.disciplines.items():
        for r in d.reads:
            if r != project.PROJECT and r not in d.assume:
                assert order.index(t.sender(r)) < order.index(name)


@pytest.mark.parametrize("change, why", [
    (lambda d: d["disciplines"]["mechanical"]["reads"].append("rack_layuot"), "reads 'rack_layuot', which no discipline sends"),
    (lambda d: d["disciplines"]["mechanical"].pop("assume") and d["disciplines"]["electrical"].pop("assume"), "wait for each other"),
    (lambda d: d["disciplines"]["electrical"]["sends"].append("piping"), "sends: 'piping' is there twice"),
    (lambda d: d["made_of"].pop("piping"), "'piping' must be under made_of or from_the_building_model"),
    (lambda d: d["made_of"].update(steam=["steam pipe"]), "'steam' is not something a discipline sends"),
    (lambda d: d["brings"].update(power="utility"), "brings: power: 'utility' is not a discipline"),
    (lambda d: d["buried"].update({"steam pipe": {}}), "buried: 'steam pipe' is not a kind under made_of"),
    (lambda d: d["buried"]["duct bank"].update(cover="duct_cover"), "'duct_cover' is not a length under defaults"),
    (lambda d: d["most_loaded"].update(pumpp="most_loaded"), "most_loaded: 'pumpp' is not a kind under made_of"),
    (lambda d: d["most_loaded"].update(ups="spares"), "'spares' is not a share under defaults"),
    (lambda d: d["pulled"]["kinds"].append("fan"), "pulled: 'fan' is not a kind under made_of"),
    (lambda d: d["pulled"].update(most="most_loaded"), "'most_loaded' is not a count under defaults"),
    (lambda d: d["overhead"]["on_top"].append("fan"), "overhead: 'fan' is not a kind under made_of"),
    (lambda d: d["overhead"]["turns"].update(elbow="spares"), "'spares' is not a factor under defaults"),
    (lambda d: d["overhead"].update(depth="spares"), "'spares' is not a length under defaults"),
    (lambda d: d["outage"]["cools"].append("fan"), "outage: 'fan' is not a kind under made_of"),
    (lambda d: d["disciplines"]["mechanical"]["assume"].update(rooms={"power": "3% of it_load", "source": "x"}) or
     d["disciplines"]["mechanical"]["reads"].remove("rooms"), "assumes 'rooms', which it doesn't read"),
    (lambda d: d["disciplines"]["mechanical"]["assume"]["electrical_equipment"].update(cooling="__import__('os')"), "pattern")])
def test_a_template_that_does_not_hold_together_is_refused(change, why):
    with pytest.raises(ValueError, match=why.replace("(", r"\(")):
        template(change)


@pytest.mark.parametrize("change, why", [
    ({"it_load": None, "location": None}, "still needed: it_load, location"), ({"it_laod": 3}, "'it_laod' is not one of the project_inputs"),
    ({"it_load": "10 ft"}, "it_load: can't read '10 ft' as a power"), ({"liquid_cooled_share": 70}, "a number from 0 to 1"),
    ({"changes": [{"name": "spares", "value": 1.5, "reason": "x"}]}, "a whole number"), ({"source": ""}, "where its values come from"),
    ({"changes": [{"name": "duct_bank_cover", "value": "42 in"}]}, "reason"),
    ({"changes": [{"name": "most_loaded", "value": 0, "reason": "x"}]}, "more than 0"),
    ({"battery_time": 10}, "say why that long"), ({"battery_for": "luck"}, "'luck' is not one of generators, controlled shutdown"),
    ({"battery_for": "controlled shutdown"}, "has no usual time"),
    ({"changes": [{"name": "duct_cover", "value": "42 in", "reason": "x"}]}, "'duct_cover' is not one of the template's defaults"),
    ({"changes": [{"name": "duct_bank_cover", "value": "slab_length_m", "reason": "x"}]}, "can't read")])
def test_a_bad_project_file_says_what_is_wrong(change, why):
    with pytest.raises(ValueError) as e:
        Project(GIVEN | change, load_template())
    assert str(e.value).startswith("project.yaml: ") and why in str(e.value)


def test_a_change_to_a_usual_value_keeps_its_reason():
    usual = Project(GIVEN, load_template())
    ours = Project(GIVEN | {"changes": [{"name": "duct_bank_cover", "value": "42 in", "reason": "client standard"}]}, load_template())
    assert usual.value("duct_bank_cover") == pytest.approx(0.9144) and "Missouri" in usual.where_from("duct_bank_cover")
    assert ours.value("duct_bank_cover") == pytest.approx(1.0668) and ours.where_from("duct_bank_cover") == "Test hall: client standard"


def test_an_assumption_is_a_share_of_this_projects_load():
    this = Project(GIVEN, template(lambda d: d["disciplines"]["electrical"]["assume"]["mechanical_equipment"].update(power="25% of it_load")))
    assert this.assumed("electrical", "mechanical_equipment", "power") == pytest.approx(2000)
    assert this.assumed("electrical", "mechanical_equipment", "cooling") is None and this.assumed("electrical", "rooms", "power") is None


def test_the_rules_run_on_the_projects_values():
    g = load_rules(project=Project(GIVEN, load_template()))
    assert (g.get("it_load_kw"), g.get("density_kw"), g.get("racks")) == (8000, 80, 100) and g.nodes["it_load_kw"].source == "the client"
    rack = g.nodes["rack_weight_kg"]
    heavy = load_rules(project=Project(GIVEN | {"rack_weight": "4000 lb"}, load_template())).nodes["rack_weight_kg"]
    assert "TBD" in rack.source and heavy.value == pytest.approx(1814.369, abs=0.01) and (heavy.source, heavy.assumption) == ("the client", "")


def test_a_project_needs_only_its_load_and_its_place():
    """Which rack, and so how its heat leaves, isn't known at the start: white space has a stand-in until it is."""
    start = {k: GIVEN[k] for k in ("project", "source", "it_load", "location", "future")}
    g = load_rules(project=Project(start, load_template()))
    assert g.nodes["density_kw"].source.startswith("TBD") and g.get("racks") > 0
    assert g.get("liquid_load_kw") + g.get("air_load_kw") == pytest.approx(8000)
    chosen = load_rules(project=Project(GIVEN, load_template()))
    assert (chosen.get("liquid_load_kw"), chosen.get("air_load_kw")) == (4000, 4000)


def test_a_rule_that_asks_the_project_for_something_it_does_not_have(tmp_path):
    for ask, why in (("it_laod", "'it_laod' is not one of the project_inputs"), ("frost_depth", "the project must give frost_depth")):
        (tmp_path / "x.yaml").write_text(f"discipline: x\ninputs:\n  - {{name: a, from_project: {ask}, category: requirement}}\n", encoding="utf-8")
        with pytest.raises(ValueError, match=f"x.yaml: .*{why}"):
            load_rules(tmp_path, project=Project(GIVEN, load_template()))
    (tmp_path / "x.yaml").write_text("discipline: x\ninputs:\n  - {name: a, category: requirement}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="needs a value, or from_project"):
        load_rules(tmp_path)


def test_a_bad_schedule_template_is_named(tmp_path):
    (tmp_path / "pump.yaml").write_text("title: Pumps\nmade_from: items\ncolumns:\n  - {name: id, label: A}\n  - {name: id, label: B}\n",
                                        encoding="utf-8")
    with pytest.raises(ValueError, match="schedules/pump.yaml: a column is there twice"):
        load_schedules(tmp_path)
