"""What a design costs and how long it takes."""
import pytest

import cost
from coordination import Joined
from engines import run
from graph_engine import build_graph
from workflow import report


def model_at(mw=10):
    """The sample at a load, joined."""
    g = build_graph()
    g.set("it_load_kw", mw * 1000)
    g.project.given["it_load"] = mw * 1000
    return Joined(run(g.project, g), g, g.project)


@pytest.fixture(scope="module")
def sample():
    return model_at()


def test_everything_drawn_has_a_price_and_is_counted(sample):
    e = cost.estimate(sample)
    assert not [r.what for r in e.rows if r.group == "No price"]
    rows = {r.what: r for r in e.rows}
    assert rows["generator"].count == 7 and rows["generator"].cost == pytest.approx(7 * 2800 * 1200)
    assert rows["battery"].cost == pytest.approx(14 * 4 * 65000 * 1.15)                                     # by the cabinet, not the lineup
    assert sum(r.cost for r in e.rows) + sum(e.added.values()) == pytest.approx(e.total)
    assert 7e6 < e.per_mw < 16e6                     # published: $10 to 13 million, and more for AI


def test_the_last_to_come_sets_the_time(sample):
    e = cost.estimate(sample)
    assert e.waits_for == "transformer" and e.waiting > 0 and e.delay == pytest.approx(e.waiting * sum(e.by_month.values()))
    sample.project.on_hand = {"transformer": 7}
    try:
        assert cost.estimate(sample).waits_for == "generator"
        sample.project.on_hand = {"transformer": 6}  # one short: the project waits for that one
        assert cost.estimate(sample).waits_for == "transformer"
    finally:
        sample.project.on_hand = {}


def test_any_setting_may_be_zero(sample):
    costs = cost.load_costs()
    e = cost.estimate(sample, costs, {name: 0 for name in costs.settings})
    assert e.total == pytest.approx(sum(r.cost for r in e.rows)) and e.delay == 0 and e.interest == 0
    with pytest.raises(ValueError, match="'rents' is not one of the settings"):
        cost.estimate(sample, costs, {"rents": 1})


def test_a_model_with_its_own_price_uses_it(sample):
    costs = cost.load_costs()
    quote = cost.Price(price=100000, per="each", source="a quote")
    costs = costs.model_copy(update={"models": {"mtu 20V4000 DS3000": quote}})
    assert next(r for r in cost.estimate(sample, costs).rows if r.what == "generator").cost == 700000


def test_a_needless_bend_costs_money(sample):
    run_ = next(r for r in sample.runs if r.id == "CHWS-1-H")
    straight, was = cost.estimate(sample).total, sample.points[run_.id]
    a, b = was[0], was[-1]
    middle = (a[1] + b[1]) / 2
    try:
        sample.points[run_.id] = [a, (a[0], middle, a[2]), (a[0] + 1.3, middle, a[2]), (a[0] + 1.3, b[1], a[2])]
        assert cost.estimate(sample).total > straight
    finally:
        sample.points[run_.id] = was


def test_the_price_goes_up_in_steps():
    (nine, _, _), (ten, _, more), (eleven, _, _) = cost.at_loads(None, [9, 10, 11])
    assert ten.total - nine.total > 10 * (eleven.total - ten.total) and "+1 generator" in more
    assert "| 10 MW |" in cost.loads_table([(ten, 0, more)])


def test_the_report_has_it_and_says_it_is_no_quote(sample):
    text = report(sample.project, sample.designs, sample.g)
    assert "## Cost and time" in text and "not a quote" in text and "Not counted: land" in text


@pytest.mark.parametrize("change, error", [({"costs": {"rent": -1}}, "costs: give a name and a number"), ({"costs": {"rent": "1 + 1"}}, "costs: give a name"), ({"on_hand": {"ups": True}}, "on_hand: give a name")])
def test_a_projects_own_costs_are_plain_numbers(change, error):
    from project import PROJECT_DIR, PROJECT_FILE, Project, load_template
    from units import read_yaml
    with pytest.raises(ValueError, match=error):
        Project(read_yaml(PROJECT_DIR / PROJECT_FILE) | change, load_template())
