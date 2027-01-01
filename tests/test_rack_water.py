"""The cooling units (CDUs) in the data hall, and the water to them and to the racks."""
import pytest

from coordination import Joined
from engines import run
from engines.rack_water import behind
from graph_engine import build_graph
from plain_hall import hall


@pytest.fixture(scope="module")
def sample():
    """The sample project with both stand-ins' designs, joined."""
    g = build_graph()
    return Joined(run(g.project, g), g, g.project)


def units(model):
    """The CDUs."""
    return [i for i in model.items if i.type == "cdu"]


def test_the_cdus_carry_all_the_liquid_heat_with_one_to_spare(sample):
    cdus = units(sample)
    running = [c for c in cdus if not c.spare]
    assert (len(cdus), len(running)) == (7, 6) and sum(c.gives.cooling for c in running) >= sample.g.get("liquid_load_kw") == 7000
    assert sum(f.cooling for f in sample.feeds if f.start.startswith("CDU") and f.end == "data_hall") == pytest.approx(7000)
    assert sample.findings() == []


def test_every_cdu_is_piped_and_the_spare_can_stand_in(sample):
    ends = {(r.start, r.end) for r in sample.runs}
    for c in units(sample):                          # the building's water to one side, the racks' to the other, for the spare as well
        assert {("WWS-1-C", c.id), (c.id, "WWR-1-C"), (c.id, "RWS-H"), ("RWR-H", c.id)} <= ends


def test_the_two_waters_never_meet(sample):
    for r in sample.runs:
        for end in (r.start, r.end):
            other = sample.entries.get(end)
            if "water" in r.type and "water" in getattr(other, "type", ""):
                assert r.type.startswith("rack") == other.type.startswith("rack"), (r.id, end)


def test_the_pipes_to_a_cdu_come_straight_down_through_the_ceiling(sample):
    ceiling = sample.g.get("data_hall_ceiling_m")
    for c in units(sample):
        points = sample.points[f"{c.id}-WS"]
        assert len(points) == 2 and points[0][:2] == points[1][:2] and points[0][2] > ceiling > points[1][2] == pytest.approx(c.bottom.metres + c.size.height)


def test_every_rack_has_pipes_behind_it(sample):
    fed = [int(r.note.split("behind ")[1].split()[0]) for r in sample.runs if r.id.startswith("RWS-") and r.id != "RWS-H"]
    assert sum(fed) == sample.g.get("racks") and len(fed) == 7


def test_the_cdus_keep_running_on_the_ups_units(sample):
    fed = {f.end: f.start for f in sample.feeds if f.power and f.end.startswith("CDU")}
    assert set(fed) == {c.id for c in units(sample)} and all(s.startswith("UPS") for s in fed.values())
    assert max(sum(f.power for f in sample.feeds if f.start == f"UPS-{n}" and f.power) for n in range(1, 15)) <= 960
    moved = [d.model_copy(update={"feeds": [f.model_copy(update={"start": "DB-1"}) if f.end == "CDU-1" and f.power else f for f in d.feeds]}) for d in sample.designs]
    said = [f.message for f in Joined(moved, sample.g, sample.g.project).findings() if f.check == "no backup power"]
    assert said == ["CDU-1 (cdu) may not stop when the utility is lost, and no UPS feeds it"]


@pytest.mark.parametrize("load", [1000, 5000])
@pytest.mark.parametrize("arrangement", ["left", "right"])
def test_they_fit_other_halls(tmp_path, load, arrangement):
    p, g = hall(tmp_path / "hall", load, arrangement=arrangement)
    model = Joined(run(p, g), g, p)
    assert units(model) and [r for r in model.runs if r.id == "RWS-H"] and model.findings() == []


def test_no_liquid_no_cdus():
    g = build_graph()
    g.set("liquid_cooled_share", 0)
    assert units(Joined(run(g.project, g), g, g.project)) == []


def test_rows_back_onto_each_other_in_pairs():
    layout = {"rack": {"width": 1.2}, "rows": [{"y": y, "racks": 5} for y in (1.5, 3.9, 6.3, 8.7)]}
    aisles, wide = behind(layout, {"y": 0.0, "width": 11.4})
    assert [(round(y, 2), len(rows)) for y, rows in aisles] == [(0.9, 1), (5.7, 2), (10.5, 1)] and wide == pytest.approx(1.2)
