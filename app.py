"""Data hall design studio: change requirements and criteria, watch the design and checks update.

Run with:  python -m streamlit run app.py
"""
import io
import tempfile
import zipfile
from dataclasses import dataclass
from typing import Any, Callable
from pathlib import Path
from datetime import datetime

import pandas as pd
import streamlit as st

import cost
import graph_engine
import schedule_file
import sizes
import window_table as wt
from coordination import Joined, load_designs, parse_design
from door_table import (COLUMNS, doors_from_rows, entry_problem, follow, length_or_none, neighbours, new_row, places,
                        rows_from_doors, wall_sketch)
from doors import KINDS, Door, door_hand, swing_problems
from engines import design_text, fit_sizes, run
from openings import in_wall, opening_problem, overlap_problem
from rooms import unassigned_m2
from project import PROJECT_DIR, PROJECT_FILE, load_project, project_folders
from rules import (LAYOUT_FILE, RULES_DIR, WINDOW_CATALOG, bar_list_csv, load_rebar_catalog, load_rule_files,
                   load_window_catalog, load_window_schedule, set_bar)
from site_plan import SITE_FILE
from studio import load_studio, picked_value, slider_range, studio_title
from studio import problems as studio_problems
from units import in_mw, load_settings
from view import DRAWING, in_words, scene, viewer_html
from windows import SILL, Window, WindowSize
from workflow import Workflow, future_words, inputs_text, report, space_table, standing_table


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
CAN_SAVE = schedule_file.saving_allowed(secret("STUDIO_CAN_SAVE", False), visitors_host())
st.set_page_config(page_title=TITLE, layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.5rem; padding-bottom: 0.5rem;}
[data-testid="stMetricValue"] {font-size: 1.6rem;}
[data-testid="stMetric"] {padding: 0;}
</style>
""", unsafe_allow_html=True)

st.title(TITLE)
SCHEDULES = {"Room and yard sizes": "room", "Doors": "door", "Windows": "window"}      # the sidebar's Schedules section: title -> first part of its state's names


def state(kind, name, default=None):
    """What the page remembers for one schedule, such as its rows."""
    return st.session_state.get(f"{kind}_{name}", default)


def keep(kind, **values):
    """Remember values for one schedule."""
    for name, value in values.items():
        st.session_state[f"{kind}_{name}"] = value


def pick_project():
    """The project to show, by its folder's name: a menu when there are several. Another project starts afresh."""
    folders = project_folders()                    # only a name from this list is used
    first = PROJECT_DIR.name
    names = sorted(folders, key=lambda name: (name != first, name))
    if len(names) < 2:
        return None
    picked = st.sidebar.selectbox("Project", names, key="project", format_func=lambda name: load_project(folders[name] / PROJECT_FILE).name)
    if picked != st.session_state.get("open_project", names[0]):
        visit = st.session_state.get("visit", 0) + 1
        for name in [n for n in st.session_state if n != "project"]:       # sliders, schedules, undo and uploads were the last one's
            del st.session_state[name]
        st.session_state["open_project"], st.session_state["visit"] = picked, visit
        for kind in SCHEDULES.values():
            keep(kind, version=visit * 1000)       # past any number the last project's tables had
    return picked


def fresh(key):
    """A control's key, a new one after each change of project: the browser remembers a control's value by its key."""
    visit = st.session_state.get("visit", 0)
    return f"{key}:{visit}" if visit else key


# Streamlit reruns this whole script on every change, so build a fresh graph each time.
PROJECT = pick_project()
g = graph_engine.build_graph(project=PROJECT)
SYSTEM = load_settings().display.system           # sliders in US or SI units, as settings.yaml says
STUDIO = load_studio()                             # which inputs get controls: standards/studio.yaml
problems = studio_problems(STUDIO, g)
if problems:                                       # say what's wrong instead of drawing a broken sidebar
    st.error("standards/studio.yaml doesn't fit the rule files:\n\n" + "\n".join(f"- {p}" for p in problems))
    st.stop()
CATALOG = load_rebar_catalog()                     # bar sizes a bar control offers
INPUTS = {name: n.units for name, n in g.nodes.items() if not n.formula}
baseline = {name: g.nodes[name].value for name in INPUTS}
MADE_OF = g.project.template.made_of if g.project else {}
ENGINEERS = [n for n, d in g.project.template.disciplines.items() if any(s in MADE_OF for s in d.sends)] if g.project else []


def control(c):
    """Draw one control; return the input's value in its internal unit, or a bar's size."""
    if c.bar is not None:
        sizes = list(CATALOG)
        return st.selectbox(c.label, sizes, index=sizes.index(g.bars[c.bar]["size"]), key=fresh(f"bar:{c.bar}"))
    n = g.nodes[c.node]
    if c.choices is not None:
        keys = list(c.choices)
        return st.radio(c.label, keys, index=keys.index(n.value),
                        format_func=lambda k: f"{k} · {c.choices[k]}", key=fresh(c.node))
    lo, hi, step, unit, start = slider_range(c, n.units, baseline[c.node], SYSTEM)
    picked = st.slider(f"{c.label} ({unit})" if unit not in ("", "%") else c.label, lo, hi, start, step=step, key=fresh(c.node), help=c.help)
    return picked_value(picked, start, baseline[c.node], unit, n.units)


MOST_SHOWN = 6                                       # more problems across disciplines than this are shown by kind


def show_schedule(title):
    """Open a schedule on the main page, or close it with None. Edits are kept while it is closed."""
    st.session_state["schedule"] = title
    for kind in SCHEDULES.values():
        restart(kind, state(kind, "rows"))


def restart(kind, rows):
    """Start a schedule's tables again from these rows, or from the file's with None, with its Add fields closed."""
    keep(kind, version=state(kind, "version", 0) + 1, start=rows, adding=None, preview=None)      # a new key drops old edits


UNDO_STEPS = 50


def remember(kind, rows):
    """Keep a schedule as it was before a change, for Undo; a new change ends what could be redone."""
    keep(kind, undo=[*state(kind, "undo", []), rows][-UNDO_STEPS:], redo=[])


def step(kind, take, give):
    """One step back or forward: the newest rows on the `take` list replace the schedule, which goes on `give`."""
    keep(kind, **{give: [*state(kind, give, []), state(kind, "rows")]})
    rows = state(kind, take)[-1]
    keep(kind, **{take: state(kind, take)[:-1], "rows": rows})
    restart(kind, rows)


def forget(kind):
    """Back to the file's entries, as one more step that Undo can take back."""
    remember(kind, state(kind, "rows"))
    keep(kind, rows=None)
    restart(kind, None)


def adding(kind, what, chosen=()):
    """Open a schedule's fields to add, edit or delete ("door", "edit_door", "delete_door", "size"), or close them with None.

    `chosen` is the numbers of the rows ticked at that moment: a tick changed later doesn't change what is being edited or deleted.
    """
    keep(kind, adding=what, chosen=list(chosen), preview=None)


def editing(kind):
    """True while a schedule's Add or Edit fields are open."""
    return state(kind, "adding") in (kind, f"edit_{kind}", *(("size", "edit_size") if kind == "window" else ()))


def settle(kind):
    """Rerun the whole page once after fields open or close: the drawing and the buttons below depend on it."""
    if state(kind, "adding") != state(kind, "drawn"):
        st.rerun()


def preview(kind, before, after):
    """Have the drawing show a change before it is saved. It reruns the page, so call it after the buttons were read.

    Args:
        before: The schedule's lists as they are, as design() takes them.
        after: The lists with the change; the same as before for nothing to show.
    """
    shown_now = None if after == before else after
    if shown_now != state(kind, "preview"):
        keep(kind, preview=shown_now)
        st.rerun()


values, bars = {}, {}
with st.sidebar:
    for section in STUDIO.sections:                # one collapsible section per discipline
        with st.expander(section.title, expanded=section.expanded):
            for c in section.controls:
                if c.bar is not None:
                    bars[c.bar] = control(c)
                else:
                    values[c.node] = control(c)
    uploaded = {}                                  # {discipline: the design someone sent}, for this visit only: never saved
    if g.site:
        with st.expander("Engines"):
            for name in ENGINEERS:
                file = st.file_uploader(f"{name.capitalize()} design", type=["yaml", "yml"], key=fresh(f"upload:{name}"),
                                        help="A design from this discipline's own engine, in place of the stand-in's. "
                                             "Only you see it, and it isn't saved.")
                if file is None:
                    continue
                try:
                    sent = parse_design(file.getvalue(), file.name, g.project.template)
                    if sent.discipline != name:
                        raise ValueError(f"{file.name}: this is a design from {sent.discipline}, not {name}")
                    uploaded[name] = sent
                    st.caption(f"In use: {sent.source}")
                except (ValueError, ArithmeticError) as e:
                    st.error(str(e))
    if g.layout:
        with st.expander("Schedules", expanded=st.session_state.get("schedule") is not None):
            for name in SCHEDULES:                 # opens on the main page: a schedule is too wide for the sidebar
                shown_now = st.session_state.get("schedule") == name
                st.button(name, key=f"schedule:{name}", on_click=show_schedule, args=(None if shown_now else name,),
                          type="tertiary", help="Close" if shown_now else "Open on the main page",
                          icon=":material/expand_more:" if shown_now else ":material/chevron_right:")   # an arrow, like the sections'


def exchange(g, model, work):
    """What goes to each discipline's engine and what has come back, and the joined report."""
    st.markdown(standing_table(work))
    space = space_table(model)
    if space:
        st.markdown("**Design for the future.** " + future_words(model))
        st.markdown("**Space the equipment needs.** The least that works: a room's doors take more.")
        st.markdown(space)
    for d in ENGINEERS:
        send, back = st.columns(2)
        if work.waiting(d):
            send.caption(f"{d.capitalize()} can't start yet, so it has no inputs file.")
        else:
            send.download_button(f"Download {d} inputs", inputs_text(work.inputs(d)), file_name=f"{d}_inputs.yaml", mime="text/yaml",
                                 key=f"inputs:{d}", help="What this discipline's engine reads, in one file")
        made = next((x for x in model.designs if x.discipline == d), None)
        if made:
            back.download_button(f"Download {d} design", design_text(made.as_sent()), file_name=f"{d}.yaml", mime="text/yaml",
                                 key=f"design:{d}", help=made.source)
        else:
            back.caption(f"No {d} design yet. Upload one under Engines in the sidebar.")
    st.download_button("Download joined report", report(g.project, model.designs, g), file_name="joined_report.md", mime="text/markdown",
                       help="Who can start, one equipment schedule, the buried runs and the checks, across every discipline")


MOST_LOADS = 20                                    # as many loads as the cost panel works out at a time


def arrived(g):
    """The designs that have come from a discipline: the uploaded ones, then the ones in designs/."""
    return ({d.discipline: d for d in load_designs(template=g.project.template).values()} | uploaded).values()


def design(**lists):
    """The design with the sidebar's values, on the files' schedules or these; raises if they don't work.

    Args:
        **lists: doors, windows and catalog, as graph_engine.build_graph() takes them; and sizes, as sizes.changes() gives them.
    """
    changed = lists.pop("sizes", {})
    new = sizes.resize(graph_engine.build_graph(project=PROJECT, **lists), changed)
    for name, value in values.items():
        new.set(name, value)
    if new.project:                                # the rooms and yards that size themselves follow the sliders
        new.project.given["it_load"] = new.get("it_load_kw")
        try:
            fit_sizes(new.project, new, arrived(new))
        except ValueError:
            pass                                   # the engines can't work with this: join() says why
    for name, size in bars.items():                # a bar size sets its diameter and weight nodes
        set_bar(new, name, size, CATALOG)
    new.violations()                               # computes every check, so a bad row fails here and not halfway down the page
    return new


def last_good():
    """The design with the schedules as they last worked: what the Add fields measure against."""
    try:
        return design(**st.session_state.get("good_lists", {}))
    except (ValueError, ArithmeticError):          # they may not work with the sliders as they are now
        return design()


def shown(metres):
    """A length in display units."""
    return g.shown(metres, "m")


HOW_KEPT = ("Save to project keeps your changes in the project's files." if CAN_SAVE else
            "This changes only your view: download the list to keep it.")
NEAR_END = "The near end is the left or top end of the wall in the plan view."


PLACE_COLUMNS = {"door": ("From", "To"), "window": ("Room", "Other side")}


def row_key(kind):
    """A function giving a table row's key, as schedule_file.entry_key() gives a door's or a window's."""
    first, second = PLACE_COLUMNS[kind]
    return lambda row: row.get("Name") or (PLACES.get(row[first]), PLACES.get(row[second]))


def prefix(kind, row):
    """The node prefix of the opening in a table row, such as "door_corridor_mechanical"."""
    key = row_key(kind)(row)
    return f"{kind}_{key if isinstance(key, str) else '_'.join(str(p) for p in key)}"


def renames(kind, rows):
    """{key now: key in the file} for the rows whose rooms or name changed."""
    return {row_key(kind)(r): r["_was"] for r in rows if "_was" in r}


def tick_table(kind, rows, columns, version, extra=None):
    """The schedule as a table to tick rows in; returns the ticked rows' numbers.

    `extra` is a column to show that isn't the person's to fill in: (its name, the column it follows, a value for each row).

    st.dataframe, because st.data_editor never tells Python which rows are ticked; the cost is that its cells can't be edited.
    """
    shown_rows = pd.DataFrame(rows, columns=columns)
    if extra:
        title, after, cells = extra
        shown_rows.insert(columns.index(after) + 1, title, cells)
    table = st.dataframe(shown_rows, key=f"{kind}s:{version}", hide_index=True,
                         on_select="rerun", selection_mode="multi-row")
    return sorted(i for i in table.selection.rows if i < len(rows))


def pick_wall(kind, fields, near, first, second, starts, version, old):
    """The two choices that name a wall: the second offers only places that touch the first. `old` is the row being edited."""
    a, b = fields
    at = lambda options, value: options.index(value) if value in options else None
    start = a.selectbox(first, starts, index=at(starts, old.get(first)), key=f"add_{kind}from:{version}")
    ends = list(near.get(start, {}))
    end = b.selectbox(second, ends, index=at(ends, old.get(second)) if start == old.get(first) else None, disabled=start is None,
                      placeholder=f"Choose {first} first" if start is None else "Choose a place", key=f"add_{kind}to:{version}:{start}")
    return start, end


def is_kept(typed, old):
    """True for the file's own text that isn't a length, such as a formula, while nobody has changed it."""
    return bool(typed) and typed == old and length_or_none(typed) is None


def say_limits(fields):
    """Under each field, what fits, or what is wrong: fields is [(field, typed text, least in m, most in m, text before), ...]."""
    for field, typed, least, most, old in fields:
        if is_kept(typed, old):
            field.caption("a formula from the file; type a length to replace it")
            continue
        problem = entry_problem(typed, most, shown, least)
        fits = f"{shown(least)} to {shown(most)}" if 0 < least < most else f"up to {shown(max(most, 0))}"
        field.caption(f":red[{problem}]" if problem else fits)


def show_wall(current, names, wall, width, offset_text, near_end, bottom, height, margin, skip=None, kept=None):
    """The wall with this opening and the ones already there, and where there is room when they overlap.

    `margin` is how far it stays from the side walls, `skip` is the prefix of the opening being edited, and `kept` where a formula puts it.
    """
    offset = length_or_none(offset_text) if kept is None else kept
    if offset is None and (offset_text or "").strip():
        return                                     # not readable yet
    others = [(o, w) for _, o, w, _, _ in in_wall(current, *names, skip)]
    sketch = wall_sketch(wall, width, offset, near_end, shown, others)
    if sketch:
        st.image(sketch)
    at = (wall - width) / 2 if offset is None else offset
    free = wt.free_stretches(current, *names, wall, bottom, height, skip)
    if others and width > 0 and not any(lo <= at + 1e-3 and at + width <= hi + 1e-3 for lo, hi in free):
        free = wt.free_stretches(current, *names, wall, bottom, height, skip, margin)
        room = [f"{shown(lo)} to {shown(hi)}" for lo, hi in free if hi - lo >= width - 1e-3]
        st.caption(f":red[It overlaps an opening already in this wall.] Free from the near end: {', '.join(room) or 'nowhere this wide'}.")


def refuse(problem, editing=False):
    """Say why nothing was added or changed."""
    st.error(f"Not {'changed, so the drawing still shows it as it was' if editing else 'added'}. {problem}")


def open_buttons(kind, ticked, what=None):
    """Add, Edit and Delete, side by side; Edit and Delete wait until a row is ticked. `what` is "size" for the table of sizes."""
    what = what or kind
    add, change, drop, _ = st.columns([1, 1, 1, 4])
    hint = None if ticked else "Tick a row in the table first."
    add.button(f"Add {what}", key=f"add_{what}", on_click=adding, args=(kind, what))
    change.button(f"Edit {what}", key=f"edit_{what}", disabled=not ticked, help=hint, on_click=adding, args=(kind, f"edit_{what}", ticked))
    drop.button(f"Delete {what}{'s' if len(ticked) > 1 else ''}", key=f"delete_{what}", disabled=not ticked, help=hint, on_click=adding,
                args=(kind, f"delete_{what}", ticked))


def row_title(what, row):
    """What a row is called in words, such as "Corridor to Kitchen" or "W1: 3 ft x 4 ft"."""
    if what == "size":
        return f"{row['Type']}: {row['Width']} x {row['Height']}"
    first, second = PLACE_COLUMNS[what]
    return f"{row[first]} to {row[second]}" + (f" ({row['Name']})" if row.get("Name") else "")


def chosen_rows(kind, rows):
    """The numbers of the rows that were ticked when Edit or Delete was pressed."""
    return [i for i in state(kind, "chosen", []) if i < len(rows)]


def confirm_delete(kind, rows, version, what=None):
    """Name the rows about to go and ask; returns the rows that are left once the answer is yes, else None."""
    what, going = what or kind, chosen_rows(kind, rows)
    several = len(going) > 1
    st.warning(f"Delete {f'these {len(going)} {what}s' if several else f'this {what}'}?\n\n"
               + "\n".join(f"- {row_title(what, rows[i])}" for i in going) + "\n\nUndo can bring back what you delete.")
    yes, no, _ = st.columns([1, 1, 4])
    no.button("Cancel", key=f"delete_{what}_cancel:{version}", on_click=adding, args=(kind, None))
    if yes.button(f"Yes, delete {len(going) if several else ''}".strip(), key=f"delete_{what}_yes:{version}", type="primary"):
        return [row for i, row in enumerate(rows) if i not in going]
    return None


def pick_row(kind, rows, version, what=None):
    """The number of the ticked row to edit. With several ticked it asks which, and gives None until there is an answer."""
    what, chosen = what or kind, chosen_rows(kind, rows)
    if len(chosen) == 1:
        return chosen[0]
    which = st.selectbox(f"Which {what}", chosen, index=None, format_func=lambda i: row_title(what, rows[i]), placeholder=f"Choose a {what}",
                         key=f"edit_{what}_pick:{version}")
    if which is None:
        st.button("Cancel", key=f"edit_{what}_cancel:{version}", on_click=adding, args=(kind, None))
    return which


def put_row(kind, rows, which, row):
    """The rows with this one added at the end, or in place of row number `which`."""
    if which is None:
        return [*rows, row]
    return [*rows[:which], follow(rows[which], row, row_key(kind)), *rows[which + 1:]]


def placing_problem(design, key):
    """Why an opening can't be where it is, in words; "" when it can."""
    return opening_problem(design, key) or overlap_problem(design, key)


def source_fields(kind, old, version):
    """Where the numbers come from, and what was assumed: a row's last two columns."""
    s, a = st.columns(2)
    return {"Source": s.text_input("Source", value=old.get("Source") or "", placeholder="studio table, not confirmed",
                                   key=f"add_{kind}source:{version}"),
            "Assumption": a.text_input("Assumption", value=old.get("Assumption") or "", key=f"add_{kind}assumption:{version}")}


def check_new(tried, key):
    """Raise when a new opening can't be built where it was put."""
    problem = placing_problem(tried, key)
    if problem:
        raise ValueError(f"{problem[0].upper()}{problem[1:]}.")


def buttons(kind, version, what):
    """Save and Cancel under the Add fields; True when Save was pressed."""
    save, cancel, _ = st.columns([1, 1, 4])
    cancel.button("Cancel", key=f"add_{'' if what == 'door' else what + '_'}cancel:{version}", on_click=adding, args=(kind, None))
    return save.button(f"Save {what}", key=f"add_{'' if what == 'door' else what + '_'}save:{version}", type="primary")


# ---------------------------------------------------------------- the door schedule

def door_schedule(rows):
    """Draw the door table with its buttons and fields; return the table's rows."""
    st.subheader("Door schedule")
    if not editing("door"):                        # out of the way while the drawing below is what matters
        st.caption("Tick rows at their left edge to edit or delete them. Lengths need a unit: 3 ft, 90 in, 7'-6\". Leave the "
                   f"distance from the wall's near end empty to center the door. {NEAR_END} "
                   "Doors open into the room you reach from the entrance, or to the outside, with the hinges nearer the side wall, unless you "
                   "say otherwise. Hand is worked out: LH, RH, LHR or RHR as US drawings write it, with A for the active leaf of a pair. "
                   f"One way means from the first room to the second. {HOW_KEPT}")
    change_doors(rows, state("door", "version", 0), hands(rows))
    return rows


def hands(rows):
    """The hand of the door in each row; blank for all while the table doesn't work."""
    try:
        tried = design(**st.session_state.get("good_lists", {}) | {"doors": doors_from_rows(rows, FILES.access)[0]})
        return [door_hand(tried, prefix("door", row)) for row in rows]
    except (ValueError, ArithmeticError, KeyError):
        return [""] * len(rows)


def door_kind(old, start, end, near_end, version):
    """The fields that say what kind of door it is and how it swings, as part of a table row."""
    k, i, h = st.columns(3)
    kind = k.selectbox("Kind", list(KINDS.values()), index=list(KINDS.values()).index(old.get("Kind") or "swing"), key=f"add_kind:{version}",
                       help="Open means no door. Leave its width empty and the whole side is open.")
    row = {"Kind": kind, "Opens into": "", "Hinges": ""}
    if kind == "swing" and end is not None:
        ways, ends = ["", start, end], ["", "near", "far"]
        far_end = {"left": "right", "top": "bottom"}[near_end]
        words = {"": "nearer the side wall", "near": f"near end ({near_end})", "far": f"far end ({far_end})"}
        row["Opens into"] = i.selectbox("Opens into", ways, index=ways.index(old["Opens into"]) if old.get("Opens into") in ways else 0,
                                        format_func=lambda p: p or "the usual way", key=f"add_into:{version}:{start}:{end}")
        row["Hinges"] = h.selectbox("Hinges", ends, index=ends.index(old.get("Hinges") or ""), format_func=words.get, key=f"add_hinges:{version}",
                                    help="Which end of the wall, in the plan view. For a pair, the side its active leaf hangs on.")
    return row


def try_door(rows, which, cells):
    """The schedule with these fields as a door: (its rows, its doors, the design with them, the door's node prefix).

    Raises:
        ValueError: Saying what is wrong with the fields, as new_row() and doors_from_rows() do.
    """
    made = new_row(cells)
    changed = put_row("door", rows, which, made)
    doors = doors_from_rows(changed, FILES.access)[0]
    return changed, doors, design(**st.session_state.get("good_lists", {}) | {"doors": doors}), prefix("door", made)


def say_swing(tried, key):
    """The door's hand and which way it opens, and what it would hit."""
    if door_hand(tried, key):
        st.caption(f"Hand: {door_hand(tried, key)}. It opens into {tried.access.label(tried.access.into[key])}.")
    for doors, why in swing_problems(tried):
        if key in doors:
            st.caption(f":red[It can't open all the way: {why}.]")


@st.fragment
def change_doors(rows, version, hands):
    """The door table and what adds, edits or deletes a door. Each answer narrows the next, and the drawing follows.

    Args:
        rows: The table's rows.
        version: Part of every key, so the fields empty once a door is saved.
        hands: The hand of the door in each row, to show.
    """
    settle("door")
    mode = state("door", "adding")
    ticked = [] if editing("door") else tick_table("door", rows, COLUMNS, version, ("Hand", "Hinges", hands))
    if mode is None:
        open_buttons("door", ticked)
        return
    if mode == "delete_door":
        left = confirm_delete("door", rows, version)
        if left is not None:
            restart("door", left)
            st.rerun()
        return
    st.markdown(f"**{'Add' if mode == 'door' else 'Edit'} door**")
    which, old = None, {}
    if mode == "edit_door":
        which = pick_row("door", rows, version)
        if which is None:
            return
        old, version = rows[which], f"{version}-{which}"      # its own keys, so another door's values don't stay in the fields
        st.caption(row_title("door", old))
    current, near_text = last_good(), "From wall's near end"
    near = neighbours(current)
    a, b, w, h, o = st.columns(5)
    start, end = pick_wall("", (a, b), near, "From", "To", list(near), version, old)
    wide, tall, near_end = near[start][end] if end is not None else (0, 0, "left")
    row = {"From": start, "To": end} | door_kind(old, start, end, near_end, version)
    gap = row["Kind"] == "open"                      # its own fields: an opening's size can be left empty
    size = lambda column, name: (old.get(column) or "") if gap else old.get(column) or shown(g.get(name))
    tag = f"open:{version}" if gap else version
    row |= {"Width": w.text_input("Width", value=size("Width", "default_door_width_m"), placeholder="the whole side", key=f"add_width:{tag}"),
            "Height": h.text_input("Height", value=size("Height", "default_door_height_m"), placeholder="to the ceiling", key=f"add_height:{tag}"),
            near_text: o.text_input(near_text, value=old.get(near_text) or "", placeholder="centered", key=f"add_offset:{version}")}
    if end is not None:
        width, height = (length_or_none(row[c]) or (whole if gap and not row[c].strip() else 0) for c, whole in (("Width", wide), ("Height", tall)))
        margin = 0 if gap else g.get("door_side_margin_m")
        most = wide - 2 * margin
        say_limits([(w, row["Width"], 0, most, old.get("Width")), (h, row["Height"], 0, tall, old.get("Height")),
                    (o, row[near_text], margin, wide - margin - width if width <= most else wide - margin, old.get(near_text))])
        mine = prefix("door", old) if old else None
        kept = current.get(f"{mine}_offset_m") if is_kept(row[near_text], old.get(near_text)) and f"{mine}_offset_m" in current.nodes else None
        show_wall(current, [PLACES[start], PLACES[end]], wide, width, row[near_text], near_end, 0.0, height, margin, mine, kept)
    c, d, n = st.columns([1, 1, 3])
    row["One way"] = c.checkbox("One way", value=bool(old.get("One way", False)), key=f"add_one_way:{version}")
    row["Way out"] = d.checkbox("Way out", value=bool(old.get("Way out", True)), key=f"add_way_out:{version}")
    row["Name"] = n.text_input("Name (only for a second door between the same rooms)", value=old.get("Name") or "", key=f"add_name:{version}")
    row |= source_fields("", old, version)
    problem = changed = doors = None
    try:
        changed, doors, tried, key = try_door(rows, which, old | row)
        say_swing(tried, key)
    except (ValueError, ArithmeticError) as e:
        problem = e
    if not buttons("door", version, "door"):
        if doors is not None:                        # while a field can't be read, the drawing stays as it was
            preview("door", {"doors": doors_from_rows(rows, FILES.access)[0]}, {"doors": doors})
        return
    try:
        if problem:
            raise problem
        check_new(tried, key)
    except (ValueError, ArithmeticError) as e:
        refuse(e, editing=which is not None)
        return
    restart("door", changed)
    st.rerun()


# ---------------------------------------------------------------- the window schedule and its sizes

def window_schedule(rows):
    """Draw the window table, the sizes to choose from, and the fields that add to them; return both tables' rows."""
    st.subheader("Window schedule")
    if not editing("window"):
        st.caption("Tick rows at their left edge to edit or delete them. Type is a size from the list below. Sill is the height "
                   f"from the floor to the window's bottom; empty means {shown(g.get(SILL))}. Leave the distance from the wall's near "
                   f"end empty to center the window. {NEAR_END} {HOW_KEPT}")
    change_windows(rows, state("window", "version", 0))
    return rows


@st.fragment
def change_windows(tables, version):
    """Both tables with their buttons; while the fields of one are open, only those fields."""
    settle("window")
    if editing("window"):
        (size_part if state("window", "adding") in ("size", "edit_size") else window_part)(tables, version)
        return
    window_part(tables, version)
    st.markdown("**Window sizes to choose from**")
    st.caption("Tick rows at their left edge to edit or delete them. Changing a size changes every window of that type. "
               "The calculation package lists only the types in use.")
    size_part(tables, version)


def window_part(tables, version):
    """The window table and what adds, edits or deletes a window: a wall, then only the sizes that fit it."""
    mode, rows = state("window", "adding"), tables["windows"]
    ticked = [] if editing("window") else tick_table("window", rows, wt.COLUMNS, version)
    if mode == "delete_window":
        left = confirm_delete("window", rows, version)
        if left is not None:
            restart("window", tables | {"windows": left})
            st.rerun()
        return
    if mode not in ("window", "edit_window"):
        open_buttons("window", ticked)
        return
    st.markdown(f"**{'Add' if mode == 'window' else 'Edit'} window**")
    which, old = None, {}
    if mode == "edit_window":
        which = pick_row("window", rows, version)
        if which is None:
            return
        old, version = rows[which], f"{version}-{which}"
        st.caption(row_title("window", old))
    current = last_good()
    near = neighbours(current)
    a, b, t, s, o = st.columns(5)
    start, end = pick_wall("window_", (a, b), near, "Room", "Other side", wt.rooms_first(near), version, old)
    catalog = wt.catalog_from_rows(tables["sizes"], FILE_CATALOG)
    wide, tall, near_end = near[start][end] if end is not None else (0, 0, "")
    margin = g.get("window_side_margin_m")
    offered = wt.fitting(catalog, wide - 2 * margin, tall)
    size = {k: (length_or_none(schedule_file.written(v.width)), length_or_none(schedule_file.written(v.height))) for k, v in catalog.sizes.items()}
    kind = t.selectbox("Type", offered, index=offered.index(old["Type"]) if old.get("Type") in offered else None, disabled=end is None, key=f"add_window_type:{version}:{start}:{end}",
                       format_func=lambda k: f"{k}: {shown(size[k][0])} x {shown(size[k][1])}",
                       placeholder="Choose a wall first" if end is None else "Choose a size" if offered else "No size fits; add one below")
    row = {"Room": start, "Other side": end, "Type": kind,
           "Sill": s.text_input("Sill", value=old.get("Sill") or shown(g.get(SILL)), key=f"add_window_sill:{version}"),
           wt.NEAR: o.text_input(wt.NEAR, value=old.get(wt.NEAR) or "", placeholder="centered", key=f"add_window_offset:{version}")}
    if kind is not None:
        width, height = size[kind]
        say_limits([(s, row["Sill"], 0, tall - height, old.get("Sill")),
                    (o, row[wt.NEAR], margin, wide - margin - width, old.get(wt.NEAR))])
        mine = prefix("window", old) if old else None
        where = {}                                 # what formulas in the file make of the sill and the position
        for part, column in (("sill", "Sill"), ("offset", wt.NEAR)):
            if is_kept(row[column], old.get(column)) and f"{mine}_{part}_m" in current.nodes:
                where[part] = current.get(f"{mine}_{part}_m")
        sill = where.get("sill", length_or_none(row["Sill"]))
        show_wall(current, [PLACES[start], PLACES[end]], wide, width, row[wt.NEAR], near_end, g.get(SILL) if sill is None else sill, height,
                  margin, mine, where.get("offset"))
    row["Name"] = st.text_input("Name (only when the wall already has a window)", value=old.get("Name") or "", key=f"add_window_name:{version}")
    row |= source_fields("window_", old, version)
    if row["Sill"].strip() == shown(g.get(SILL)):
        row["Sill"] = ""                           # left at the default: it follows the rule file's
    made = {c: (old | row).get(c) or "" for c in wt.COLUMNS}
    changed, problem = put_row("window", rows, which, made), None
    try:
        empty = [c for c in ("Room", "Other side", "Type") if not row[c]]
        if empty:
            raise ValueError(f"Fill in {', '.join(empty)} first.")
        lists = window_lists(changed, catalog)
        tried = design(**st.session_state.get("good_lists", {}) | lists)
    except (ValueError, ArithmeticError) as e:
        problem = e
    if not buttons("window", version, "window"):
        if not problem:
            preview("window", window_lists(rows, catalog), lists)
        return
    try:
        if problem:
            raise problem
        check_new(tried, prefix("window", made))
    except (ValueError, ArithmeticError) as e:
        refuse(e, editing=which is not None)
        return
    restart("window", tables | {"windows": changed})
    st.rerun()


def window_lists(rows, catalog):
    """The window rows and a catalog, as design() takes them."""
    return {"windows": wt.windows_from_rows(rows, FILES.layout, FILE_WINDOWS, catalog)[0], "catalog": catalog}


def users(tables, types):
    """The windows that use one of these types."""
    return [w for w in tables["windows"] if w["Type"] in types]


def delete_sizes(tables, version):
    """Ask before sizes go. A size some window still uses stays."""
    rows = tables["sizes"]
    used = users(tables, [rows[i]["Type"] for i in chosen_rows("window", rows)])
    if used:
        st.error("Not deleted. Windows still use what you ticked. Delete them or give them another type first:\n\n"
                 + "\n".join(f"- {row_title('window', w)}: {w['Type']}" for w in used))
        st.button("OK", key=f"delete_size_ok:{version}", on_click=adding, args=("window", None))
        return
    left = confirm_delete("window", rows, version, "size")
    if left is not None:
        restart("window", tables | {"sizes": left})
        st.rerun()


def check_size(tables, sizes, kind):
    """Raise when a size can't be read, or when a window of this type that was fine would stop fitting its wall."""
    catalog = wt.catalog_from_rows(sizes, FILE_CATALOG)
    used = users(tables, [kind])
    if not used:
        return
    windows = wt.windows_from_rows(tables["windows"], FILES.layout, FILE_WINDOWS, catalog)[0]
    before, tried = last_good(), design(**st.session_state.get("good_lists", {}) | {"windows": windows, "catalog": catalog})
    for row in used:
        key = prefix("window", row)
        problem = placing_problem(tried, key)
        if problem and not (f"{key}_gap_m" in before.nodes and placing_problem(before, key)):
            raise ValueError(f"{row_title('window', row)}: {problem}.")


def size_part(tables, version):
    """The table of sizes and what adds, edits or deletes one."""
    mode, rows = state("window", "adding"), tables["sizes"]
    ticked = [] if editing("window") else tick_table("size", rows, wt.SIZE_COLUMNS, version)
    if mode == "delete_size":
        delete_sizes(tables, version)
        return
    if mode not in ("size", "edit_size"):
        open_buttons("window", ticked, "size")
        return
    st.markdown(f"**{'Add' if mode == 'size' else 'Edit'} size**")
    which, old = None, {}
    if mode == "edit_size":
        which = pick_row("window", rows, version, "size")
        if which is None:
            return
        old, version = rows[which], f"{version}-{which}"
        count = len(users(tables, [old["Type"]]))
        st.caption(f"{row_title('size', old)}. {f'{count} window' + 's' * (count > 1) if count else 'No window'} of this type.")
    a, b, c, d = st.columns(4)
    row = {"Type": a.text_input("Type", value=old.get("Type") or wt.next_type({r["Type"].lower() for r in rows}), disabled=bool(old),
                                key=f"add_size_type:{version}"),      # windows name their size by type, so it stays
           "Width": b.text_input("Width", value=old.get("Width") or "", placeholder="such as 3 ft", key=f"add_size_width:{version}"),
           "Height": c.text_input("Height", value=old.get("Height") or "", placeholder="such as 4 ft", key=f"add_size_height:{version}"),
           "Source": d.text_input("Source", value=old.get("Source") or "studio, not confirmed", key=f"add_size_source:{version}")}
    row["Type"] = old.get("Type") or row["Type"].strip()
    changed = [*rows, row] if which is None else [*rows[:which], row, *rows[which + 1:]]
    if not buttons("window", version, "size"):
        try:
            before, after = (window_lists(tables["windows"], wt.catalog_from_rows(r, FILE_CATALOG)) for r in (rows, changed))
            design(**st.session_state.get("good_lists", {}) | after)
        except (ValueError, ArithmeticError):        # not a size yet
            return
        preview("window", before, after)
        return
    try:
        empty = [k for k in ("Type", "Width", "Height") if not row[k].strip()]
        if empty:
            raise ValueError(f"Fill in {', '.join(empty)} first.")
        check_size(tables, changed, row["Type"])
    except (ValueError, ArithmeticError) as e:
        refuse(e, editing=which is not None)
        return
    restart("window", tables | {"sizes": changed})
    st.rerun()


# ---------------------------------------------------------------- room and yard sizes

def size_schedule(rows):
    """Draw a pair of fields for each room and yard; return the rows with what was typed."""
    st.subheader("Room and yard sizes")
    st.caption("Lengths need a unit: 24 ft, 90 in, 7'-6\". Press Enter or Tab after typing. A room's length is its size down the plan view, "
               "and its width is across it. A yard's length runs along the building, and its width away from it. "
               f"A faint size is as big as what stands there needs, and changes with it; type one to fix it. Sizes in gray follow from others and can't be typed. Doors and equipment move with the walls. {HOW_KEPT}")
    version, out, gray, shares = state("room", "version", 0), [], [], [1.6, 1, 1]
    as_is = last_good()
    for box in st.columns(2):
        for cell, heading in zip(box.columns(shares), ("Room or yard", *sizes.FIELDS)):
            cell.markdown(f"**{heading}**")
    for part, (left, right) in enumerate(st.columns(2) for _ in range(-(-len(rows) // 2))):
        for box, row in zip((left, right), rows[2 * part:2 * part + 2]):
            title, *cells = box.columns(shares)
            title.markdown(row["Place"])
            typed = {}
            for cell, (label, field) in zip(cells, sizes.FIELDS.items()):
                if row[label] is None:
                    gray.append((cell, row["name"], field))
                else:
                    typed[label] = cell.text_input(f"{row['Place']} {label.lower()}", row[label], key=f"size:{version}:{row['name']}:{field}",
                                                   placeholder=shown(sizes.now(as_is, row["name"], field)), label_visibility="collapsed", help=label)
            out.append(row | typed)
    try:
        now = design(**st.session_state.get("good_lists", {}) | {"sizes": sizes.changes(out, schedules[0].listed)})
    except (ValueError, ArithmeticError):          # what was typed can't be used: the page says why, and shows the last that could
        now = last_good()
    for cell, place, field in gray:
        cell.caption(shown(sizes.now(now, place, field)))
    return out


def size_files(lists, renamed):
    """The files a size change can touch: the rule file with the rooms, and the site layout."""
    return [(path, sizes.update_sizes, name, lists["sizes"]) for name, path in SIZE_FILES.items() if any(kind == name for kind, _ in lists["sizes"])]


# ---------------------------------------------------------------- what every schedule does

@dataclass
class Schedule:
    """One schedule on the page: how to draw it, read it back and save it."""
    title: str
    kind: str                                      # the first part of its state's names
    listed: Any                                    # the files' rows
    draw: Callable                                 # rows -> the rows after editing
    read: Callable                                 # rows -> ({"doors": [..]} or the like, numbers of unfinished rows)
    files: Callable                                # what read() gave, and renamed -> what save_files() takes
    changed: bool = False
    whole: bool = True                             # false while it holds something that can't be saved
    holds: tuple = ()                              # the names of its lists, as design() takes them
    lists: dict | None = None
    renamed: dict | None = None                    # {key now: key in the file}, for entries whose rooms or name changed


def read_doors(rows):
    """The door table as doors."""
    doors, waiting = doors_from_rows(rows, FILES.access)
    return {"doors": doors}, waiting


def read_windows(rows):
    """The window tables as windows and a catalog."""
    catalog = wt.catalog_from_rows(rows["sizes"], FILE_CATALOG)
    windows, waiting = wt.windows_from_rows(rows["windows"], FILES.layout, FILE_WINDOWS, catalog)
    return {"windows": windows, "catalog": catalog}, waiting


def window_files(lists, renamed):
    """The two files a window change can touch."""
    return [(PLACE / "windows.yaml", "windows", lists["windows"], Window, renamed),
            (WINDOW_CATALOG, "sizes", lists["catalog"].sizes, WindowSize)]


def save(kind, files, listed):
    """Write a schedule to the project's files. Undo still steps back on screen; saving again writes that."""
    try:
        schedule_file.save_files(files)
    except (ValueError, OSError) as e:
        st.session_state["note"] = (st.error, f"Not saved. {e}")
        return
    # In the history None means "as in the file", and the file has just changed: name the rows it had.
    keep(kind, rows=None, **{steps: [listed if r is None else r for r in state(kind, steps, [])] for steps in ("undo", "redo")})
    names = " and ".join(f"{path.parent.name}/{path.name}" for path, *_ in files)
    st.session_state["note"] = (st.success, f"Saved to {names}. Review it with git diff, then commit.")
    restart(kind, None)


def download(files, kind):
    """The project's own files with these entries, comments and all: (data, file name, type), a zip for more than one that changed."""
    texts = {path: schedule_file.new_text(path.read_text(encoding="utf-8"), *rest) for path, *rest in files}
    texts = {p: t for p, t in texts.items() if t != p.read_text(encoding="utf-8")} or dict([next(iter(texts.items()))])
    if len(texts) == 1:
        (path, text), = texts.items()
        return text, path.name, "text/yaml"
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:        # with their folders: unzip it over the project
        for path, text in texts.items():
            z.writestr(f"{path.parent.name}/{path.name}", text)
    return packed.getvalue(), f"{kind}s.zip", "application/zip"


def schedule_buttons(s):
    """Undo, redo, undo all, and save or download, for a schedule that has changed."""
    kind, back, forward = s.kind, state(s.kind, "undo"), state(s.kind, "redo")
    if not (s.changed or back or forward):
        return
    if s.changed:
        st.caption(f"The {s.title.lower()} differ from the project's. {'Save' if CAN_SAVE else 'Download the list'} to keep them.")
    undo, redo, undo_all, out, _ = st.columns([1, 1, 1.6, 2, 2])
    undo.button("Undo", key=f"{kind}_undo_step", disabled=not back, on_click=step, args=(kind, "undo", "redo"))
    redo.button("Redo", key=f"{kind}_redo_step", disabled=not forward, on_click=step, args=(kind, "redo", "undo"))
    undo_all.button("Undo all", key=f"{kind}_undo_all", disabled=not s.changed, on_click=forget, args=(kind,),
                    help="Back to the project's own. Undo takes this back too.")
    ready = s.changed and s.whole and not editing(kind)
    if CAN_SAVE:
        out.button("Save to project", key=f"{kind}_save", type="primary", disabled=not ready, on_click=save,
                   help="Save or cancel the fields first." if editing(kind) else None,
                   args=(kind, s.files(s.lists, s.renamed) if ready else [], s.listed))
    else:
        data, name, mime = download(s.files(s.lists, s.renamed), kind) if ready else ("", f"{kind}s.yaml", "text/yaml")
        out.download_button(f"Download {kind} list", data, file_name=name, mime=mime, disabled=not ready, key=f"{kind}_download")


def join(g):
    """The disciplines' designs on this building: the uploaded ones, then the ones in designs/, and the stand-in
    engines' for the rest.

    Returns:
        (Joined, Workflow, ""), or (None, None, what stopped it).
    """
    g.project.given["it_load"] = g.get("it_load_kw")      # the slider's: what a discipline assumes is a share of it
    try:
        designs = run(g.project, g, arrived(g))
        return Joined(designs, g, g.project), Workflow(g.project, designs, g), ""
    except (ValueError, ArithmeticError) as e:
        return None, None, str(e)


def problem_lines(findings):
    """Problems across disciplines as lines to show: every one when they are few, or else one for each kind, with a count."""
    line = lambda f: f"{f.check}: {f.message} [{', '.join(f.disciplines)}]"
    if len(findings) <= MOST_SHOWN:
        return [line(f) for f in findings]
    kinds = {}
    for f in findings:
        kinds.setdefault(f.check, []).append(f)
    return [line(found[0]) + (f" and {len(found) - 1} more like it" if len(found) > 1 else "") for found in kinds.values()]


def results(g, model, work, stopped):
    """The key results and the checks."""
    cols = st.columns([1, 1, 2, 2, 1.3, 1.3])
    cols[0].metric("Racks", g.get("racks"))
    cols[1].metric("Rows", g.get("rows"))
    cols[2].metric("Hall", f"{g.shown(g.get('hall_length_m'), 'm')} x {g.shown(g.get('hall_width_m'), 'm')}")
    cols[3].metric("Building", f"{g.shown(g.get('slab_length_m'), 'm')} x {g.shown(g.get('slab_width_m'), 'm')}")
    cols[4].metric("Hall floor load", g.shown(g.get("floor_load_kpa"), "kPa"))
    cols[5].metric("Facility power", in_mw(g.get("facility_kw")))
    st.caption(f"Rack heat: {in_mw(g.get('liquid_load_kw'))} by liquid, {in_mw(g.get('air_load_kw'))} by air")

    # Checks
    failing = g.violations()
    if failing:
        for n in failing:
            rule = "" if n.schedule else f" (`{n.formula}`)"     # generated rules name every room: too long to read
            st.markdown(f":red[**FAIL** {n.name}: {g.failure(n.name)}{rule}]")
    site = [f"site layout: {text}" for text in model.plan.problems()] if model and model.plan else []
    joined = problem_lines(model.findings()) if model else [stopped]
    late = [s for s in work.standings() if s.state == "out of date"] if work else []
    for s in late:
        st.warning(f"**Out of date:** the {s.discipline} design. Since it was made, {'; '.join(s.changed)}.")
    for text in [*site, *joined]:
        st.markdown(f":red[**FAIL** {text}]")
    for f in model.to_settle() if model else []:
        st.warning(f"**Still to settle:** {f.message}.")
    for d in model.designs if model else []:
        kinds = {}
        for i in d.items:
            kinds[i.type] = kinds.get(i.type, 0) + 1
        names = {kind: in_words(style.label) for kind, style in DRAWING.equipment.items()}
        st.caption(f"{d.source}. {', '.join(f'{n} {names[kind]}' for kind, n in kinds.items())}{'. ' * bool(d.assumption)}{d.assumption}")
    for who, kind, n, kw in model.waiting() if model else []:
        st.caption(f"Waiting for {who}: {n} items, spares included, need {in_mw(kw)} of {kind}")
    if not failing and not site and not joined and not late:
        st.markdown(":green[**All checks pass**]")

    st.caption(f"Unassigned floor area, in no room and no wall: {g.shown(unassigned_m2(g), 'm²')}")


top, panel = st.container(), st.container()        # the results, then the open schedule: the results are filled in last
FILES = g                                          # the design as the project's files have it
schedules = []
if g.layout:
    PLACES = places(g.layout)
    PLACE = g.place                                # the project's folder: the files the schedules read and save
    SIZE_FILES = {"rooms": PLACE / LAYOUT_FILE if (PLACE / LAYOUT_FILE).exists() else next(path for path, rf in load_rule_files(RULES_DIR) if rf.rooms),
                  "yards": PLACE / SITE_FILE}
    schedules.append(Schedule("Room and yard sizes", "room", sizes.size_rows(g, {n: sizes.listed(p, n) for n, p in SIZE_FILES.items()}),
                              size_schedule, lambda rows: ({"sizes": sizes.changes(rows, schedules[0].listed)}, []), size_files, holds=("sizes",)))
    FILE_CATALOG, FILE_WINDOWS = load_window_catalog(WINDOW_CATALOG), load_window_schedule(PLACE) or []
    if g.access:
        schedules.append(Schedule("Doors", "door", rows_from_doors(g.access), door_schedule, read_doors,
                                  lambda lists, renamed: [(PLACE / "doors.yaml", "doors", lists["doors"], Door, renamed)], holds=("doors",)))
    schedules.append(Schedule("Windows", "window", {"windows": wt.window_rows(FILE_WINDOWS, g.layout), "sizes": wt.size_rows(FILE_CATALOG)},
                              window_schedule, read_windows, window_files, holds=("windows", "catalog")))
good, lists = st.session_state.get("good_lists", {}), {}
for s in schedules:
    before = state(s.kind, "rows")                 # None: no changes
    rows = s.listed if before is None else before
    if st.session_state.get("schedule") == s.title:
        with panel:
            keep(s.kind, drawn=state(s.kind, "adding"))
            start = state(s.kind, "start")
            rows = s.draw(s.listed if start is None else start)
    s.changed = rows != s.listed
    if rows != (s.listed if before is None else before):
        remember(s.kind, before)
    keep(s.kind, rows=rows if s.changed else None)   # kept here, so closing the schedule loses nothing
    if not s.changed:
        continue
    try:
        s.lists, waiting = s.read(rows)
        s.renamed = {} if s.kind == "room" else renames(s.kind, rows["windows"] if s.kind == "window" else rows)
        if waiting:
            s.whole = False
            panel.info(f"{s.title}: row {', '.join(map(str, waiting))} isn't complete, so it doesn't count yet.")
        lists |= s.lists
    except (ValueError, ArithmeticError) as e:
        s.whole = False
        panel.error(f"{e}\n\nThe last {s.title.lower()} that worked are shown.")
        lists |= {k: v for k, v in good.items() if k in s.holds}
try:
    g = design(**lists)
    st.session_state["good_lists"] = lists
except (ValueError, ArithmeticError) as e:
    panel.error(f"{e}\n\nThe last schedules that worked are shown.")
    for s in schedules:
        s.whole = s.whole and not s.changed
    g = last_good()
with panel:
    for s in schedules:
        schedule_buttons(s)
    note = st.session_state.pop("note", None)
    if note:
        show_note, words = note
        show_note(words)

model, work, stopped = join(g)
with top:
    results(g, model, work, stopped)

# The model: the three.js viewer, redrawn from scene() on every slider change, and on every field that adds or edits an opening.
drawn = g
for s in schedules:
    if st.session_state.get("schedule") == s.title and editing(s.kind):
        change = state(s.kind, "preview")
        st.caption("The drawing shows your change, which isn't saved yet." if change else "The drawing follows the fields: press Enter or Tab after typing. Lengths need a unit: 3 ft, 90 in, 7'-6\".")
        if change:
            try:
                drawn = design(**st.session_state.get("good_lists", {}) | change)
            except (ValueError, ArithmeticError):  # a slider moved and it no longer works: draw what is saved
                continue
            failing = {n.name for n in g.violations()}
            for n in drawn.violations():
                if n.name not in failing:
                    st.caption(f":red[This change would fail a check. {drawn.failure(n.name)}]")
st.iframe(viewer_html(scene(drawn, model if drawn is g else join(drawn)[0])), height=750)      # an HTML string or a URL

def cost_panel(model):
    """What this design would cost and how long it would take, with the project's settings to change for a look."""
    costs = cost.load_costs()
    usual, changed = cost.settings_for(g.project, costs), {}
    st.caption("Every number here starts at a usual value, or the project's own, and can be changed, to 0 too. Changes count only for this visit: to keep one, put it under `costs` in the project's project.yaml. "
               "Prices are in catalog/costs.yaml, each with where it is from.")
    for start in range(0, len(costs.settings), 3):
        for cell, (name, s) in zip(st.columns(3), list(costs.settings.items())[start:start + 3]):
            changed[name] = float(cell.number_input(f"{s.label} ({s.unit})", min_value=0.0, max_value=1e9, value=usual[name], key=fresh(f"cost:{name}"), help=s.source))
    found = cost.estimate(model, costs, changed)
    st.markdown(cost.words(found, costs).replace("$", "\\$"))
    st.markdown(cost.cost_table(found).replace("$", "\\$"))
    st.markdown("**Where the price jumps**")
    st.caption("The same project at other IT loads, each with its own equipment, rooms and yards. It takes a second or more for each.")
    low, high = (int(cell.number_input(f"{word} (MW)", min_value=1, max_value=100, value=at, key=fresh(f"cost:{word}"))) for cell, word, at in zip(st.columns(2), ("From", "To"), (5, 14)))
    if st.button("Work it out", key="cost:loads"):
        if not low <= high <= low + MOST_LOADS:
            st.warning(f"Give a range of up to {MOST_LOADS} MW, the lower one first.")
        else:
            def prepare(other):
                """Put the sidebar's other settings in."""
                for name, value in values.items():
                    if name != "it_load_kw":
                        other.set(name, value)
            try:
                with st.spinner("Working out each load"):
                    st.markdown(cost.loads_table(cost.at_loads(PROJECT, range(low, high + 1), changed, prepare)).replace("$", "\\$"))
            except (ValueError, ArithmeticError) as e:
                st.warning(str(e))


if model and g.site and g.project:
    with st.expander("Cost and time"):
        try:
            cost_panel(model)
        except ValueError as e:
            st.warning(str(e))

if work and g.site:
    with st.expander("Exchange with the disciplines' engines"):
        exchange(g, model, work)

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
