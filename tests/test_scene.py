import json

from graph_engine import build_graph
from view import DRAWING, scene, write_scene


def test_scene_lists_layers_in_standard_order_with_their_styles():
    s = scene(build_graph())
    drawn = [l["name"] for l in s["layers"]]
    assert drawn == [n for n in DRAWING.layers if n in drawn]                   # a schedule may be empty: no layer then
    assert set(DRAWING.layers) - set(drawn) <= {"doors", "door_swings", "open_sides", "windows", "pads", "work_fronts", "roads"}
    racks = next(l for l in s["layers"] if l["name"] == "racks")
    assert len(racks["boxes"]) == 250
    assert racks["color"] == DRAWING.layers["racks"].color
    assert racks["outline"]["width"] == DRAWING.layers["racks"].outline.width


def test_scene_carries_each_layers_panel_group():
    s = scene(build_graph())
    assert s["groups"] == DRAWING.groups
    assert all(l["group"] == DRAWING.layers[l["name"]].group for l in s["layers"])


def test_scene_carries_the_hall_size_and_axes():
    s = scene(build_graph())
    assert s["up"] == "z" and s["units"] == "m"
    assert s["hall"]["length_m"] == 18.7056              # 12 m of racks, 10 ft and 12 ft
    assert s["hall"]["width_m"] == 39.9648                 # rounded to 0.1 mm, no float noise
    assert "250 racks" in s["title"]


def test_failing_check_marks_its_layer_in_the_scene():
    g = build_graph()
    g.set("rack_weight_kg", 4000)                    # slab_ok fails
    slab = next(l for l in scene(g)["layers"] if l["name"] == "slab")
    assert slab["failed"] is True
    assert slab["color"] == DRAWING.fail.color
    assert slab["label"].endswith(DRAWING.fail.label_suffix)


def test_write_scene_saves_json_the_viewer_can_read(tmp_path):
    path = write_scene(build_graph(), tmp_path / "web" / "scene.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == json.loads(json.dumps(scene(build_graph())))   # round-trips exactly


def test_viewer_html_carries_the_scene_into_the_page():
    import re
    from view import viewer_html
    s = scene(build_graph())
    html = viewer_html(s)
    m = re.search(r"window\.SCENE = (.*?);</script>", html)
    assert json.loads(m.group(1)) == json.loads(json.dumps(s))   # the same data, read back
    assert html.index("window.SCENE") < html.index('<script id="loader">')   # set before the viewer runs


def test_the_repo_holds_every_three_js_file_the_viewer_reads():
    """The loader's list, and what those files import from one another, are all in static/three, with the license."""
    import re
    from view import THREE_FILES, VIEWER_PAGE
    page, home = VIEWER_PAGE.read_text(encoding="utf-8"), VIEWER_PAGE.parent.parent / "static" / "three"
    listed = set(re.findall(r'"([A-Za-z]+/[A-Za-z]+)"', page.split("const ADDONS = [")[1].split("]")[0]))
    assert THREE_FILES == "app/static/three/" and (home / "LICENSE").exists() and (home / "build" / "three.module.min.js").exists()
    assert listed == {p.relative_to(home / "examples" / "jsm").with_suffix("").as_posix() for p in (home / "examples" / "jsm").rglob("*.js")}
    for name in listed:
        for path in re.findall(r"from\s*'(\.[^']+)'", (home / "examples" / "jsm" / f"{name}.js").read_text(encoding="utf-8")):
            assert (home / "examples" / "jsm" / f"{name}.js").parent.joinpath(path).resolve().relative_to(home / "examples" / "jsm").with_suffix("").as_posix() in listed
    used = set(re.findall(r'"three/addons/(controls/\w+)\.js"', page)) | {f"postprocessing/{n}" for n in re.findall(r'"(\w+)"', page.split("await Promise.all(\n      [")[1].split("]")[0])}
    assert used and used <= listed


def test_text_in_the_scene_cannot_close_the_script_tag():
    from view import viewer_html
    html = viewer_html({"title": "</script><b>oops</b>"})
    assert "</script><b>oops" not in html             # would end the script tag early
    assert "<\\/script><b>oops" in html               # escaped: still just text in the data


def test_viewer_html_needs_its_slot(tmp_path):
    import pytest
    from view import viewer_html
    page = tmp_path / "index.html"
    page.write_text("<html>no import map here</html>", encoding="utf-8")
    with pytest.raises(ValueError, match="expected one"):
        viewer_html({}, page)
