"""Tests for the rule files: every worked example, plus the loader's guardrails."""
import pytest

from graph_engine import build_graph, evaluate
from rules import load_rule_files, load_rules


# ---------------------------------------------------------------- worked examples from rules/*.yaml

def all_examples():
    cases = []
    for path, rf in load_rule_files():
        for n, ex in enumerate(rf.examples, 1):
            cases.append(pytest.param(ex, id=f"{path.stem}-{n}-{ex.node}"))
    return cases


@pytest.fixture(scope="module")
def design():
    """One design for all the worked examples: they read its formulas and never change it."""
    return build_graph()


@pytest.mark.parametrize("ex", all_examples())
def test_worked_example(ex, design):
    g = design
    assert ex.node in g.nodes, f"example names unknown node '{ex.node}'"
    node = g.nodes[ex.node]
    assert node.formula, f"'{ex.node}' is an input; examples are for calculations and checks"
    # An example must give exactly the rule's direct inputs, no more and no fewer.
    assert set(ex.given) == set(node.deps), (
        f"example for '{ex.node}' must give {sorted(node.deps)}, got {sorted(ex.given)}")
    result = evaluate(node.formula, ex.given)
    if isinstance(ex.expect, bool):
        assert result is ex.expect, ex.note
    else:
        assert result == pytest.approx(ex.expect, rel=ex.rel), ex.note


def test_every_calculation_and_check_has_an_example():
    covered = {ex.node for _, rf in load_rule_files() for ex in rf.examples}
    # Nodes a loader writes from a list (such as rooms) have a schedule; test_rooms.py checks those formulas.
    rules = {n.name for n in build_graph().nodes.values() if n.formula and not n.schedule}
    assert rules - covered == set(), f"rules without a worked example: {sorted(rules - covered)}"


# ---------------------------------------------------------------- loader guardrails

def write(folder, name, text):
    (folder / name).write_text(text, encoding="utf-8")


def test_input_without_source_is_rejected(tmp_path):
    write(tmp_path, "a.yaml", "discipline: a\ninputs:\n  - {name: x, value: 1, category: criterion}\n")
    with pytest.raises(ValueError, match="(?s)a.yaml.*source"):
        load_rules(tmp_path)


def test_misspelled_field_is_rejected(tmp_path):
    write(tmp_path, "a.yaml",
          "discipline: a\ninputs:\n  - {name: x, value: 1, category: criterion, source: s, unit: m}\n")
    with pytest.raises(ValueError, match="unit"):
        load_rules(tmp_path)


def test_unknown_category_is_rejected(tmp_path):
    write(tmp_path, "a.yaml",
          "discipline: a\ninputs:\n  - {name: x, value: 1, category: guess, source: s}\n")
    with pytest.raises(ValueError, match="category"):
        load_rules(tmp_path)


def test_same_name_in_two_files_is_rejected(tmp_path):
    write(tmp_path, "a.yaml", "discipline: a\ninputs:\n  - {name: x, value: 1, category: criterion, source: s}\n")
    write(tmp_path, "b.yaml", "discipline: b\ninputs:\n  - {name: x, value: 2, category: criterion, source: s}\n")
    with pytest.raises(ValueError, match="'x' is defined in both a.yaml and b.yaml"):
        load_rules(tmp_path)


def test_formula_with_unknown_node_is_rejected_at_load(tmp_path):
    write(tmp_path, "a.yaml", "discipline: a\ncalculations:\n  - {name: y, formula: x * 2}\n")
    with pytest.raises(ValueError, match="unknown node 'x'"):
        load_rules(tmp_path)


def test_formula_syntax_error_names_the_file(tmp_path):
    write(tmp_path, "a.yaml",
          "discipline: a\ninputs:\n  - {name: x, value: 1, category: criterion, source: s}\n"
          "calculations:\n  - {name: y, formula: 'x +'}\n")
    with pytest.raises(ValueError, match="a.yaml: formula syntax error"):
        load_rules(tmp_path)


def test_rule_files_build_the_same_design_as_before():
    g = load_rules()
    assert g.get("racks") == 250
    area = (12 + 22 * 0.3048) * (14 * 1.2 + (7 * 4 + 6 * 6 + 2 * 6) * 0.3048)           # 10 ft and 12 ft past the rows; 4 ft and 6 ft aisles, and 6 ft at the sides
    assert g.get("hall_area_m2") == pytest.approx(area)
    assert g.get("floor_load_kpa") == pytest.approx(2943 / area)
    assert g.get("slab_ok") is True
    assert g.nodes["floor_load_kpa"].discipline == "structural"
