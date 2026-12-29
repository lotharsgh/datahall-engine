"""A stand-in for the mechanical engineer's engine. SIMPLIFIED, NOT FOR DESIGN.

It reads the racks' heat, the site layout and the mechanical room, sizes two cooling loops by the
rules in mechanical.yaml, and lays the equipment out: dry coolers and chillers in the yard, pumps in
the room, and a supply and return pipe for each loop in the route the architect gave them. It writes no
coordinates for the pipes: the platform works those out from the route. Everything it knows about the
project comes from its inputs, as it would for an engine outside this repo.

Run with:  python -m engines mechanical inputs.yaml [design.yaml]
"""
from functools import lru_cache
from pathlib import Path

from graph_engine import Graph
from rooms import SIDES
from rules import RuleFile
from units import load_settings, read_yaml, shower, to_internal

RULES = Path(__file__).with_suffix(".yaml")
PIPES = Path(__file__).parent.parent / "catalog" / "pipe_us.yaml"
SOURCE = "Mechanical stand-in engine: simplified, not for design"
LOOPS = {"chilled": "CHW", "warm": "WW"}             # a loop's name in the rules, and in its pipes' marks


@lru_cache(maxsize=1)
def pipe_sizes():
    """Steel pipe sizes, smallest first: [(nominal size, outside m, inside m), ...]."""
    sizes = read_yaml(PIPES)["sizes"]
    return sorted(((n, to_internal(s["outside"], "m"), to_internal(s["inside"], "m")) for n, s in sizes.items()), key=lambda s: s[2])


def pipe_for(bore):
    """The smallest pipe at least `bore` m inside: (nominal size, outside diameter in m).

    Raises:
        ValueError: If none in the catalog is big enough.
    """
    for nominal, outside, inside in pipe_sizes():
        if inside >= bore:
            return nominal, outside
    raise ValueError(f"no pipe in {PIPES.name} is {bore:.2f} m inside; the loop needs more than one main")


def sizing(read):
    """The rules in mechanical.yaml on what was read from the others.

    Args:
        read: {name: (value, unit, who it came from)}.

    Returns:
        A Graph, so every number can be traced as in the building's.
    """
    g, rules = Graph(), RuleFile.model_validate(read_yaml(RULES))
    for name, (value, units, source) in read.items():
        g.add(name, value=value, units=units, category="requirement", source=source, discipline="mechanical")
    for i in rules.inputs:
        g.add(i.name, value=i.value, units=i.units, category=i.category, source=i.source, assumption=i.assumption, discipline="mechanical")
    for c in rules.calculations:
        g.add(c.name, c.formula, units=c.units, assumption=c.assumption, source=c.source, discipline="mechanical")
    g.order()
    g.show = shower(load_settings().display)
    return g


def reads(inputs):
    """What sizing() takes from the inputs."""
    heat, whose = inputs["electrical_equipment"], "electrical design"
    if "assumed" in heat:
        cooling, whose = heat["assumed"]["cooling"], "assumed until electrical sends its design"
    else:
        cooling = sum(i.get("needs", {}).get("cooling", 0.0) for i in heat.get("items", []))
    loads = inputs["cooling_loads"]
    return {"air_load_kw": (loads["air"], "kW", "white space"), "liquid_load_kw": (loads["liquid"], "kW", "white space"),
            "electrical_heat_kw": (cooling, "kW", whose), "spares": (inputs["project_inputs"]["spares"], "pieces", "project")}


def _row(area, axis, near, mark, kind, count, size, gap, **more):
    """Units side by side, centered along an area: items as a design writes them.

    Args:
        area: Where they stand: its x, y, length (along x) and width (along y).
        axis: "x" or "y", the way each unit's length runs; the row runs along the other.
        near: Where the units' low end is along that axis.
        size: (length, width, height) of one unit, in m.
    """
    length, width, height = size
    along, span = (area["y"], area["width"]) if axis == "x" else (area["x"], area["length"])
    start = along + (span - count * width - (count - 1) * gap) / 2
    items = []
    for n in range(count):
        at = start + n * (width + gap)
        x, y, dx, dy = (near, at, length, width) if axis == "x" else (at, near, width, length)
        items.append({"id": f"{mark}-{n + 1}", "type": kind, "position": {"x": x, "y": y},
                      "size": {"length": dx, "width": dy, "height": height}, "clearance": gap} | more)
    return items


def design(data):
    """The mechanical design, as plain data in the shared form.

    Args:
        data: The inputs file as plain data, as workflow.Workflow.inputs() gives it.

    Raises:
        ValueError: If the site layout has no route for chilled water, or no pipe is big enough.
        KeyError: If the inputs lack something.
    """
    inputs = data["inputs"]
    site = inputs["site_layout"]
    name = next((n for n, r in site["routes"].items() if "chilled water supply" in r["side_by_side"]), None)
    if name is None:
        raise ValueError("mechanical stand-in: the site layout has no route for chilled water supply")
    route = site["routes"][name]
    s = sizing(reads(inputs))
    v, yard = s.get, site["yards"][route["from"]]

    # The yard: a row of dry coolers nearest the building, and a row of chillers behind it.
    axis, far = SIDES[yard["side"]]
    low, deep = (yard["x"], yard["length"]) if axis == "x" else (yard["y"], yard["width"])
    cooler, chiller = ([v(f"{unit}_{d}_m") for d in ("length", "width", "height")] for unit in ("dry_cooler", "chiller"))
    if far:                                          # the yard is past the building's far edge, so its near side is its low one
        first = low + yard["clear_around"]
        second = first + cooler[0] + v("unit_gap_m")
    else:
        first = low + deep - yard["clear_around"] - cooler[0]
        second = first - v("unit_gap_m") - chiller[0]
    items = _row(yard, axis, first, "DC", "dry cooler", v("dry_coolers"), cooler, v("unit_gap_m"), room=route["from"],
                 gives={"cooling": v("dry_cooler_kw")}, needs={"power": v("dry_cooler_power_kw")})
    items += _row(yard, axis, second, "CH", "chiller", v("chillers"), chiller, v("unit_gap_m"), room=route["from"],
                  weight=v("chiller_weight_kg"), gives={"cooling": v("chiller_kw")}, needs={"power": v("chiller_power_kw")})

    # The room: every pump in one row, along the wall across from where the pipes come in.
    room = inputs["rooms"][route["to"]]
    axis, far = SIDES[route["enters"]]
    pump = [v(f"pump_{d}_m") for d in ("length", "width", "height")]
    low, deep = (room["x"], room["length"]) if axis == "x" else (room["y"], room["width"])
    near = low + v("pump_wall_gap_m") if far else low + deep - v("pump_wall_gap_m") - pump[0]
    pumps = _row(room, axis, near, "P", "pump", v("chilled_pumps") + v("warm_pumps"), pump, v("pump_gap_m"), room=route["to"],
                 needs={"power": v("pump_power_kw")})
    for n, p in enumerate(pumps):
        loop = "chilled" if n < v("chilled_pumps") else "warm"
        p["id"] = f"{LOOPS[loop]}P-{n + 1 if loop == 'chilled' else n + 1 - v('chilled_pumps')}"
        p["assumption"] = f"{loop} water"

    runs = []
    for loop, mark in LOOPS.items():
        if v(f"{loop}_load_kw") <= 0:
            continue
        nominal, outside = pipe_for(v(f"{loop}_bore_m"))
        for way, letter in (("supply", "S"), ("return", "R")):
            runs.append({"id": f"{mark}{letter}-1", "type": f"{loop} water {way}", "from": route["from"], "to": route["to"], "route": name,
                         "diameter": outside + 2 * v("insulation_m"), "assumption": f"{nominal} in steel pipe, with its insulation"}
                        | ({"carries": {"cooling": v(f"{loop}_load_kw")}} if way == "supply" else {}))
    return {"discipline": "mechanical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "items": [*items, *pumps], "runs": runs}

