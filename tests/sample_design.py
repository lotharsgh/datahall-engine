"""The design the layout tests run on: the real rule files with a frozen building layout."""
import shutil
import tempfile
from pathlib import Path

import yaml

from rules import RULES_DIR, load_rules
from units import read_yaml

LAYOUT = Path(__file__).parent / "data" / "sample_layout.yaml"
DUMPER = getattr(yaml, "CSafeDumper", yaml.SafeDumper)          # the C writer where it is installed
LISTS = ("rooms", "walls", "room_rules", "doors", "exits", "routes")


def frozen_project(folder):
    """Write a small project with the frozen layout: rules/, schedules/ and catalog/, as the repo has them.

    Args:
        folder: An existing empty folder.

    Returns:
        The folder. Its schedules hold the frozen doors and no windows; its catalog has two sizes.
    """
    folder = Path(folder)
    layout = read_yaml(LAYOUT)
    doors = layout.pop("doors")
    shutil.copytree(RULES_DIR, folder / "rules")
    for path in (folder / "rules").glob("*.yaml"):
        data = read_yaml(path)
        for name in LISTS:
            data.pop(name, None)
        if data["discipline"] == "architectural":
            data |= layout
        path.write_text(yaml.dump(data, Dumper=DUMPER, allow_unicode=True, sort_keys=False), encoding="utf-8")
    sizes = {"W1": {"width": "3 ft", "height": "4 ft"}, "W2": {"width": "5 ft", "height": "4 ft"}}
    for name, data in (("schedules/doors", {"doors": doors}), ("schedules/windows", {"windows": []}),
                       ("catalog/windows", {"catalog": "windows", "source": "test maker", "sizes": sizes})):
        path = folder / f"{name}.yaml"
        path.parent.mkdir(exist_ok=True)
        path.write_text("# frozen for the tests\n" + yaml.dump(data, Dumper=DUMPER, sort_keys=False), encoding="utf-8")
    return folder


def studio_page(monkeypatch, folder, can_save=False):
    """Run app.py without a browser on a frozen project, never on the architect's own files.

    Args:
        monkeypatch: Pytest's fixture; it puts everything back after the test.
        folder: Where to write the project.
        can_save: True to show Save to project, which then writes in `folder`.

    Returns:
        Streamlit's AppTest, after its first run.
    """
    import pytest
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    import graph_engine
    import rules
    import schedule_file
    project = frozen_project(folder)

    def build_graph(doors=None, windows=None, catalog=None):
        """The frozen project's design."""
        catalog = catalog or rules.load_window_catalog(project / "catalog" / "windows.yaml")
        return load_rules(project / "rules", doors, project / "schedules", windows, catalog)

    monkeypatch.setattr(graph_engine, "build_graph", build_graph)
    monkeypatch.setattr(rules, "SCHEDULES_DIR", project / "schedules")
    monkeypatch.setattr(rules, "WINDOW_CATALOG", project / "catalog" / "windows.yaml")
    monkeypatch.setattr(schedule_file, "saving_allowed", lambda setting, host: can_save)
    page = AppTest.from_file(str(Path(graph_engine.__file__).parent / "app.py"), default_timeout=120).run()
    assert not page.exception, page.exception
    return page


def sample_graph(doors=None, windows=None, catalog=None):
    """Build the design with the layout from tests/data/ in place of the architect's.

    Args:
        doors: Doors to use in place of the frozen ones, as rules.load_rules() takes them.
        windows, catalog: Windows and their sizes, as rules.load_rules() takes them; the
            frozen layout has none.

    Returns:
        A Graph from the real rule files, whose rooms, walls, location rules, doors,
        exits and routes are the frozen ones, whatever rules/ says today.
    """
    layout = read_yaml(LAYOUT)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(shutil.copytree(RULES_DIR, Path(tmp) / "rules"))
        for path in folder.glob("*.yaml"):
            data = read_yaml(path)
            for name in LISTS:
                data.pop(name, None)
            if data["discipline"] == "architectural":
                data |= layout
            path.write_text(yaml.dump(data, Dumper=DUMPER, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return load_rules(folder, doors, windows=windows, catalog=catalog)
