"""The stand-in engines: their rules, what they send, and how a change upstream works through them."""
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml

import engines
import solids
from coordination import BIGGEST, Joined, parse_design, read_design
from engines import design_text, electrical, mechanical, run
from engines.common import rows_that_fit, sizing
from engines.piping import _laid, yard_pipes
from graph_engine import evaluate
from project import Project, load_schedules, load_template
from rules import RuleFile
from sample_design import drawn, sample_graph, studio_page
from site_plan import load_site
from test_site import SITE
from standards import load_drawing
from symbols import SYMBOLS, name_box, symbol
from units import check_formula_units, read_yaml
from view import scene
from workflow import Workflow, inputs_text, report, schedule_rows

ROOT = Path(__file__).parent.parent
GIVEN = {"project": "Test hall", "source": "the client", "it_load": 10000, "location": "here"}
RULES = RuleFile.model_validate(read_yaml(mechanical.RULES))
READ = {"air_load_kw": (3000, "kW", "t"), "liquid_load_kw": (7000, "kW", "t"), "electrical_heat_kw": (500, "kW", "t"), "spares": (1, "pieces", "t")}


def this(**more):
    """A project of our own, whatever project.yaml says today."""
    return Project(GIVEN | more, load_template())


def big_site(change=lambda site: None):
    """A site layout with yards big enough for the equipment, as plain data."""
    data = deepcopy(SITE)
    data["yards"][0] |= {"length": "130 ft", "width": "110 ft"}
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
    assert kinds(m) == {"dry cooler": 5, "chiller": 5, "pump": 7} and "not for design" in m.source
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
        out = 0 if side[8] == "x" else 1
        middle = lambda kind: sum((i.position.x + i.size.length / 2, i.position.y + i.size.width / 2)[out] for i in m.items if i.type == kind)
        nearer = middle("dry cooler") - middle("chiller")
        assert nearer > 0 if side.endswith("0") else nearer < 0                                            # dry coolers nearest the building


def test_more_load_outgrows_the_yard_and_the_room(tmp_path):
    g = building(tmp_path, it_load_kw=20000)
    project = this(it_load="20 MW")
    m, = alone(project, g)
    assert kinds(m)["dry cooler"] == 8
    checks = {f.check for f in Joined([m], g, project).findings()}
    assert "outside its yard" in checks and "outside its room" in checks


def test_nothing_to_cool_needs_no_equipment(tmp_path):
    m, = alone(this(), building(tmp_path, liquid_cooled_share=0.0))
    assert "dry cooler" not in kinds(m) and [r.id for r in m.runs if r.route] == [f"CHW{way}-{n}" for n in range(1, 7) for way in "SR"]        # 11 chillers and a spare, 2 to a loop


def test_a_kind_too_long_for_one_row_takes_two_when_the_yard_is_deep_enough(tmp_path):
    g = building(tmp_path, liquid_cooled_share=0.0)                                                          # all by air: no dry coolers
    m = alone(this(), g)[0]
    chillers = [i for i in m.items if i.type == "chiller"]
    assert len(chillers) == 12 and len({round(i.position.y, 3) for i in chillers}) == 2 and [i.id for i in chillers][-1] == "CH-12"
    assert "outside its yard" not in {f.check for f in Joined([m], g, this()).findings()}


@pytest.mark.parametrize("kinds, rows", [
    ([(3, 8, 4), (0, 8, 4)], [(False, [0, 0, 0])]),                                                          # one row, and none of the other
    ([(9, 8, 4), (2, 8, 4)], [(False, [0] * 5), (False, [0] * 4), (False, [1, 1])]),                         # 3 rows of 8 m and 2 gaps: exactly 26 m deep
    ([(9, 8, 4), (9, 8, 4)], [(False, [0] * 7), (False, [0, 0] + [1] * 5), (False, [1] * 4)]),               # they share a row when separate ones are too deep
    ([(9, 13, 4), (2, 8, 4)], [(False, [0] * 7), (True, [0, 0]), (True, [1, 1])])])                          # and some turn sideways when that isn't enough
def test_units_are_arranged_to_fit_their_yard(kinds, rows):
    assert rows_that_fit(36, 26, tuple(kinds), 1) == rows


def test_when_no_way_fits_the_most_that_can_stand_inside(tmp_path):
    rows = rows_that_fit(36, 26, ((40, 8, 4), (0, 8, 4)), 1)
    assert [len(r) for _, r in rows][:3] == [7, 7, 7] and sum(len(r) for _, r in rows) == 40
    assert rows_that_fit(3, 26, ((1, 8, 4),), 1) == [(False, [0])]                                           # not even one fits


def test_all_liquid_at_12_5_mw_fits_the_yard_with_some_units_turned(tmp_path):
    def smaller(d):
        d["yards"][1] |= {"length": "112 ft", "width": "100 ft"}
    g, project = building(tmp_path, smaller, it_load_kw=12500, liquid_cooled_share=1.0), this(it_load="12.5 MW")
    m, e = run(project, g)
    units = [i for i in m.items if i.room == "chillers"]
    assert kinds(m)["dry cooler"] == 8 and kinds(m)["chiller"] == 2 and len({i.size.length > i.size.width for i in units}) == 2
    found = Joined([m, e], g, project).findings()
    assert not [f for f in found if f.check in ("outside its yard", "too close") and f.ids[0] in {i.id for i in units}]
    assert "overloaded" not in {f.check for f in found}                                                      # the spare block isn't given every spare unit


# ---------------------------------------------------------------- the pipes in the yard

def test_every_unit_is_piped_both_ways_and_nothing_is_in_the_way(both):
    _, m, _, model = both
    assert [f.message for f in model.findings() if "mechanical" in f.disciplines] == []
    ends = {(r.start, r.end) for r in m.runs}
    for i in m.items:
        if i.type in ("chiller", "dry cooler"):
            assert any(a == i.id for a, _ in ends) and any(b == i.id for _, b in ends), i.id
    low = min(min(p[2] for p in model.points[r.id][:-2]) for r in m.runs if "-CH-" in r.id and r.type.endswith("return"))
    assert low > 10 * 0.3048                                                                                 # overhead, until it comes down at its unit


def test_losing_a_chiller_is_traced_to_its_loop(both):
    _, m, e, model = both
    cut = m.model_copy(update={"runs": [r for r in m.runs if r.id != "CHWS-2-CH-3"]})
    short = [f.message for f in Joined([cut, e], model.g, this()).findings() if f.check == "not supplied"]
    assert short == ["CHWS-2-H1 (chilled water supply) is to carry 1,700 kW of cooling and 850 kW is brought to it"]


def test_more_drawn_from_a_main_than_it_carries_is_named(both):
    _, m, e, model = both
    more = m.model_copy(update={"feeds": [f.model_copy(update={"cooling": f.cooling + 500}) if f.start == "WWS-1" else f for f in m.feeds]})
    assert [f.message for f in Joined([more, e], model.g, this()).findings() if "mechanical" in f.disciplines] == ["WWS-1 (warm water supply) carries 7,000 kW of cooling and 7,500 kW is drawn from it"]


def test_the_pipe_schedule_has_every_pipe_with_its_length(both):
    _, m, _, model = both
    rows = {r["id"]: r for r in schedule_rows(load_schedules()["pipe"], model, m.schedules["pipe"])}
    assert set(rows) == {r.id for r in m.runs} and all(r["long"] > 0.5 and 0 < r["speed"] <= 2.5 for r in rows.values())
    assert rows["CHWS-1"]["size"] == "6 in" and rows["CHWS-1"]["flow"] == pytest.approx(1700 / 41860, abs=1e-6)
    assert rows["CHWS-1-CH-1"]["flow"] == pytest.approx(rows["CHWS-1"]["flow"] / 2, abs=1e-6)


@pytest.mark.parametrize("load, share", [(4000, 0.0), (7000, 0.5), (12000, 1.0)])
def test_the_yard_is_piped_at_other_loads(tmp_path, load, share):
    g, project = building(tmp_path, it_load_kw=load, liquid_cooled_share=share), this(it_load=load)
    m, = alone(project, g)
    yard = {i.id for i in m.items if i.room == "chillers"} | {r.id for r in m.runs}
    assert [f.message for f in Joined([m], g, project).findings() if f.ids[0] in yard and f.check != "outside its room"] == []


def test_pipes_find_a_free_way_and_say_so_when_there_is_none():
    row = tuple((f"U{n}", 4.0 * n + 1, 4.0 * n + 3, 4.0, 12.0) for n in range(4))
    (supply, back), = yard_pipes(row, (0.0, 17.0), (((8.0, 9.0), ("U0", "U1", "U2", "U3")),), 0.3, 0.5)
    for headers, branches in (supply, back):
        assert set(branches) == {"U0", "U1", "U2", "U3"} and headers[0][0] is None and all(p is not None for p, _ in headers[1:])
    assert _laid(row, (0.0, 17.0), (((8.0, 9.0), ("U0", "U3")),), 0.3, 0.5, (0,), (0, 1))[0] == 0
    close = tuple((k, a, b, 0.8, w1) for k, a, b, _, w1 in row)                                              # one lane in front, and six pipes
    many = tuple(((5.0 + n, 5.5 + n), ("U0", "U3")) for n in range(3))
    assert _laid(close, (0.0, 17.0), many, 0.3, 0.5, (0, 1, 2), (0, 1))[0] > 0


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
    with pytest.raises(ValueError, match="no route for chilled water supply"):
        alone(this(), building(tmp_path, lambda d: d["routes"].pop()))
    with pytest.raises(ValueError, match="needs more than one main"):
        mechanical.pipe_for(5)


def test_engines_that_never_settle_are_stopped(tmp_path, monkeypatch):
    turn = iter(range(1000))
    restless = lambda data: {"discipline": "mechanical", "source": f"try {next(turn)}"}
    monkeypatch.setattr(engines, "ENGINES", {"mechanical": restless})
    with pytest.raises(ValueError, match="mechanical engines keep changing"):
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
    assert (who, kind, n) == ("electrical", "power", 17)
    flow = 4 * 1750 / 41860 + 3 * 3500 / 41860                                                               # m³/s of all the pumps, the spares included
    assert kw == pytest.approx(5 * 40 + 5 * 250 + flow * 250 / 0.75, abs=0.1)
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
    s = scene(g, Joined(alone(this(), g), g, this()))
    layers = {l["name"]: l for l in s["layers"]}
    assert s["groups"][-1] == "Mechanical" and layers["pump"]["group"] == "Mechanical"
    assert [len(layers[n]["boxes"]) for n in ("dry_cooler", "chiller", "pump", "chilled_water_return")][:3] == [5, 5, 7]
    assert [n["label"] for n in layers["chiller"]["names"]] == [f"CH-{n}" for n in range(1, 6)] and layers["chiller"]["names"][0]["size"] == "1,000 kW"
    assert len(layers["routes"]["boxes"]) == 2                                                               # only the duct bank still waits
    assert not any(l["failed"] for l in s["layers"])
    assert "chiller" not in {l["name"] for l in scene(g)["layers"]}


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
    assert Joined([again], g, this()).findings() == []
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
    assert "5 dry coolers, 5 chillers, 7 pumps" in words() and "6 generators" in words() and "11,743 kW running" in words() and "outside its yard" not in words()
    assert len(drawn(run_page, "chiller")) == 5
    run_page.slider(key="it_load_kw").set_value(20000).run()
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

ELECTRICAL = RuleFile.model_validate(read_yaml(electrical.RULES))
LOADS = {"it_load_kw": (10000, "kW", "t"), "spares": (1, "pieces", "t"), "utility_v": (14400, "V", "t"), "mechanical_kw": (1255, "kW", "t")}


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
    assert kinds(e) == {"switchgear": 6, "transformer": 6, "generator": 6, "ups": 12, "battery": 12, "panel": 6}
    assert {i.id for i in e.items if i.spare} == {"SG-6", "TX-6", "GEN-6", "DB-6", "UPS-11", "UPS-12", "BAT-11", "BAT-12"}
    assert e.assumption == "11,743 kW running; 471 A from the utility at 14.4 kV" and "not for design" in e.source


def test_the_two_engines_settle_on_each_others_results(both):
    g, m, e, _ = both
    states = {s.discipline: (s.state, s.assumes) for s in Workflow(this(), [m, e], g).standings()}
    assert states["mechanical"] == states["electrical"] == ("up to date", [])
    heat = sum(i.needs.cooling or 0 for i in e.items if not i.spare)
    assert heat == pytest.approx(400) and next(r for r in m.runs if r.id == "CHWS-1").carries.cooling == pytest.approx((3000 + heat) / 2)


def test_everything_that_needs_power_or_cooling_gets_it(both):
    _, m, e, model = both
    assert "not supplied" not in {f.check for f in model.findings()} and "overloaded" not in {f.check for f in model.findings()} and model.waiting() == []
    fed = {f.end for f in e.feeds}
    assert {i.id for i in m.items} <= fed and "data_hall" in fed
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
    assert sorted(served) == sorted(i.id for i in m.items)
    chiller = next(r for r in rows if r["serves"] == "CH-1")
    assert (chiller["breaker"], chiller["voltage"], chiller["load"]) == (450, 480, 250)                      # 334 A x 1.25 = 418


def test_the_duct_banks_lie_side_by_side_at_their_least_spacing(both):
    _, _, e, model = both
    banks = [model.solids[r.id] for r in e.runs]
    assert len(banks) == 6
    for a, b in zip(banks, banks[1:]):
        assert min(solids.gap(p, q) for p in a for q in b) == pytest.approx(0.3048)


def test_a_seventh_block_breaks_what_the_architect_gave(tmp_path):
    g, project = building(tmp_path, it_load_kw=11000), this(it_load="11 MW")
    m, e = run(project, g)
    messages = [f.message for f in Joined([m, e], g, project).findings()]
    assert kinds(e)["generator"] == 7
    assert any("GEN-1" in x and "Generator yard" in x for x in messages) and any("BANK-1 (duct bank) comes up" in x for x in messages)


def test_electrical_alone_works_from_the_assumed_cooling_power(tmp_path):
    g = building(tmp_path)
    with patch.object(engines, "ENGINES", {"electrical": electrical.design}):
        e, = run(this(), g)
    assert e.assumption.startswith("13,500 kW running") and {f.end for f in e.feeds} & {"CH-1"} == set()     # 30% assumed: 3,000 kW


def test_what_stops_the_electrical_engine_is_said(tmp_path):
    g = building(tmp_path, lambda d: d["routes"].pop(0))
    with pytest.raises(ValueError, match="no route for a duct bank"):
        run(this(), g)
    data = Workflow(this(), [], building(tmp_path)).inputs("electrical")
    del data["inputs"]["rooms"]["ups_battery"]
    with pytest.raises(ValueError, match="no ups_battery room"):
        electrical.design(data)
    with pytest.raises(ValueError, match="no breaker"):
        electrical.breaker_for(9999)


@pytest.mark.parametrize("feed, why", [({"from": "A", "to": "B"}, "give power or cooling"), ({"from": "A", "to": "B", "power": 1, "cooling": 1}, "give power or cooling")])
def test_a_feed_carries_one_thing(feed, why):
    with pytest.raises(ValueError, match=why):
        read_design({"discipline": "electrical", "source": "t", "feeds": [feed]}, "e")


def test_a_feed_to_nowhere_is_named(both):
    g, m, _, _ = both
    lost = read_design({"discipline": "electrical", "source": "t", "feeds": [{"from": "CHWS-1", "to": "XX-9", "power": 1}]}, "e")
    assert "CHWS-1 feeds XX-9, and no design has 'XX-9'" in [f.message for f in Joined([m, lost], g, this()).findings()]
