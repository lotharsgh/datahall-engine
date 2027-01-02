"""The stand-in engines at any size and on more than one building. Every unit is the engine's own choice."""
import pytest

from coordination import Joined, read_design
from engines import run
from engines.common import fair
from equipment import catalog, choose
from engines.pump_room import easy
from plain_hall import hall
from workflow import space_table

ROOMY = {"electrical": (80, 90), "mechanical": (400, 90), "ups": (14, 400), "power_yard": (900, 150), "cooling_yard": (400, 600)}
SHALLOW = {"power_yard": (70, 150), "cooling_yard": (260, 50)}


def joined(folder, it_load, **more):
    """(the designs by discipline, the Joined model) of a plain building."""
    project, g = hall(folder, it_load, **more)
    designs = run(project, g)
    return {d.discipline: d for d in designs}, Joined(designs, g, project)


def wrong(model):
    """What is wrong with what is drawn. Not needless bends: these yards have typed sizes, so they don't slide into line with the building.
    Nor what had no room to be drawn: in these plain halls of one piece, the busway and the racks' pipes don't fit from about 20 MW."""
    return [f.message for f in model.findings() if f.check not in ("needless bends", "not drawn")]


def running(design, kind):
    """What the units of a kind that aren't spare give: [kW, ...]."""
    return [i.gives.power or i.gives.cooling for i in design.items if i.type == kind and not i.spare]


@pytest.mark.slow
@pytest.mark.parametrize("arrangement", ["left", "right"])
@pytest.mark.parametrize("it_load, liquid, sizes", [(1000, 0.85, {}), (5000, 0.0, {}), (25000, 1.0, {}), (56000, 0.85, {}), (56000, 0.3, SHALLOW), (100000, 0.85, ROOMY)])
def test_nothing_is_wrong_where_there_is_room(tmp_path, arrangement, it_load, liquid, sizes):
    found, model = joined(tmp_path / "hall", it_load, liquid=liquid, arrangement=arrangement, **sizes)
    assert wrong(model) == []
    cooling = sum(running(found["mechanical"], "chiller")) + sum(running(found["mechanical"], "dry cooler"))
    assert cooling >= it_load and sum(running(found["electrical"], "generator")) > it_load and sum(running(found["electrical"], "ups")) >= it_load
    for kind in ("generator", "transformer", "switchgear"):
        assert sum(i.spare for i in found["electrical"].items if i.type == kind) == 1


@pytest.mark.parametrize("it_load", [1000, 56000, pytest.param(200000, marks=pytest.mark.slow)])
def test_what_does_not_fit_is_found_and_nothing_crashes(tmp_path, it_load):
    small = {"electrical": (6, 8), "mechanical": (10, 8), "ups": (6, 20), "power_yard": (30, 20), "cooling_yard": (30, 20)}
    found, model = joined(tmp_path / "hall", it_load, **small)
    assert set(found) == {"mechanical", "electrical"} and {"outside its yard", "outside its room"} & {f.check for f in model.findings()}


@pytest.mark.slow
def test_a_shallow_yard_takes_bays_and_rows(tmp_path):
    deep, wide = (joined(tmp_path / name, 56000, **sizes)[0] for name, sizes in (("deep", {}), ("wide", SHALLOW)))
    rows = lambda design, kind, axis: len({round(getattr(i.position, axis), 2) for i in design.items if i.type == kind})
    assert rows(wide["mechanical"], "dry cooler", "x") > rows(deep["mechanical"], "dry cooler", "x")
    assert rows(deep["electrical"], "generator", "x") == 1 < rows(wide["electrical"], "generator", "x")


@pytest.mark.slow
def test_a_big_load_takes_more_loops_and_a_higher_room_takes_bigger_mains(tmp_path):
    loops = lambda found: len([r for r in found["mechanical"].runs if r.type == "warm water supply" and r.route])
    (tmp_path / "high").mkdir()
    project, g = hall(tmp_path / "low", 56000)
    low = {d.discipline: d for d in run(project, g)}
    g.set("clear_height_m", 8.0)
    high = {d.discipline: d for d in run(project, g)}
    assert loops(joined(tmp_path / "small", 5000)[0]) == 1 and loops(low) > loops(high) > 1


def test_a_building_without_a_room_says_so_and_the_rest_goes_on(tmp_path):
    project, g = hall(tmp_path / "hall", 5000)
    g.layout.rooms["ups_hall"].purpose = None
    designs = {d.discipline: d for d in run(project, g)}
    assert not [i for i in designs["electrical"].items if i.type in ("ups", "battery")] and [i for i in designs["electrical"].items if i.type == "generator"]
    told = [f for f in Joined(list(designs.values()), g, project).findings() if f.check == "not worked out"]
    assert [f.disciplines for f in told] == [("electrical",)] and "no room in the layout has the purpose ups" in told[0].message


def test_an_engine_that_cannot_work_says_why_and_the_other_goes_on(tmp_path):
    project, g = hall(tmp_path / "hall", 5000)
    g.site.routes[:] = [r for r in g.site.routes if r.name != "mains"]
    designs = {d.discipline: d for d in run(project, g)}
    assert designs["mechanical"].problems == ["the site layout has no route for chilled water supply"] and designs["electrical"].items
    assert "mechanical: the site layout has no route" in " ".join(f.message for f in Joined(list(designs.values()), g, project).findings())


def test_what_an_engine_says_is_kept_short():
    design = {"discipline": "mechanical", "source": "test", "problems": ["x" * 401]}
    with pytest.raises(ValueError, match="problems"):
        read_design(design, "theirs.yaml")


def test_shares_are_as_even_as_can_be():
    assert fair(17, 3) == [6, 6, 5] and fair(4, 1) == [4] and sum(fair(100, 7)) == 100


def test_pipes_side_by_side_all_take_45s_or_none_does():
    assert easy([(0, 1), (2, 2.5)], 1, 2) and not easy([(0, 1.5), (2, 2.5)], 1, 2)


PLACES = {"switch_room": "electrical", "plant": "mechanical", "ups_hall": "ups", "engines": "power_yard", "coolers": "cooling_yard"}
CATALOGS = {"chiller": "chillers", "dry cooler": "dry_coolers", "generator": "generators", "transformer": "transformers", "switchgear": "switchgear", "ups": "ups", "pump": "pumps"}


def asked_for(found, later=False):
    """The sizes the engines ask for, as plain_hall.hall() takes them. The plant and the switch room are side by side, so they are as deep as each other."""
    sizes = {PLACES[s.place]: ((s.later_length if later else s.length) + 0.01, (s.later_width if later else s.width) + 0.01) for d in found.values() for s in d.space}
    deep = max(sizes[k][1] for k in ("electrical", "mechanical"))
    return sizes | {k: (sizes[k][0], deep) for k in ("electrical", "mechanical")}


@pytest.mark.slow
@pytest.mark.parametrize("it_load, liquid", [(1000, 0.85), (10000, 0.3), (30000, 1.0), (56000, 0.85)])
def test_the_space_the_engines_ask_for_is_enough_now_and_grown(tmp_path, it_load, liquid):
    found, _ = joined(tmp_path / "roomy", it_load, liquid=liquid)
    _, exact = joined(tmp_path / "exact", it_load, liquid=liquid, **asked_for(found))
    assert wrong(exact) == []
    used = {i.type: i.model for d in found.values() for i in d.items}
    same = {kind.replace(" ", "_"): next(u.name for u in catalog(name) if u.title == used[kind]) for kind, name in CATALOGS.items()}
    _, grown = joined(tmp_path / "grown", it_load * 2.2, liquid=liquid, equipment=same, **asked_for(found, later=True))
    assert wrong(grown) == []


def test_the_report_says_what_fits_and_what_can_grow(tmp_path):
    project, g = hall(tmp_path / "hall", 5000, ups=(9.5, 28), electrical=(4, 45))
    rows = {line.split(" | ")[0].strip("| "): line for line in space_table(Joined(run(project, g), g, project)).splitlines()}
    assert "fits, with room to grow" in rows["coolers"] and "to be built onto later" in rows["Ups hall"] and "too small now" not in "".join(rows.values())
    project, g = hall(tmp_path / "tight", 5000, power_yard=(20, 20))
    assert "too small now" in next(line for line in space_table(Joined(run(project, g), g, project)).splitlines() if line.startswith("| engines"))


def test_a_chiller_rated_only_for_warm_water_is_not_chosen_for_cold(tmp_path):
    assert choose("chillers", 20000, 12).coldest_water == 66 and choose("chillers", 20000, 12, water=45).coldest_water is None
    found, model = joined(tmp_path / "hall", 5000, equipment={"chiller": "MECH-iC 1232"})
    assert "rated for water no colder than 66 °F" in found["mechanical"].problems[0] and "not worked out" in {f.check for f in model.findings()}


def test_every_ups_and_battery_can_be_worked_on_from_the_front(tmp_path):
    found, model = joined(tmp_path / "hall", 20000)
    units = {i.id: i for i in found["electrical"].items if i.type in ("ups", "battery")}
    assert units and all(i.front for i in units.values()) and "no access" not in {f.check for f in model.findings()}
    ups, cells = units["UPS-1"], units["BAT-1"]
    assert ups.front.side[0] == cells.front.side[0] and ups.front.side != cells.front.side                    # they face each other
    between = max(ups.position.x, cells.position.x) - min(ups.position.x + ups.size.length, cells.position.x + cells.size.length)
    assert between == pytest.approx(105 * 0.0254)


def test_longer_on_batteries_takes_more_cabinets_and_a_bigger_room(tmp_path):
    project, g = hall(tmp_path / "hall", 10000)
    seen = {}
    for minutes in (2, 5, 15):
        g.set("battery_run_time", minutes)
        e = next(d for d in run(project, g) if d.discipline == "electrical")
        room = next(s for s in e.space if s.place == "ups_hall")
        seen[minutes] = int(next(i for i in e.items if i.type == "battery").note.split()[0]), room.length * room.width
    assert seen[2] == seen[5] and seen[15][0] >= 2 * seen[5][0] and seen[15][1] > seen[5][1]                 # no fewer than their power needs
