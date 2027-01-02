"""Room and yard sizes typed in the studio: what is read, what changes, and what is written back."""
from pathlib import Path

import pytest
import yaml

import sizes
from project import PROJECT_DIR
from rules import RULES_DIR
from sample_design import drawn, sample_graph, studio_page
from site_plan import SitePlan
from test_engines import big_site, building

FT = 0.3048
RULES = """rooms:   # the architect's
  - {name: electrical, label: Electrical, x: {after: outside}, length: 20 ft, width: 28 ft, source: "TBD: architect"}   # by the hall
  - {name: hall, length: hall_length_m, width: 9 m}
"""


@pytest.mark.parametrize("text, want", [("24 ft", 24 * FT), ("90 in", 2.286), ("7'-6\"", 2.286), ("8 m", 8)])
def test_a_size_is_a_measurement(text, want):
    assert sizes.metres(text) == pytest.approx(want)


@pytest.mark.parametrize("text", ["24", "", "0 ft", "-3 ft", "2000 ft", "3 kg", "hall_length_m", "9**9 m", "().__class__", "20 ft + 1 ft"])
def test_anything_else_is_refused(text):
    with pytest.raises(ValueError):
        sizes.metres(text)


def test_the_table_leaves_out_what_the_rules_work_out(tmp_path):
    g = building(tmp_path)
    plain = {n: {p.name: {"length": p.length, "width": p.width} for p in places}
             for n, places in (("rooms", g.layout.rooms.values()), ("yards", g.site.yards))}
    rows = {r["name"]: r for r in sizes.size_rows(g, plain)}
    assert (rows["electrical"]["Length"], rows["electrical"]["Width"]) == ("20 ft", "28 ft") and rows["electrical"]["list"] == "rooms"
    assert rows["data_hall"]["Length"] is None and rows["chillers"]["list"] == "yards"
    assert sizes.metres(rows["chillers"]["Length"]) == pytest.approx(130 * FT, rel=1e-5)


def test_only_what_was_typed_over_changes():
    before = [{"list": "rooms", "name": "electrical", "Place": "Electrical", "Length": "20 ft", "Width": None}]
    assert sizes.changes(before, before) == {}
    assert sizes.changes([before[0] | {"Length": "24'"}], before) == {("rooms", "electrical"): {"length": "288 in"}}
    with pytest.raises(ValueError, match="Electrical, length: "):
        sizes.changes([before[0] | {"Length": "big"}], before)


def test_a_bigger_room_and_yard_move_what_is_next_to_them(tmp_path):
    g = building(tmp_path)
    hall_entry, yard = g.get("hall_entry_y_m"), SitePlan(g).yards["chillers"]
    was = g.site
    sizes.resize(g, {("rooms", "electrical"): {"width": "38 ft"}, ("yards", "chillers"): {"length": "150 ft"}})
    assert g.get("hall_entry_y_m") == pytest.approx(hall_entry + 10 * FT)
    assert SitePlan(g).yards["chillers"].dx == pytest.approx(yard.dx + 20 * FT)
    assert was.yards[1].length == pytest.approx(130 * FT)                                                  # the one from the file is left alone
    sizes.resize(sample_graph(), {("rooms", "electrical"): {"width": "38 ft"}})                            # and a building with no site is fine


def test_saving_changes_only_the_sizes():
    new = sizes.update_sizes(RULES, "rooms", {("rooms", "electrical"): {"length": "24 ft", "width": "30 ft"}, ("yards", "x"): {"width": "1 ft"}})
    assert new == RULES.replace("20 ft", "24 ft").replace("28 ft", "30 ft")
    for changed in ({("rooms", "attic"): {"length": "1 ft"}}, {("rooms", "hall"): {"height": "1 ft"}}):
        with pytest.raises(ValueError, match="the file has no"):
            sizes.update_sizes(RULES, "rooms", changed)
    with pytest.raises(ValueError, match="doesn't read back"):
        sizes.update_sizes(RULES, "rooms", {("rooms", "hall"): {"width": "1 ft, x: 2"}})


def test_the_projects_own_files_can_be_changed():
    for path, name in ((PROJECT_DIR / "layout.yaml", "rooms"), (PROJECT_DIR / "site.yaml", "yards")):
        text = Path(path).read_text(encoding="utf-8").replace("\r\n", "\n")
        entries = sizes.listed(path, name)
        place, field = next((n, f) for n, e in entries.items() for f in ("width", "length") if sizes._typed(e[f]) or sizes.sizes_itself(e[f], n))
        new = sizes.update_sizes(text, name, {(name, place): {field: "77 ft"}})
        assert sum(a != b for a, b in zip(text.split("\n"), new.split("\n"))) == 1
    assert sizes.listed(Path("nowhere.yaml"), "rooms") == {}


def sized(page, place, field):
    """The field for one size."""
    return next(t for t in page.text_input if t.key.endswith(f":{place}:{field}"))


@pytest.fixture
def page(monkeypatch, tmp_path):
    """The studio with the sizes open, on a project it may save to; a slow test, so --all runs it."""
    page = studio_page(monkeypatch, tmp_path, can_save=True, site=big_site())
    page.button(key="schedule:Room and yard sizes").click().run()
    assert not page.exception, page.exception
    return page


def test_a_size_typed_in_the_studio_changes_the_drawing_and_can_be_undone(page):
    assert [m.value for m in page.markdown if m.value in ("**Room or yard**", "**Length**", "**Width**")] == ["**Room or yard**", "**Length**", "**Width**"] * 2
    before = drawn(page, "yards")
    sized(page, "chillers", "length").set_value("150 ft").run()
    assert not page.exception and drawn(page, "yards") != before
    sized(page, "chillers", "length").set_value("long").run()
    assert "Chiller yard, length" in page.error[0].value and drawn(page, "yards") != before                # the last that worked
    sized(page, "chillers", "length").set_value("150 ft").run()
    page.button(key="room_undo_all").click().run()
    assert drawn(page, "yards") == before


def test_sizes_are_saved_to_both_files(page, tmp_path):
    sized(page, "chillers", "width").set_value("120 ft").run()
    sized(page, "electrical", "width").set_value("38 ft").run()
    page.button(key="room_save").click().run()
    assert not page.exception, page.exception
    site = yaml.safe_load((tmp_path / "place" / "site.yaml").read_text(encoding="utf-8"))
    assert next(y for y in site["yards"] if y["name"] == "chillers")["width"] == "120 ft"
    found = [e for p in (tmp_path / "rules").glob("*.yaml") for e in (yaml.safe_load(p.read_text(encoding="utf-8")).get("rooms") or [])]
    assert next(r for r in found if r["name"] == "electrical")["width"] == "38 ft"
