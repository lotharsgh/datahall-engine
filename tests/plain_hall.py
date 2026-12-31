"""Plain buildings of any size for testing the engines: a data hall and the engineers' three rooms, with their yards.

The rooms have other names than the sample's, and stand on other sides in the second arrangement, so an engine that
knew one design would fail here.
"""
import yaml

from project import Project, load_template
from rules import RULES_DIR, load_rules

M = " m"
FUTURE = {"design_for_it": True, "power_and_cooling": {"times": 2.2, "how": "open ground"}}
BIG = {"electrical": (60, 45), "mechanical": (150, 45), "ups": (14, 200), "power_yard": (400, 150), "cooling_yard": (150, 500)}


def _room(name, purpose, x, y, length, width):
    """One room for layout.yaml."""
    return {"name": name, "label": name.replace("_", " ").capitalize(), "purpose": purpose, "x": x, "y": y, "length": length, "width": width, "source": "test"}


def write_hall(folder, sizes, arrangement):
    """Write a project's layout.yaml and site.yaml.

    Args:
        folder: An existing empty folder.
        sizes: {what: (m, m)} as BIG has them. A room's are along x and y; a yard's along the building and away from it.
        arrangement: "left" puts the mechanical room and its yard at y0 and the power yard at x0; "right" puts them at y1 and x1.
    """
    s = BIG | sizes
    outside, hall = {"after": "outside"}, ("hall_length_m", "hall_width_m")
    m = lambda what: tuple(f"{v:.4f}{M}" for v in s[what])
    if arrangement == "left":
        rooms = [_room("data_hall", "racks", outside, {"after": ["switch_room", "plant"]}, *hall),
                 _room("switch_room", "electrical", outside, outside, *m("electrical")),
                 _room("plant", "mechanical", {"after": "switch_room"}, outside, *m("mechanical")),
                 _room("ups_hall", "ups", {"after": "data_hall"}, {"after": ["switch_room", "plant"]}, *m("ups"))]
        sides = {"power": "outside_x0", "cooling": "outside_y0"}
    else:
        rooms = [_room("ups_hall", "ups", outside, outside, *reversed(m("ups"))),
                 _room("data_hall", "racks", outside, {"after": "ups_hall"}, *hall),
                 _room("plant", "mechanical", {"align": "data_hall"}, {"after": "data_hall"}, *m("mechanical")),
                 _room("switch_room", "electrical", {"after": "plant"}, {"align": "plant"}, *m("electrical"))]
        sides = {"power": "outside_x1", "cooling": "outside_y1"}
    yard = lambda name, kind, beside: {"name": name, "label": name, "side": sides[kind], "beside": beside, "from_building": "20 m", "clear_around": "12 ft",
                                       "length": f"{s[f'{kind}_yard'][0]:.4f}{M}", "width": f"{s[f'{kind}_yard'][1]:.4f}{M}"}
    route = lambda name, start, end, kind, *holds: {"name": name, "from": start, "to": end, "enters": sides[kind], "from_building": "6 ft", "inside": "4 ft",
                                                    "side_by_side": [*holds], "working_space": "2 ft", "assumed_width": "18 in"}
    site = {"source": "test", "yards": [yard("engines", "power", "switch_room"), yard("coolers", "cooling", "plant") | {"apart": "30 ft"}],
            "routes": [route("feeders", "engines", "switch_room", "power", "duct bank"),
                       route("mains", "coolers", "plant", "cooling", "chilled water supply", "chilled water return", "warm water supply", "warm water return")]}
    layout = {"discipline": "architectural", "rooms": rooms}
    for name, data in (("layout", layout), ("site", site), ("doors", {"doors": []})):
        (folder / f"{name}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def hall(folder, it_load, liquid=0.85, density=130, arrangement="left", equipment=None, future=None, **sizes):
    """(the Project, the building's Graph) for so many kW of compute; every unit is the engine's own choice, but for those in `equipment`."""
    folder.mkdir(exist_ok=True)
    write_hall(folder, sizes, arrangement)
    project = Project({"project": "Plain", "source": "test", "it_load": it_load, "kw_per_rack": density, "liquid_cooled_share": liquid, "location": "here", "equipment": equipment or {}, "future": future or FUTURE}, load_template())
    return project, load_rules(RULES_DIR, place=folder, project=project)
