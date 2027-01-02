"""Rooms and yards that size themselves to what stands in them."""
import pytest

import engines
import fitting
import sizes
from coordination import Joined
from engines import run
from graph_engine import build_graph

FT, STEP = 0.3048, 0.1524
WHERE = ("electrical", "mechanical", "ups_battery", "generator_yard", "chiller_yard")


def at(mw, **more):
    """(the sample's Graph at a load, everything joined)."""
    g = build_graph()
    for name, value in ({"it_load_kw": mw * 1000} | more).items():
        g.set(name, value)
    g.project.given["it_load"] = mw * 1000
    return g, Joined(run(g.project, g), g, g.project)


def as_sized(g):
    """{(place, size): m}"""
    return {k: round(v, 4) for k, v in fitting.sizes(g).items()}


@pytest.mark.parametrize("mw, minutes", [(2, 5), (6, 5), (10, 5), (12, 5), (10, 10), (10, 12), (7, 10)])
def test_everything_fits_at_any_load_and_battery_time(mw, minutes):
    g, model = at(mw, battery_run_time=minutes)
    assert [f.message for f in model.findings()] == [] and model.plan.problems() == []
    assert all(abs(v / STEP - round(v / STEP)) < 1e-3 for v in as_sized(g).values())                        # multiples of 6 in


def test_they_grow_and_shrink_with_the_load():
    small, now, big = (fitting.sizes(at(mw)[0]) for mw in (6, 10, 14))
    area = lambda of, place: of[place, "length"] * of[place, "width"]
    for place in ("ups_battery", "generator_yard", "chiller_yard"):
        assert area(small, place) < area(now, place) < area(big, place)
    assert small["electrical", "width"] < now["electrical", "width"] < big["electrical", "width"]


def test_more_battery_time_takes_a_bigger_room_and_more_slab():
    now, longer = at(10)[0], at(10, battery_run_time=10)[0]
    assert longer.get("ups_battery_width_m") * longer.get("ups_battery_length_m") > now.get("ups_battery_width_m") * now.get("ups_battery_length_m")


@pytest.mark.parametrize("mw", [20, 56])
def test_no_room_grows_without_end(mw):
    """What can't be helped by a bigger room is left for the checks to say."""
    g, _ = at(mw)
    assert all(v < 200 for v in as_sized(g).values()) and g.get("electrical_length_m") < 15


def test_the_slab_follows_the_rooms():
    g, _ = at(14)
    assert g.get("slab_width_m") == pytest.approx(g.get("rooms_width_m")) and g.get("slab_width_m") > build_graph().get("slab_width_m")


def test_the_same_project_gives_the_same_building_whatever_was_tried_before():
    g, _ = at(10)
    want = as_sized(g)
    fitting._known.clear()
    for mw in (14, 2, 10):
        g.set("it_load_kw", mw * 1000)
        g.project.given["it_load"] = mw * 1000
        run(g.project, g)
    assert as_sized(g) == want


def test_none_is_bigger_than_it_has_to_be():
    """A step less, and something no longer fits."""
    g, _ = at(10)
    want = fitting.sizes(g)
    for k in [("ups_battery", "width"), ("ups_battery", "length"), ("generator_yard", "width"), ("chiller_yard", "length")]:
        fitting.put(g, want | {k: want[k] - STEP})
        assert Joined(engines.design_all(g.project, g), g, g.project).findings()
    fitting.put(g, want)


def test_a_second_row_goes_behind_one_as_long_as_it_may_be():
    g, _ = at(12)
    yard = next(y for y in g.site.yards if y.name == "generator_yard")
    assert yard.length <= yard.at_most["length"] and yard.width > 200 * FT
    assert g.get("ups_battery_y_end_m") <= g.get("data_hall_y_end_m") + 1e-6


@pytest.mark.parametrize("mw", [2, 10, 20])
def test_the_mains_leave_the_yard_with_no_step_sideways(mw):
    _, model = at(mw)
    mains = [r for r in model.runs if r.id.endswith("-H") and r.type.startswith(("chilled", "warm"))]
    assert mains and all(model.bends(r) == 0 for r in mains)


def test_a_size_someone_types_stays():
    g = build_graph()
    sizes.resize(g, {("rooms", "ups_battery"): {"width": "60 ft", "length": "29 ft"}, ("yards", "generator_yard"): {"length": "150 ft"}})
    model = Joined(run(g.project, g), g, g.project)
    assert g.get("ups_battery_width_m") == pytest.approx(60 * FT) and g.site.yards[0].length == pytest.approx(150 * FT)
    assert "outside its room" in {f.check for f in model.findings()}                                        # and the checks say so
    assert ("ups_battery", "width") not in fitting.places(g) and ("generator_yard", "width") in fitting.places(g)


def test_the_table_says_which_size_themselves():
    g = build_graph()
    files = {n: sizes.listed(g.place / f"{f}.yaml", n) for n, f in (("rooms", "layout"), ("yards", "site"))}
    rows = {r["name"]: r for r in sizes.size_rows(g, files)}
    assert rows["ups_battery"]["Width"] == sizes.ITSELF and rows["generator_yard"]["Length"] == sizes.ITSELF
    assert rows["data_hall"]["Width"] is None and rows["lobby"]["Width"] == "9 ft"
    typed = [r | {"Width": "95 ft"} if r["name"] == "ups_battery" else r for r in rows.values()]
    assert sizes.changes(typed, list(rows.values())) == {("rooms", "ups_battery"): {"width": "95 ft"}}


def test_an_unknown_room_is_named(tmp_path):
    from rules import load_rules
    place = build_graph().place
    for f in place.iterdir():
        text = f.read_text(encoding="utf-8")
        (tmp_path / f.name).write_text(text.replace("ups_battery_needs_length_m", "attic_needs_length_m"), encoding="utf-8")
    with pytest.raises(ValueError, match="'attic' is not a room"):
        load_rules(place=tmp_path)
