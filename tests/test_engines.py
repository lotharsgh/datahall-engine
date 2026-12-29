"""The stand-in engines: their rules, what they send, and how a change upstream works through them."""
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import engines
from coordination import BIGGEST, Joined, parse_design, read_design
from engines import design_text, mechanical, run
from graph_engine import evaluate
from project import Project, load_template
from rules import RuleFile
from sample_design import drawn, sample_graph, studio_page
from site_plan import load_site
from test_site import SITE
from standards import load_drawing
from symbols import SYMBOLS, name_box, symbol
from units import check_formula_units, read_yaml
from view import scene
from workflow import Workflow, inputs_text, report

ROOT = Path(__file__).parent.parent
GIVEN = {"project": "Test hall", "source": "the client", "it_load": 10000, "location": "here"}
RULES = RuleFile.model_validate(read_yaml(mechanical.RULES))
READ = {"air_load_kw": (3000, "kW", "t"), "liquid_load_kw": (7000, "kW", "t"), "electrical_heat_kw": (500, "kW", "t"), "spares": (1, "pieces", "t")}


def this(**more):
    """A project of our own, whatever project.yaml says today."""
    return Project(GIVEN | more, load_template())


def big_site(change=lambda site: None):
    """A site layout with a yard big enough for the equipment, as plain data."""
    data = deepcopy(SITE)
    data["yards"][1] |= {"length": "130 ft", "width": "100 ft"}
    data["routes"][1]["side_by_side"] += ["warm water supply", "warm water return"]
    data["routes"][1]["to"] = "high_bay"             # the frozen mechanical room is too small for five pumps
    data["routes"][1]["assumed_width"] = "12 in"
    data["routes"][1]["working_space"] = "18 in"
    change(data)
    return data


def building(tmp_path, change=lambda site: None, **inputs):
    """The frozen building on that site."""
    path = tmp_path / "site.yaml"
    path.write_text(yaml.safe_dump(big_site(change)), encoding="utf-8")
    g = sample_graph()
    for name, value in inputs.items():
        g.set(name, value)
    g.site = load_site(path, g.layout.rooms, load_template())
    return g


def kinds(design):
    """{kind: how many} of a design's items."""
    out = {}
    for i in design.items:
        out[i.type] = out.get(i.type, 0) + 1
    return out


@pytest.mark.parametrize("ex", [pytest.param(e, id=f"{n}-{e.node}") for n, e in enumerate(RULES.examples, 1)])
def test_worked_example(ex):
    node = mechanical.sizing(READ).nodes[ex.node]
    assert set(ex.given) == set(node.deps)
    assert evaluate(node.formula, ex.given) == pytest.approx(ex.expect, rel=ex.rel), ex.note


def test_the_rules_are_whole():
    assert {c.name for c in RULES.calculations} == {e.node for e in RULES.examples}
    assert check_formula_units(mechanical.sizing(READ)) == []


def test_two_loops_with_a_spare_of_each(tmp_path):
    g = building(tmp_path)
    m, = run(this(), g)
    assert kinds(m) == {"dry cooler": 5, "chiller": 5, "pump": 5} and "not for design" in m.source
    assert [r.id for r in m.runs] == ["CHWS-1", "CHWR-1", "WWS-1", "WWR-1"] and all(r.route == "water" for r in m.runs)
    by = {r.id: r for r in m.runs}
    assert by["CHWS-1"].carries.cooling == 3500 and by["WWS-1"].carries.cooling == 7000                      # air + electrical, and liquid
    assert by["WWS-1"].assumption.startswith("12 in") and by["CHWS-1"].assumption.startswith("10 in")


def test_everything_stands_in_the_yard_the_architect_gave_whichever_side_it_is(tmp_path):
    yards = {"outside_y0": "electrical", "outside_x0": "data_hall", "outside_x1": "mechanical", "outside_y1": "data_hall"}
    for side, room in yards.items():
        def move(d):
            d["yards"][1] = {k: v for k, v in d["yards"][1].items() if k not in ("next_to", "toward", "apart")} | {"side": side, "beside": room}
            d["yards"].pop(0), d["routes"].pop(0)
            d["routes"][0]["enters"] = "outside_x1" if side[8] == "y" else side if side == "outside_x1" else "outside_y0"
            d["routes"][0]["to"] = "mechanical" if d["routes"][0]["enters"] == "outside_x1" else "high_bay"
        g = building(tmp_path, move)
        m, = run(this(), g)
        found = [f for f in Joined([m], g, this()).findings() if f.check == "outside its yard"]
        assert found == [], (side, found)
        out = 0 if side[8] == "x" else 1
        middle = lambda kind: sum((i.position.x + i.size.length / 2, i.position.y + i.size.width / 2)[out] for i in m.items if i.type == kind)
        nearer = middle("dry cooler") - middle("chiller")
        assert nearer > 0 if side.endswith("0") else nearer < 0                                            # dry coolers nearest the building


def test_more_load_outgrows_the_yard_and_the_room(tmp_path):
    g = building(tmp_path, it_load_kw=20000)
    project = this(it_load="20 MW")
    m, = run(project, g)
    assert kinds(m)["dry cooler"] == 8
    checks = {f.check for f in Joined([m], g, project).findings()}
    assert "outside its yard" in checks and "outside its room" in checks


def test_nothing_to_cool_needs_no_equipment(tmp_path):
    m, = run(this(), building(tmp_path, liquid_cooled_share=0.0))
    assert "dry cooler" not in kinds(m) and [r.id for r in m.runs] == ["CHWS-1", "CHWR-1"]


def test_it_uses_electricals_own_heat_once_it_has_come(tmp_path):
    g = building(tmp_path)
    assert run(this(), g)[0].made_from.endswith("-assumed")
    ups = {"id": "UPS-1", "type": "ups", "room": "ups_battery", "position": {"x": g.get("ups_battery_x_m") + 1, "y": g.get("ups_battery_y_m") + 1},
           "size": {"length": 1, "width": 1, "height": 2}, "needs": {"cooling": "1.4 MW"}}
    electrical = read_design({"discipline": "electrical", "source": "test", "items": [ups]}, "e.yaml")
    sent, m = run(this(), g, [electrical])
    assert sent is electrical and kinds(m)["chiller"] == 6 and "assumed" not in m.made_from     # 4,400 kW now, not 3,500


def test_a_design_that_was_sent_takes_the_stand_ins_place(tmp_path):
    own = read_design({"discipline": "mechanical", "source": "the engineer"}, "m.yaml")
    assert run(this(), building(tmp_path), [own]) == [own]


def test_a_stand_in_waits_until_it_can_start():
    assert run(this(), sample_graph()) == []                                                                 # no site layout yet


def test_no_route_or_no_pipe_says_so(tmp_path):
    with pytest.raises(ValueError, match="no route for chilled water supply"):
        run(this(), building(tmp_path, lambda d: d["routes"].pop()))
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
    m, = run(this(), g)
    model = Joined([m], g, this())
    who, kind, n, kw = model.waiting()[0]
    assert (who, kind, n) == ("electrical", "power", 15) and kw == pytest.approx(5 * 40 + 5 * 250 + 5 * 31.545, abs=0.1)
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
    assert [i.id for i in from_file.items] == [i.id for i in run(this(), g)[0].items]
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
    (b"[" * 5000, "not a YAML file"), (b"- 1\n", "not a design"), (b"!!python/object/apply:os.system ['x']", "not a YAML file"),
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
    s = scene(g, Joined(run(this(), g), g, this()))
    layers = {l["name"]: l for l in s["layers"]}
    assert s["groups"][-1] == "Mechanical" and layers["pump"]["group"] == "Mechanical"
    assert [len(layers[n]["boxes"]) for n in ("dry_cooler", "chiller", "pump", "warm_water_supply")] == [5, 5, 5, 3]
    assert [n["label"] for n in layers["chiller"]["names"]] == [f"CH-{n}" for n in range(1, 6)] and layers["chiller"]["names"][0]["size"] == "1,000 kW"
    assert len(layers["routes"]["boxes"]) == 2                                                               # only the duct bank still waits
    assert not any(l["failed"] for l in s["layers"])
    assert "chiller" not in {l["name"] for l in scene(g)["layers"]}


def test_what_does_not_fit_is_drawn_as_failing(tmp_path):
    g, project = building(tmp_path, it_load_kw=20000), this(it_load="20 MW")
    layers = {l["name"]: l for l in scene(g, Joined(run(project, g), g, project))["layers"]}
    good, bad = layers["pump"], layers["pump_failing"]
    assert bad["color"] == load_drawing().fail.color and bad["label"] == "Pumps (fails check)" and not good["failed"] and not layers["warm_water_supply"]["failed"]
    assert len(good["boxes"]) + len(bad["boxes"]) == 8 and "CHWP-1" in [n["label"] for n in bad["names"]]        # only the ones that don't fit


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
    m, = run(this(), g)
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
    assert "5 dry coolers, 5 chillers, 5 pumps" in words() and "Waiting for electrical: 15 items" in words() and "FAIL" not in words()
    assert len(drawn(run_page, "chiller")) == 5
    run_page.slider(key="it_load_kw").set_value(20000).run()
    assert not run_page.exception
    assert "8 dry coolers" in words() and "outside its yard" in words() and "more]" in words()
    assert len(drawn(run_page, "dry_cooler")) + len(drawn(run_page, "dry_cooler_failing")) == 8


def test_a_design_uploaded_to_the_studio_takes_the_stand_ins_place(monkeypatch, tmp_path, run_page):
    import streamlit as st
    sent = {}
    monkeypatch.setattr(st, "file_uploader", lambda label, key=None, **options: sent.get(key))
    words = lambda: " ".join(e.value for e in [*run_page.markdown, *run_page.caption, *run_page.error, *run_page.warning])
    upload = lambda text: SimpleNamespace(name="ours.yaml", getvalue=text.encode)
    (tmp_path / "again").mkdir()
    m, = run(this(), building(tmp_path / "again"))
    old = m.as_sent() | {"source": "Their own engine", "made_from": "v" + "-".join(["000000"] * 5) + "-assumed"}
    sent["upload:mechanical"] = upload(design_text(old))
    run_page.run()
    assert not run_page.exception
    assert "In use: Their own engine" in words() and "Out of date" in words() and "rack_layout has changed" in words()
    assert "stand-in engine" not in words() and "All checks pass" not in words()
    sent["upload:mechanical"] = upload(design_text(old | {"discipline": "electrical", "items": [], "runs": []}))
    run_page.run()
    assert "this is a design from electrical, not mechanical" in words() and "stand-in engine" in words()        # back to the stand-in
