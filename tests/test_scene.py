import json

from graph_engine import build_graph
from view import DRAWING, scene, write_scene


def test_scene_lists_layers_in_standard_order_with_their_styles():
    s = scene(build_graph())
    assert [l["name"] for l in s["layers"]] == list(DRAWING.layers)
    racks = next(l for l in s["layers"] if l["name"] == "racks")
    assert len(racks["boxes"]) == 250
    assert racks["color"] == DRAWING.layers["racks"].color
    assert racks["outline"]["width"] == DRAWING.layers["racks"].outline.width


def test_scene_carries_the_hall_size_and_axes():
    s = scene(build_graph())
    assert s["up"] == "z" and s["units"] == "m"
    assert s["hall"]["length_m"] == 15.0
    assert s["hall"]["width_m"] == 35.4                 # rounded to 0.1 mm, no float noise
    assert "250 racks" in s["title"]


def test_failing_check_marks_its_layer_in_the_scene():
    g = build_graph()
    g.set("rack_weight_kg", 3000)                    # slab_ok fails
    slab = next(l for l in scene(g)["layers"] if l["name"] == "slab")
    assert slab["failed"] is True
    assert slab["color"] == DRAWING.fail.color
    assert slab["label"].endswith(DRAWING.fail.label_suffix)


def test_write_scene_saves_json_the_viewer_can_read(tmp_path):
    path = write_scene(build_graph(), tmp_path / "web" / "scene.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == json.loads(json.dumps(scene(build_graph())))   # round-trips exactly
