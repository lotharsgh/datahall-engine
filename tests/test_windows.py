"""Windows: sizes from a catalog, walls, sills, openings that overlap, and the studio's window schedule."""
import re

import pytest
import yaml

import graph_engine
import window_table as wt
from door_table import measurement, neighbours, wall_sketch
from doors import Door
from openings import clashes, in_wall, opening_problem, overlap_problem
from rules import WINDOW_CATALOG, load_window_catalog, load_window_schedule
from sample_design import drawn, sample_graph, studio_page
from schedule_file import save_files, update_entries
from view import DRAWING, scene
from windows import Window, WindowCatalog, WindowSize, window_boxes, windows_section

CATALOG = WindowCatalog(catalog="windows", source="test maker", sizes={
    "W1": WindowSize(width="3 ft", height="4 ft"), "W2": WindowSize(width=1.5, height=1.2),
    "Big": WindowSize(width="12 ft", height="12 ft", source="special order")})


def window(room="kitchen", side="outside_x1", type="W1", **more):
    return Window(between=(room, side), type=type, source="test", **more)


def failed(g):
    return {n.name: g.failure(n.name) for n in g.violations()}


# ---------------------------------------------------------------- the engine

def test_a_window_takes_its_size_from_its_type_and_the_default_sill():
    g = sample_graph(windows=[window(), window("office_1", type="W2", sill="2 ft")], catalog=CATALOG)
    k = "window_kitchen_outside_x1"
    assert (g.get(f"{k}_width_m"), g.get(f"{k}_height_m")) == pytest.approx((0.9144, 1.2192))
    assert g.get(f"{k}_sill_m") == g.get("default_window_sill_m")
    assert g.get("window_office_1_outside_x1_sill_m") == pytest.approx(0.6096)
    assert g.get(f"{k}_offset_m") == pytest.approx((g.get("kitchen_width_m") - 0.9144) / 2)      # centred
    assert failed(g) == {}


def test_changing_a_type_changes_every_window_of_it():
    g = sample_graph(windows=[window(), window("office_1"), window("office_2", type="W2")], catalog=CATALOG)
    g.set("window_type_w1_width_m", 1.1)
    assert [g.get(f"window_{r}_outside_x1_width_m") for r in ("kitchen", "office_1", "office_2")] == [1.1, 1.1, 1.5]


def test_only_the_types_in_use_are_counted_and_reported(tmp_path):
    g = sample_graph(windows=[window(), window("office_1"), window("office_2", type="W2")], catalog=CATALOG)
    assert g.glazing.used() == {"W1": 2, "W2": 1}
    assert "window_type_big_width_m" not in g.nodes
    g.report(str(tmp_path / "r.md"))
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "## Windows" in text and "| W1 | 3'-0\" | 4'-0\" | 2 | test maker |" in text and "special order" not in text
    assert any(line.startswith("| Kitchen to outside (x1 side) | W1 |") for line in windows_section(g)[1])


@pytest.mark.parametrize("w, check, words", [
    (window(type="Big"), "windows_fit_ok", "Kitchen to outside (x1 side)"),             # wider than the wall
    (window(sill="13 ft"), "windows_fit_ok", "Kitchen"),                                # 13 + 4 ft, over the ceiling
    (window(sill=-0.1), "windows_fit_ok", "Kitchen"),                                   # below the floor
    (window(offset="6 ft"), "windows_fit_ok", "Kitchen"),                               # past the wall's end
    (window(side="outside_x0"), "windows_join_ok", "Kitchen to outside (x0 side)")])
def test_a_window_that_cannot_be_built_fails_by_name(w, check, words):
    g = sample_graph(windows=[w], catalog=CATALOG)
    assert words in failed(g)[check]
    assert opening_problem(g, list(g.glazing.windows)[0]) != ""


def test_a_window_is_drawn_from_its_sill_up():
    g = sample_graph(windows=[window(sill="3 ft")], catalog=CATALOG)
    (x, y, z, dx, dy, dz), = window_boxes(g)
    assert (z, dy, dz, dx) == pytest.approx((0.9144, 0.9144, 1.2192, g.get("exterior_wall_m")))
    assert x + dx == pytest.approx(g.get("slab_length_m"))                              # flush with the slab's edge
    layer = next(l for l in scene(g)["layers"] if l["name"] == "windows")
    assert layer["color"] == DRAWING.layers["windows"].color and len(layer["boxes"]) == 1
    assert window_boxes(sample_graph(windows=[window(side="outside_x0")], catalog=CATALOG)) == []     # no wall to be in


def test_no_windows_at_all():
    g = sample_graph()
    assert g.glazing is None and window_boxes(g) == []
    assert "windows" not in [l["name"] for l in scene(g)["layers"]]


@pytest.mark.parametrize("windows, why", [
    ([window(type="W9")], "type 'W9' isn't in catalog"), ([window("attic")], "'attic' is not a room"),
    ([window("outside_x0")], "isn't a window between two places"), ([window(), window()], "give one a name")])
def test_mistakes_are_rejected_with_a_reason(windows, why):
    with pytest.raises(ValueError, match=why):
        sample_graph(windows=windows, catalog=CATALOG)


# ---------------------------------------------------------------- openings in one wall

def test_a_window_on_top_of_a_door_fails_and_names_both():
    g = sample_graph(windows=[window("lobby")], catalog=CATALOG)                        # both centred
    assert set(failed(g)) == {"openings_apart_ok"}
    assert "door Lobby to outside (x1 side) and window Lobby to outside (x1 side)" in failed(g)["openings_apart_ok"]
    assert clashes(g) == [("door_lobby_outside_x1", "window_lobby_outside_x1")]
    assert overlap_problem(g, "window_lobby_outside_x1") == "it overlaps the door Lobby to outside (x1 side)"


@pytest.mark.parametrize("more, clear", [
    ({"offset": "0 ft"}, True),                                                         # the door starts at 3 ft: they touch
    ({"offset": "1 in"}, False),
    ({"offset": "6 ft"}, True),                                                         # past the door
    ({"sill": "7 ft"}, True),                                                           # over the 7 ft door
    ({"sill": "6 ft 11 in"}, False)])
def test_beside_or_above_is_clear(more, clear):
    more = {k: measurement(v) for k, v in more.items()}
    g = sample_graph(windows=[window("lobby", **more)], catalog=CATALOG)
    assert ("openings_apart_ok" in failed(g)) is not clear


def test_two_windows_and_two_doors_in_one_wall():
    pair = [window("mechanical", offset="2 ft"), window("mechanical", offset="6 ft", name="second")]
    assert failed(sample_graph(windows=pair, catalog=CATALOG)) == {}
    close = [pair[0], pair[1].model_copy(update={"offset": "4 ft"})]
    assert "(second)" in failed(sample_graph(windows=close, catalog=CATALOG))["openings_apart_ok"]
    doors = [*sample_graph().access.doors.values(), Door(between=("corridor", "mechanical"), name="side", width="3 ft", height="7 ft", source="t")]
    assert "openings_apart_ok" in failed(sample_graph(doors))                           # doors are checked against each other too


def test_a_window_keeps_its_distance_from_the_side_walls():
    margin = {k: sample_graph(windows=[window(offset=k)], catalog=CATALOG) for k in ("18 in", "17 in")}
    assert failed(margin["18 in"]) == {}                                                # exactly enough
    assert failed(margin["17 in"]) == {"windows_side_ok": "A window is too close to a side wall: Kitchen to outside (x1 side), "
                                                          "1'-5\" from a side wall, and it needs 1'-6\""}


def test_free_stretches_say_where_there_is_room():
    g = sample_graph()
    ft = lambda n: n * 0.3048
    free = lambda bottom, height: wt.free_stretches(g, "lobby", "outside_x1", ft(9), ft(bottom), ft(height))
    assert free(3, 4) == [pytest.approx((0, ft(3))), pytest.approx((ft(6), ft(9)))]     # either side of the door
    assert free(7, 2) == [pytest.approx((0, ft(9)))]                                    # over it
    clear = wt.free_stretches(g, "lobby", "outside_x1", ft(9), ft(3), ft(4), margin=ft(1.5))
    assert clear == [pytest.approx((ft(1.5), ft(3))), pytest.approx((ft(6), ft(7.5)))]  # and off the side walls
    assert [k for k, *_ in in_wall(g, "outside_x1", "lobby")] == ["door_lobby_outside_x1"]


def test_the_sketch_shows_what_is_already_there():
    svg = wall_sketch(8, 1, 0, "left", lambda m: f"{m:g} m", [(4, 2)])
    assert '<rect x="220.0" y="38" width="100.0"' in svg and "already there" in svg


# ---------------------------------------------------------------- the catalog

@pytest.mark.parametrize("sizes, why", [
    ({"W1": {"width": "3 ft", "height": "0 ft"}}, "needs a width and a height"), ({"W 1": {"width": 1, "height": 1}}, "a type is a letter"),
    ({"W1": {"width": 1, "height": 1}, "w1": {"width": 2, "height": 1}}, "only in capitals"), ({"W1": {"width": "3 kg", "height": 1}}, "converted"),
    ({"W1": {"width": "kitchen_width_m", "height": 1}}, "can't read")])
def test_a_bad_catalog_is_rejected(tmp_path, sizes, why):
    path = tmp_path / "windows.yaml"
    path.write_text(yaml.safe_dump({"catalog": "windows", "source": "t", "sizes": sizes}), encoding="utf-8")
    with pytest.raises(ValueError, match=f"(?s)catalog/windows.yaml.*{why}"):
        load_window_catalog(path)


def test_the_projects_own_windows_load_and_survive_a_round_trip():
    g, listed = graph_engine.build_graph(), load_window_schedule() or []
    catalog = load_window_catalog()
    assert len(g.glazing.windows if g.glazing else []) == len(listed)
    again = wt.catalog_from_rows(wt.size_rows(catalog), catalog)
    text = WINDOW_CATALOG.read_text(encoding="utf-8")
    assert update_entries(text, "sizes", again.sizes, WindowSize) == text
    path = WINDOW_CATALOG.parent.parent / "schedules" / "windows.yaml"
    windows, waiting = wt.windows_from_rows(wt.window_rows(listed, g.layout), g.layout, listed, catalog)
    assert waiting == [] and update_entries(path.read_text(encoding="utf-8"), "windows", windows, Window) == path.read_text(encoding="utf-8")


FILE = """\
catalog: windows
source: maker      # call them
sizes:             # openings
  W1: {width: 3 ft, height: 4 ft}   # the usual
  # wide ones
  W2: {width: 1.5, height: 1.2}
# end
"""


def test_a_catalog_keeps_its_comments():
    sizes = WindowCatalog.model_validate(yaml.safe_load(FILE)).sizes
    assert update_entries(FILE, "sizes", sizes, WindowSize) == FILE
    wider = sizes | {"W1": WindowSize(width="4 ft", height="4 ft")}
    assert update_entries(FILE, "sizes", wider, WindowSize) == FILE.replace("width: 3 ft", "width: 4 ft")
    more = sizes | {"W3": WindowSize(width="5 ft", height="4 ft", source="new")}
    assert update_entries(FILE, "sizes", more, WindowSize) == FILE.replace("# end", "  W3: {width: 5 ft, height: 4 ft, source: new}\n# end")
    gone = update_entries(FILE, "sizes", {"W1": sizes["W1"]}, WindowSize)
    assert "W2" not in gone and "# wide ones" in gone and "# call them" in gone
    none = update_entries(FILE, "sizes", {}, WindowSize)
    assert yaml.safe_load(none)["sizes"] == {} and yaml.safe_load(update_entries(none, "sizes", sizes, WindowSize)) == yaml.safe_load(FILE)


def test_files_are_saved_together_or_not_at_all(tmp_path):
    good, bad = tmp_path / "windows.yaml", tmp_path / "other.yaml"
    good.write_text(FILE, encoding="utf-8")
    bad.write_text("nothing: here\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no windows: list"):
        save_files([(good, "sizes", {}, WindowSize), (bad, "windows", [], Window)])
    assert good.read_text(encoding="utf-8") == FILE


# ---------------------------------------------------------------- the tables

LAYOUT = sample_graph().layout


def test_rows_go_both_ways():
    listed = [window(), window("lobby", sill="2 ft", offset="6 in", name="side")]
    assert wt.windows_from_rows(wt.window_rows(listed, LAYOUT), LAYOUT, listed, CATALOG) == (listed, [])


@pytest.mark.parametrize("cells, why", [
    ({"Type": "W9"}, "there is no size 'W9'"), ({"Sill": "__import__('os')"}, "can't read"), ({"Sill": "clear_height_m"}, "can't read"),
    ({"Room": "Attic"}, "not a room"), ({"Name": "Bad Name"}, "name: ")])
def test_a_bad_row_is_named(cells, why):
    rows = wt.window_rows([window(), window("lobby")], LAYOUT)
    rows[1].update(cells)
    with pytest.raises(ValueError, match=f"window table, row 2: .*{re.escape(why)}"):
        wt.windows_from_rows(rows, LAYOUT, [], CATALOG)


def test_a_row_without_a_type_waits_and_there_is_a_limit():
    rows = wt.window_rows([window(), window("lobby")], LAYOUT)
    rows[0]["Type"] = None
    assert wt.windows_from_rows(rows, LAYOUT, [], CATALOG)[1] == [1]
    with pytest.raises(ValueError, match="at most"):
        wt.windows_from_rows(rows * 60, LAYOUT, [], CATALOG)


@pytest.mark.parametrize("row, why", [
    ({"Type": "W1", "Width": "1 ft", "Height": "1 ft"}, "window size W1: there is already"),
    ({"Type": "w1", "Width": "1 ft", "Height": "1 ft"}, "only in capitals"),
    ({"Type": "W7", "Width": "wide", "Height": "1 ft"}, "window size W7: can't read 'wide'"),
    ({"Type": "W7", "Width": "0 ft", "Height": "1 ft"}, "window size W7: a window needs"),
    ({"Type": "7", "Width": "1 ft", "Height": "1 ft"}, "a type is a letter")])
def test_a_bad_size_is_named(row, why):
    with pytest.raises(ValueError, match=why):
        wt.catalog_from_rows([*wt.size_rows(CATALOG), row], CATALOG)


def test_only_sizes_that_fit_are_offered():
    assert wt.fitting(CATALOG, 2.4384, 4.2) == ["W1", "W2"]                             # an 8 ft wall
    assert wt.fitting(CATALOG, 1.0, 4.2) == ["W1"] and wt.fitting(CATALOG, 0, 0) == []
    assert wt.next_type({"w1", "w2", "big"}) == "W3" and wt.next_type(set()) == "W1"


def test_the_room_list_leaves_out_the_outside():
    near = neighbours(sample_graph())
    assert "Kitchen" in wt.rooms_first(near) and not [p for p in wt.rooms_first(near) if p.startswith("Outside")]


# ---------------------------------------------------------------- the studio page itself (needs streamlit)

@pytest.fixture
def page(monkeypatch, tmp_path):
    """The studio on a frozen project it may save in, with Windows open."""
    return click(studio_page(monkeypatch, tmp_path, can_save=True), "schedule:Windows")


def click(app, key):
    """Press a button by key."""
    app.button(key=key).click().run()
    assert not app.exception, app.exception
    return app


def choose_wall(app, room, side):
    """Open Add window and name a wall."""
    click(app, "add_window")
    app.selectbox(key="add_window_from:1").set_value(room).run()
    app.selectbox(key=f"add_window_to:1:{room}").set_value(side).run()
    assert not app.exception, app.exception
    return app.selectbox(key=f"add_window_type:1:{room}:{side}")


def test_adding_a_window_saving_it_and_undoing(page, tmp_path):
    kind = choose_wall(page, "Kitchen", "Outside (x1 side)")
    assert kind.options
    kind.select_index(0).run()
    click(page, "add_window_save:1")
    assert not page.error and len(page.session_state["window_rows"]["windows"]) == 1
    assert page.session_state["window_rows"]["windows"][0]["Sill"] == ""                # untouched: it follows the default
    click(page, "window_save")
    text = (tmp_path / "schedules" / "windows.yaml").read_text(encoding="utf-8")
    assert text.startswith("# frozen") and "[kitchen, outside_x1]" in text
    click(page, "window_undo_step")
    assert page.session_state["window_rows"]["windows"] == []


def test_adding_a_size_makes_it_a_choice(page):
    click(page, "add_size")
    page.text_input(key="add_size_type:1").set_value("Tiny").run()
    page.text_input(key="add_size_width:1").set_value("6 in").run()
    page.text_input(key="add_size_height:1").set_value("6 in").run()
    click(page, "add_size_save:1")
    assert page.session_state["window_rows"]["sizes"][-1]["Type"] == "Tiny"


def test_doors_and_windows_undo_separately(page):
    choose_wall(page, "Kitchen", "Outside (x1 side)").select_index(0).run()
    click(page, "add_window_save:1")
    assert [b.key for b in page.button if b.key in ("window_undo_step", "door_undo_step")] == ["window_undo_step"]
    click(page, "schedule:Doors")
    assert page.session_state["window_rows"]["windows"]                                 # still there with Doors open


def test_editing_a_window_to_another_room(page, tmp_path):
    choose_wall(page, "Kitchen", "Outside (x1 side)").select_index(0).run()
    page.text_input(key="add_window_sill:1").set_value("30 in").run()
    click(page, "add_window_save:1")
    click(page, "window_save")
    path = tmp_path / "schedules" / "windows.yaml"
    path.write_text(path.read_text(encoding="utf-8").rstrip() + "   # Ann's\n", encoding="utf-8")
    page.run()
    version = page.session_state["window_version"]
    page.ticks[f"windows:{version}"] = [0]
    click(page.run(), "edit_window")
    tag = f"{version}-0"
    assert page.text_input(key=f"add_window_sill:{tag}").value == "30 in"
    page.selectbox(key=f"add_window_from:{tag}").set_value("Office 1").run()
    page.selectbox(key=f"add_window_to:{tag}:Office 1").set_value("Outside (x1 side)").run()
    kind = page.selectbox(key=f"add_window_type:{tag}:Office 1:Outside (x1 side)")
    assert kind.value == "W1"                                                           # it still fits, so it stays chosen
    click(page, f"add_window_save:{tag}")
    assert not page.error and len(page.session_state["window_rows"]["windows"]) == 1
    click(page, "window_save")
    text = path.read_text(encoding="utf-8")
    assert "[office_1, outside_x1]" in text and "kitchen" not in text and text.endswith("# Ann's\n")


def test_a_window_being_edited_does_not_overlap_itself(page):
    choose_wall(page, "Kitchen", "Outside (x1 side)").select_index(0).run()
    click(page, "add_window_save:1")
    page.ticks["windows:2"] = [0]
    click(page.run(), "edit_window")
    assert not [c for c in page.caption if "overlaps" in c.value]
    page.text_input(key="add_window_offset:2-0").set_value("2 ft").run()
    click(page, "add_window_save:2-0")
    assert not page.error and page.session_state["window_rows"]["windows"][0]["From wall's near end"] == "2 ft"


def test_deleting_a_window_asks_first(page):
    assert page.button(key="edit_window").disabled and page.button(key="delete_window").disabled
    choose_wall(page, "Kitchen", "Outside (x1 side)").select_index(0).run()
    click(page, "add_window_save:1")
    page.ticks["windows:2"] = [0]
    click(page.run(), "delete_window")
    assert "this window" in page.warning[0].value and "Kitchen to Outside (x1 side)" in page.warning[0].value
    assert len(page.session_state["window_rows"]["windows"]) == 1
    click(page, "delete_window_yes:2")
    assert page.session_state["window_rows"] is None                                    # as in the file again: no windows
    click(page, "window_undo_step")
    assert len(page.session_state["window_rows"]["windows"]) == 1


def edit_size(app, version, which):
    """Tick a size and press Edit; returns the key ending its fields use."""
    app.ticks[f"sizes:{version}"] = [which]
    click(app.run(), "edit_size")
    return f"{version}-{which}"


def test_editing_a_size_keeps_its_type_and_its_place(page, tmp_path):
    assert page.button(key="edit_size").disabled and page.button(key="delete_size").disabled
    tag = edit_size(page, 1, 0)
    assert page.text_input(key=f"add_size_type:{tag}").disabled and page.text_input(key=f"add_size_width:{tag}").value == "3 ft"
    page.text_input(key=f"add_size_width:{tag}").set_value("4 ft").run()
    click(page, f"add_size_save:{tag}")
    assert not page.error
    assert [(r["Type"], r["Width"]) for r in page.session_state["window_rows"]["sizes"]] == [("W1", "4 ft"), ("W2", "5 ft")]
    click(page, "window_save")
    assert yaml.safe_load((tmp_path / "catalog" / "windows.yaml").read_text(encoding="utf-8"))["sizes"]["W1"]["width"] == "4 ft"


def test_a_size_cannot_outgrow_the_walls_its_windows_are_in(page):
    choose_wall(page, "Kitchen", "Outside (x1 side)").select_index(0).run()
    click(page, "add_window_save:1")
    tag = edit_size(page, 2, 0)
    assert any("1 window of this type" in c.value for c in page.caption)
    page.text_input(key=f"add_size_width:{tag}").set_value("60 ft").run()
    click(page, f"add_size_save:{tag}")
    assert "as it was. Kitchen to Outside (x1 side):" in page.error[0].value
    assert page.session_state["window_rows"]["sizes"][0]["Width"] == "3 ft"


def test_deleting_a_size_asks_first_and_refuses_one_in_use(page):
    choose_wall(page, "Kitchen", "Outside (x1 side)").select_index(0).run()
    click(page, "add_window_save:1")
    page.ticks["sizes:2"] = [0]
    click(page.run(), "delete_size")
    assert "Kitchen to Outside (x1 side): W1" in page.error[0].value and not page.warning
    click(page, "delete_size_ok:2")
    page.ticks["sizes:2"] = [1]
    click(page.run(), "delete_size")
    assert "W2: 5 ft x 4 ft" in page.warning[0].value
    click(page, "delete_size_yes:2")
    assert not page.error and [r["Type"] for r in page.session_state["window_rows"]["sizes"]] == ["W1"]
    click(page, "window_undo_step")
    assert len(page.session_state["window_rows"]["sizes"]) == 2


def test_the_drawing_shows_a_window_before_it_is_saved(page):
    kind = choose_wall(page, "Kitchen", "Outside (x1 side)")
    assert drawn(page, "windows") is None
    kind.select_index(0).run()
    (x, y, z, dx, dy, dz), = drawn(page, "windows")
    assert not page.session_state["window_rows"]
    page.text_input(key="add_window_sill:1").set_value("4 ft").run()
    page.text_input(key="add_window_offset:1").set_value("2 ft").run()
    now, = drawn(page, "windows")
    assert now[1] < y and now[2] == pytest.approx(4 * 0.3048, abs=1e-3)
    click(page, "add_window_cancel:1")
    assert drawn(page, "windows") is None


def test_the_drawing_shows_a_size_before_it_is_saved(page):
    choose_wall(page, "Kitchen", "Outside (x1 side)").select_index(0).run()
    click(page, "add_window_save:1")
    tag = edit_size(page, 2, 0)
    page.text_input(key=f"add_size_width:{tag}").set_value("4 ft").run()
    assert drawn(page, "windows")[0][4] == pytest.approx(4 * 0.3048, abs=1e-3)
    assert page.session_state["window_rows"]["sizes"][0]["Width"] == "3 ft"


def test_opening_one_tables_fields_closes_the_others(page):
    click(page, "add_size")
    assert not [b for b in page.button if b.key in ("add_window", "edit_window")]
    click(page, "add_size_cancel:1")
    assert [b for b in page.button if b.key == "add_window"]


def test_every_size_can_be_deleted(page):
    page.ticks["sizes:1"] = [0, 1]
    click(page.run(), "delete_size")
    click(page, "delete_size_yes:1")
    assert not page.error and page.session_state["window_rows"]["sizes"] == []
    click(page, "add_window")
    click(page, "add_window_cancel:2")
    click(page, "window_save")
    assert not page.error
