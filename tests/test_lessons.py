"""The lessons in standards/design_lessons.yaml are each kept by a test that is there."""
import re
from pathlib import Path

import pytest

from coordination import Joined, read_design
from engines import run
from graph_engine import build_graph
from units import read_yaml

ROOT = Path(__file__).parent.parent


def test_every_lesson_is_kept_by_a_test():
    tests = {name for path in (ROOT / "tests").glob("test_*.py") for name in re.findall(r"^def (test_\w+)", path.read_text(encoding="utf-8"), re.M)}
    lessons = read_yaml(ROOT / "standards" / "design_lessons.yaml")["lessons"]
    assert lessons and all(l["lesson"] and l["why"] and l["kept_by"] for l in lessons)
    waiting = read_yaml(ROOT / "standards" / "design_lessons.yaml")["to_build"]
    assert all(l["lesson"] and l["why"] and l["done_when"] for l in waiting)
    assert {t for l in lessons for t in l["kept_by"]} - tests == set()


@pytest.mark.parametrize("over, kind, found", [("4 ft", "chilled water supply", True), ("30 ft", "chilled water supply", False), ("4 ft", "conduit", False)])
def test_a_short_step_sideways_is_found(over, kind, found):
    g = build_graph()
    y = float(over.split()[0]) * 0.3048
    at = lambda a, b: {"x": a, "y": b, "bottom": "6 ft below ground"}
    path = [at(-60.0, 60.0), at(-50.0, 60.0), at(-50.0, 60.0 + y), at(-40.0, 60.0 + y)]
    size = {"diameter": "6 in"} if "water" in kind else {"width": "6 in", "height": "6 in"}
    data = {"discipline": "mechanical" if "water" in kind else "electrical", "source": "a test",
            "runs": [{"id": "R-1", "type": kind, "from": "chiller_yard", "to": "chiller_yard", "path": path} | size]}
    model = Joined([read_design(data, "test", g.project.template)], g, g.project)
    assert ("needless bends" in {f.check for f in model.findings()}) == found


@pytest.mark.parametrize("mw, minutes", [(3, 5), (10, 5), (10, 12), (13, 5)])
def test_the_sample_has_no_needless_bends(mw, minutes):
    g = build_graph()
    g.set("it_load_kw", mw * 1000)
    g.set("battery_run_time", minutes)
    g.project.given["it_load"] = mw * 1000
    assert "needless bends" not in {f.check for f in Joined(run(g.project, g), g, g.project).findings()}
