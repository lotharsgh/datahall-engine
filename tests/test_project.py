"""The template every project follows, and one project's file."""
from copy import deepcopy

import pytest

import project
from project import Project, Template, load_project, load_schedules, load_template
from rules import load_rules
from units import read_yaml

GIVEN = {"project": "Test hall", "source": "the client", "it_load": "8 MW", "kw_per_rack": 80, "liquid_cooled_share": 0.5,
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
    start = {k: GIVEN[k] for k in ("project", "source", "it_load", "location")}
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
