"""The stand-in engines: their rules, what they send, and how a change upstream works through them."""
import subprocess
import sys
from copy import deepcopy
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml

import engines
import solids
from coordination import BIGGEST, Joined, parse_design, read_design
from engines import design_text, electrical, mechanical, run
from engines.common import EngineRules, sizing
from engines.pump_room import jog
from engines.piping import Stand, _steps, aisle_for, buried, moved, two_rows
from graph_engine import evaluate
from project import Project, load_schedules, load_template
from sample_design import drawn, sample_graph, studio_page
from site_plan import SitePlan, load_site
from test_site import SITE
from standards import load_drawing
from symbols import SYMBOLS, name_box, symbol
from units import check_formula_units, read_yaml
from view import in_words, scene
from workflow import Workflow, inputs_text, report, schedule_rows

ROOT = Path(__file__).parent.parent
GIVEN = {"changes": [{"name": "most_loaded", "value": 1, "reason": "the frozen building's rooms are for units at their full rating"}], "future": {"design_for_it": False}, "project": "Test hall", "source": "the client", "it_load": 10000, "location": "here",
         "equipment": {"chiller": "TCAA220", "dry_cooler": "LVZ140", "generator": "20V4000 DS2800", "transformer": "Prolec GE 2500",
                       "switchgear": "LV 4000 A", "ups": "MegaFlex 1200", "pump": "1500 gpm"}}
RULES = EngineRules.model_validate(read_yaml(mechanical.RULES))
READ = {"air_load_kw": (3000, "kW", "t"), "liquid_load_kw": (7000, "kW", "t"), "electrical_heat_kw": (500, "kW", "t"), "spares": (1, "pieces", "t")}


def this(**more):
    """A project of our own, whatever project.yaml says today."""
    return Project(GIVEN | more, load_template())


def big_site(change=lambda site: None):
    """A site layout with yards big enough for the equipment, as plain data."""
    data = deepcopy(SITE)
    data["yards"][0] |= {"length": "144 ft", "width": "110 ft"}
    data["yards"][1] |= {"length": "130 ft", "width": "100 ft"}
    data["routes"][1]["side_by_side"] += ["warm water supply", "warm water return"]
    data["routes"][1] |= {"to": "high_bay", "enters": "outside_y0"}      # the frozen mechanical room is too small for the pumps
    data["routes"][1]["assumed_width"] = "12 in"
    data["routes"][1]["working_space"] = "12 in"
    change(data)
    return data


WIDER = {"mechanical_length_m": 12.0}                # makes the high bay longer too: the frozen one is short of wall for the pumps


def building(tmp_path, change=lambda site: None, **inputs):
    """The frozen building on that site."""
    path = tmp_path / "site.yaml"
    path.write_text(yaml.safe_dump(big_site(change)), encoding="utf-8")
    g = sample_graph()
    for name, value in (WIDER | inputs).items():
        g.set(name, value)
    g.site = load_site(path, g.layout.rooms, load_template())
    return g


def alone(project, g, sent=()):
    """The mechanical stand-in's design with no electrical stand-in to read from, and any that were sent."""
    with patch.object(engines, "ENGINES", {"mechanical": mechanical.design}):
        return run(project, g, sent)


def kinds(design):
    """{kind: how many} of a design's items."""
    out = {}
    for i in design.items:
        out[i.type] = out.get(i.type, 0) + 1
    return out


@pytest.mark.parametrize("ex", [pytest.param(e, id=f"{n}-{e.node}") for n, e in enumerate(RULES.examples, 1)])
def test_worked_example(ex):
    node = sizing(mechanical.RULES, "mechanical", READ).nodes[ex.node]
    assert set(ex.given) == set(node.deps)
    assert evaluate(node.formula, ex.given) == pytest.approx(ex.expect, rel=ex.rel), ex.note


def test_the_rules_are_whole():
    assert {c.name for c in RULES.calculations} == {e.node for e in RULES.examples}
    assert check_formula_units(sizing(mechanical.RULES, "mechanical", READ)) == []


def test_loops_with_a_spare_of_each_kind(tmp_path):
    g = building(tmp_path)
    m, = alone(this(), g)
    assert kinds(m) == {"dry cooler": 5, "chiller": 5, "pump": 7, "pump drive": 7, "cdu": 7} and "not for design" in m.source
    assert [r.id for r in m.runs if r.route] == ["CHWS-1", "CHWR-1", "CHWS-2", "CHWR-2", "WWS-1", "WWR-1"] and {r.route for r in m.runs} == {"water", None}
    by = {r.id: r for r in m.runs}
    assert by["CHWS-1"].carries.cooling == by["CHWS-2"].carries.cooling == 1750 and by["WWS-1"].carries.cooling == 7000                      # air + electrical, and liquid
    assert by["WWS-1"].assumption.startswith("12 in") and by["CHWS-1"].assumption.startswith("6 in")


def test_everything_stands_in_the_yard_the_architect_gave_whichever_side_it_is(tmp_path):
    yards = {"outside_y0": "electrical", "outside_x0": "data_hall", "outside_x1": "mechanical", "outside_y1": "data_hall"}
    for side, room in yards.items():
        def move(d):
            d["yards"][1] = {k: v for k, v in d["yards"][1].items() if k not in ("next_to", "toward", "apart")} | {"side": side, "beside": room}
            d["yards"].pop(0), d["routes"].pop(0)
            d["routes"][0]["enters"] = "outside_x1" if side[8] == "y" else side if side == "outside_x1" else "outside_y0"
            d["routes"][0]["to"] = "mechanical" if d["routes"][0]["enters"] == "outside_x1" else "high_bay"
        g = building(tmp_path, move)
        m, = alone(this(), g)
        found = [f for f in Joined([m], g, this()).findings() if f.check == "outside its yard"]
        assert found == [], (side, found)
        units = [i.size for i in m.items if i.type in ("dry cooler", "chiller")]
        assert all((s.width > s.length) == (side[8] == "x") for s in units), side                          # across an aisle that points at the building


def test_more_load_outgrows_the_yard_and_the_room(tmp_path):
    g = building(tmp_path, it_load_kw=20000)
    project = this(it_load="20 MW")
    m, = alone(project, g)
    assert kinds(m)["dry cooler"] == 8
    checks = {f.check for f in Joined([m], g, project).findings()}
    assert "outside its yard" in checks and "outside its room" in checks


def test_nothing_to_cool_needs_no_equipment(tmp_path):
    m, = alone(this(), building(tmp_path, liquid_cooled_share=0.0))
    assert "dry cooler" not in kinds(m) and [r.id for r in m.runs if r.route] == [f"CHW{way}-{n}" for n in range(1, 5) for way in "SR"]        # 11 chillers and a spare, 3 to a loop


@pytest.mark.parametrize("load, share", [(4, 0.0), (8, 0.0), (10, 0.0), (10, 0.1), (10, 0.5), (10, 0.7), (10, 1.0), (12, 0.0)])
def test_supply_and_return_go_in_as_pairs_and_no_loop_passes_another(tmp_path, load, share):
    g, project = building(tmp_path, deeper, liquid_cooled_share=share, it_load_kw=load * 1000), this(it_load=f"{load} MW")
    m, = alone(project, g)
    model = Joined([m], g, project)
    mains = sorted((model.points[r.id][-1][0], r.id) for r in m.runs if r.route)
    pairs = [{key[4 if key[0] == "C" else 3:] + key[0] for _, key in mains[n:n + 2]} for n in range(0, len(mains), 2)]
    assert all(len(p) == 1 for p in pairs)                                                                  # the same loop's
    loop_of = lambda key: (key.startswith("C"), key.split("-")[1])
    legs = [(loop_of(r.id), min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1]))
            for r in m.runs if r.route or r.id.endswith("-H") or r.id.count("-") > 2 for p, q in zip(model.points[r.id], model.points[r.id][1:])]      # the yard's
    assert not [1 for n, (a, *p) in enumerate(legs) for b, *q in legs[:n] if a != b and p[0] <= q[1] and q[0] <= p[1] and p[2] <= q[3] and q[2] <= p[3]]


@pytest.mark.parametrize("share", [0.0, 0.7])
def test_every_branch_lies_flat_to_its_long_run_and_the_returns_are_deeper(tmp_path, share):
    g = building(tmp_path, deeper, liquid_cooled_share=share)
    m, = alone(this(), g)
    model = Joined([m], g, this())
    levels, out = {}, {}
    for r in (r for r in m.runs if r.id.endswith("-H")):
        level, = {round(p[2], 4) for p in model.points[r.id]} | {round(model.points[r.id[:-2]][0][2], 4)}      # one level, all the way to the building
        levels.setdefault(r.type.split()[-1], []).append((level - r.diameter / 2, level + r.diameter / 2))
        branches = [b for b in m.runs if r.id in (b.start, b.end) and b.id.startswith(r.id[:-1]) and b is not r]
        for b in branches:
            path = model.points[b.id] if b.end == r.id else model.points[b.id][::-1]
            assert [round(z, 4) for *_, z in path[2:]] == [level, level] and len(path) == 4                     # down, then flat
            out.setdefault(b.start if b.end == r.id else b.end, {})[r.type.split()[-1]] = -path[0][1]
        assert sum(b.note.startswith("90") for b in branches) == 1 and all(b.note.startswith(("90", "tee")) for b in branches)
    assert out and all(d["return"] > d["supply"] for d in out.values())                                     # each unit's return is the farther from the building
    assert min(low for low, _ in levels["supply"]) - max(high for _, high in levels["return"]) == pytest.approx(6 * 0.0254, abs=1e-3)


def test_pipes_lie_in_a_route_in_the_order_they_are_sent(tmp_path):
    g = building(tmp_path)
    m, = alone(this(), g)
    last = m.model_copy(update={"runs": m.runs[::-1]})
    order = lambda d: [key for _, key in sorted((Joined([d], g, this()).points[r.id][-1][0], r.id) for r in d.runs if r.route)]
    assert order(m) == order(last)[::-1] and len(order(m)) == 6


def test_one_kind_on_its_own_stands_in_both_rows(tmp_path):
    g = building(tmp_path, deeper, liquid_cooled_share=0.0)                                                  # all by air: no dry coolers
    m = alone(this(), g)[0]
    chillers = [i for i in m.items if i.type == "chiller"]
    assert len(chillers) == 12 and len({round(i.position.x, 3) for i in chillers}) == 2
    assert "outside its yard" not in {f.check for f in Joined([m], g, this()).findings()}


def deeper(d):
    """A yard that holds six units side by side, away from the building."""
    d["yards"][1] |= {"width": "130 ft"}


ROOMY = {"start": 0, "long": 40, "deep": 30, "clear": 3, "first": 3, "target": 20, "aisle": 6, "gap": 2}
LONG, SHORT = (10, 2), (8, 2)


def rows(*kinds, **more):
    """Units set out in two rows: ([kinds in the first row], [in the second], the aisle's middle)."""
    units, middle = two_rows(**ROOMY | more, kinds=list(kinds))
    return [u.kind for u in units if u.row == 0], [u.kind for u in units if u.row == 1], middle


def test_each_kind_has_a_side_of_the_aisle():
    assert rows((3, *LONG), (2, *SHORT)) == ([0, 0, 0], [1, 1], 20)                                          # there is room either way round
    assert rows((3, *LONG), (2, *SHORT), target=5) == ([1, 1], [0, 0, 0], 14)                                # the shorter ones let the aisle come nearer
    assert rows((5, *LONG), (0, *SHORT))[:2] == ([0, 0, 0], [0, 0]) and rows((0, *LONG), (4, *SHORT))[:2] == ([1, 1], [1, 1])


def test_what_one_side_does_not_hold_goes_to_the_other_or_out_of_the_yard():
    assert rows((8, *LONG), (2, *SHORT))[:2] == ([0] * 6, [1, 1, 0, 0])                                      # six to a side
    assert rows((9, *LONG), (6, *SHORT))[:2] == ([0] * 9, [1] * 6)
    units, _ = two_rows(**ROOMY, kinds=[(9, *LONG), (6, *SHORT)])
    assert max(u.w + u.wide for u in units) > 30                                                            # the checks name those


def test_units_are_numbered_out_along_one_row_and_back_along_the_other():
    units, _ = two_rows(**ROOMY, kinds=[(5, *LONG), (0, *SHORT)])
    along = lambda row: [u.number for u in sorted(units, key=lambda u: u.w) if u.row == row]
    assert (along(0), along(1)) == ([1, 2, 3], [5, 4])


def test_the_units_face_the_aisle_and_nothing_stands_in_it():
    units, middle = two_rows(**ROOMY, kinds=[(3, *LONG), (3, *SHORT)])
    assert all(u.face() == pytest.approx(middle - 3 if u.row == 0 else middle + 3) for u in units)
    assert all(u.u >= 3 and u.u + u.long <= 37 and u.w >= 3 for u in units)


def test_pipes_step_sideways_in_an_order_that_keeps_them_apart():
    right = _steps([1, 2, 3], [2.5, 3.5, 4.5], 0.5)
    left = _steps([2.5, 3.5, 4.5], [1, 2, 3], 0.5)
    assert right[2] < right[1] < right[0] and left[0] < left[1] < left[2]
    assert _steps([1, 2], [1, 2], 0.5) == [None, None]


def test_branches_pass_between_one_another():
    units, middle = two_rows(**ROOMY, kinds=[(3, 10, 2.3), (3, 8, 2.3)])
    stands = {f"{u.kind}{u.number}": u for u in units}
    laid = buried(stands, [(middle, 6)], [18.5, 19.5, 20.5, 21.5], [((0, 1), ("11", "12", "13"), 0), ((2, 3), ("01", "02", "03"), 0)], 0.3, 0.6, 0.15)
    places = sorted(w for pair in laid for _, _, _, branches in pair for w in branches.values())
    assert len(places) == 12 and min(b - a for a, b in zip(places, places[1:])) >= 0.45 - 1e-6
    assert all(stands[key].w < w < stands[key].w + 2.3 for pair in laid for _, _, _, branches in pair for key, w in branches.items())
    lanes = sorted(lane for pair in laid for lane, *_ in pair)
    assert lanes == [18.5, 19.5, 20.5, 21.5] and all(step is None for pair in laid for _, step, _, _ in pair)      # straight in


def test_pipes_step_sideways_only_when_the_aisle_cannot_line_up():
    assert moved(20, 6, [19, 20, 21], 0.3, 0.6, 0.15) == 0
    assert moved(20, 6, [21, 22, 23], 0.3, 0.6, 0.15) == pytest.approx(-1.05)                                # just enough
    assert aisle_for(4, 0.3, 0.6, 0.15) == pytest.approx(5.8)
    laid = buried({"01": Stand(0, 1, 0, 7, 3, 10, 2.3)}, [(20, 6)], [21.5, 23], [((0, 1), ("01",), 0)], 0.3, 0.6, 0.15)
    assert all(step is not None and lane < 22 for pair in laid for lane, step, _, _ in pair)


def test_the_pipes_go_straight_into_a_room_the_yard_is_beside(tmp_path):
    def beside(d):
        d["yards"][1] = {k: w for k, w in d["yards"][1].items() if k not in ("next_to", "toward", "apart")} | {"beside": "high_bay"}
        d["yards"].pop(0), d["routes"].pop(0)
    g = building(tmp_path, beside)
    m, = alone(this(), g)
    model = Joined([m], g, this())
    lines = {r.id: {round(p[0], 6) for p in model.points[r.id]} for r in m.runs if r.route or r.id.endswith("-H")}
    assert len(lines) == 12 and all(len(u) == 1 for u in lines.values()) and lines["CHWS-1"] == lines["CHWS-1-H"]


def test_a_route_keeps_no_place_for_pipes_that_are_not_coming(tmp_path):
    g = building(tmp_path, deeper, liquid_cooled_share=0.0)                                                  # no warm loop
    m, = alone(this(), g)
    model = Joined([m], g, this())
    mains = [(model.points[r.id][-1][0], r.wide / 2) for r in model.runs if r.route]
    middle = (min(x - half for x, half in mains) + max(x + half for x, half in mains)) / 2
    assert len(mains) == 8 and middle == pytest.approx(SitePlan(g).lands("water")[0])                         # centered, edge to edge, where the route comes up
    for r in m.runs:
        if r.route:                                  # every main meets its long run exactly, the last loop's smaller ones too
            assert model.points[r.id][0][0] == pytest.approx(next(model.points[h.id] for h in m.runs if h.id == f"{r.id}-H")[-1 if r.type.endswith("supply") else 0][0], abs=1e-4)
    assert not [f for f in model.findings() if f.check in ("doesn't reach", "clash") and "mechanical" in f.disciplines and f.ids[0][:3] == "CHW" and "P-" not in f.ids[0]]


@pytest.mark.parametrize("load, each, loops", [(4000, 2, 2), (8000, 2, 4), (11000, 3, 4), (14000, 4, 4)])
def test_loops_take_more_chillers_when_there_would_be_too_many(load, each, loops):
    v = sizing(mechanical.RULES, "mechanical", READ | {"air_load_kw": (load - 500, "kW", "t")}, {"chiller": "TCAA220"}).get
    assert (v("chillers_in_loop"), v("chilled_loops")) == (each, loops)


def test_dry_coolers_stand_on_both_sides_when_one_does_not_hold_them(tmp_path):
    def roomy(d):
        d["yards"][1] |= {"length": "120 ft", "width": "100 ft"}
    g, project = building(tmp_path, roomy, it_load_kw=13000, liquid_cooled_share=1.0), this(it_load="13 MW")
    m, = alone(project, g)
    coolers = [i for i in m.items if i.type == "dry cooler"]
    assert len(coolers) == 8 and len({round(i.position.x, 3) for i in coolers}) == 2
    assert "outside its yard" not in {f.check for f in Joined([m], g, project).findings()}


# ---------------------------------------------------------------- the pipes in the yard

def test_every_unit_is_piped_both_ways_underground(both):
    _, m, _, model = both
    assert [f.message for f in model.findings() if "mechanical" in f.disciplines and f.check != "not drawn"] == []      # the mains don't meet this hall, so its CDUs aren't piped
    ends = {(r.start, r.end) for r in m.runs}
    for i in m.items:
        if i.type in ("chiller", "dry cooler"):
            assert any(a == i.id for a, _ in ends) and any(b == i.id for _, b in ends), i.id
    for r in m.runs:
        if model.points[r.id][0][1] > 0 or model.points[r.id][-1][1] > 0 and not r.route:
            continue                                 # in the room
        level = [p[2] for p, q in zip(model.points[r.id], model.points[r.id][1:]) if abs(p[2] - q[2]) < 1e-6]
        assert max(p[2] for p in model.points[r.id]) < 1 and (r.route or all(z < -4 * 0.3048 or z == pytest.approx(3 * 0.3048) for z in level))
        assert ("valve" in r.note) == ("-CH-" in r.id or "-DC-" in r.id)


def test_each_loop_has_its_own_insulation(both):
    _, m, _, _ = both
    by = {r.id: r for r in m.runs}
    assert by["CHWS-1"].diameter == pytest.approx((6.625 + 4) * 0.0254) and "with its insulation" in by["CHWS-1"].assumption
    assert by["WWS-1"].diameter == pytest.approx(12.75 * 0.0254) and "not insulated" in by["WWS-1"].assumption


@pytest.mark.parametrize("start, share", [(-5, 1), (0.5, 0.5), (0, 0.35)])
def test_the_pipes_reach_the_data_hall_though_the_room_is_longer_than_the_wall_between(tmp_path, start, share):
    g = building(tmp_path)
    data = Workflow(this(), [], g).inputs("mechanical")
    rooms = data["inputs"]["rooms"]
    room = rooms["high_bay"]
    hall = rooms["data_hall"] = {"purpose": "racks", "x": room["x"] + max(start, 0) * room["length"] + min(start, 0), "y": room["y"] + room["width"] + 0.2, "length": share * room["length"] - min(start, 0),
                                 "width": 20, "height": room["height"]}      # behind only a part of the wall
    m = read_design(mechanical.design(data), "m")
    wall = {r.id: (r, r.points()[-1 if r.type.endswith("supply") else 0]) for r in m.runs if "data_hall" in (r.start, r.end)}
    assert len(wall) == sum(r.route is not None for r in m.runs) == 6                                        # one of each main
    assert all(hall["x"] < x - r.wide / 2 and x + r.wide / 2 < hall["x"] + hall["length"] and y > hall["y"] for r, (x, y, _) in wall.values())
    inside = [r for r in m.runs if not r.route and min(p[1] for p in r.points()) > 0]
    parts = {r.id: r.solids(r.points()) for r in inside}
    assert len(inside) == 3 + 5 * 3 - 3 + 14                                                                 # each loop's supply, its four shared pieces, and two for each pump
    for a, b in combinations(inside, 2):
        if not {a.start, a.end} & {b.id} and not {b.start, b.end} & {a.id}:
            assert min(solids.gap(p, q) for p in parts[a.id] for q in parts[b.id]) > -1e-3, (a.id, b.id)


def test_a_loops_pumps_share_a_pipe_and_each_has_a_drive(both):
    _, m, _, model = both
    ends = {r.id: (r.start, r.end) for r in m.runs}
    for main in ("CHWR-1", "CHWR-2", "WWR-1"):
        assert ends[f"{main}-F"] == (f"{main}-D", main) and ends[f"{main}-R"][1] == f"{main}-P"              # from the hall, through the pumps, out under the floor
    pumps = [i for i in m.items if i.type == "pump"]
    assert all(f"{p.id}-S" in ends and f"{p.id}-D" in ends for p in pumps)
    drives = {i.id: i for i in m.items if i.type == "pump drive"}
    assert set(drives) == {f"VFD-{p.id}" for p in pumps} and not any(d.needs.amounts() for d in drives.values())
    wall = max(p.position.y + p.size.width for p in pumps)
    assert {round(p.position.y + p.size.width, 6) for p in pumps} == {round(wall, 6)}                        # all along the inner wall
    crossing = [r.id for r in m.runs if any(p[2] > 1 and q[2] > 1 and min(p[1], q[1]) < pumps[0].position.y - 0.5 for p, q in zip(model.points[r.id], model.points[r.id][1:]))
                and model.points[r.id][0][1] > 0]
    assert set(crossing) == {"CHWS-1-R", "CHWS-2-R", "WWS-1-R"}                                              # only the supplies cross the room overhead


@pytest.mark.parametrize("to, end, expected", [
    (5.0, 9, []),                                    # in line already
    (7.0, 9, [(5.0, 1), (7.0, 3.0)]),                # two 45s, either way
    (3.0, 9, [(5.0, 1), (3.0, 3.0)]),
    (7.0, 2.5, [(5.0, 1.4), (7.0, 1.4)]),            # no room for them: two 90s
])
def test_a_jog_is_two_45s_where_there_is_room(to, end, expected):
    assert jog(5.0, 1, to, end, 0.4) == expected


def test_the_rooms_pipes_move_sideways_no_more_than_they_have_to(both):
    _, m, _, model = both
    for r in (r for r in m.runs if r.id.endswith(("-R", "-F")) and r.type.split()[-1] in ("supply", "return")):
        legs = [tuple(q - p for p, q in zip(a, b)) for a, b in zip(model.points[r.id], model.points[r.id][1:])]
        flat = [leg for leg in legs if abs(leg[2]) < 1e-6]
        aside = [leg for leg in flat if abs(leg[0]) > 1e-3]
        assert len(aside) <= 1 and all(abs(leg[0]) == pytest.approx(abs(leg[1])) for leg in aside)           # one move at most, at 45 degrees


def test_the_row_of_pumps_moves_so_the_returns_come_in_straight(tmp_path, monkeypatch):
    g = building(tmp_path)
    data = Workflow(this(), [], g).inputs("mechanical")
    room = data["inputs"]["rooms"]["high_bay"]
    middle = lambda d: sum(i.position.x + i.size.length / 2 for i in d.items if i.type == "pump") / 7
    before = read_design(mechanical.design(data), "m")
    data["inputs"]["rooms"]["data_hall"] = {"x": room["x"] - 5, "y": room["y"] + room["width"] + 0.2, "length": 5 + 0.5 * room["length"], "width": 20, "height": room["height"]}
    assert middle(read_design(mechanical.design(data), "m")) == middle(before)                              # not in front of the door there
    monkeypatch.setattr(mechanical, "door_fronts", lambda *_: [])
    after = read_design(mechanical.design(data), "m")
    assert middle(after) < middle(before) - 0.04                                                             # toward the part of the wall the hall is behind
    returns = [r.points() for r in after.runs if r.id.endswith("-R") and r.type.endswith("return")]
    assert len(returns) == 3 and all(len({round(p[0], 6) for p in points}) == 1 for points in returns)


def test_with_no_spares_a_loop_has_one_pump_and_nothing_to_share(tmp_path):
    project = this(changes=[{"name": "spares", "value": 0, "reason": "a test"}])
    g = building(tmp_path, liquid_cooled_share=0.5)
    m, = alone(project, g)
    model = Joined([m], g, project)
    ends = {r.id: (r.start, r.end) for r in m.runs}
    assert ends["CHWR-1-R"][1] == "CHWP-1" and ends["CHWR-1-F"] == ("CHWP-1", "CHWR-1") and "CHWR-1-P" not in ends
    assert [f.message for f in model.findings() if f.ids and f.ids[0] in ends] == []


def test_a_pipe_near_a_unit_is_let_off_only_when_it_is_the_units_own(both):
    _, m, _, model = both
    assert "CHWR-1-F" in model._piping("CHWP-1") and "CHWR-2-F" not in model._piping("CHWP-1") and "CHWR-1-F" not in model._piping("CH-1")


def test_losing_a_chiller_is_traced_to_its_loop(both):
    _, m, e, model = both
    cut = m.model_copy(update={"runs": [r for r in m.runs if r.id != "CHWS-2-CH-3"]})
    short = [f.message for f in Joined([cut, e], model.g, this()).findings() if f.check == "not supplied"]
    assert short == ["CHWS-2-H (chilled water supply) is to carry 1,702 kW of cooling and 851 kW is brought to it"]


def test_more_drawn_from_a_main_than_it_carries_is_named(both):
    _, m, e, model = both
    more = m.model_copy(update={"feeds": [f.model_copy(update={"cooling": f.cooling + 500}) if (f.start, f.end) == ("WWS-1", "CDU-1") else f for f in m.feeds]})
    assert [f.message for f in Joined([more, e], model.g, this()).findings() if "mechanical" in f.disciplines and f.check != "not drawn"] == ["WWS-1 (warm water supply) carries 7,000 kW of cooling and 7,500 kW is drawn from it"]


def test_the_pipe_schedule_has_every_pipe_with_its_length(both):
    _, m, _, model = both
    rows = {r["id"]: r for r in schedule_rows(load_schedules()["pipe"], model, m.schedules["pipe"])}
    assert set(rows) == {r.id for r in m.runs} and all(r["long"] > 0.5 and 0 < r["speed"] <= 2.5 for r in rows.values())
    assert rows["CHWS-1"]["size"] == "6 in" and rows["CHWS-1"]["flow"] == pytest.approx(1701.62 / 41860, abs=1e-6)
    assert rows["CHWS-1-CH-1"]["flow"] == pytest.approx(rows["CHWS-1"]["flow"] / 2, abs=1e-6)


@pytest.mark.parametrize("load, share", [(4000, 0.0), (7000, 0.5), (10000, 0.3), (12000, 0.5), (12500, 1.0)])
def test_the_yard_is_piped_at_other_loads(tmp_path, load, share):
    def bigger(d):
        d["yards"][1] |= {"width": "160 ft"}
    g, project = building(tmp_path, bigger, it_load_kw=load, liquid_cooled_share=share), this(it_load=load)
    m, = alone(project, g)
    yard = {i.id for i in m.items if i.room == "chillers"} | {r.id for r in m.runs if r.id.endswith("-H") or r.id.count("-") > 2}
    assert [f.message for f in Joined([m], g, project).findings() if f.ids and f.ids[0] in yard] == []


def test_it_uses_electricals_own_heat_once_it_has_come(tmp_path):
    g = building(tmp_path)
    assert alone(this(), g)[0].made_from.endswith("-assumed")
    ups = {"id": "UPS-1", "type": "ups", "room": "ups_battery", "position": {"x": g.get("ups_battery_x_m") + 1, "y": g.get("ups_battery_y_m") + 1},
           "size": {"length": 1, "width": 1, "height": 2}, "needs": {"cooling": "1.4 MW"}}
    electrical = read_design({"discipline": "electrical", "source": "test", "items": [ups]}, "e.yaml")
    sent, m = alone(this(), g, [electrical])
    assert sent is electrical and kinds(m)["chiller"] == 6 and "assumed" not in m.made_from     # 4,400 kW now, not 3,500


def test_a_design_that_was_sent_takes_the_stand_ins_place(tmp_path):
    own = read_design({"discipline": "mechanical", "source": "the engineer"}, "m.yaml")
    assert alone(this(), building(tmp_path), [own]) == [own]


def test_a_stand_in_waits_until_it_can_start():
    assert alone(this(), sample_graph()) == []                                                                 # no site layout yet


def test_no_route_or_no_pipe_says_so(tmp_path):
    m, = alone(this(), building(tmp_path, lambda d: d["routes"].pop()))
    assert m.problems == ["the site layout has no route for chilled water supply"] and not m.items
    with pytest.raises(ValueError, match="too much flow"):
        mechanical.pipe_for(5)


def test_engines_that_never_settle_are_stopped(tmp_path, monkeypatch):
    turn = iter(range(1000))
    unit = lambda kind: {"id": f"U-{next(turn)}", "type": kind, "position": {"x": 1, "y": 1}, "size": {"length": 1, "width": 1, "height": 1}, "needs": {"power": 1, "cooling": 1}}
    restless = lambda who, kind: lambda data: {"discipline": who, "source": "never the same twice", "items": [unit(kind)]}
    monkeypatch.setattr(engines, "ENGINES", {"mechanical": restless("mechanical", "chiller"), "electrical": restless("electrical", "ups")})
    with pytest.raises(ValueError, match="engines keep changing"):
        run(this(), building(tmp_path))


def test_the_file_it_writes_reads_back_the_same(tmp_path):
    g = building(tmp_path)
    data = mechanical.design(Workflow(this(), [], g).inputs("mechanical"))
    text = design_text(data)
    assert "&id" not in text and "not for design" in text.splitlines()[0]
    back, direct = read_design(yaml.safe_load(text), "back"), read_design(data, "direct")
    assert kinds(back) == kinds(direct) and back.items[0].corner() == pytest.approx(direct.items[0].corner(), abs=1e-4)


def test_power_is_waited_for_not_called_missing(tmp_path):
    g = building(tmp_path)
    m, = alone(this(), g)
    model = Joined([m], g, this())
    who, kind, n, kw = model.waiting()[0]
    assert (who, kind, n) == ("electrical", "power", 24)                                                 # the 7 CDUs too
    flow = 4 * 1750 / 41860 + 3 * 3500 / 41860                                                               # m³/s of all the pumps, the spares included
    assert kw == pytest.approx(7 * 13.5 + 5 * 42.2 + 5 * 250 + flow * 250 / 0.75, abs=0.1)
    assert "not supplied" not in {f.check for f in model.findings()}
    assert "## Waiting" in report(this(), [m], g)


def test_an_engine_works_from_its_inputs_file_alone(tmp_path):
    """As an outside one has to: the platform writes a file, the engine writes one back, and neither sees the other."""
    g = building(tmp_path)
    work = Workflow(this(), [], g)
    text = inputs_text(work.inputs("mechanical"))
    data = yaml.safe_load(text)
    assert data["version"] == work.code("mechanical") and data["inputs"]["electrical_equipment"] == {"assumed": {"cooling": 500}}
    from_file, = [read_design(mechanical.design(data), "m")]
    assert [i.id for i in from_file.items] == [i.id for i in alone(this(), g)[0].items]
    stands = {s.discipline: s for s in Workflow(this(), [from_file], g).standings()}
    assert stands["mechanical"].state == "up to date" and stands["mechanical"].assumes == ["electrical_equipment"]


def test_the_command_lines_pass_files_to_each_other(tmp_path):
    go = lambda *words: subprocess.run([sys.executable, *words], cwd=ROOT, capture_output=True, text=True)
    given, back = tmp_path / "in.yaml", tmp_path / "out.yaml"
    assert go("workflow.py", "--inputs", "mechanical", str(given)).returncode == 0
    done = go("-m", "engines", "mechanical", str(given), str(back))
    assert done.returncode == 0 and done.stderr == ""
    assert yaml.safe_load(back.read_text(encoding="utf-8"))["made_from"] == yaml.safe_load(given.read_text(encoding="utf-8"))["version"]
    assert "'plumbing' is not a discipline" in go("workflow.py", "--inputs", "plumbing").stderr
    assert "Say which engine" in go("-m", "engines", "mechanical").stderr
    assert "not an inputs file for mechanical" in go("-m", "engines", "mechanical", str(back)).stderr
    given.write_text("for: mechanical\ninputs: {}\n", encoding="utf-8")
    assert "has no 'site_layout'" in go("-m", "engines", "mechanical", str(given)).stderr


@pytest.mark.parametrize("data, why", [
    (b"x" * (BIGGEST + 1), "over 512 kB"), (b"a: &x [1]\nb: *x\n", "YAML anchors"), (b"a: [", "not a YAML file"), (b"\xff\xfe\x00", "not a YAML file"),
    pytest.param(b"[" * 5000, "not a YAML file", id="nested far too deeply"), (b"- 1\n", "not a design"), (b"!!python/object/apply:os.system ['x']", "not a YAML file"),
    (b"discipline: mechanical\nsource: t\nitems: [{id: P, type: pump, position: {x: 1.0e+300, y: 0}, size: {length: 1, width: 1, height: 1}}]", "can't read")])
def test_a_file_from_someone_else_cannot_do_harm(data, why):
    with pytest.raises(ValueError, match=why):
        parse_design(data, "sent.yaml")


def test_runs_with_far_too_many_points_are_refused(monkeypatch):
    monkeypatch.setattr("coordination.MOST", 2)
    long = {"id": "R", "type": "duct bank", "from": "a", "to": "b", "width": 1, "height": 1, "top": "3 ft below ground",
            "path": [{"x": n, "y": 0} for n in range(6)]}
    with pytest.raises(ValueError, match="more than 4 points"):
        Joined([read_design({"discipline": "electrical", "source": "t", "runs": [long]}, "e")], project=this())


# ---------------------------------------------------------------- the drawing

def test_the_drawing_shows_each_kind_in_its_disciplines_section(tmp_path):
    g = building(tmp_path)
    m, = alone(this(), g)
    s = scene(g, Joined([m], g, this()))
    layers = {l["name"]: l for l in s["layers"]}
    assert s["groups"][-1] == "Mechanical" and layers["pump"]["group"] == "Mechanical"
    assert [len(layers[n]["boxes"]) for n in ("dry_cooler", "chiller", "pump", "chilled_water_return")][:3] == [5, 5, 7]
    assert [n["label"] for n in layers["chiller"]["names"]] == [f"CH-{n}" for n in range(1, 6)] and layers["chiller"]["names"][0]["size"] == "1 MW"
    assert len(layers["routes"]["boxes"]) == 2                                                               # only the duct bank still waits
    assert not any(l["failed"] for l in s["layers"]) and len(layers["pump_drive"]["boxes"]) == 7
    back, runs = layers["chilled_water_return"], [r for r in m.runs if r.type == "chilled water return"]     # round: a cylinder for each leg
    assert back["boxes"] == [] and {t[0].split()[0] for t in back["tube_tips"]} == {r.id for r in runs} and {t[6] for t in back["tubes"]} == {round(r.diameter, 4) for r in runs}
    model = Joined([m], g, this())
    assert len(back["tubes"]) == len(back["tube_tips"]) == sum(len(model.points[r.id]) - 1 for r in runs)
    bends = [tuple(round(c, 4) for c in p) for r in runs for p in model.points[r.id][1:-1]]
    corner = {tuple(round(c, 4) for c in model.points[r.id][-1 if r.type.endswith("supply") else 0]) for r in runs if r.id.endswith("-H")}
    balls = {tuple(j[:3]) for j in back["joints"]}
    assert set(bends) <= balls and corner <= balls                                                           # and where one pipe meets the end of another
    assert "chiller" not in {l["name"] for l in scene(g)["layers"]}


def test_hovering_says_what_a_unit_is_and_what_is_wrong_with_it(tmp_path):
    g, project = building(tmp_path, it_load_kw=20000), this(it_load="20 MW")
    model = Joined(alone(project, g), g, project)
    layers = {l["name"]: l for l in scene(g, model)["layers"]}
    assert all(len(l["tips"]) == len(l["boxes"]) for l in layers.values() if "tips" in l)
    tips = {t[0].split()[0]: t for l in layers.values() for t in [*l.get("tips", []), *l.get("tube_tips", [])]}
    assert tips["CH-1"][0] == "CH-1 (chiller, Trane TCAA220): gives 1 MW (284 tons) of cooling, needs 250 kW of power"
    assert tips["VFD-CHWP-1"][0] == "VFD-CHWP-1 (pump drive, 50 hp): drive for CHWP-1" and tips["CHWS-1"][0] == "CHWS-1 (chilled water supply)"
    spare = next(i.id for i in model.items if i.type == "chiller" and i.spare)
    assert tips[spare][0].startswith(f"{spare} (chiller, Trane TCAA220, spare)")
    wrong = {i for f in model.findings() for i in f.ids}
    assert {key for key, t in tips.items() if t[1]} == wrong & set(tips) and any("outside" in tips[key][1] for key in wrong if key in tips)


def test_labels_in_a_sentence_keep_their_initials():
    assert [in_words(x) for x in ("Pump drives (VFDs)", "UPS", "Chilled water supply")] == ["pump drives (VFDs)", "UPS", "chilled water supply"]


def test_what_does_not_fit_is_drawn_as_failing(tmp_path):
    g, project = building(tmp_path, it_load_kw=20000), this(it_load="20 MW")
    layers = {l["name"]: l for l in scene(g, Joined(alone(project, g), g, project))["layers"]}
    good, bad = layers["pump"], layers["pump_failing"]
    assert bad["color"] == load_drawing().fail.color and bad["label"] == "Pumps (fails check)" and not good["failed"] and not layers["warm_water_supply"]["failed"]
    assert len(good["boxes"]) + len(bad["boxes"]) == 13 and "WWP-5" in [n["label"] for n in bad["names"]]        # only the ones that don't fit


def test_every_kind_a_design_can_hold_has_a_style():
    kinds = {k for listed in load_template().made_of.values() for k in listed}
    assert kinds == set(load_drawing().equipment)


@pytest.mark.parametrize("kind", SYMBOLS)
@pytest.mark.parametrize("box", [(1, 2, 0, 8, 2, 3), (1, 2, 0, 2, 8, 3), (0, 0, 0, 1, 1, 1)])
def test_a_symbol_stays_on_top_of_its_unit_clear_of_the_name(kind, box):
    lines, (nx, ny, _, ndx, ndy, _) = symbol(kind, box), name_box(box)
    assert len(lines) > 10
    for x0, y0, z0, x1, y1, z1 in lines:
        for x, y in ((x0, y0), (x1, y1)):
            assert box[0] - 1e-9 <= x <= box[0] + box[3] + 1e-9 and box[1] - 1e-9 <= y <= box[1] + box[4] + 1e-9
            assert not (nx < x < nx + ndx - 1e-9 and ny < y < ny + ndy - 1e-9)
        assert z0 == z1 > box[2] + box[5]


def test_a_design_can_be_downloaded_and_sent_back(tmp_path):
    g = building(tmp_path)
    m, = alone(this(), g)
    again = read_design(yaml.safe_load(design_text(m.as_sent())), "downloaded.yaml")
    assert [i.id for i in again.items] == [i.id for i in m.items] and again.made_from == m.made_from
    assert [f for f in Joined([again], g, this()).findings() if f.check != "not drawn"] == []
    bank = {"id": "DB", "type": "duct bank", "from": "a", "to": "b", "width": 1, "height": 1, "top": "3 ft below ground",
            "path": [{"x": 0, "y": 0}, {"x": 1, "y": 0}]}
    e = read_design({"discipline": "electrical", "source": "t", "runs": [bank]}, "e")
    back = read_design(yaml.safe_load(design_text(e.as_sent())), "back")
    assert [c for p in back.runs[0].points() for c in p] == pytest.approx([c for p in e.runs[0].points() for c in p], abs=1e-5)


@pytest.fixture
def run_page(monkeypatch, tmp_path):
    """The studio page on a building with a site; a slow test, so --all runs it."""
    return studio_page(monkeypatch, tmp_path, site=big_site())


def test_the_studio_runs_the_stand_in_and_says_what_no_longer_fits(run_page):
    words = lambda: " ".join(e.value for e in [*run_page.markdown, *run_page.caption])
    assert "5 dry coolers, 5 chillers, 7 pumps" in words() and "7 generators" in words() and "11.8 MW running" in words() and "outside its yard" not in words()
    assert len(drawn(run_page, "chiller")) == 5
    run_page.slider(key="it_load_kw").set_value(20).run()
    assert not run_page.exception
    assert "8 dry coolers" in words() and "outside its yard" in words() and "more like it" in words()
    assert len(drawn(run_page, "dry_cooler")) + len(drawn(run_page, "dry_cooler_failing") or []) == 8 and drawn(run_page, "chiller_failing")


def test_a_design_uploaded_to_the_studio_takes_the_stand_ins_place(monkeypatch, tmp_path, run_page):
    import streamlit as st
    sent = {}
    monkeypatch.setattr(st, "file_uploader", lambda label, key=None, **options: sent.get(key))
    words = lambda: " ".join(e.value for e in [*run_page.markdown, *run_page.caption, *run_page.error, *run_page.warning])
    upload = lambda text: SimpleNamespace(name="ours.yaml", getvalue=text.encode)
    (tmp_path / "again").mkdir()
    m, = alone(this(), building(tmp_path / "again"))
    old = m.as_sent() | {"source": "Their own engine", "made_from": "v" + "-".join(["000000"] * 6) + "-assumed"}
    sent["upload:mechanical"] = upload(design_text(old))
    run_page.run()
    assert not run_page.exception
    assert "In use: Their own engine" in words() and "Out of date" in words() and "rack_layout has changed" in words()
    assert "Mechanical stand-in engine" not in words() and "All checks pass" not in words()
    sent["upload:mechanical"] = upload(design_text(old | {"discipline": "electrical", "items": [], "runs": [], "schedules": {}}))
    run_page.run()
    assert "this is a design from electrical, not mechanical" in words() and "Mechanical stand-in engine" in words()        # back to the stand-in


# ---------------------------------------------------------------- electrical, and the two together

ELECTRICAL = EngineRules.model_validate(read_yaml(electrical.RULES))
LOADS = {"it_load_kw": (10000, "kW", "t"), "kept_kw": (81, "kW", "t"), "spares": (1, "pieces", "t"), "utility_v": (14400, "V", "t"), "battery_time": (5, "", "t"), "most_loaded": (0.8, "", "t"), "mechanical_kw": (1255, "kW", "t")}


@pytest.mark.parametrize("ex", [pytest.param(e, id=f"{n}-{e.node}") for n, e in enumerate(ELECTRICAL.examples, 1)])
def test_electrical_worked_example(ex):
    node = sizing(electrical.RULES, "electrical", LOADS).nodes[ex.node]
    assert set(ex.given) == set(node.deps)
    assert evaluate(node.formula, ex.given) == pytest.approx(ex.expect, rel=ex.rel), ex.note


def test_the_electrical_rules_are_whole():
    assert {c.name for c in ELECTRICAL.calculations} == {e.node for e in ELECTRICAL.examples}
    assert check_formula_units(sizing(electrical.RULES, "electrical", LOADS)) == []


@pytest.fixture
def both(tmp_path):
    """The frozen building with both stand-ins' designs: (its Graph, mechanical, electrical, the Joined model)."""
    g = building(tmp_path)
    m, e = run(this(), g)
    return g, m, e, Joined([m, e], g, this())


def test_power_comes_in_blocks_with_a_spare(both):
    _, _, e, _ = both
    assert kinds(e) == {"switchgear": 6, "transformer": 6, "generator": 6, "ups": 12, "battery": 12, "battery disconnect": 12, "panel": 6}
    assert {i.id for i in e.items if i.spare} == {"SG-6", "TX-6", "GEN-6", "DB-6", "UPS-11", "UPS-12", "BAT-11", "BAT-12", "DS-11", "DS-12"}
    assert e.assumption == "11.8 MW running; 475 A from the utility at 14.4 kV" and "not for design" in e.source


def test_the_two_engines_settle_on_each_others_results(both):
    g, m, e, _ = both
    states = {s.discipline: (s.state, s.assumes) for s in Workflow(this(), [m, e], g).standings()}
    assert states["mechanical"] == states["electrical"] == ("up to date", [])
    heat = sum(i.needs.cooling or 0 for i in e.items if not i.spare)
    assert heat == pytest.approx(0.04 * (10000 + 6 * 13.5))                      # the UPS units' losses, on the racks and the CDUs
    assert next(r for r in m.runs if r.id == "CHWS-1").carries.cooling == pytest.approx((3000 + heat) / 2)


def test_everything_that_needs_power_or_cooling_gets_it(both):
    _, m, e, model = both
    assert "not supplied" not in {f.check for f in model.findings()} and "overloaded" not in {f.check for f in model.findings()} and model.waiting() == []
    fed = {f.end for f in e.feeds}
    assert {i.id for i in m.items if i.type != "pump drive"} <= fed and "data_hall" in fed
    cut = e.model_copy(update={"feeds": [f for f in e.feeds if f.end != "CH-3"]})
    assert [f.message for f in Joined([m, cut], model.g, this()).findings() if f.check == "not supplied"] == [
        "CH-3 (chiller) needs 250 kW of power and nothing brings it any"]


def test_a_rounding_in_a_file_is_not_a_shortage(tmp_path):
    g = building(tmp_path, liquid_cooled_share=0.0)                                                          # 27.7778 kW of heat in each UPS
    m, e = run(this(), g)
    assert "not supplied" not in {f.check for f in Joined([m, e], g, this()).findings()}


def test_the_panel_schedule_lists_every_cooling_unit_once(both):
    _, m, e, _ = both
    rows = e.schedules["panel"]
    served = [r["serves"] for r in rows if r["serves"] != "lights and controls"]
    assert sorted(served) == sorted(i.id for i in m.items if i.type not in ("pump drive", "cdu"))                             # the CDUs are on the UPS units
    chiller = next(r for r in rows if r["serves"] == "CH-1")
    assert (chiller["breaker"], chiller["voltage"], chiller["load"]) == (450, 480, 250)                      # 334 A x 1.25 = 418


def test_the_duct_banks_lie_side_by_side_at_their_least_spacing(both):
    _, _, e, model = both
    banks = [model.solids[r.id] for r in e.runs if r.type == "duct bank"]
    assert len(banks) == 6
    for a, b in zip(banks, banks[1:]):
        assert min(solids.gap(p, q) for p in a for q in b) == pytest.approx(0.3048)


def test_a_seventh_block_breaks_what_the_architect_gave(tmp_path):
    g, project = building(tmp_path, lambda site: site["yards"][0].update(length="130 ft"), it_load_kw=11000), this(it_load="11 MW")
    m, e = run(project, g)
    messages = [f.message for f in Joined([m, e], g, project).findings()]
    assert kinds(e)["generator"] == 7
    assert any("GEN-1" in x and "Generator yard" in x for x in messages) and any("BANK-1 (duct bank) comes up" in x for x in messages)


def test_electrical_alone_works_from_the_assumed_cooling_power(tmp_path):
    g = building(tmp_path)
    with patch.object(engines, "ENGINES", {"electrical": electrical.design}):
        e, = run(this(), g)
    assert e.assumption.startswith("13.5 MW running") and {f.end for f in e.feeds} & {"CH-1"} == set()     # 30% assumed: 3,000 kW


def test_what_stops_the_electrical_engine_is_said(tmp_path):
    g = building(tmp_path, lambda d: d["routes"].pop(0))
    m, e = run(this(), g)
    assert e.problems == ["the site layout has no route for a duct bank"] and not e.items and m.items
    data = Workflow(this(), [], building(tmp_path)).inputs("electrical")
    del data["inputs"]["rooms"]["ups_battery"]
    assert "no room in the layout has the purpose ups" in electrical.design(data)["problems"][0]
    with pytest.raises(ValueError, match="no breaker"):
        electrical.breaker_for(9999)


def test_a_block_with_more_cooling_on_it_carries_fewer_racks():
    v = {"it_per_block_kw": 2000, "ups_loss_share": 0.04, "block_load_kw": 2500, "other_per_block_kw": 20, "ups_per_block": 2, "ups_most_kw": 1200}.get
    assert electrical.share_racks(v, [300, 300]) == [2000, 2000]                                               # alike when it fits: 2080 + 20 + 300
    shares = electrical.share_racks(v, [500, 200, 200])
    assert shares[0] == pytest.approx(1980 / 1.04) and sum(shares) == pytest.approx(6000)                     # 2500 - 20 - 500 = 1980 for its UPS units
    assert shares[1] == shares[2] and electrical.share_racks(v, [500, 500]) is None                           # nowhere for the rest to go


def test_nothing_is_loaded_past_the_projects_share(tmp_path):
    g, p = building(tmp_path), this(changes=[])
    m, e = run(p, g)
    drawn = lambda i: sum(f.power for f in e.feeds if f.start == i.id and f.power)
    loads = {i.id: drawn(i) / i.gives.power for i in e.items if i.type in ("generator", "transformer", "switchgear", "ups") and drawn(i)}
    assert len(loads) > 20 and max(loads.values()) <= 0.8 and "overloaded" not in {f.check for f in Joined([m, e], g, p).findings()}
    full = run(this(), g)                            # the same building, designed to the full ratings
    assert "and the project allows 80%" in " ".join(f.message for f in Joined(full, g, p).findings() if f.check == "overloaded")
    assert not [f for f in Joined(full, g, this()).findings() if f.check == "overloaded"]


def test_a_block_is_no_bigger_than_its_transformer(tmp_path):
    p = this(changes=[], equipment=GIVEN["equipment"] | {"generator": "C175-20"})                             # 4,000 kW behind 2,500 kVA
    e = run(p, building(tmp_path))[1]
    assert {i.gives.power for i in e.items if i.type == "transformer"} == {2500} and {i.gives.power for i in e.items if i.type == "generator"} == {4000}
    assert max(f.power for f in e.feeds if f.start.startswith("TX")) <= 2000


def test_batteries_are_no_help_without_cooling(tmp_path):
    g = building(tmp_path)
    def told(**given):
        """(what is wrong, what is still to settle) about the cooling when the utility is lost."""
        model = Joined(run(this(), g), g, this(**given))
        return [f.message for f in model.findings() if f.check == "no cooling"], [f.message for f in model.to_settle() if f.check == "no cooling"]
    wrong, unsettled = told(battery_for="generators")
    assert not wrong and "batteries carry the racks for 5 minutes, but 4 dry coolers, 4 chillers" in unsettled[0] and "(cooling_back) and" in unsettled[0]
    assert "what the battery time is for" in told()[1][0]
    assert told(battery_for="generators", cooling_back=1, racks_without_cooling=2) == ([], [])
    wrong, unsettled = told(battery_for="controlled shutdown", battery_time=10, racks_without_cooling=2)
    assert "no cooling for 5 minutes, and the racks can go 2 minutes without" in wrong[0] and not unsettled                 # the building's time, as the studio's slider has it
    m, e = run(this(), g)
    kept = [f.model_copy(update={"start": "UPS-1"}) if f.end[:2] in ("CH", "DC", "WW") else f for f in e.feeds]
    assert Joined([m, e.model_copy(update={"feeds": kept})], g, this()).to_settle()[1:] == []                 # all of it on batteries


def test_half_liquid_overloads_no_block(tmp_path):
    g, project = building(tmp_path, liquid_cooled_share=0.5), this()
    designs = run(project, g)
    assert not [f for f in Joined(designs, g, project).findings() if f.check in ("overloaded", "not supplied")]
    assert kinds(designs[1])["generator"] == 6


@pytest.mark.parametrize("feed, why", [({"from": "A", "to": "B"}, "give power or cooling"), ({"from": "A", "to": "B", "power": 1, "cooling": 1}, "give power or cooling")])
def test_a_feed_carries_one_thing(feed, why):
    with pytest.raises(ValueError, match=why):
        read_design({"discipline": "electrical", "source": "t", "feeds": [feed]}, "e")


def test_a_feed_to_nowhere_is_named(both):
    g, m, _, _ = both
    lost = read_design({"discipline": "electrical", "source": "t", "feeds": [{"from": "CHWS-1", "to": "XX-9", "power": 1}]}, "e")
    assert "CHWS-1 feeds XX-9, and no design has 'XX-9'" in [f.message for f in Joined([m, lost], g, this()).findings()]
