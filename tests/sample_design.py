"""The design the layout tests run on: the real rule files with a frozen building layout."""
import json
import re
import tempfile
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import yaml

from rules import RULES_DIR, load_rules
from units import read_yaml

LAYOUT = Path(__file__).parent / "data" / "sample_layout.yaml"
LISTS = ("rooms", "entrance", "walls", "room_rules", "doors", "exits", "routes")


@lru_cache(maxsize=2)
def _frozen_rules(with_doors):
    """The rule files' text with the frozen layout in them: {file name: text}, worked out once for all the tests."""
    layout, texts = read_yaml(LAYOUT), {}
    if not with_doors:
        del layout["doors"]
    for path in RULES_DIR.glob("*.yaml"):
        data = read_yaml(path)
        for name in LISTS:
            data.pop(name, None)
        if data["discipline"] == "architectural":
            data |= layout
        texts[path.name] = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    return texts


def _write_rules(folder, with_doors):
    """Write the frozen rule files to a new folder."""
    folder.mkdir()
    for name, text in _frozen_rules(with_doors).items():
        (folder / name).write_text(text, encoding="utf-8")


def frozen_project(folder, site=None):
    """Write a small project with the frozen layout: rules/, catalog/, and place/ for the project's own folder.

    Args:
        folder: An existing empty folder.
        site: A site layout as plain data, or None for a building without one.

    Returns:
        The folder. Its place/ holds the frozen doors and no windows; its catalog has two sizes.
    """
    folder = Path(folder)
    doors = read_yaml(LAYOUT)["doors"]
    _write_rules(folder / "rules", with_doors=False)
    sizes = {"W1": {"width": "3 ft", "height": "4 ft"}, "W2": {"width": "5 ft", "height": "4 ft"}}
    for name, data in (("place/doors", {"doors": doors}), ("place/windows", {"windows": []}),
                       ("catalog/windows", {"catalog": "windows", "source": "test maker", "sizes": sizes}),
                       *([("place/site", site)] if site else [])):
        path = folder / f"{name}.yaml"
        path.parent.mkdir(exist_ok=True)
        path.write_text("# frozen for the tests\n" + yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return folder


def studio_page(monkeypatch, folder, can_save=False, site=None):
    """Run app.py without a browser on a frozen project, never on the architect's own files.

    Args:
        monkeypatch: Pytest's fixture; it puts everything back after the test.
        folder: Where to write the project.
        site: A site layout as plain data, or None; the stand-in engines need one.
        can_save: True to show Save to project, which then writes in `folder`.

    Returns:
        Streamlit's AppTest, after its first run. Its `ticks` stands in for the mouse, which AppTest
        has no way to use in a table: {"doors:1": [0, 2]} ticks two rows of the table with that key.
        Its `frames` holds the viewer pages drawn so far; see drawn(). Its `asked` holds the project named
        in each build.
    """
    import pytest
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    import streamlit as st

    import graph_engine
    import rules
    import schedule_file
    project = home = frozen_project(folder, site)
    asked = []
    ticks, frames, real_table, real_frame = {}, [], st.dataframe, st.iframe

    def frame(page_html, **options):
        """The real viewer frame, with its page kept."""
        frames.append(page_html)
        return real_frame(page_html, **options)

    def table(data, key=None, **options):
        """The real table, with the rows in `ticks` ticked."""
        drawn = real_table(data, key=key, **options)
        return SimpleNamespace(selection=SimpleNamespace(rows=ticks[key])) if key in ticks else drawn

    def build_graph(doors=None, windows=None, catalog=None, project=None):
        """The frozen project's design, whichever project the studio asks for; `asked` keeps the names."""
        asked.append(project)
        catalog = catalog or rules.load_window_catalog(home / "catalog" / "windows.yaml")
        return load_rules(home / "rules", doors, home / "place", windows, catalog)

    monkeypatch.setattr(st, "dataframe", table)
    monkeypatch.setattr(st, "iframe", frame)
    monkeypatch.setattr(graph_engine, "build_graph", build_graph)
    monkeypatch.setattr(rules, "RULES_DIR", project / "rules")
    monkeypatch.setattr(rules, "WINDOW_CATALOG", project / "catalog" / "windows.yaml")
    monkeypatch.setattr(schedule_file, "saving_allowed", lambda setting, host: can_save)
    page = AppTest.from_file(str(Path(graph_engine.__file__).parent / "app.py"), default_timeout=120).run()
    assert not page.exception, page.exception
    page.ticks, page.frames, page.asked = ticks, frames, asked
    return page


def drawn(page, layer):
    """What the studio's viewer shows of one layer now: its boxes or lines, or None when the layer isn't there."""
    data = re.search(r"window\.SCENE = (.*?);</script>", page.frames[-1], re.S)[1]
    found = [l for l in json.loads(data)["layers"] if l["name"] == layer]
    return (found[0].get("boxes") or found[0].get("lines")) if found else None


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
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "rules"
        _write_rules(folder, with_doors=True)
        return load_rules(folder, doors, windows=windows, catalog=catalog)
