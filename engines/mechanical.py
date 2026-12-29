"""A stand-in for the mechanical engineer's engine. SIMPLIFIED, NOT FOR DESIGN.

It reads the racks' heat, the site layout and the mechanical room, sizes two cooling loops by the
rules in mechanical.yaml, and lays the equipment out: dry coolers and chillers in the yard, pumps in
the room, and a supply and return pipe for each loop in the route the architect gave them. It writes no
coordinates for the pipes: the platform works those out from the route.

Run with:  python -m engines mechanical [file to write]
"""
from functools import lru_cache
from pathlib import Path

from graph_engine import Graph
from rooms import SIDES
from rules import RuleFile
from site_plan import SitePlan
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


def reads(g, work):
    """What this engine takes from the others, for sizing()."""
    sent = work.designs.get("electrical")
    if sent:
        heat, whose = sum(i.needs.cooling or 0.0 for i in sent.items), "electrical design"
    else:
        heat, whose = work.project.assumed("mechanical", "electrical_equipment", "cooling"), "assumed until electrical sends its design"
    return {"air_load_kw": (g.get("air_load_kw"), "kW", "white space"), "liquid_load_kw": (g.get("liquid_load_kw"), "kW", "white space"),
            "electrical_heat_kw": (heat, "kW", whose), "spares": (work.project.value("spares"), "pieces", work.project.where_from("spares"))}


def _row(area, axis, near, mark, kind, count, size, gap, **more):
    """Units side by side, centered along an area: items as a design writes them.

    Args:
        area: The Rect they stand in.
        axis: "x" or "y", the way each unit's length runs; the row runs along the other.
        near: Where the units' low end is along that axis.
        size: (length, width, height) of one unit, in m.
    """
    length, width, height = size
    along, span = (area.y, area.dy) if axis == "x" else (area.x, area.dx)
    start = along + (span - count * width - (count - 1) * gap) / 2
    items = []
    for n in range(count):
        at = start + n * (width + gap)
        x, y, dx, dy = (near, at, length, width) if axis == "x" else (at, near, width, length)
        items.append({"id": f"{mark}-{n + 1}", "type": kind, "position": {"x": x, "y": y},
                      "size": {"length": dx, "width": dy, "height": height}, "clearance": gap} | more)
    return items


def design(g, work):
    """The mechanical design for this building, as plain data in the shared form.

    Args:
        g: The building's Graph, with a site layout.
        work: The workflow.Workflow, for what the others have sent.

    Raises:
        ValueError: If the site layout has no route for chilled water, or no pipe is big enough.
    """
    plan = SitePlan(g, work.project)
    route = next((r for r in plan.site.routes if "chilled water supply" in r.side_by_side), None)
    if route is None:
        raise ValueError("mechanical stand-in: the site layout has no route for chilled water supply")
    s = sizing(reads(g, work))
    v = s.get
    yard, area = next(y for y in plan.site.yards if y.name == route.start), plan.yards[route.start]

    # The yard: a row of dry coolers nearest the building, and a row of chillers behind it.
    axis, far = SIDES[yard.side]
    low, deep = (area.x, area.dx) if axis == "x" else (area.y, area.dy)
    cooler, chiller = ([v(f"{unit}_{d}_m") for d in ("length", "width", "height")] for unit in ("dry_cooler", "chiller"))
    if far:                                          # the yard is past the building's far edge, so its near side is its low one
        first = low + yard.clear_around
        second = first + cooler[0] + v("unit_gap_m")
    else:
        first = low + deep - yard.clear_around - cooler[0]
        second = first - v("unit_gap_m") - chiller[0]
    items = _row(area, axis, first, "DC", "dry cooler", v("dry_coolers"), cooler, v("unit_gap_m"), room=yard.name,
                 gives={"cooling": v("dry_cooler_kw")}, needs={"power": v("dry_cooler_power_kw")})
    items += _row(area, axis, second, "CH", "chiller", v("chillers"), chiller, v("unit_gap_m"), room=yard.name,
                  weight=v("chiller_weight_kg"), gives={"cooling": v("chiller_kw")}, needs={"power": v("chiller_power_kw")})

    # The room: every pump in one row, along the wall across from where the pipes come in.
    room = plan.room(route.end)
    axis, far = SIDES[route.enters]
    pump = [v(f"pump_{d}_m") for d in ("length", "width", "height")]
    low, deep = (room.x, room.dx) if axis == "x" else (room.y, room.dy)
    near = low + v("pump_wall_gap_m") if far else low + deep - v("pump_wall_gap_m") - pump[0]
    pumps = _row(room, axis, near, "P", "pump", v("chilled_pumps") + v("warm_pumps"), pump, v("pump_gap_m"), room=route.end,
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
            runs.append({"id": f"{mark}{letter}-1", "type": f"{loop} water {way}", "from": route.start, "to": route.end, "route": route.name,
                         "diameter": outside + 2 * v("insulation_m"), "assumption": f"{nominal} in steel pipe, with its insulation"}
                        | ({"carries": {"cooling": v(f"{loop}_load_kw")}} if way == "supply" else {}))
    return {"discipline": "mechanical", "source": SOURCE, "status": "preliminary", "used": work.used("mechanical"),
            "items": [*items, *pumps], "runs": runs}

