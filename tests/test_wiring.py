"""The busway overhead, the battery cables and their disconnects, room above the UPS units, and what is laid now for later."""
import re

import pytest

from coordination import Joined, read_design
from engines import run
from engines.wiring import Unit, crossings, lanes, outward, share_racks_out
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


def busway_length(model):
    """All the busway, in m."""
    runs = [[dict(zip("xyz", p)) for p in model.points[r.id]] for r in model.runs if r.type == "busway"]
    return sum(sum(abs(b[k] - a[k]) for k in "xyz") for path in runs for a, b in zip(path, path[1:]))


def test_a_ups_room_next_to_electrical_keeps_the_busway_short(sample):
    assert busway_length(sample) < 975               # 3,115 ft; it was 4,321 ft with the UPS room across the data hall
    ways_in = [[dict(zip("xyz", p)) for p in sample.points[r.id]] for r in sample.runs if r.id.startswith("IN-")]
    hall = sample.room_of["data_hall"]
    assert len(ways_in) == 14 and crossings(ways_in) == 0 and max(p["x"] for path in ways_in for p in path) < hall.x       # none goes over the hall


@pytest.mark.parametrize("mw", [1, 3, 6])
def test_a_ups_room_next_to_electrical_fits_smaller_loads(mw):
    g = build_graph()
    g.set("it_load_kw", mw * 1000)
    g.project.given["it_load"] = mw * 1000
    model = Joined(run(g.project, g), g, g.project)
    assert model.findings() == [] and fed(model) == g.get("racks")


@pytest.mark.parametrize("arrangement", ["left", "right"])
def test_it_fits_other_buildings_too(tmp_path, arrangement):
    p, g = hall(tmp_path / "hall", 10000, arrangement=arrangement)
    model = Joined(run(p, g), g, p)
    assert fed(model) == g.get("racks") and model.findings() == []


def test_what_does_not_fit_is_said_and_not_drawn(tmp_path):
    p, g = hall(tmp_path / "hall", 56000)
    model = Joined(run(p, g), g, p)
    assert not [r for r in model.runs if r.type == "busway"] and [r for r in model.runs if r.type == "cable tray"]
    assert any(re.search(r"the busway .* isn't drawn: \d+ busways side by side take \d+'", f.message) for f in model.findings() if f.check == "not drawn")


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


def test_what_is_laid_now_for_later_lies_under_todays():
    g = build_graph()
    assert not Joined(run(g.project, g), g, g.project).stubs          # the sample lays nothing
    g.project.future.stubbed_in = ["duct banks"]
    sample = Joined(run(g.project, g), g, g.project)
    banks = [s for s in sample.stubs if s.startswith("BANK")]
    assert len(banks) == 7 and len(sample.stubs) == sum(l.more for d in sample.designs for l in d.later if l.kind == "duct banks")
    today, later = sample.points["BANK-1"], sample.points["BANK-1-LATER"]
    assert [p[:2] for p in later] == [p[:2] for p in today[:-1]] and later[0][2] < today[0][2] - sample.entries["BANK-1"].high
    assert max(p[2] for p in later) < 0              # capped below the floor


def test_busway_hangs_on_top_and_pipes_below_it(sample):
    g, hall_ = sample.g, sample.room_of["data_hall"]
    level = lambda key, least: [(low, high) for rect, low, high in sample.pieces[key] if rect.overlap(hall_) > 0.01 and min(rect.dx, rect.dy) < 0.5 < max(rect.dx, rect.dy) and low > least]
    ceiling = g.get("data_hall_ceiling_m")
    pipes = [x for r in sample.runs if r.type.startswith(("warm", "chilled")) for x in level(r.id, 1.5)]                  # the racks' own stay below the ceiling
    busway = [x for r in sample.runs if r.id.startswith(("IN-", "OUT-")) for x in level(r.id, ceiling)]
    assert pipes and busway and max(high for _, high in pipes) < min(low for low, _ in busway)
    assert min(low for low, _ in pipes) > ceiling    # all of it in the 4 ft


def test_a_run_in_the_others_layer_is_found(sample):
    g, room = sample.g, sample.room_of["data_hall"]
    def over(kind, feet, **size):
        """What is said about a run so high over the data hall."""
        ends = [{"x": room.x + a, "y": room.y + 20, "bottom": f"{feet} ft above floor"} for a in (2, 8)]
        who = "mechanical" if "water" in kind else "electrical"
        theirs = read_design({"discipline": who, "source": "t", "runs": [{"id": "T-1", "type": kind, "from": "data_hall", "to": "data_hall", "path": ends} | size]}, "t")
        return [f.message for f in Joined([theirs], g, g.project).findings() if f.check == "out of its layer"]
    pipe, busway = {"diameter": "6 in"}, {"width": "9 in", "height": "5 in"}
    assert over("chilled water supply", 14, **pipe) == [] == over("busway", 15, **busway) == over("busway", 9, **busway)      # the last is over the racks
    assert over("chilled water supply", 14.5, **pipe) == ["T-1 (chilled water supply) is 3\" up in the space for busway and conduit over Data hall"]
    assert over("busway", 13, **busway) == ["T-1 (busway) hangs 1'-9\" into the space for pipes over Data hall"]


def test_pipes_over_the_hall_can_turn_down_through_its_ceiling(sample):
    g, room, ceiling = sample.g, sample.room_of["data_hall"], sample.g.get("data_hall_ceiling_m")
    mains = [r for r in sample.runs if r.type.startswith(("warm", "chilled")) and r.id.endswith("-R")]
    assert len(mains) >= 4 and {r.type.split()[-1] for r in mains} == {"supply", "return"}
    for r in mains:                                  # supplies and returns beside each other, at the trusses' end of the space
        over = [(low + high) / 2 for rect, low, high in sample.pieces[r.id] if rect.overlap(room) > 0.01 and low > ceiling]
        assert over and min(over) - ceiling >= 1.5 * r.diameter + 4 * 0.0254
    def said(inches, end="data_hall"):
        """What is said about a 4 in pipe with its middle so far above the ceiling."""
        ends = [{"x": room.x + a, "y": room.y + 20, "bottom": f"{ceiling + (inches - 2) * 0.0254:.5f} m above floor"} for a in (2, 8)]
        pipe = {"id": "T-1", "type": "chilled water supply", "from": end, "to": end, "diameter": "4 in", "path": ends}
        theirs = read_design({"discipline": "mechanical", "source": "t", "runs": [pipe]}, "t")
        return [f.message for f in Joined([theirs], g, g.project).findings() if f.check == "no room to turn"]
    assert said(10.1) == [] == said(5, "mechanical")          # 6 in of elbow and 4 in straight; one that only passes over needs neither
    assert said(7) == ["T-1 (chilled water supply) hangs 3\" too low to turn down and go straight through the false ceiling in Data hall"]


def test_four_feet_are_kept_above_the_ceiling():
    g = build_graph()
    assert not [n for n in g.violations() if n.name == "ceiling_space_ok"]
    g.set("hall_ceiling_m", 12.5 * 0.3048)
    assert [n for n in g.violations() if n.name == "ceiling_space_ok"]


def test_the_drawing_marks_the_floor_in_front(sample):
    layers = {l["name"]: l for l in scene(sample.g, sample)["layers"]}
    assert len(layers["work_fronts"]["boxes"]) == 14 * 3 + 7 and "busway" in layers and "battery_disconnect" in layers


def plan(model, prefix):
    """The busways whose ids start so, as crossings() takes them, and their ids."""
    ids = [r.id for r in model.runs if r.id.startswith(prefix)]
    return [[dict(zip("xyz", p)) for p in model.points[k]] for k in ids], ids


def test_the_ways_in_are_in_order_and_never_cross(sample):
    paths, ids = plan(sample, "IN-")
    assert len(paths) == 14 and crossings(paths) == 0
    assert {round(sample.bends(sample.entries[k])) for k in ids} == {4}                                      # up, over, along, across and down
    for k in ids:                                    # all at one height until they come down
        assert len({round(z, 4) for _, _, z in sample.points[k][1:-1]}) == 1


def test_the_farthest_ups_feeds_the_farthest_racks(sample):
    rows = {}
    for r in sample.runs:
        if r.id.startswith("ROW-"):
            rows.setdefault(int(r.start.split("-")[1]), []).append(int(r.id.split("-")[1][:-1]))
    by_distance = sorted(rows, key=lambda n: sample.points[f"OUT-{n}"][0][1])
    firsts = [min(rows[n]) for n in by_distance]
    assert firsts == sorted(firsts) and max(rows[by_distance[-1]]) == 13
    live, _ = plan(sample, "OUT-")
    assert crossings([p for p, k in zip(live, plan(sample, "OUT-")[1]) if sample.entries[k].note.startswith("feeds")]) == 0


@pytest.mark.parametrize("arrangement", ["left", "right"])
def test_they_never_cross_in_other_buildings(tmp_path, arrangement):
    p, g = hall(tmp_path / "hall", 10000, arrangement=arrangement)
    paths, _ = plan(Joined(run(p, g), g, p), "IN-")
    assert paths and crossings(paths) == 0


def test_too_many_bends_in_conduit_need_a_pull_box(sample):
    def said(kind, corners):
        """What is said about a run with so many corners."""
        path, x, y = [(0.0, 60.0)], 0.0, 60.0
        for n in range(corners + 1):
            x, y = (x + 3, y) if n % 2 == 0 else (x, y + 3)
            path.append((x, y))
        data = {"id": "C-1", "type": kind, "from": "power_yard", "to": "power_yard", "width": "6 in", "height": "6 in", "path": [{"x": a, "y": b, "bottom": "8 ft below ground"} for a, b in path]}
        theirs = read_design({"discipline": "electrical", "source": "t", "runs": [data]}, "t")
        return [f.message for f in Joined([theirs], sample.g, sample.g.project).findings() if f.check == "too many bends"]
    assert said("conduit", 4) == [] == said("busway", 6)     # busway is bolted together, with no wire to pull
    assert said("conduit", 5) == ["C-1 (conduit) has 450 degrees of bends and may have 360 between places to pull wire from: put a pull box in it"]


def test_a_way_out_lies_beyond_the_ones_it_passes():
    assert outward([(0, (0, 5)), (3, (3, 9)), (7, (7, 8))], 0.5) == [2, 1, 0]
    assert outward([(0, (0, 5)), (3, (-1, 3))], 0.5) is None                                                  # each passes the other


def test_lanes_are_shared_by_what_does_not_meet():
    places, count = lanes([(0, 4), (3, 6), (5, 9)], 1.0, 0.5, 0.2)
    assert places == [1.0, 1.5, 1.0] and count == 2


def test_racks_are_shared_out_whole():
    units = [Unit(n, 0, {}, 2.0, racks) for n, racks in ((1, 20.83), (2, 20.83), (3, 20.84), (4, 0))]
    out = share_racks_out(units, [{"racks": 25}, {"racks": 25}, {"racks": 12}])
    assert sum(b - a for given in out.values() for _, a, b in given) == 62 and 4 not in out and out[2] == [(0, 21, 25), (1, 0, 16)]
