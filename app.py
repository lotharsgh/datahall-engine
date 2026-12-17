"""Data hall design studio: change requirements and criteria, watch the design and checks update.

Run with:  streamlit run app.py
"""
import tempfile
from pathlib import Path
from datetime import datetime

import streamlit as st

import graph_engine
from view import make_figure, scene, viewer_html

st.set_page_config(page_title="Data hall design studio", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.5rem; padding-bottom: 0.5rem;}
[data-testid="stMetricValue"] {font-size: 1.6rem;}
[data-testid="stMetric"] {padding: 0;}
</style>
""", unsafe_allow_html=True)

st.subheader("Data hall design studio")

st.title("Data hall design studio")

# Streamlit reruns this whole script on every change, so build a fresh graph each time.
g = graph_engine.build_graph()
CONTROLS = ["it_load_kw", "density_kw", "rack_weight_kg", "slab_capacity_kpa"]
baseline = {name: g.nodes[name].value for name in CONTROLS}

with st.sidebar:
    st.header("Requirements")
    it_load = st.slider("IT load (kW)", 1_000, 50_000, int(baseline["it_load_kw"]), step=500)
    density = st.slider("Rack density (kW/rack)", 10, 150, int(baseline["density_kw"]), step=5)
    st.header("Design criteria")
    weight = st.slider("Rack weight (kg)", 500, 6_000, int(baseline["rack_weight_kg"]), step=100)
    slab = st.slider("Slab rating (kPa)", 5.0, 30.0, float(baseline["slab_capacity_kpa"]), step=0.5)

for name, value in zip(CONTROLS, [it_load, density, weight, slab]):
    g.set(name, value)

# Key results, straight from the engine
cols = st.columns(5)
cols[0].metric("Racks", g.get("racks"))
cols[1].metric("Rows", g.get("rows"))
cols[2].metric("Hall", f"{g.get('hall_length_m'):.1f} x {g.get('hall_width_m'):.1f} m")
cols[3].metric("Floor load", f"{g.get('floor_load_kpa'):.2f} kPa")
cols[4].metric("Facility power", f"{g.get('facility_kw'):,.0f} kW")

# Checks
failing = g.violations()
if failing:
    for n in failing:
        st.markdown(f":red[**FAIL** {n.name}: {n.message} (`{n.formula}`)]")
else:
    st.markdown(":green[**All checks pass**]")

# The model: the three.js viewer, with Plotly kept as a fallback for now.
# Both draw the same scene(g); every slider change reruns this script and redraws.
viewer = st.radio("Viewer", ["3D viewer", "Plotly"], horizontal=True, label_visibility="collapsed")
if viewer == "3D viewer":
    st.iframe(viewer_html(scene(g)), height=750)          # an HTML string or a URL
else:
    fig = make_figure(g)
    fig.update_layout(
        title=None,                                   # the metrics row above already says this
        height=750,                                   # default is 450 px
        margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(orientation="h", x=0, y=1.0),     # legend across the top, not eating the side
        scene_camera=dict(eye=dict(x=1.0, y=-1.0, z=0.7)),   # closer than the default 1.25
    )
    st.plotly_chart(fig, width="stretch")

# The calculation package for exactly this scenario
changes = [(name, baseline[name], g.nodes[name].value, g.nodes[name].units)
           for name in CONTROLS if g.nodes[name].value != baseline[name]]
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "calc_report.md"
    g.report(str(path), title="Data hall calculation report (studio scenario)", changes=changes)
    report_text = path.read_text(encoding="utf-8")

stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
st.download_button("Download calculation package", report_text,
                   file_name=f"calc_report_{stamp}.md", mime="text/markdown")
