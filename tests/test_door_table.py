"""The studio's door table: rows in, doors out, and nothing typed is ever run as code."""
import re

import pytest
import yaml

import graph_engine
from door_table import (COLUMNS, LENGTH, MOST_DOORS, doors_from_rows, entry_problem, follow, length_or_none, measurement,
                        neighbours, new_row, places, rows_from_doors, table_rows, wall_sketch)
from doors import Door, door_problem
from rules import SCHEDULES_DIR, load_door_schedule, load_rules
from sample_design import drawn, sample_graph, studio_page
from schedule_file import save_files, saving_allowed, update_entries
from units import to_internal


@pytest.fixture(scope="module")
def access():
    return sample_graph().access


def blank_row(**cells):
    """A row with every untouched cell None."""
    return dict.fromkeys(COLUMNS) | cells


def find(rows, a, b):
    return next(r for r in rows if (r["From"], r["To"]) == (a, b))


# ---------------------------------------------------------------- lengths

@pytest.mark.parametrize("typed, inches", [
    ("3 ft", 36), ("3ft", 36), ("90 in", 90), ('90"', 90), ("7'-6\"", 90), ("7' 6\"", 90), ("7'6\"", 90), ("7'", 84),
    ("7 ft 6 in", 90), ("7'-6 1/2\"", 90.5), ("1/2 in", 0.5), ("7 1/2 in", 7.5), ("  3 ft ", 36), ("7\u2019-6\u201d", 90)])
def test_lengths_as_people_write_them(typed, inches):
    assert to_internal(measurement(typed), "m") == pytest.approx(inches * 0.0254, rel=1e-5)


def test_metric_lengths():
    assert [to_internal(measurement(t), "m") for t in ("0.9 m", "90 cm", "900 mm")] == pytest.approx([0.9] * 3)


@pytest.mark.parametrize("typed", [
    "3", "", "wide", "-3 ft", "3 kg", "1/0 in", "3 ft + 1 ft", "9**9**9 m", "corridor_width_m",
    "__import__('os').system('x')", "().__class__", "[x for x in ()]", "3 ft; import os"])
def test_anything_else_is_refused(typed):
    with pytest.raises(ValueError, match="can't read"):
        measurement(typed)


@pytest.mark.parametrize("typed", [
    "3 ft", "3ft", "90 in", '90"', "7'-6\"", "7' 6\"", "7'6\"", "7'", "7 ft 6 in", "7'-6 1/2\"", "1/2 in", "7 1/2 in", "0.9 m", "90 cm",
    "7\u2019-6\u201d", "3", "wide", "-3 ft", "3 kg", "3 ft + 1 ft", "9**9**9 m", "corridor_width_m", "().__class__", "7'-", "3 ft in"])
def test_the_cells_pattern_agrees_with_the_reader(typed):
    try:
        measurement(typed)
        readable = True
    except ValueError:
        readable = False
    assert bool(re.search(LENGTH, typed)) == readable
    assert re.search(LENGTH, "")                                                        # an empty cell is allowed


# ---------------------------------------------------------------- what fits, before it is entered

def test_the_to_list_holds_only_rooms_that_touch():
    g = sample_graph()
    near = neighbours(g)
    assert "Control room" not in near["Mechanical"]
    assert set(near["Mechanical"]) == {"High bay", "Corridor", "Storage", "Outside (x1 side)"}
    assert set(near["Kitchen"]) == {"Restrooms", "Office 1", "Corridor", "Outside (x1 side)"}
    assert all(near[b][a] == size for a, others in near.items() for b, size in others.items())      # the same both ways


def test_the_biggest_door_offered_really_fits(access):
    walls = {frozenset((a, b)): size for a, others in neighbours(sample_graph()).items() for b, size in others.items()}
    margin = sample_graph().get("door_side_margin_m")
    rows = [new_row({"From": a, "To": b, "Width": f"{wide - 2 * margin:.4f} m", "Height": f"{tall:.4f} m", "Name": f"biggest_{i}"})
            for i, ((a, b), (wide, tall, _)) in enumerate(walls.items())]                  # each wall once
    g = sample_graph(doors_from_rows([*rows_from_doors(access), *rows], access)[0])      # all of them in one design
    assert len(rows) > 20
    assert [r for r in rows if door_problem(g, f"door_{r['Name']}")] == []


def test_neighbours_follow_the_rooms():
    g = sample_graph()
    g.set("kitchen_width_m", 5)
    assert neighbours(g)["Kitchen"]["Corridor"][0] == pytest.approx(5)


def test_the_near_end_is_named_as_the_plan_shows_it():
    near = neighbours(sample_graph())
    assert near["Kitchen"]["Corridor"][2] == "left"                                     # the wall runs along y: across the plan
    assert near["Kitchen"]["Office 1"][2] == "top"                                      # along x: down the plan


def test_the_sketch_draws_the_door_where_it_will_go():
    shown = lambda m: f"{m:g} m"
    placed = wall_sketch(8, 2, 1, "left", shown)                                        # 400 px for 8 m, from x = 20
    assert '<rect x="70.0" y="38" width="100.0"' in placed and ">1 m<" in placed and "near end (left" in placed
    assert '<rect x="170.0"' in wall_sketch(8, 2, None, "top", shown) and "3 m (centered)" in wall_sketch(8, 2, None, "top", shown)
    assert wall_sketch(8, 9, None, "left", shown) == wall_sketch(8, 2, 7, "left", shown) == wall_sketch(8, 0, None, "left", shown) == ""


def test_an_unfinished_length_is_none():
    assert length_or_none("3 ft") == pytest.approx(0.9144)
    assert length_or_none("") is length_or_none(None) is length_or_none("3") is None


def test_cleared_cells_compare_equal():
    assert table_rows([{"Width": float("nan"), "One way": True}]) == table_rows([{"Width": None, "One way": True}])


def test_the_default_door_can_be_typed_back():
    """The studio fills its fields with these in display units; its own reader must accept them."""
    g = graph_engine.build_graph()
    for name in ("default_door_width_m", "default_door_height_m"):
        assert length_or_none(g.shown(g.get(name), "m")) == pytest.approx(g.get(name), rel=1e-4)


def test_a_length_is_checked_as_it_is_typed():
    shown = lambda m: f"{m:g} m"
    assert entry_problem("", 2.4, shown) == entry_problem("  ", 2.4, shown) == entry_problem("2.4 m", 2.4, shown) == ""
    assert entry_problem("2.5 m", 2.4, shown) == "at most 2.4 m fits here"
    assert "can't read" in entry_problem("wide", 2.4, shown)
    assert entry_problem("0.4 m", 2.4, shown, 0.5) == "at least 0.5 m, to stay clear of the side wall"
    assert entry_problem("0.5 m", 2.4, shown, 0.5) == ""


# ---------------------------------------------------------------- rows and doors

def test_an_untouched_table_gives_the_same_doors(access):
    doors, waiting = doors_from_rows(rows_from_doors(access), access)
    assert waiting == [] and doors == list(access.doors.values())


def test_every_place_has_one_name(access):
    known = places(access.layout)
    assert len(known) == len(access.layout.rooms) + 4 and known["Outside (x1 side)"] == "outside_x1"


def test_rooms_with_the_same_label_stay_apart(access):
    twins = access.layout.rooms
    a, b = list(twins)[:2]
    old = twins[b]
    twins[b] = old.model_copy(update={"label": twins[a].label})
    try:
        assert {f"{twins[a].label} ({a})", f"{twins[a].label} ({b})"} <= set(places(access.layout))
    finally:
        twins[b] = old


def test_moving_widening_adding_and_deleting_doors(access):
    rows = rows_from_doors(access)
    find(rows, "Corridor", "Mechanical").update({"From wall's near end": "2 ft", "Width": "7'"})
    rows.remove(find(rows, "Corridor", "Janitor"))
    rows.append(blank_row(From="Kitchen", To="Outside (x1 side)", Width="3 ft", Height="7 ft"))
    doors, _ = doors_from_rows(rows, access)
    g = sample_graph(doors)
    assert g.get("door_corridor_mechanical_offset_m") == pytest.approx(2 * 0.3048)
    assert g.get("door_corridor_mechanical_width_m") == pytest.approx(7 * 0.3048)
    assert "door_corridor_janitor" not in g.access.doors
    added = g.access.doors["door_kitchen_outside_x1"]
    assert added.egress and not added.one_way and "not confirmed" in added.source      # an untouched box keeps its default
    assert [n.name for n in g.violations()] == ["rooms_way_out_ok"]                     # the janitor is now shut in
    assert "Janitor" in g.failure("rooms_way_out_ok")


def test_a_row_missing_a_cell_waits(access):
    rows = rows_from_doors(access) + [blank_row(From="Kitchen"), blank_row()]
    doors, waiting = doors_from_rows(rows, access)
    assert waiting == [len(rows) - 1] and len(doors) == len(access.doors)
    rows[-2]["Width"] = float("nan")                                                    # how pandas writes an empty cell
    assert doors_from_rows(rows, access)[1] == [len(rows) - 1]


def test_only_a_formula_from_the_rule_file_is_kept(access):
    rows = rows_from_doors(access)
    formula = find(rows, "Data hall", "Outside (x0 side)")["From wall's near end"]
    assert "door_data_hall_outside_x0_wall_m" in formula
    assert doors_from_rows(rows, access)[0] == list(access.doors.values())
    rows[1]["Width"] = formula + " + 1"
    with pytest.raises(ValueError, match="row 2: can't read"):
        doors_from_rows(rows, access)


@pytest.mark.parametrize("cells, why", [
    ({"To": "Nowhere"}, "'Nowhere' is not a room"), ({"Name": "Side Door"}, "name: "), ({"Height": "tall"}, "can't read 'tall'")])
def test_a_bad_row_is_named(access, cells, why):
    rows = rows_from_doors(access)
    rows[2].update(cells)
    with pytest.raises(ValueError, match=f"door table, row 3: .*{why}"):
        doors_from_rows(rows, access)


def test_the_table_has_a_limit(access):
    with pytest.raises(ValueError, match="at most"):
        doors_from_rows([blank_row()] * (MOST_DOORS + 1), access)


def test_deleting_a_door_a_route_needs_says_so(access):
    rows = rows_from_doors(access)
    rows.remove(find(rows, "Corridor", "Hall entry"))
    with pytest.raises(ValueError, match="route 'racks': a door from corridor to hall_entry isn't in the doors list"):
        sample_graph(doors_from_rows(rows, access)[0])


def test_the_engine_takes_doors_in_place_of_the_rule_files():
    own = graph_engine.build_graph()
    fewer = list(own.access.doors.values())
    assert len(load_rules(doors=fewer).access.doors) == len(graph_engine.build_graph(fewer).access.doors) == len(fewer)


def test_a_scenario_report_shows_added_and_deleted_inputs(tmp_path):
    g = sample_graph()
    g.report(str(tmp_path / "r.md"), changes=[("door_new_width_m", None, 0.9144, "m"), ("door_old_width_m", 0.9144, None, "m")])
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "| `door_new_width_m` | none | 3'-0\"" in text and "(0.914 m) | none |" in text


def test_the_add_form_makes_a_whole_row(access):
    row = new_row({"From": "Kitchen", "To": "Outside (x1 side)", "Width": " 3 ft ", "Height": "7 ft", "One way": True})
    assert list(row) == COLUMNS and row["One way"] is True and row["Way out"] is True and row["Name"] == ""
    doors, waiting = doors_from_rows(rows_from_doors(access) + [row], access)
    assert waiting == [] and doors[-1].between == ("kitchen", "outside_x1")


def test_the_add_form_asks_for_what_is_missing():
    with pytest.raises(ValueError, match="Fill in To, Height first"):
        new_row({"From": "Kitchen", "To": None, "Width": "3 ft", "Height": " "})


# ---------------------------------------------------------------- saving to the schedule file

FILE = """\
# Doors for the test house.
doors:            # clear openings
  # front
  - {between: [a, outside_x0], width: 3 ft, height: 7 ft, source: "it's # 1"}   # ask Ann about this one
  - {between: [a, b],   width: 2, height: 2.1, source: test}  # plain metres, odd spacing

  # back
  - between: [b, c]     # a block entry
    width: 3 ft
    height: 7 ft        # check headroom
    source: test
  - {between: [c, a], width: 3 ft, height: 7 ft,
     source: test}      # two lines
# the end
"""


def update_schedule(text, doors):
    """The doors list of a file brought up to date."""
    return update_entries(text, "doors", doors, Door)


def save_schedule(path, doors):
    """The same, saved to the file."""
    save_files([(path, "doors", doors, Door)])


def listed(text, tmp_path):
    """The doors a schedule text holds, by the loader."""
    (tmp_path / "doors.yaml").write_text(text, encoding="utf-8")
    return load_door_schedule(tmp_path)


def test_saving_without_changes_changes_nothing(tmp_path):
    assert update_schedule(FILE, listed(FILE, tmp_path)) == FILE


def test_bare_metres_shown_as_text_are_not_a_change(tmp_path):
    doors = listed(FILE, tmp_path)
    doors[1] = doors[1].model_copy(update={"width": "2 m", "height": "2.1 m"})          # as the table gives them back
    assert update_schedule(FILE, doors) == FILE


def test_an_edited_door_keeps_its_comments_and_leaves_the_rest_alone(tmp_path):
    doors = listed(FILE, tmp_path)
    doors[0] = doors[0].model_copy(update={"width": "4 ft"})
    new = update_schedule(FILE, doors)
    changed = [(a, b) for a, b in zip(FILE.splitlines(), new.splitlines()) if a != b]
    assert len(changed) == 1 and len(new.splitlines()) == len(FILE.splitlines())
    assert "width: 4 ft" in changed[0][1] and changed[0][1].endswith("   # ask Ann about this one")
    assert listed(new, tmp_path) == doors                                               # the # inside the quotes is still text


def test_an_edited_block_entry_keeps_the_comments_inside_it(tmp_path):
    doors = listed(FILE, tmp_path)
    doors[2] = doors[2].model_copy(update={"height": "8 ft"})
    new = update_schedule(FILE, doors)
    assert listed(new, tmp_path) == doors
    assert all(c in new for c in ("# a block entry", "# check headroom", "# back", "# two lines", "# the end"))


def test_a_deleted_door_takes_only_its_own_line(tmp_path):
    doors = listed(FILE, tmp_path)
    new = update_schedule(FILE, doors[1:])
    assert new == FILE.replace(FILE.splitlines(True)[3], "")                            # "# front" stays
    assert listed(update_schedule(FILE, doors[:3]), tmp_path) == doors[:3]              # the last one, on two lines


def test_a_new_door_goes_after_the_last_one(tmp_path):
    doors = listed(FILE, tmp_path)
    more = doors[0].model_copy(update={"between": ("c", "outside_y1"), "source": "a: b, # c"})
    new = update_schedule(FILE, [*doors, more])
    assert listed(new, tmp_path) == [*doors, more]
    assert new.startswith(FILE[:FILE.index("# the end")]) and new.endswith("# the end\n")


@pytest.mark.parametrize("margin", ["", "  ", "    "])
def test_a_new_door_lines_up_with_the_files_own(tmp_path, margin):
    text = f"doors:\n{margin}- {{between: [a, b], width: 3 ft, height: 7 ft, source: test}}\n# the end\n"
    doors = listed(text, tmp_path)
    more = doors[0].model_copy(update={"between": ("b", "c")})
    new = update_schedule(text, [*doors, more])
    assert listed(new, tmp_path) == [*doors, more]
    assert new.splitlines()[2].startswith(f"{margin}- {{between: [b, c]") and new.endswith("# the end\n")


def test_a_door_given_another_room_or_name_keeps_its_line_and_comment(tmp_path):
    doors = listed(FILE, tmp_path)
    moved = [doors[0].model_copy(update={"between": ("a", "outside_y0")}), *doors[1:]]
    renamed = {("a", "outside_y0"): ("a", "outside_x0")}
    new = update_entries(FILE, "doors", moved, Door, renamed)
    assert listed(new, tmp_path) == moved and "[a, outside_y0]" in new.splitlines()[3] and new.splitlines()[3].endswith("# ask Ann about this one")
    assert "ask Ann" not in update_schedule(FILE, moved)                                # without the note it is a new door
    taken = [*moved, doors[0]]                                                          # a new door where the old one was
    new = update_entries(FILE, "doors", taken, Door, renamed)
    assert listed(new, tmp_path) == [doors[0], *doors[1:], moved[0]]                    # that one owns the line now


def test_a_row_remembers_which_entry_it_was():
    key = lambda row: row.get("Name") or row["From"]
    first = {"From": "a", "Name": ""}
    second = follow(first, {"From": "b", "Name": ""}, key)
    assert second == {"From": "b", "Name": "", "_was": "a"}
    assert follow(second, {"From": "b", "Name": "x"}, key)["_was"] == "a"               # still the file's own key
    assert follow(second, {"From": "a", "Name": ""}, key) == first                      # back where it was: nothing to note


def test_all_the_doors_can_go_and_come_back(tmp_path):
    doors = listed(FILE, tmp_path)
    empty = update_schedule(FILE, [])
    assert listed(empty, tmp_path) == [] and "# clear openings" in empty and "# back" in empty
    assert listed(update_schedule(empty, doors), tmp_path) == doors
    assert listed(update_schedule("doors: []\n", doors), tmp_path) == doors
    assert listed(update_schedule(FILE.rstrip("\n"), doors[::-1][:1]), tmp_path) == doors[-1:]


def test_every_door_replaced_at_once(tmp_path):
    new_doors = [d.model_copy(update={"name": f"n{i}"}) for i, d in enumerate(listed(FILE, tmp_path))]
    new = update_schedule(FILE, new_doors)
    assert listed(new, tmp_path) == new_doors and "# clear openings" in new and "# front" in new


@pytest.mark.parametrize("text", ["", "windows: []\n", "doors: 3\n"])
def test_a_file_without_a_list_is_left_alone(text):
    with pytest.raises(ValueError, match="no doors: list"):
        update_schedule(text, [])


def test_two_doors_with_one_key_are_never_saved(tmp_path):
    doors = listed(FILE, tmp_path)
    with pytest.raises(ValueError, match="nothing was changed"):
        update_schedule(FILE, [*doors, doors[0].model_copy(update={"width": "9 ft"})])


def test_saving_keeps_windows_line_endings(tmp_path):
    path = tmp_path / "doors.yaml"
    path.write_bytes(FILE.replace("\n", "\r\n").encode())
    save_schedule(path, load_door_schedule(tmp_path)[:-1])
    data = path.read_bytes()
    assert data.count(b"\r\n") == data.count(b"\n") > 5
    before = path.read_bytes()
    save_schedule(path, load_door_schedule(tmp_path))
    assert path.read_bytes() == before


def test_the_projects_own_file_survives_a_table_round_trip():
    text = (SCHEDULES_DIR / "doors.yaml").read_bytes().decode("utf-8").replace("\r\n", "\n")
    access = graph_engine.build_graph().access
    assert update_schedule(text, doors_from_rows(rows_from_doors(access), access)[0]) == text


@pytest.mark.parametrize("setting, host, allowed", [
    (True, "localhost:8501", True), (True, "127.0.0.1:8501", True), (True, "localhost", True),
    (False, "localhost:8501", False), ("true", "localhost:8501", False), (True, None, False),
    (True, "datahall-engine-dev.streamlit.app", False), (True, "192.168.1.20:8501", False), (True, "localhost.evil.com", False)])
def test_saving_needs_the_setting_and_this_computer(setting, host, allowed):
    assert saving_allowed(setting, host) is allowed


def test_doors_belong_in_one_place(tmp_path):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "a.yaml").write_text("discipline: a\nrooms:\n  - {name: a, label: A, x: {after: outside}, y: {after: outside}, "
        "length: 5, width: 4, source: t}\ndoors:\n  - {between: [a, outside_x0], width: 1, height: 2, source: t}\n", encoding="utf-8")
    (tmp_path / "doors.yaml").write_text("doors: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="keep one"):
        load_rules(tmp_path / "rules", schedules=tmp_path)


def test_a_bad_schedule_file_is_named(tmp_path):
    with pytest.raises(ValueError, match="(?s)schedules/doors.yaml.*width"):
        listed("doors:\n  - {between: [a, b], height: 2, source: t}\n", tmp_path)
    assert load_door_schedule(tmp_path / "nowhere") is None


# ---------------------------------------------------------------- the studio page itself (needs streamlit)

@pytest.fixture
def run_page(monkeypatch, tmp_path):
    """A function that opens the studio on a frozen project, with Schedules > Doors open.

    Its `edit` changes the schedule's rows behind the fields' back, `adding` opens the Add
    fields, and `can_save` shows Save to project, which writes in tmp_path.
    """
    def run(edit=None, schedule=True, adding=False, can_save=False):
        """Open the page."""
        page = studio_page(monkeypatch, tmp_path, can_save)
        for key in ["schedule:Doors"] * schedule + ["add_door"] * adding:
            page.button(key=key).click().run()
        if edit:
            rows = file_rows()
            edit(rows)
            page.session_state["door_start"] = rows
            page.run()
        assert not page.exception, page.exception
        return page
    return run


def file_rows():
    """The frozen project's doors as table rows, while a page test runs."""
    import graph_engine
    return rows_from_doors(graph_engine.build_graph().access)


def test_the_studio_page_runs(run_page):
    page = run_page(schedule=False)
    assert not [b for b in page.button if b.key == "add_door"]                          # the schedule is closed at the start
    assert not page.error and len(page.metric) == 6


def test_the_studio_page_survives_a_bad_row(run_page):
    page = run_page(lambda rows: rows[0].update(Width="wide"))
    assert "row 1: can't read 'wide'" in page.error[0].value and len(page.metric) == 6


def test_the_studio_page_takes_an_edited_door(run_page):
    page = run_page(lambda rows: rows[0].update(Width="11 ft"))
    assert not page.error and len(page.metric) == 6


def fill(page, start=None, end=None, **typed):
    """Fill in the Add fields as a person would, one at a time."""
    if start:
        page.selectbox(key="add_from:1").set_value(start).run()
    if end:
        page.selectbox(key=f"add_to:1:{start}").set_value(end).run()
    for name, value in typed.items():
        page.text_input(key=f"add_{name}:1").set_value(value).run()
    assert not page.exception, page.exception
    return page


def press_add(page):
    """Press the Save door button."""
    page.button(key="add_save:1").click().run()
    assert not page.exception, page.exception
    return page


def test_choosing_from_narrows_to(run_page):
    page = fill(run_page(adding=True), "Mechanical")
    assert set(page.selectbox(key="add_to:1:Mechanical").options) == {"High bay", "Corridor", "Storage", "Outside (x1 side)"}


def test_a_width_that_does_not_fit_is_refused_at_the_field(run_page):
    page = fill(run_page(adding=True), "Kitchen", "Outside (x1 side)", width="9 ft")
    assert any("at most 6'-8\" fits here" in c.value for c in page.caption)
    page = press_add(fill(page, height="7 ft"))
    assert "Not added." in page.error[0].value and not page.session_state["door_rows"]


def test_a_door_too_close_to_the_side_wall_is_refused(run_page):
    page = fill(run_page(adding=True), "Kitchen", "Outside (x1 side)", offset="5 in")
    assert any("at least 8\"" in c.value for c in page.caption)
    page = press_add(page)
    assert "5\" from a side wall, and it needs 8\"" in page.error[0].value and not page.session_state["door_rows"]


def test_adding_a_door(run_page):
    page = press_add(fill(run_page(adding=True), "Kitchen", "Outside (x1 side)", width="3 ft", height="7 ft"))
    assert not page.error
    assert page.session_state["door_rows"][-1]["From"] == "Kitchen"


def test_empty_fields_add_nothing_and_say_why(run_page):
    page = press_add(fill(run_page(adding=True), width="3 ft"))
    assert "Not added. Fill in From, To first." in page.error[0].value
    assert not page.session_state["door_rows"]


def test_a_second_door_between_the_same_rooms_is_not_added_without_a_name(run_page):
    page = press_add(fill(run_page(adding=True), "Corridor", "Mechanical", width="3 ft", height="7 ft"))
    assert "give one a name" in page.error[0].value and not page.session_state["door_rows"]


def test_the_add_fields_stay_hidden_until_asked_for(run_page):
    page = run_page()
    assert not [b for b in page.selectbox if (b.key or "").startswith("add_from")]
    page.button(key="add_door").click().run()
    assert [b for b in page.selectbox if (b.key or "").startswith("add_from")]
    page.button(key="add_cancel:1").click().run()
    assert not [b for b in page.selectbox if (b.key or "").startswith("add_from")]


def test_closing_the_schedule_keeps_the_doors(run_page):
    page = press_add(fill(run_page(adding=True), "Kitchen", "Outside (x1 side)", width="3 ft", height="7 ft"))
    page.button(key="schedule:Doors").click().run()
    assert not page.exception and not [b for b in page.button if b.key == "add_door"]
    assert page.session_state["door_rows"][-1]["From"] == "Kitchen"


def test_a_door_saved_without_touching_its_size_gets_the_default(run_page):
    page = press_add(fill(run_page(adding=True), "Mechanical", "Outside (x1 side)"))
    assert not page.error
    row = page.session_state["door_rows"][-1]
    g = sample_graph()
    assert length_or_none(row["Width"]) == pytest.approx(g.get("default_door_width_m"), rel=1e-4)


def test_undo_redo_and_undo_all_step_through_the_changes(run_page):
    def click(key):
        """Press a button by key."""
        page.button(key=key).click().run()
        assert not page.exception, page.exception

    page = press_add(fill(run_page(adding=True), "Kitchen", "Outside (x1 side)"))
    added = page.session_state["door_rows"]
    click("door_undo_step")
    assert page.session_state["door_rows"] is None
    click("door_redo_step")
    assert page.session_state["door_rows"] == added
    click("door_undo_all")
    assert page.session_state["door_rows"] is None
    click("door_undo_step")                                                             # takes "Undo all" back
    assert page.session_state["door_rows"] == added


def test_save_to_project_writes_the_file_and_undo_still_works(run_page, tmp_path):
    folder = tmp_path / "schedules"
    page = press_add(fill(run_page(adding=True, can_save=True), "Kitchen", "Outside (x1 side)"))
    count = len(load_door_schedule(folder))
    page.button(key="door_save").click().run()
    assert not page.exception and not page.error
    assert "Saved to schedules/doors.yaml" in page.success[0].value
    assert load_door_schedule(folder)[-1].between == ("kitchen", "outside_x1")
    assert page.session_state["door_rows"] is None                                      # the file is the new starting point
    page.button(key="door_undo_step").click().run()
    assert not page.exception and len(page.session_state["door_rows"]) == count
    assert len(load_door_schedule(folder)) == count + 1                               # undo changes the screen, not the file


def test_a_kitchen_without_a_door_is_open(run_page, tmp_path):
    page = run_page(can_save=True)
    tag = edit_row(page, "Corridor to Kitchen")
    page.selectbox(key=f"add_kind:{tag}").set_value("open").run()
    for size in ("width", "height"):
        page.text_input(key=f"add_{size}:open:{tag}").set_value("").run()
    press(page, f"add_save:{tag}")
    assert not page.error
    press(page, "door_save")
    door = next(d for d in load_door_schedule(tmp_path / "schedules") if "kitchen" in d.between)
    assert (door.kind, door.width, door.height) == ("open", None, None)
    assert "kind: open" in (tmp_path / "schedules" / "doors.yaml").read_text(encoding="utf-8")


def test_the_page_says_the_hand_and_what_a_door_would_hit(run_page):
    page = run_page()
    tag = edit_row(page, "Corridor to Kitchen")
    says = lambda words: any(words in c.value for c in page.caption)
    assert says("Hand: RH. It opens into Kitchen.")
    page.selectbox(key=f"add_hinges:{tag}").set_value("far").run()
    assert says("Hand: LH.")
    page.selectbox(key=f"add_into:{tag}:Corridor:Kitchen").set_value("Corridor").run()
    assert says("Hand: LHR. It opens into Corridor.") and not says("can't open")
    page.text_input(key=f"add_width:{tag}").set_value("13 ft").run()
    page.selectbox(key=f"add_from:{tag}").set_value("Mechanical").run()
    page.selectbox(key=f"add_to:{tag}:Mechanical").set_value("Corridor").run()
    page.text_input(key=f"add_name:{tag}").set_value("wide").run()
    assert says("Hand: ") and not page.exception


def test_the_drawing_follows_the_fields_before_a_door_is_saved(run_page):
    page = run_page(can_save=True)
    saved = drawn(page, "door_swings"), drawn(page, "doors")
    tag = edit_row(page, "Corridor to Kitchen")
    assert (drawn(page, "door_swings"), drawn(page, "doors")) == saved                  # nothing changed yet
    page.selectbox(key=f"add_hinges:{tag}").set_value("far").run()
    assert drawn(page, "door_swings") != saved[0] and drawn(page, "doors") == saved[1]
    page.text_input(key=f"add_offset:{tag}").set_value("1 ft").run()
    moved = drawn(page, "doors")
    assert moved != saved[1] and not page.session_state["door_rows"]                    # shown, not kept
    page.text_input(key=f"add_offset:{tag}").set_value("1 f").run()
    assert drawn(page, "doors") == moved                                                # can't read it: as it was
    press(page, f"add_cancel:{tag}")
    assert (drawn(page, "door_swings"), drawn(page, "doors")) == saved


def test_a_change_that_fails_a_check_says_so_before_it_is_saved(run_page):
    page = run_page()
    tag = edit_row(page, "Corridor to Kitchen")
    page.text_input(key=f"add_offset:{tag}").set_value("2 in").run()
    assert any("This change would fail a check. A door is too close" in c.value for c in page.caption)
    assert not any("FAIL" in m.value for m in page.markdown)                            # the results are still the saved design's


def test_save_to_project_waits_for_open_fields(run_page):
    page = press_add(fill(run_page(adding=True, can_save=True), "Kitchen", "Outside (x1 side)"))
    assert not page.button(key="door_save").disabled
    press(page, "add_door")
    assert page.button(key="door_save").disabled
    press(page, "add_cancel:2")
    assert not page.button(key="door_save").disabled


def test_there_is_no_save_button_without_permission(run_page):
    page = press_add(fill(run_page(adding=True), "Kitchen", "Outside (x1 side)"))
    assert not [b for b in page.button if b.key == "door_save"]


def tick(page, *titles):
    """Tick doors by name, such as "Corridor to Kitchen"; returns their row numbers."""
    names = [f"{r['From']} to {r['To']}" for r in file_rows()]
    page.ticks["doors:1"] = [names.index(t) for t in titles]
    page.run()
    assert not page.exception, page.exception
    return page.ticks["doors:1"]


def press(page, key):
    """Press a button by key."""
    page.button(key=key).click().run()
    assert not page.exception, page.exception


def edit_row(page, title):
    """Tick a door and press Edit; returns the key ending its fields use."""
    which, = tick(page, title)
    press(page, "edit_door")
    return f"1-{which}"


def test_edit_and_delete_wait_for_a_tick(run_page):
    page = run_page()
    assert page.button(key="edit_door").disabled and page.button(key="delete_door").disabled
    assert not page.button(key="add_door").disabled
    tick(page, "Corridor to Kitchen")
    assert not page.button(key="edit_door").disabled and not page.button(key="delete_door").disabled


def test_with_several_ticked_edit_asks_which(run_page):
    page = run_page()
    _, second = tick(page, "Corridor to Kitchen", "Corridor to Mechanical")
    press(page, "edit_door")
    pick = page.selectbox(key="edit_door_pick:1")
    assert set(pick.options) == {"Corridor to Kitchen", "Corridor to Mechanical"}       # only the ticked ones
    pick.select_index(list(pick.options).index("Corridor to Mechanical")).run()
    assert page.selectbox(key=f"add_to:1-{second}:Corridor").value == "Mechanical"


def test_delete_asks_first_and_undo_brings_the_doors_back(run_page):
    page, before = run_page(), file_rows()
    going = tick(page, "Corridor to Kitchen", "Corridor to Storage")
    press(page, "delete_door")
    assert "these 2 doors" in page.warning[0].value and "Corridor to Kitchen" in page.warning[0].value
    assert not page.session_state["door_rows"]                                          # nothing is gone yet
    press(page, "delete_door_cancel:1")
    assert not page.warning and not page.session_state["door_rows"]
    press(page, "delete_door")
    page.ticks["doors:1"] = [0]                                                         # ticked after asking: not what was agreed to
    press(page, "delete_door_yes:1")
    assert page.session_state["door_rows"] == [r for i, r in enumerate(before) if i not in going]
    assert page.button(key="delete_door").disabled                                      # the new table has nothing ticked
    press(page, "door_undo_step")
    assert page.session_state["door_rows"] is None


def test_the_source_of_a_door_can_be_edited(run_page):
    page = run_page()
    tag = edit_row(page, "Corridor to Kitchen")
    page.text_input(key=f"add_source:{tag}").set_value("sheet A-101").run()
    press(page, f"add_save:{tag}")
    assert not page.error and page.session_state["door_rows"][int(tag.split("-")[1])]["Source"] == "sheet A-101"


def test_editing_a_door_starts_from_its_values_and_replaces_it(run_page, tmp_path):
    page = run_page(can_save=True)
    before = load_door_schedule(tmp_path / "schedules")
    tag = edit_row(page, "Corridor to Kitchen")
    assert page.selectbox(key=f"add_from:{tag}").value == "Corridor" and page.text_input(key=f"add_width:{tag}").value == "3 ft"
    page.selectbox(key=f"add_from:{tag}").set_value("Restrooms").run()
    page.selectbox(key=f"add_to:{tag}:Restrooms").set_value("Kitchen").run()
    page.button(key=f"add_save:{tag}").click().run()
    assert not page.exception and not page.error
    rows = page.session_state["door_rows"]
    at = int(tag.split("-")[1])
    assert len(rows) == len(before) and (rows[at]["From"], rows[at]["To"], rows[at]["Width"]) == ("Restrooms", "Kitchen", "3 ft")
    page.button(key="door_save").click().run()
    assert not page.exception and not page.error
    after = load_door_schedule(tmp_path / "schedules")
    assert after[at].between == ("restrooms", "kitchen") and after[:at] + after[at + 1:] == before[:at] + before[at + 1:]


def test_a_formula_survives_an_edit_that_leaves_it_alone(run_page):
    page = run_page()
    tag = edit_row(page, "Data hall to Outside (x0 side)")
    formula = page.text_input(key=f"add_offset:{tag}").value
    assert "side_clearance_m" in formula and any("a formula from the file" in c.value for c in page.caption)
    page.text_input(key=f"add_width:{tag}").set_value("4 ft").run()
    page.button(key=f"add_save:{tag}").click().run()
    assert not page.exception and not page.error
    row = page.session_state["door_rows"][int(tag.split("-")[1])]
    assert row["Width"] == "4 ft" and row["From wall's near end"] == formula


def test_an_edit_that_cannot_work_changes_nothing(run_page):
    page = run_page()
    tag = edit_row(page, "Corridor to Kitchen")
    page.text_input(key=f"add_width:{tag}").set_value("20 ft").run()
    page.button(key=f"add_save:{tag}").click().run()
    assert "Not changed, so" in page.error[0].value and not page.session_state["door_rows"]
