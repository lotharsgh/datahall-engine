"""The equipment catalogs, and how a unit is picked from one."""
import pytest
import yaml

import equipment
from engines import electrical, mechanical
from engines.common import EngineRules, sizing
from equipment import FOLDER, RATED, catalog, choose, named
from project import Project, load_template, project_folders, load_project, PROJECT_FILE
from units import read_yaml

READ = {"air_load_kw": (3000, "kW", "t"), "liquid_load_kw": (7000, "kW", "t"), "electrical_heat_kw": (500, "kW", "t"), "spares": (1, "pieces", "t")}
FILES = sorted(p.stem for p in FOLDER.glob("*.yaml"))


@pytest.mark.parametrize("name", FILES)
def test_a_catalog_in_the_repo_is_sound(name):
    units = catalog(name)
    assert read_yaml(FOLDER / f"{name}.yaml")["catalog"] == name
    assert [u.rating for u in units] == sorted(u.rating for u in units) and all(u.source for u in units)
    for u in units:
        assert all(0.2 < u.values[k] < 20 for k in ("length_m", "width_m", "height_m")), u.name              # a slip in a unit would show


def write(folder, **more):
    """A catalog of two units in a folder of its own."""
    unit = {"unit": "A", "maker": "Acme", "rating": "100 kW", "length": "10 ft", "width": "4 ft", "height": "6 ft", "source": "a data sheet"}
    data = {"catalog": "things", "rated_in": "kW", "units": [unit, unit | {"unit": "B", "rating": "0.25 MW"} | more]}
    (folder / "things.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    equipment.catalog.cache_clear()
    return folder


def test_amounts_are_read_with_their_units(tmp_path):
    small, big = catalog("things", write(tmp_path, weight="1000 lb"))
    assert (small.rating, big.rating) == (100, 250) and small.values["length_m"] == pytest.approx(3.048)
    assert big.values["weight_kg"] == pytest.approx(453.592, rel=1e-4) and "weight_kg" not in small.values
    assert big.title == "Acme B"


@pytest.mark.parametrize("more, says", [({"unit": "A"}, "'A' is there twice"), ({"rating": "10 ft"}, "can't be converted to kW"),
                                        ({"height": "-1 ft"}, "height_m must be more than 0"), ({"colour": "red"}, "colour"), ({"source": ""}, "source")])
def test_a_wrong_catalog_says_what_is_wrong(tmp_path, more, says):
    with pytest.raises(ValueError, match=f"(?s)catalog/equipment/things.yaml: .*{says}"):
        catalog("things", write(tmp_path, **more))


def test_unknown_names_say_what_there_is():
    with pytest.raises(ValueError, match="there is no catalog '../pipe_us'"):
        catalog("../pipe_us")
    with pytest.raises(ValueError, match="'X9' is not in catalog/equipment/ups.yaml .*MegaFlex 1200"):
        named("ups", "X9")


def test_the_smallest_that_does_with_few_enough_and_else_the_biggest():
    sizes = [u.rating for u in catalog("generators")]
    assert choose("generators", 0, 4).rating == sizes[0] == choose("generators", 4 * sizes[0], 4).rating
    assert choose("generators", 4 * sizes[0] + 1, 4).rating == sizes[1]
    assert choose("generators", 1e6, 4).rating == sizes[-1]


@pytest.mark.parametrize("rules", [mechanical.RULES, electrical.RULES])
def test_each_pick_is_of_a_catalog_there_is_and_waits_for_nothing_it_sets(rules):
    file = EngineRules.model_validate(read_yaml(rules))
    made = {c.name: c.formula for c in file.calculations}
    order = [p.name for p in file.equipment]
    assert set(p.catalog for p in file.equipment) <= set(FILES)

    def from_picks(node, seen=()):
        """The picks a node depends on."""
        found = {p for p in order if any(node == f"{p}_{k}" for k in (*RATED.values(), "length_m", "width_m", "height_m", "weight_kg", "power_kw", "lasts"))}
        words = set(equipment_words(made.get(node, "")))
        return found.union(*(from_picks(w, (*seen, node)) for w in words if w not in seen))
    for n, p in enumerate(file.equipment):
        assert from_picks(p.needs) <= set(order[:n]), p.name


def equipment_words(formula):
    """The names in a formula."""
    import re
    return re.findall(r"[a-z_][a-z0-9_]*", formula)


def test_a_project_names_the_unit_or_the_engine_chooses(tmp_path):
    chosen = sizing(mechanical.RULES, "mechanical", READ)
    ours = sizing(mechanical.RULES, "mechanical", READ, {"chiller": "MECH-iC 1764"})
    assert ours.picked["chiller"].name == "MECH-iC 1764" and ours.get("chillers_running") == 2 and ours.get("chiller_kw") == 1768
    assert "mitsubishicritical.com" in ours.nodes["chiller_kw"].source and ours.picked["dry_cooler"] is chosen.picked["dry_cooler"]
    with pytest.raises(ValueError, match="'big one' is not in"):
        sizing(mechanical.RULES, "mechanical", READ, {"chiller": "big one"})


def test_more_load_takes_bigger_units_before_more_of_them():
    small, big = (sizing(mechanical.RULES, "mechanical", READ | {"liquid_load_kw": (kw, "kW", "t")}) for kw in (7000, 30000))
    assert big.get("dry_cooler_kw") > small.get("dry_cooler_kw") and big.get("dry_coolers") <= 13


def test_a_projects_choices_are_names():
    given = {"project": "P", "source": "s", "it_load": 1000, "location": "here", "future": {"design_for_it": False}}
    assert Project(given | {"equipment": {"chiller": "TCAA220"}}, load_template()).equipment == {"chiller": "TCAA220"} and Project(given, load_template()).equipment == {}
    for wrong in (["TCAA220"], {"chiller": 220}, "TCAA220"):
        with pytest.raises(ValueError, match="equipment: give a kind of unit and its name"):
            Project(given | {"equipment": wrong}, load_template())


def test_every_unit_a_project_in_the_repo_names_is_in_its_catalog():
    where = {p.name: p.catalog for rules in (mechanical.RULES, electrical.RULES) for p in EngineRules.model_validate(read_yaml(rules)).equipment}
    for folder in project_folders().values():
        for kind, name in load_project(folder / PROJECT_FILE).equipment.items():
            assert named(where[kind], name).name == name
