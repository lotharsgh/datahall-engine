"""Data hall design studio: change requirements and criteria, watch the design and checks update.

Run with:  python -m streamlit run app.py
"""
import tempfile
from pathlib import Path
from datetime import datetime

import pandas as pd
import streamlit as st

import graph_engine
from door_table import (COLUMNS, LENGTH, doors_from_rows, entry_problem, length_or_none, neighbours, new_row,
                        rows_from_doors, save_schedule, saving_allowed, table_rows, update_schedule, wall_sketch)
from doors import door_problem
from rooms import unassigned_m2
from rules import SCHEDULES_DIR, bar_list_csv, load_rebar_catalog, set_bar
from studio import load_studio, picked_value, slider_range, studio_title
from studio import problems as studio_problems
from units import load_settings
from view import scene, viewer_html


def secret(name, default):
    """A setting of this one installation, from its secrets; the default when there are none."""
    try:
        return st.secrets.get(name, default)
    except Exception:                              # no secrets file at all
        return default


def visitors_host():
    """The address in the visitor's browser, such as "localhost:8501"; None when it isn't known."""
    try:
        return st.context.headers.get("Host")
    except Exception:
        return None


# STUDIO_LABEL is set only on a test deployment, such as "Development". STUDIO_CAN_SAVE is set only on a
# computer whose own files the studio may change (.streamlit/secrets.toml, which git ignores).
TITLE = studio_title(str(secret("STUDIO_LABEL", "")))
CAN_SAVE = saving_allowed(secret("STUDIO_CAN_SAVE", False), visitors_host())
DOORS_FILE = SCHEDULES_DIR / "doors.yaml"
st.set_page_config(page_title=TITLE, layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.5rem; padding-bottom: 0.5rem;}
[data-testid="stMetricValue"] {font-size: 1.6rem;}
[data-testid="stMetric"] {padding: 0;}
</style>
""", unsafe_allow_html=True)

st.title(TITLE)

# Streamlit reruns this whole script on every change, so build a fresh graph each time.
g = graph_engine.build_graph()
SYSTEM = load_settings().display.system           # sliders in US or SI units, as settings.yaml says
STUDIO = load_studio()                             # which inputs get controls: standards/studio.yaml
problems = studio_problems(STUDIO, g)
if problems:                                       # say what's wrong instead of drawing a broken sidebar
    st.error("standards/studio.yaml doesn't fit the rule files:\n\n" + "\n".join(f"- {p}" for p in problems))
    st.stop()
CATALOG = load_rebar_catalog()                     # bar sizes a bar control offers
INPUTS = {name: n.units for name, n in g.nodes.items() if not n.formula}
baseline = {name: g.nodes[name].value for name in INPUTS}


def control(c):
    """Draw one control; return the input's value in its internal unit, or a bar's size."""
    if c.bar is not None:
        sizes = list(CATALOG)
        return st.selectbox(c.label, sizes, index=sizes.index(g.bars[c.bar]["size"]), key=f"bar:{c.bar}")
    n = g.nodes[c.node]
    if c.choices is not None:
        keys = list(c.choices)
        return st.radio(c.label, keys, index=keys.index(n.value),
                        format_func=lambda k: f"{k} · {c.choices[k]}", key=c.node)
    lo, hi, step, unit, start = slider_range(c, n.units, baseline[c.node], SYSTEM)
    picked = st.slider(f"{c.label} ({unit})" if unit else c.label, lo, hi, start, step=step, key=c.node)
    return picked_value(picked, start, baseline[c.node], unit, n.units)


SCHEDULES = ["Doors"]                              # what the sidebar's Schedules section offers


def show_schedule(name):
    """Open a schedule on the main page, or close it with None. Edits are kept while it is closed."""
    st.session_state["schedule"] = name
    restart_doors(st.session_state.get("door_rows"))


def restart_doors(rows):
    """Start the door table again from these rows, or from the rule file's with None, with the Add fields closed."""
    st.session_state["doors_version"] = st.session_state.get("doors_version", 0) + 1       # a new key drops old edits
    st.session_state["door_start"] = rows
    st.session_state["adding_door"] = False


UNDO_STEPS = 50


def remember_doors(rows):
    """Keep the table as it was before a change, for Undo; a new change ends what could be redone."""
    st.session_state["door_undo"] = [*st.session_state.get("door_undo", []), rows][-UNDO_STEPS:]
    st.session_state["door_redo"] = []


def step_doors(take, keep):
    """One step back or forward: the newest rows on the `take` list replace the table, which goes on `keep`."""
    st.session_state[keep] = [*st.session_state.get(keep, []), st.session_state.get("door_rows")]
    rows = st.session_state[take][-1]
    st.session_state[take] = st.session_state[take][:-1]
    st.session_state["door_rows"] = rows
    restart_doors(rows)


values, bars = {}, {}
with st.sidebar:
    for section in STUDIO.sections:                # one collapsible section per discipline
        with st.expander(section.title, expanded=section.expanded):
            for c in section.controls:
                if c.bar is not None:
                    bars[c.bar] = control(c)
                else:
                    values[c.node] = control(c)
    if g.access:
        with st.expander("Schedules", expanded=st.session_state.get("schedule") is not None):
            for name in SCHEDULES:                 # opens on the main page: a schedule is too wide for the sidebar
                shown_now = st.session_state.get("schedule") == name
                st.button(name, key=f"schedule:{name}", on_click=show_schedule, args=(None if shown_now else name,),
                          type="tertiary", help="Close" if shown_now else "Open on the main page",
                          icon=":material/expand_more:" if shown_now else ":material/chevron_right:")   # an arrow, like the sections'


def design(doors=None):
    """The design with the sidebar's values, on the rule file's doors or the table's; raises if they don't work."""
    new = graph_engine.build_graph(doors)
    for name, value in values.items():
        new.set(name, value)
    for name, size in bars.items():                # a bar size sets its diameter and weight nodes
        set_bar(new, name, size, CATALOG)
    new.violations()                               # computes every check, so a bad row fails here and not halfway down the page
    return new


def door_table(access):
    """Draw the door schedule and, when asked, the fields that add a door; return the table's rows."""
    st.subheader("Door schedule")
    st.caption("Change a cell, or tick a row's left edge and press Delete. Lengths need a unit: 3 ft, 90 in, 7'-6\". "
               "Leave the distance from the wall's near end empty to centre the door; the near end is the left or top end "
               "of the wall in the plan view. To move a door to another wall, "
               "delete it and add it there. One way means from the first room to the second. "
               + ("Save to project keeps your changes in the project's files." if CAN_SAVE else
                  "This changes only your view: download the list to keep it."))
    version = st.session_state.get("doors_version", 0)
    start = st.session_state.get("door_start")
    cells = {c: st.column_config.TextColumn(c) for c in COLUMNS}
    cells |= {c: st.column_config.TextColumn(c, disabled=True) for c in ("From", "To")}
    cells |= {c: st.column_config.TextColumn(c, validate=LENGTH) for c in ("Width", "Height", "From wall's near end")}
    cells |= {c: st.column_config.CheckboxColumn(c) for c in ("One way", "Way out")}
    table = st.data_editor(pd.DataFrame(rows_from_doors(access) if start is None else start, columns=COLUMNS),
                           key=f"doors:{version}", num_rows="delete", hide_index=True, column_config=cells)
    rows = table_rows(table.to_dict("records"))
    add_door(access, rows, neighbours(design()), version)
    return rows


def adding_door(on):
    """Open or close the fields that add a door."""
    st.session_state["adding_door"] = on


@st.fragment
def add_door(access, rows, near, version):
    """The fields that add a door. Each answer narrows the next, and only this part of the page reruns.

    Args:
        access: The rule file's doors.
        rows: The table's rows.
        near: Which places share a wall and the biggest door there, from neighbours().
        version: Part of every key, so the fields empty once a door is added.
    """
    if not st.session_state.get("adding_door"):
        st.button("Add door", key="add_door", on_click=adding_door, args=(True,))
        return
    def shown(metres):
        """A length in display units."""
        return g.shown(metres, "m")

    st.markdown("**Add door**")
    a, b, w, h, o = st.columns(5)
    start = a.selectbox("From", list(near), index=None, key=f"add_from:{version}")
    end = b.selectbox("To", list(near.get(start, {})), index=None, disabled=start is None,      # only rooms it touches
                      placeholder="Choose From first" if start is None else "Choose a room", key=f"add_to:{version}:{start}")
    row = {"From": start, "To": end,
           "Width": w.text_input("Width", value=shown(g.get("default_door_width_m")), key=f"add_width:{version}"),
           "Height": h.text_input("Height", value=shown(g.get("default_door_height_m")), key=f"add_height:{version}"),
           "From wall's near end": o.text_input("From wall's near end", placeholder="centred", key=f"add_offset:{version}")}
    if end is not None:                            # say what fits, and what doesn't, under each field
        wide, tall, near_end = near[start][end]
        width, offset = length_or_none(row["Width"]), length_or_none(row["From wall's near end"])
        left = wide if width is None or width > wide else wide - width
        for field, typed, most in ((w, row["Width"], wide), (h, row["Height"], tall), (o, row["From wall's near end"], left)):
            problem = entry_problem(typed, most, shown)
            field.caption(f":red[{problem}]" if problem else f"up to {shown(most)}")
        sketch = wall_sketch(wide, width or 0, offset, near_end, shown)
        if sketch and (offset is not None or not row["From wall's near end"].strip()):
            st.image(sketch)                       # where the near end is, and the door as typed so far
    c, d, n = st.columns([1, 1, 3])
    row["One way"] = c.checkbox("One way", key=f"add_one_way:{version}")
    row["Way out"] = d.checkbox("Way out", value=True, key=f"add_way_out:{version}")
    row["Name"] = n.text_input("Name (only for a second door between the same rooms)", key=f"add_name:{version}")
    save, cancel, _ = st.columns([1, 1, 4])
    cancel.button("Cancel", key=f"add_cancel:{version}", on_click=adding_door, args=(False,))
    if not save.button("Save door", key=f"add_save:{version}", type="primary"):
        return
    try:
        added = rows + [new_row(row)]
        tried = design(doors_from_rows(added, access)[0])
        problem = door_problem(tried, list(tried.access.doors)[-1])      # the new door is the last
        if problem:
            raise ValueError(f"{problem}.")
    except (ValueError, ArithmeticError) as e:
        st.error(f"Not added. {e}")
        return
    restart_doors(added)
    st.rerun()


def forget_doors():
    """Back to the rule file's doors, as one more step that Undo can take back."""
    remember_doors(st.session_state.get("door_rows"))
    st.session_state["door_rows"] = None
    restart_doors(None)


def save_doors(doors, file_rows):
    """Write the doors to the project's schedule file. Undo still steps back on screen; saving again writes that."""
    try:
        save_schedule(DOORS_FILE, doors)
    except (ValueError, OSError) as e:
        st.session_state["door_note"] = (st.error, f"Not saved. {e}")
        return
    # In the history None means "as in the file", and the file has just changed: name the rows it had.
    for steps in ("door_undo", "door_redo"):
        st.session_state[steps] = [file_rows if r is None else r for r in st.session_state.get(steps, [])]
    st.session_state["door_rows"] = None
    st.session_state["door_note"] = (st.success, "Saved to schedules/doors.yaml. Review it with git diff, then commit.")
    restart_doors(None)


def results(g):
    """The key results and the checks."""
    cols = st.columns([1, 1, 2, 2, 1.3, 1.3])
    cols[0].metric("Racks", g.get("racks"))
    cols[1].metric("Rows", g.get("rows"))
    cols[2].metric("Hall", f"{g.shown(g.get('hall_length_m'), 'm')} x {g.shown(g.get('hall_width_m'), 'm')}")
    cols[3].metric("Building", f"{g.shown(g.get('slab_length_m'), 'm')} x {g.shown(g.get('slab_width_m'), 'm')}")
    cols[4].metric("Hall floor load", g.shown(g.get("floor_load_kpa"), "kPa"))
    cols[5].metric("Facility power", f"{g.get('facility_kw'):,.0f} kW")

    # Checks
    failing = g.violations()
    if failing:
        for n in failing:
            rule = "" if n.schedule else f" (`{n.formula}`)"     # generated rules name every room: too long to read
            st.markdown(f":red[**FAIL** {n.name}: {g.failure(n.name)}{rule}]")
    else:
        st.markdown(":green[**All checks pass**]")

    st.caption(f"Unassigned floor area, in no room and no wall: {g.shown(unassigned_m2(g), 'm²')}")


top, panel = st.container(), st.container()        # the results, then the open schedule: the results are filled in last
if g.access:
    file_rows = rows_from_doors(g.access)
    before = st.session_state.get("door_rows")     # None: no changes; an empty list: every door deleted
    rows = file_rows if before is None else before
    if st.session_state.get("schedule") == "Doors":
        with panel:
            rows = door_table(g.access)
    changed = rows != file_rows
    if rows != (file_rows if before is None else before):
        remember_doors(before)
    st.session_state["door_rows"] = rows if changed else None         # kept here, so closing the schedule loses nothing
    whole = True                                   # false while the table holds something that can't be saved
    if changed:
        with panel:
            try:
                doors, waiting = doors_from_rows(rows, g.access)
                g = design(doors)
                st.session_state["good_doors"] = doors
                whole = not waiting
                if waiting:
                    st.info(f"Door schedule: row {', '.join(map(str, waiting))} needs From, To, Width and Height before it counts.")
            except (ValueError, ArithmeticError) as e:
                whole = False
                st.error(f"{e}\n\nThe last doors that worked are shown.")
                try:                               # they may not work with the sliders as they are now
                    g = design(st.session_state.get("good_doors"))
                except (ValueError, ArithmeticError):
                    g = design()
            st.caption(f"The doors differ from the project's. {'Save' if CAN_SAVE else 'Download the list'} to keep them.")
    else:
        st.session_state.pop("good_doors", None)
        g = design()
    back, forward = st.session_state.get("door_undo"), st.session_state.get("door_redo")
    if changed or back or forward:
        with panel:
            undo, redo, undo_all, save, _ = st.columns([1, 1, 1.6, 2, 2])
            undo.button("Undo", key="door_undo_step", disabled=not back, on_click=step_doors, args=("door_undo", "door_redo"))
            redo.button("Redo", key="door_redo_step", disabled=not forward, on_click=step_doors, args=("door_redo", "door_undo"))
            undo_all.button("Undo all", key="door_undo_all", disabled=not changed, on_click=forget_doors,
                            help="Back to the project's doors. Undo takes this back too.")
            doors = list(g.access.doors.values()) if g.access else []
            if CAN_SAVE:
                save.button("Save to project", key="door_save", type="primary", disabled=not (changed and whole),
                            on_click=save_doors, args=(doors, file_rows))
            else:                                  # the project's own file with these doors: put it in schedules/
                text = update_schedule(DOORS_FILE.read_text(encoding="utf-8"), doors) if changed and whole else ""
                save.download_button("Download door list (YAML)", text, file_name="doors.yaml", mime="text/yaml",
                                     disabled=not text)
    note = st.session_state.pop("door_note", None)
    if note:
        with panel:
            show_note, words = note
            show_note(words)
else:
    g = design()

with top:
    results(g)

# The model: the three.js viewer, redrawn from scene(g) on every slider change.
st.iframe(viewer_html(scene(g)), height=750)          # an HTML string or a URL

# The calculation package for exactly this scenario
now = {name: n.value for name, n in g.nodes.items() if not n.formula}      # the door table can add and drop inputs
changes = [(name, baseline.get(name), now.get(name), INPUTS[name] if name in INPUTS else g.nodes[name].units)
           for name in [*INPUTS, *(n for n in now if n not in INPUTS)] if now.get(name) != baseline.get(name)]
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "calc_report.md"
    g.report(str(path), title="Data hall calculation report (studio scenario)", changes=changes)
    report_text = path.read_text(encoding="utf-8")

stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
left, right = st.columns(2)
left.download_button("Download calculation package", report_text,
                     file_name=f"calc_report_{stamp}.md", mime="text/markdown")
right.download_button("Download bar list (CSV)", bar_list_csv(g),        # for the rebar fabricator
                      file_name=f"bar_list_{stamp}.csv", mime="text/csv")
