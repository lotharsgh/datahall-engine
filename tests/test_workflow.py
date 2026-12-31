"""Who can start, what is assumed, owed and out of date, and the schedules made from the designs."""
from pathlib import Path

import pytest

from coordination import Joined, load_designs
from project import PROJECT, Project, ScheduleTemplate, load_schedules, load_template
from sample_design import sample_graph
from site_plan import Site
from test_site import SITE
from units import TON, read_amount
from workflow import Workflow, report, schedule_rows, schedule_table, standing_table, version

SAMPLES = Path(__file__).parent / "data" / "designs"
GIVEN = {"future": {"design_for_it": False}, "project": "Test hall", "source": "the client", "it_load": 10000, "kw_per_rack": 40, "liquid_cooled_share": 0.5,
         "location": "here"}


def this(**more):
    """A project of our own, whatever project.yaml says today."""
    return Project(GIVEN | more, load_template())


def with_site():
    """The frozen building with a site layout, which the engineers read."""
    g = sample_graph()
    g.site = Site.model_validate(SITE)
    return g


def samples(**codes):
    """The sample designs, {discipline: Design}, with the inputs each says it was made from."""
    return {d.discipline: d.model_copy(update={"made_from": codes.get(d.discipline)}) for d in load_designs(SAMPLES).values()}


def standing(work, discipline):
    """One discipline's Standing."""
    return next(s for s in work.standings() if s.discipline == discipline)


def test_nobody_but_white_space_can_start_without_a_building():
    states = {s.discipline: s.state for s in Workflow(this(), []).standings()}
    assert states.pop("white_space") == "can start" and set(states.values()) == {"waiting"}
    assert standing(Workflow(this(), []), "mechanical").waiting_for == [
        ("rack_layout", "white_space"), ("cooling_loads", "white_space"), ("rooms", "architectural"), ("doors", "architectural"), ("site_layout", "architectural")]
    with pytest.raises(ValueError, match="mechanical can't start: it needs rack_layout from white_space, cooling_loads from white_space, rooms from architectural"):
        Workflow(this(), []).inputs("mechanical")


def test_with_a_building_the_engineers_can_start_on_assumptions():
    work = Workflow(this(), [], with_site())
    s = standing(work, "mechanical")
    assert (s.state, s.assumes, s.owes) == ("can start", ["electrical_equipment"], ["mechanical_equipment", "piping", "pipe schedule"])
    given = work.inputs("mechanical")["inputs"]
    assert given["electrical_equipment"] == {"assumed": {"cooling": 500}} and set(given) >= {PROJECT, "rooms"}
    assert "kW (" in standing_table(work) and standing(work, "architectural").state == "up to date"


def test_assume_then_run_again_until_nothing_changes():
    g = with_site()
    first = samples(mechanical=Workflow(this(), [], g).code("mechanical"))
    assert standing(Workflow(this(), [first["mechanical"]], g), "mechanical").state == "up to date"         # on an assumption, for now
    both = Workflow(this(), [first["mechanical"], samples()["electrical"]], g)
    assert standing(both, "mechanical").changed == ["electrical_equipment has arrived; it was assumed"]
    again = samples(mechanical=both.code("mechanical"), electrical=both.code("electrical"))                 # the same result, so it settles
    assert {s.state for s in Workflow(this(), again.values(), g).standings()} == {"up to date"}


def test_a_change_names_only_those_who_used_the_old_one():
    g = with_site()
    work = Workflow(this(), samples().values(), g)
    designs = samples(mechanical=work.code("mechanical"), electrical=work.code("electrical"))
    moved = designs["mechanical"].model_copy(deep=True)
    moved.items[0].position.x -= 1
    after = Workflow(this(), [moved, designs["electrical"]], g)
    assert standing(after, "electrical").changed == ["mechanical_equipment has changed"] and standing(after, "mechanical").state == "up to date"
    g.set("density_kw", 80)
    assert "rack_layout has changed" in standing(Workflow(this(), designs.values(), g), "mechanical").changed
    hotter = with_site()
    hotter.set("liquid_cooled_share", 0.9)
    late = Workflow(this(), designs.values(), hotter)                                                       # only mechanical reads the heat
    assert standing(late, "mechanical").changed == ["cooling_loads has changed"] and standing(late, "electrical").changed == []
    more = Workflow(this(it_load="12 MW"), designs.values(), with_site())
    assert standing(more, "electrical").changed == ["project_inputs has changed"]
    alone = Workflow(this(), [designs["mechanical"]], with_site())
    assert standing(alone, "mechanical").changed == ["electrical_equipment is gone"]


def test_what_is_still_owed():
    e = samples()["electrical"]
    assert standing(Workflow(this(), [e], sample_graph()), "electrical").owes == ["busway", "panel schedule"]
    e = e.model_copy(update={"not_needed": {"busway": "cable instead"}, "schedules": {"panel": [{"panel": "P1"}]}})
    assert standing(Workflow(this(), [e], sample_graph()), "electrical").owes == []
    assert standing(Workflow(this(), [e], sample_graph()), "electrical").state == "sent"                     # it doesn't say what it used


def test_values_nobody_has_confirmed_keep_a_discipline_preliminary():
    g = sample_graph()
    s = standing(Workflow(this(), [], g), "white_space")
    assert s.status == "preliminary" and "rack_width_m" in s.to_confirm
    for name in s.to_confirm:
        g.nodes[name].source = "rack vendor's data sheet"
    s = standing(Workflow(this(), [], g), "white_space")
    assert (s.status, s.to_confirm) == ("confirmed", [])


def test_two_designs_from_one_discipline_are_refused():
    with pytest.raises(ValueError, match="two mechanical designs"):
        Workflow(this(), [samples()["mechanical"]] * 2)


def test_a_version_follows_the_content():
    assert version({"a": 1, "b": [0.1 + 0.2]}) == version({"b": [0.3], "a": 1.0}) != version({"a": 1, "b": [0.31]})


def test_every_column_of_every_schedule_can_be_filled():
    model = Joined(samples().values(), sample_graph(), this())
    for template in load_schedules().values():
        rows = schedule_rows(template, model)
        assert template.made_from in ("rows", "openings", "pads") or len(rows) == 2


def test_the_buried_runs_give_a_trenchs_depth():
    model = Joined(samples().values(), sample_graph(), this())
    template = load_schedules()["buried_runs"]
    bank, pipe = schedule_rows(template, model)
    assert (bank["top_depth"], bank["bottom_depth"]) == pytest.approx((30 * 0.0254, 50 * 0.0254))
    assert pipe["long"] == pytest.approx(52 * 0.3048) and "4'-2\"" in schedule_table(template, [bank])


def test_a_schedule_cannot_show_what_no_design_says():
    template = ScheduleTemplate.model_validate({"title": "T", "made_from": "items", "columns": [{"name": "color", "label": "Color"}]})
    with pytest.raises(ValueError, match="there is no 'color' to show; use id, type"):
        schedule_rows(template, Joined(samples().values(), project=this()))


def test_the_report_has_it_all():
    text = report(this(), list(samples().values()), sample_graph())
    for part in ("# Test hall", "## Who can start", "## Buried runs", "## Equipment schedule", "FAIL clash: DB-1"):
        assert part in text
    assert "Panel schedule" not in text                                                                     # none was sent


def test_amounts_are_read_by_kind():
    assert read_amount("100 tons", "cooling") == pytest.approx(100 * TON) and read_amount("4.16 kV", "voltage") == pytest.approx(4160)
    assert read_amount(" words ", "text") == "words" and read_amount(2, "count") == 2 and read_amount(0.7, "share") == 0.7
    for value, kind in (("", "text"), (3, "text"), (True, "count"), (-1, "count"), ("half", "share"), (float("inf"), "length"), ("3 V", "current")):
        with pytest.raises(ValueError):
            read_amount(value, kind)


def test_a_code_the_platform_did_not_make_is_out_of_date():
    odd = samples(mechanical="v123456")["mechanical"]
    assert standing(Workflow(this(), [odd], with_site()), "mechanical").changed == ["what it reads has changed since its inputs were made"]


def test_the_inputs_hold_what_the_building_says():
    g = with_site()
    given = Workflow(this(), samples().values(), g).inputs("mechanical")["inputs"]
    racks, room = given["rack_layout"], given["rooms"]["mechanical"]
    assert sum(r["racks"] for r in racks["rows"]) == racks["racks"] == g.get("racks") and len(racks["rows"]) == g.get("rows")
    assert racks["rows"][0]["length"] == pytest.approx(g.get("row_length_m"), abs=1e-3)
    assert (room["x"], room["length"]) == pytest.approx((g.get("mechanical_x_m"), g.get("mechanical_length_m")), abs=1e-4)
    assert [i["id"] for i in given["electrical_equipment"]["items"]] == ["TX-1"]
    with pytest.raises(ValueError, match="'plumbing' is not a discipline"):
        Workflow(this(), [], g).inputs("plumbing")
