"""The shared form every discipline sends its design in, and what joining the designs finds."""
from pathlib import Path

import pytest

from coordination import Joined, load_designs, read_design
from project import Project, load_project
from sample_design import sample_graph
from units import TON, read_yaml

RACKS = "data_hall"                                  # the frozen layout's room for the racks

SAMPLES = Path(__file__).parent / "data" / "designs"
FT = 0.3048


def design(items=(), runs=(), discipline="mechanical", **more):
    """A Design from plain data."""
    return read_design({"discipline": discipline, "source": "test", "items": list(items), "runs": list(runs)} | more, "test.yaml")


def height(z):
    """A height in m from the floor, as a file writes it."""
    return f"{abs(z):.6f} m {'below' if z < 0 else 'above'} floor"


def item(name="P-1", at=(0, 0, 0), size=(1, 1, 1), kind="pump", **more):
    """One item as a file writes it."""
    return {"id": name, "type": kind, "position": dict(zip("xy", at)), "bottom": height(at[2]),
            "size": dict(zip(("length", "width", "height"), size))} | more


def run(name="R-1", path=((0, 0, -1), (10, 0, -1)), size=0.3, kind="chilled water supply", start="A", end="B", **more):
    """One run as a file writes it, from the points on its centerline."""
    around = {"width": size[0], "height": size[1]} if isinstance(size, list) else {"diameter": size}
    high = around.get("diameter") or around["height"]
    return {"id": name, "type": kind, "from": start, "to": end, **around,
            "path": [{"x": x, "y": y, "top": height(z + high / 2)} for x, y, z in path]} | more


def found(*designs, g=None):
    """{check: [message, ...]} for joined designs."""
    out = {}
    for f in Joined(designs, g).findings():
        if f.ids != (RACKS,):                        # these small designs don't feed the racks; test_run_space.py has that check
            out.setdefault(f.check, []).append(f.message)
    return out


# ---------------------------------------------------------------- the form

def test_values_take_a_unit_or_the_internal_one():
    d = design([item(at=["-60 ft", "12 in", 0], size=[1, "50 cm", "2 m"], kind="chiller", weight="1000 lb", needs={"power": "1.5 MW"},
                     gives={"cooling": "100 tons"})])
    i = d.items[0]
    assert i.corner() == pytest.approx((-60 * FT, FT, 0)) and i.sides() == pytest.approx((1, 0.5, 2)) and i.weight == pytest.approx(453.592, abs=0.01)
    assert i.needs.amounts() == {"power": pytest.approx(1500)} and i.gives.amounts() == {"cooling": pytest.approx(100 * TON)}


@pytest.mark.parametrize("bad, why", [
    ({"position": {"x": "slab_length_m", "y": 0}}, "P-1: items.0.position.x: can't read 'slab_length_m' as a length"),      # never a formula
    ({"position": {"x": "__import__('os')", "y": 0}}, "can't read"), ({"position": {"x": "9**9**9 m", "y": 0}}, "can't read"),
    ({"position": {"x": "3 kg", "y": 0}}, "one of cm, ft, in, m, mm"), ({"position": {"x": float("nan"), "y": 0}}, "can't read"),
    ({"position": {"x": True, "y": 0}}, "can't read"), ({"bottom": "-3 ft above floor"}, "leave out the minus sign"),
    ({"bottom": "3 ft"}, "write it like 36 in below ground"),
    ({"position": {"x": 0}}, "items.0.position.y"), ({"size": {"length": 1, "width": 0, "height": 1}}, "greater than 0"),
    ({"type": "chillier"}, "P-1: 'chillier' is not something mechanical sends (chiller"), ({"type": "transformer"}, "not something mechanical sends"), ({"wieght": 3}, "wieght"),
    ({"id": "a b"}, "id"), ({"needs": {"steam": 3}}, "steam"), ({"needs": {"power": "-3 kW"}}, "greater than or equal to 0")])
def test_a_bad_item_is_named_with_its_file(bad, why):
    with pytest.raises(ValueError) as e:
        design([item() | bad])
    assert "test.yaml" in str(e.value) and why in str(e.value)


@pytest.mark.parametrize("bad, why", [
    ({"path": [{"x": 0, "y": 0, "top": "0 m above floor"}]}, "path"), ({"diameter": 0}, "greater than 0"),
    ({"path": [{"x": 0, "y": 0}, {"x": 0, "y": 0}], "top": "0 m above floor"}, "same point twice"),
    ({"path": [{"x": 0, "y": 0}, {"x": 1, "y": 0}]}, "say how high it runs"), ({"top": "1 m above floor", "bottom": "0 m above floor"}, "not both"),
    ({"width": 1}, "give diameter for a round one, or width and height"), ({"diameter": None, "width": 1}, "or width and height"),
    ({"type": "ductbank"}, "'ductbank' is not something mechanical sends")])
def test_a_bad_run_is_named(bad, why):
    with pytest.raises(ValueError) as e:
        design(runs=[run() | bad])
    assert "R-1" in str(e.value) and why in str(e.value)


def test_a_file_says_who_made_it():
    with pytest.raises(ValueError, match="source"):
        read_design({"discipline": "mechanical"}, "m.yaml")
    with pytest.raises(ValueError, match="m.yaml: not a design"):
        read_design(["chiller"], "m.yaml")


def test_top_or_bottom_gives_the_same_run():
    by_top = {"width": "24 in", "height": "20 in", "top": "36 in below ground", "path": [{"x": 0, "y": 0}, {"x": 9, "y": 0}]}
    by_bottom = {k: v for k, v in by_top.items() if k != "top"} | {"bottom": "56 in below ground"}
    a, b = (design(runs=[{"id": "DB", "type": "duct bank", "from": "A", "to": "B"} | r], discipline="electrical").runs[0]
            for r in (by_top, by_bottom))
    for p, q in zip(a.points(), b.points()):
        assert p == pytest.approx(q) and p[2] == pytest.approx(-46 * 0.0254)
    assert a.points(ground=-0.5)[0][2] == pytest.approx(-0.5 - 46 * 0.0254)             # it follows the ground


def test_a_point_can_have_its_own_height():
    path = [{"x": 0, "y": 0}, {"x": 5, "y": 0}, {"x": 5, "y": 0, "bottom": "10 ft above floor"}]
    r = design(runs=[{"id": "R", "type": "chilled water supply", "from": "A", "to": "B", "diameter": "12 in", "top": "36 in below ground", "path": path}]).runs[0]
    assert [p[2] for p in r.points()] == pytest.approx([-42 * 0.0254, -42 * 0.0254, 10.5 * FT])


def test_a_design_is_from_a_discipline_in_the_template():
    with pytest.raises(ValueError, match="test.yaml: 'plumbing' is not a discipline in the template"):
        design(discipline="plumbing")
    with pytest.raises(ValueError, match="not_needed: 'busway' is not something mechanical sends"):
        design(not_needed={"busway": "none here"})


def test_a_sent_schedule_has_the_templates_columns():
    row = {"panel": "P1", "circuit": 1, "serves": "CH-1", "breaker": "400 A", "poles": 3, "voltage": "480 V", "load": "600 kW"}
    panel = lambda r: design(discipline="electrical", schedules={"panel": [r]})
    assert panel(row).schedules["panel"][0]["load"] == 600
    for bad, why in (({"load": None}, "still needed: load"), ({"amps": 3}, "'amps' is not one of its columns"), ({"poles": 1.5}, "whole number")):
        with pytest.raises(ValueError, match="panel schedule: row 1: .*" + why):
            panel(row | bad)
    with pytest.raises(ValueError, match="not a schedule mechanical sends"):
        design(schedules={"panel": [row]})


def test_a_folder_with_no_designs(tmp_path):
    assert load_designs(tmp_path / "nowhere") == {} and found() == {}


# ---------------------------------------------------------------- joining them

def test_the_sample_designs_have_the_problems_planted_in_them():
    samples = load_designs(SAMPLES)
    assert list(samples) == ["electrical.yaml", "mechanical.yaml"]
    model = Joined(samples.values(), sample_graph())
    clash, shallow, unfed = (f for f in model.findings() if f.ids != (RACKS,))
    assert (clash.check, clash.ids, clash.disciplines) == ("clash", ("DB-1", "CHWS-1"), ("electrical", "mechanical"))
    assert 'by 8"' in clash.message                                                     # the bank's bottom at 50 in, the pipe's top at 42
    assert clash.at[:2] == pytest.approx((-30 * FT, 60 * FT))
    assert shallow.message == "DB-1 (duct bank) has 2'-6\" of cover; it needs 3'-0\""
    assert unfed.message == "CH-1 (chiller) needs 600 kW of power and nothing brings it any"


def test_fixing_the_samples_clears_them():
    m, data = load_designs(SAMPLES)["mechanical.yaml"], read_yaml(SAMPLES / "electrical.yaml")
    transformer, bank = data["items"], data["runs"][0]
    feed = run("DB-2", ((-33.5 * FT, 90 * FT, -1.4), (-54 * FT, 90 * FT, -1.4), (-54 * FT, 80 * FT, -1.4)), [0.5, 0.5], "duct bank",
               "TX-1", "CH-1", carries={"power": 600})
    fixed = design(transformer, [bank | {"top": "70 in below ground", "carries": {"power": 1900}}, feed], discipline="electrical")
    assert found(fixed, m, g=sample_graph()) == {}


def test_the_same_id_twice_is_refused():
    with pytest.raises(ValueError, match="P-1 is in the mechanical design and again in the electrical one"):
        Joined([design([item()]), design([item(kind="panel")], discipline="electrical")])


def test_too_many_entries_are_refused(monkeypatch):
    monkeypatch.setattr("coordination.MOST", 2)
    with pytest.raises(ValueError, match="the most is 2"):
        Joined([design([item(f"P-{i}", (3 * i, 0, 0)) for i in range(3)])])


def test_buried_runs_keep_a_duct_banks_distance_and_pipes_only_have_to_miss():
    bank = design(runs=[run("DB", kind="duct bank", size=[0.6, 0.5], path=((0, 0, -2), (10, 0, -2)))], discipline="electrical")
    pipes = lambda y: design(runs=[run("S", ((0, y, -2), (10, y, -2)))])
    assert found(bank, pipes(0.3 + 0.15 + 12 * 0.0254)) == {}                           # exactly 12 in
    assert found(bank, pipes(0.3 + 0.15 + 0.2)) == {"too close": ["DB (duct bank) is 0.20 m from S (chilled water supply); "
                                                                  "a buried duct bank needs 0.30 m"]}
    pair = [run("S", ((0, 0, -2), (10, 0, -2))), run("T", ((0, 0.35, -2), (10, 0.35, -2)), kind="chilled water return")]
    assert found(design(runs=pair)) == {}


def test_working_space_is_kept_above_ground_and_pipes_may_pass_below():
    pump = item(clearance=1)
    near_it = item("P-2", (1.5, 0, 0), kind="chiller")
    assert found(design([pump, near_it])) == {"too close": ["P-1 (pump) is 0.50 m from P-2 (chiller); P-1 needs 1.00 m"]}
    assert found(design([pump], [run(path=((-5, 0.5, -0.5), (5, 0.5, -0.5)))])) == {}
    assert "clash" in found(design([pump], [run(path=((-5, 0.5, 0.5), (5, 0.5, 0.5)))]))


def test_a_run_may_touch_what_it_connects():
    pump = item(needs={"cooling": 5})
    into = run(path=((-5, 0.5, 0.5), (0.5, 0.5, 0.5)), end="P-1", carries={"cooling": 5})
    assert found(design([pump], [into])) == {}
    branch = run("R-2", ((-3, 0.5, 0.5), (-3, 5, 0.5)), start="R-1", end="P-1")
    assert found(design([pump], [into, branch])) == {}                                  # a branch leaves the run it starts from


def test_supply_adds_up_over_several_runs():
    pump = design([item(needs={"power": 100})])
    source = item("G", (20, 0, 0), kind="generator", gives={"power": 90})
    feeds = lambda *kw: [run(f"F-{i}", ((20, i, 2), (1, i, 2)), 0.1, "conduit", "G", "P-1", carries={"power": k}) for i, k in enumerate(kw)]
    assert found(pump, design([source], feeds(40, 40), "electrical")) == {"not supplied": ["P-1 (pump) needs 100 kW of power and gets 80 kW"]}
    assert found(pump, design([source], feeds(50, 50), "electrical")) == {"overloaded": ["G (generator) gives 90 kW of power and 100 kW is drawn from it"]}


def test_runs_and_items_name_real_places():
    g = sample_graph()
    lost = design([item(at=(-9, 0, 0), room="boiler_room")], [run(start="outside_x0", end="CH-9", path=((-9, 3, -2), (-5, 3, -2)))])
    assert found(lost, g=g) == {"no such end": ["P-1 (pump) stands in 'boiler_room', which is not a room or a yard",
                                                "R-1 (chilled water supply) ends at 'CH-9', which no design has"]}


def test_equipment_stands_inside_its_room():
    g = sample_graph()
    x, y = g.get("electrical_x_m"), g.get("electrical_y_m")
    inside = lambda dx: design([item("SG", (x + dx, y + 1, 0), kind="switchgear", room="electrical")], discipline="electrical")
    assert found(inside(0), g=g) == {}
    assert found(inside(-0.5), g=g) == {"outside its room": ["SG (switchgear) reaches 1'-7 5/8\" outside Electrical"]}
    g.set("clear_height_m", 0.5)
    assert "outside its room" in found(inside(0), g=g)                                  # too tall for it now


def test_a_pipe_through_the_footing_is_a_clash():
    g = sample_graph()
    pipe = lambda z: design(runs=[run(path=((-3, 10, z), (3, 10, z)), start="outside_x0", end="outside_x0")])
    clash, = (f for f in Joined([pipe(-0.5)], g).findings() if f.ids != (RACKS,))
    assert clash.check == "clash" and clash.disciplines == ("mechanical", "structural") and "the building's footing" in clash.message
    assert found(pipe(-g.get("footing_depth_m") - 0.2), g=g) == {}


def test_the_projects_own_distance_is_the_one_checked():
    given = {"project": "P", "source": "test", "it_load": 10000, "location": "here", "future": {"design_for_it": False}}
    bank = design(runs=[run("DB", ((0, 0, -1.3), (9, 0, -1.3)), [0.6, 0.6], "duct bank")], discipline="electrical")      # 1.0 m of cover
    template = load_project().template
    ours = Project(given | {"changes": [{"name": "duct_bank_cover", "value": "42 in", "reason": "client standard"}]}, template)
    assert Joined([bank], project=Project(given, template)).findings() == []
    shallow, = Joined([bank], project=ours).findings()
    assert shallow.check == "too shallow" and "needs 1.07 m" in shallow.message
