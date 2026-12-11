import pytest
from graph_engine import Graph, build_graph


@pytest.fixture
def g():
    """A fresh graph for every test, so tests can't affect each other."""
    return build_graph()


def test_racks_from_load_and_density(g):
    assert g.get("racks") == 250                 # ceil(10000 / 40)

def test_floor_load(g):
    assert g.get("floor_load_kpa") == pytest.approx(3.924)

def test_density_change_recomputes_downstream(g):
    g.get("facility_kw")                         # compute once
    g.set("density_kw", 80)
    assert g.get("racks") == 125
    assert g.get("hall_area_m2") == pytest.approx(375)
    assert not g.nodes["facility_kw"].dirty      # not downstream: untouched

def test_cycle_is_reported():
    g = Graph()
    g.add("a", "b + 1")
    g.add("b", "a + 1")
    with pytest.raises(ValueError, match="cycle"):
        g.get("a")

def test_unknown_node_is_reported(g):
    g.add("oops", "racks * rack_wieght_kg")
    with pytest.raises(ValueError, match="unknown node 'rack_wieght_kg'"):
        g.get("oops")

def test_stack_clean_after_error(g):
    g.set("density_kw", 0)
    with pytest.raises(ZeroDivisionError):
        g.get("hall_area_m2")
    g.set("density_kw", 40)
    assert g.get("hall_area_m2") == pytest.approx(750)   # no false cycle