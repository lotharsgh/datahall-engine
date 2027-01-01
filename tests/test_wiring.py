"""The busway overhead, the battery cables and their disconnects, room above the UPS units, and what is laid now for later."""
import re

import pytest

from coordination import Joined, read_design
from engines import run
from engines.wiring import Unit, lanes, share_racks_out
from graph_engine import build_graph
from plain_hall import hall
from view import scene


@pytest.fixture(scope="module")
def sample():
    """The sample project with both stand-ins' designs, joined."""
    g = build_graph()
    return Joined(run(g.project, g), g, g.project)


def fed(model):
    """How many racks the busway over the rows feeds."""
    return sum(int(r.note.split()[0]) for r in model.runs if r.id.startswith("ROW-"))


def test_every_ups_is_wired_in_and_out_and_every_rack_is_fed(sample):
    ups = {i.id for i in sample.items if i.type == "ups"}
    busway = [r for r in sample.runs if r.type == "busway"]
    assert {r.end for r in busway if r.id.startswith("IN-")} == ups == {r.start for r in busway if r.id.startswith("OUT-")}
    assert fed(sample) == sample.g.get("racks") == 250 and sample.findings() == []
    for r in busway:                                 # from the duct bank of its own block, two UPS units to each
        if r.id.startswith("IN-"):
            assert r.start == f"BANK-{(int(r.end.split('-')[1]) + 1) // 2}"


@pytest.mark.parametrize("arrangement", ["left", "right"])
def test_it_fits_other_buildings_too(tmp_path, arrangement):
    p, g = hall(tmp_path / "hall", 10000, arrangement=arrangement)
    model = Joined(run(p, g), g, p)
    assert fed(model) == g.get("racks") and model.findings() == []


def test_what_does_not_fit_is_said_and_not_drawn(tmp_path):
    p, g = hall(tmp_path / "hall", 56000)
    model = Joined(run(p, g), g, p)
    assert not [r for r in model.runs if r.type == "busway"] and [r for r in model.runs if r.type == "cable tray"]
    assert re.search(r"the busway .* isn't drawn: \d+ busways side by side take \d+'", model.to_settle()[0].message)


def test_each_battery_has_a_disconnect_beside_it_facing_the_same_aisle(sample):
    for n in range(1, 15):
        battery, cut = sample.entries[f"BAT-{n}"], sample.entries[f"DS-{n}"]
        assert cut.front == battery.front and cut.position.y == pytest.approx(battery.position.y + battery.size.width)
        faces = [i.position.x + i.size.length * int(i.front.side[1]) for i in (battery, cut)]
        assert faces[0] == pytest.approx(faces[1])
        assert (sample.entries[f"DC-{n}A"].start, sample.entries[f"DC-{n}A"].end, sample.entries[f"DC-{n}B"].end) == (battery.id, cut.id, f"UPS-{n}")


def test_nothing_hangs_low_over_a_ups(sample):
    g, ups = sample.g, sample.entries["UPS-3"]
    x, y = ups.position.x, ups.position.y + 0.4
    def over(inches):
        """What is said about a tray so far above the units."""
        bottom = f"{0.1016 + ups.size.height + inches * 0.0254:.4f} m above floor"
        tray = {"id": "T-1", "type": "chilled water supply", "from": "ups_battery", "to": "ups_battery", "diameter": "4 in",
                "path": [{"x": x - 0.1, "y": y, "bottom": bottom}, {"x": x + 1.1, "y": y, "bottom": bottom}]}
        theirs = read_design({"discipline": "mechanical", "source": "t", "runs": [tray]}, "t")
        return [f.message for f in Joined([theirs, *(d for d in sample.designs if d.discipline == "electrical")], g, g.project).findings() if f.check == "no access"]
    assert over(19) == [] and over(10) == ["UPS-3 (ups) needs 1'-6\" clear above it; T-1 (chilled water supply) is 10\" above"]


def test_a_low_room_has_no_headroom():
    g = build_graph()
    g.set("clear_height_m", 2.6)
    said = [f.message for f in Joined(run(g.project, g), g, g.project).findings() if f.check == "no access"]
    assert "UPS-1 (ups) needs 1'-6\" clear above it; UPS / battery leaves 11 3/4\"" in said


def test_what_is_laid_now_for_later_lies_under_todays(sample):
    banks = [s for s in sample.stubs if s.startswith("BANK")]
    assert len(banks) == 7 and len(sample.stubs) == sum(l.more for d in sample.designs for l in d.later) > 7
    today, later = sample.points["BANK-1"], sample.points["BANK-1-LATER"]
    assert [p[:2] for p in later] == [p[:2] for p in today[:-1]] and later[0][2] < today[0][2] - sample.entries["BANK-1"].high
    assert max(p[2] for p in later) < 0              # capped below the floor
    g = build_graph()
    g.project.future.stubbed_in = []
    assert not Joined(sample.designs, g, g.project).stubs


def test_the_drawing_marks_the_floor_in_front(sample):
    layers = {l["name"]: l for l in scene(sample.g, sample)["layers"]}
    assert len(layers["work_fronts"]["boxes"]) == 14 * 3 and "busway" in layers and "battery_disconnect" in layers


def test_lanes_are_shared_by_what_does_not_meet():
    places, count = lanes([(0, 4), (3, 6), (5, 9)], 1.0, 0.5, 0.2)
    assert places == [1.0, 1.5, 1.0] and count == 2


def test_racks_are_shared_out_whole():
    units = [Unit(n, 0, {}, 2.0, racks) for n, racks in ((1, 20.83), (2, 20.83), (3, 20.84), (4, 0))]
    out = share_racks_out(units, [{"racks": 25}, {"racks": 25}, {"racks": 12}])
    assert sum(b - a for given in out.values() for _, a, b in given) == 62 and 4 not in out and out[2] == [(0, 21, 25), (1, 0, 16)]
