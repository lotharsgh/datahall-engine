"""The site layout: yards, gravel and areas to keep clear placed round the building, and routes worked out from it."""
from copy import deepcopy

import pytest
import yaml

import solids
from coordination import Joined, read_design
from project import load_template
from sample_design import sample_graph
from site_plan import Rect, SitePlan, _beside, _solids, load_site
from view import scene

RACKS = "data_hall"                                  # the frozen layout's room for the racks

FT, IN = 0.3048, 0.0254
SITE = {
    "source": "test",
    "gravel": {"cover_under": "48 in"},
    "yards": [{"name": "gens", "label": "Generator yard", "side": "outside_y0", "beside": "electrical", "length": "60 ft", "width": "50 ft",
               "from_building": "40 ft", "clear_around": "12 ft"},
              {"name": "chillers", "label": "Chiller yard", "side": "outside_y0", "next_to": "gens", "toward": "outside_x1", "apart": "100 ft",
               "length": "60 ft", "width": "50 ft", "from_building": "40 ft", "clear_around": "12 ft"}],
    "keep_clear": [{"name": "apron", "label": "Truck apron", "side": "outside_x1", "beside": "high_bay", "length": "40 ft", "width": "60 ft"}],
    "routes": [{"name": "power", "from": "gens", "to": "electrical", "enters": "outside_y0", "from_building": "6 ft", "inside": "4 ft",
                "side_by_side": ["duct bank"], "assumed_width": "24 in"},
               {"name": "water", "from": "chillers", "to": "mechanical", "enters": "outside_x1", "from_building": "6 ft", "inside": "4 ft",
                "side_by_side": ["chilled water supply", "chilled water return"], "working_space": "24 in", "assumed_width": "18 in"}]}


def graph(tmp_path, change=lambda data: None):
    """The frozen building with a site layout."""
    data = deepcopy(SITE)
    change(data)
    path = tmp_path / "site.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    g = sample_graph()
    g.site = load_site(path, g.layout.rooms, load_template())
    return g


def design(discipline, items=(), runs=()):
    """A Design from plain data."""
    return read_design({"discipline": discipline, "source": "test", "items": list(items), "runs": list(runs)}, "test.yaml")


def found(g, *designs):
    """{check: [message, ...]} for designs joined on a site."""
    out = {}
    for f in Joined(designs, g).findings():
        if f.ids != (RACKS,):                        # these small designs don't feed the racks; test_run_space.py has that check
            out.setdefault(f.check, []).append(f.message)
    return out


def test_no_file_means_no_site(tmp_path):
    assert load_site(tmp_path / "site.yaml", {}, load_template()) is None and sample_graph().site is None


def test_yards_stand_off_the_building_beside_their_room(tmp_path):
    g = graph(tmp_path)
    plan = SitePlan(g)
    gens, chillers, apron = plan.yards["gens"], plan.yards["chillers"], plan.clear["apron"]
    assert gens.y + gens.dy == pytest.approx(-40 * FT) and gens.dx == pytest.approx(60 * FT)
    assert gens.x + gens.dx / 2 == pytest.approx((g.get("electrical_x_m") + g.get("electrical_x_end_m")) / 2)
    assert chillers.x - (gens.x + gens.dx) == pytest.approx(100 * FT) and chillers.y == pytest.approx(gens.y)
    assert apron.x == pytest.approx(g.get("slab_length_m")) and apron.dx == pytest.approx(60 * FT)
    assert plan.problems() == []


def test_a_yard_round_the_corner_keeps_room_to_drive_between(tmp_path):
    def corner(length="60 ft", **more):
        def change(d):
            d["yards"][0] |= {"side": "outside_x0", "beside": "electrical", "length": length}
            d["yards"][1] = {k: v for k, v in d["yards"][1].items() if k not in ("next_to", "toward", "apart")} | {"beside": "electrical", "length": "200 ft"} | more
            d["routes"] = []
        return SitePlan(graph(tmp_path, change))
    gap = lambda plan: plan.yards["chillers"].x - plan.yards["gens"].x - plan.yards["gens"].dx
    assert gap(corner()) < 30 * FT                                                                         # centered on its room
    kept = corner(apart="30 ft")
    assert gap(kept) == pytest.approx(30 * FT) and kept.problems() == []
    assert corner("300 ft", apart="30 ft").yards["chillers"] == kept.yards["chillers"]                     # the other can grow without moving it


def test_yards_too_close_to_drive_between_are_named(tmp_path):
    def change(d):
        d["yards"][0]["apart"], d["yards"][1]["apart"] = "30 ft", "10 ft"
    assert SitePlan(graph(tmp_path, change)).problems() == ["Generator yard and Chiller yard are 10'-0\" apart; they need 30'-0\" to drive between them"]


def test_an_engine_learns_where_a_route_leaves_its_yard(tmp_path):
    g = graph(tmp_path)
    plan = SitePlan(g)
    for route in ("power", "water"):
        (x, y), first = plan.leaves(route)
        lanes = plan.lanes(route)
        axis = 0 if first[8] == "x" else 1
        if len(lanes) > 1:
            assert (lanes[0].points[0][axis] > lanes[1].points[0][axis]) == first.endswith("1")
        yard = plan.yards[next(r.start for r in g.site.routes if r.name == route)]
        assert y == pytest.approx(yard.y + yard.dy) and yard.x <= x <= yard.x + yard.dx


def test_the_site_moves_with_the_building(tmp_path):
    g = graph(tmp_path)
    before = SitePlan(g)
    was = before.lanes("power")[0].points[-1][0]
    g.set("max_racks_per_row", 30)
    after = SitePlan(g)
    longer = 10 * g.get("rack_width_m")
    assert after.yards["gens"].x - before.yards["gens"].x == pytest.approx(longer)
    assert after.lanes("power")[0].points[-1][0] - was == pytest.approx(longer)


def test_a_route_beside_its_yard_goes_straight_in(tmp_path):
    lane, = SitePlan(graph(tmp_path)).lanes("power")
    (x0, y0), (x1, y1) = lane.points
    assert x0 == pytest.approx(x1) and (y0, y1) == pytest.approx((-40 * FT, 4 * FT))


def test_side_by_side_services_keep_their_space_and_order_round_the_corner(tmp_path):
    plan = SitePlan(graph(tmp_path))
    supply, back = plan.lanes("water")
    assert len(supply.points) == len(back.points) == 3
    ends = [plan.path("water", l.kind, l.wide) for l in (supply, back)]
    assert min(solids.gap(p, q) for p in _solids(ends[0], supply.wide) for q in _solids(ends[1], back.wide)) == pytest.approx(24 * IN)
    sent = [("chilled water supply", 0.9), ("chilled water return", back.wide)]
    wide = plan.lanes("water", sent)
    assert (wide[0].wide, wide[1].wide) == (0.9, back.wide)
    ends = [plan.path("water", l.kind, l.wide, sent) for l in wide]
    assert min(solids.gap(p, q) for p in _solids(ends[0], 0.9) for q in _solids(ends[1], back.wide)) == pytest.approx(24 * IN)


@pytest.mark.parametrize("path", [[(0, 0), (5, 0), (5, 5)], [(0, 0), (5, 0), (5, -5)], [(0, 0), (0, 4), (-6, 4), (-6, 9)], [(0, 0), (-3, 0)]])
def test_a_path_beside_another_stays_the_same_distance_away(path):
    for off in (0.7, -0.7):
        for (p, q), (a, b) in zip(zip(path, path[1:]), zip(_beside(path, off), _beside(path, off)[1:])):
            across = 0 if p[0] == q[0] else 1
            assert abs(a[across] - p[across]) == pytest.approx(0.7) and abs(b[across] - q[across]) == pytest.approx(0.7)


def test_a_yard_too_short_to_line_up_sends_its_route_along_the_building(tmp_path):
    def far(d):
        d["yards"][0] |= {"beside": "data_hall", "length": "10 ft"}
        d["yards"].pop(), d["routes"].pop()
    g = graph(tmp_path, far)
    lane, = SitePlan(g).lanes("power")
    assert len(lane.points) == 4 and lane.points[1][1] == lane.points[2][1] == pytest.approx(-6 * FT)
    assert lane.points[-1][0] == pytest.approx((g.get("electrical_x_m") + g.get("electrical_x_end_m")) / 2)


def test_buried_services_go_deeper_where_trucks_drive(tmp_path):
    plan = SitePlan(graph(tmp_path))
    lane, = plan.lanes("power")
    assert plan.depth("duct bank", lane.points) == pytest.approx(48 * IN)
    assert plan.depth("duct bank", [(5, 5), (9, 5)]) == pytest.approx(36 * IN)                              # all under the building: its own cover
    bare = SitePlan(graph(tmp_path, lambda d: d.pop("gravel")))
    assert bare.depth("duct bank", bare.lanes("power")[0].points) == pytest.approx(36 * IN)                 # its own cover
    assert bare.depth("chilled water supply", bare.lanes("water")[0].points) == pytest.approx(bare.g.get("footing_depth_m"))


@pytest.mark.parametrize("change, why", [
    (lambda d: d["yards"].append(d["yards"][0] | {"name": "tanks", "label": "Tank yard"}), "Generator yard and Tank yard overlap by 50'-0\""),
    (lambda d: d["yards"][0].update(length="24 ft"), "Generator yard has no room for equipment inside its 12'-0\" of clear space"),
    (lambda d: d["routes"][1].update(working_space="20 ft"), "water: chilled water supply comes up outside Mechanical"),
    (lambda d: d["routes"].append(d["routes"][0] | {"name": "spare"}), "The power and spare routes run into each other")])
def test_a_layout_that_does_not_work_says_why(tmp_path, change, why):
    assert any(why in text for text in SitePlan(graph(tmp_path, change)).problems())


@pytest.mark.parametrize("change, why", [
    (lambda d: d["yards"][0].update(side="left"), "gens: 'left' is not an edge of the building"),
    (lambda d: d["yards"][0].update(beside="boiler"), "gens: 'boiler' is not a room"),
    (lambda d: d["yards"][0].pop("beside"), "gens: give beside with a room, or next_to with a yard"),
    (lambda d: d["yards"][1].pop("toward"), "next_to and toward go together"),
    (lambda d: d["yards"][1].update(toward="outside_y1"), "toward must run along outside_y0"),
    (lambda d: d["yards"].reverse(), "must be a yard on outside_y0, listed above it"),
    (lambda d: d["yards"][1].update(name="gens"), "'gens' is there twice"),
    (lambda d: d["routes"][0].update({"from": "apron"}), "starts from 'apron', which is not a yard"),
    (lambda d: d["routes"][0].update(enters="outside_y1"), "outside_y1 is on the far side of the building from gens"),
    (lambda d: d["routes"][0].update(side_by_side=["steam"]), "'steam' is not a kind under made_of"),
    (lambda d: d["routes"][0].update(side_by_side=["duct bank"] * 2), "the same thing twice"),
    (lambda d: d["gravel"].update(cover_under="slab_length_m"), "can't read 'slab_length_m' as a length")])                                # never a formula
def test_a_mistake_in_the_file_is_named(tmp_path, change, why):
    with pytest.raises(ValueError) as e:
        graph(tmp_path, change)
    assert str(e.value).startswith("site.yaml: ") and why in str(e.value)


def test_a_design_names_a_route_and_gets_its_path(tmp_path):
    g = graph(tmp_path)
    water = lambda name, kind, wide="12 in", **more: {"id": name, "type": kind, "from": "chillers", "to": "mechanical", "diameter": wide, "route": "water"} | more
    pair = design("mechanical", runs=[water("S", "chilled water supply"), water("R", "chilled water return", "20 in")])
    assert found(g, pair) == {}
    model = Joined([pair], g)
    assert min(solids.gap(a, b) for a in model.solids["S"] for b in model.solids["R"]) == pytest.approx(24 * IN)
    assert -model.points["S"][0][2] - 6 * IN == pytest.approx(48 * IN)
    for bad, why in ((water("S", "chilled water supply", route="steam"), "no route 'steam' in the site layout (power, water)"),
                     (water("S", "chilled water supply", route="power"), "the power route has no place for a chilled water supply")):
        with pytest.raises(ValueError) as e:
            Joined([design("mechanical", runs=[bad])], g)
        assert why in str(e.value)
    two = Joined([design("mechanical", runs=[water("S", "chilled water supply"), water("T", "chilled water supply")])], g)
    assert min(solids.gap(a, b) for a in two.solids["S"] for b in two.solids["T"]) == pytest.approx(24 * IN)        # two of a kind, side by side
    deep = design("mechanical", runs=[water("S", "chilled water supply"), water("R", "chilled water return", top="6 ft below ground")])
    assert found(g, deep) == {} and -Joined([deep], g).points["R"][0][2] == pytest.approx(6.5 * FT)
    assert "too shallow" in found(g, design("mechanical", runs=[water("S", "chilled water supply", top="3 ft below ground")]))
    stays = design("mechanical", runs=[water("S", "chilled water supply", comes_up=False)])                  # another run goes on from it, under the floor
    assert found(g, stays) == {} and max(p[2] for p in Joined([stays], g).points["S"]) < 0
    with pytest.raises(ValueError, match="comes_up is for a run on a route"):
        design("mechanical", runs=[{k: v for k, v in water("S", "chilled water supply", comes_up=False).items() if k != "route"}])
    with pytest.raises(ValueError, match="leave out path and bottom"):
        design("mechanical", runs=[water("S", "chilled water supply", bottom="6 ft below ground")])
    with pytest.raises(ValueError, match="there is no route 'water'"):
        Joined([pair], sample_graph())


def test_equipment_outside_stands_in_a_yard_with_its_space(tmp_path):
    g = graph(tmp_path)
    r = SitePlan(g).yards["gens"]
    gen = lambda x, y, **more: design("electrical", [{"id": "G-1", "type": "generator", "position": {"x": x, "y": y},
                                                     "size": {"length": "10 ft", "width": "20 ft", "height": "9 ft"}} | more])
    assert found(g, gen(r.x + 12 * FT, r.y + 12 * FT, room="gens")) == {}
    assert found(g, gen(r.x + 6 * FT, r.y + 12 * FT, room="gens")) == {
        "outside its yard": ["G-1 (generator) is 6'-0\" from the edge of Generator yard; it needs 12'-0\" round it"]}
    assert found(g, gen(-30, -30)) == {"in the way": ["G-1 (generator) isn't in a room or a yard"]}
    on = found(g, gen(g.get("slab_length_m") + 5, g.get("high_bay_y_m") + 1))["in the way"]
    assert len(on) == 2 and "Truck apron" in on[1]


def test_a_hand_drawn_run_needs_the_deeper_cover_outside(tmp_path):
    g = graph(tmp_path)
    run = lambda y: design("electrical", runs=[{"id": "DB", "type": "duct bank", "from": "outside_x0", "to": "outside_x1", "width": "2 ft", "height": "2 ft",
                                                "top": "40 in below ground", "path": [{"x": "10 ft", "y": y}, {"x": "30 ft", "y": y}]}])
    assert found(g, run("-20 ft")) == {"too shallow": ["DB (duct bank) has 3'-4\" of cover; it needs 4'-0\""]}
    assert found(g, run("20 ft")) == {}                                                                     # under the building, 36 in is enough


def test_the_drawing_shows_the_site(tmp_path):
    drawn = scene(graph(tmp_path))
    layers = {l["name"]: l for l in drawn["layers"]}
    assert [len(layers[n]["boxes"]) for n in ("yards", "keep_clear", "routes")] == [2, 2, 2 + 3 + 3]
    assert [y["label"] for y in drawn["yards"]] == ["Generator yard", "Chiller yard", "Truck apron", "Open ground for data hall"]
    bare = scene(sample_graph())
    assert bare["yards"] == [] and "yards" not in {l["name"] for l in bare["layers"]}


def test_overlap_is_how_deep():
    assert Rect(0, 0, 4, 4).overlap(Rect(3, 1, 4, 2)) == 1 and Rect(0, 0, 1, 1).overlap(Rect(3, 0, 1, 1)) == -2
