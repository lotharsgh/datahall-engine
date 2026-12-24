"""Data hall design studio: change requirements and criteria, watch the design and checks update.

Run with:  python -m streamlit run app.py
"""
import tempfile
from pathlib import Path
from datetime import datetime

import streamlit as st

import graph_engine
from rooms import unassigned_m2
from rules import bar_list_csv, load_rebar_catalog, set_bar
from studio import load_studio, picked_value, slider_range, studio_title
from studio import problems as studio_problems
from units import load_settings
from view import scene, viewer_html


def deployment_label():
    """The STUDIO_LABEL secret, set only on a test deployment (e.g. "Development"); "" if none."""
    try:
        return str(st.secrets.get("STUDIO_LABEL", ""))
    except Exception:                              # no secrets at all, as when run locally
        return ""


TITLE = studio_title(deployment_label())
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
INPUTS = [name for name, n in g.nodes.items() if not n.formula]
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


values, bars = {}, {}
with st.sidebar:
    for section in STUDIO.sections:                # one collapsible section per discipline
        with st.expander(section.title, expanded=section.expanded):
            for c in section.controls:
                if c.bar is not None:
                    bars[c.bar] = control(c)
                else:
                    values[c.node] = control(c)

for name, value in values.items():
    g.set(name, value)
for name, size in bars.items():                    # a bar size sets its diameter and weight nodes
    set_bar(g, name, size, CATALOG)

# Key results, straight from the engine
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

# The model: the three.js viewer, redrawn from scene(g) on every slider change.
st.iframe(viewer_html(scene(g)), height=750)          # an HTML string or a URL

# The calculation package for exactly this scenario
changes = [(name, baseline[name], g.nodes[name].value, g.nodes[name].units)
           for name in INPUTS if g.nodes[name].value != baseline[name]]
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
