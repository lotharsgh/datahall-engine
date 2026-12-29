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

from engines.common import along_walls, door_fronts, grown, ranks, row, rows_that_fit, size, sizing
from rooms import SIDES
from units import read_yaml, to_internal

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


def reads(inputs):
    """What sizing() takes from the inputs."""
    heat, whose = inputs["electrical_equipment"], "electrical design"
    if "assumed" in heat:
        cooling, whose = heat["assumed"]["cooling"], "assumed until electrical sends its design"
    else:
        cooling = sum(i.get("needs", {}).get("cooling", 0.0) for i in heat.get("items", []) if not i.get("spare"))
    loads = inputs["cooling_loads"]
    return {"air_load_kw": (loads["air"], "kW", "white space"), "liquid_load_kw": (loads["liquid"], "kW", "white space"),
            "electrical_heat_kw": (cooling, "kW", whose), "spares": (inputs["project_inputs"]["spares"], "pieces", "project")}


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
    v, yard = sizing(RULES, "mechanical", reads(inputs)).get, site["yards"][route["from"]]
    spares = inputs["project_inputs"]["spares"]

    # The yard: dry coolers nearest the building and chillers behind them, each in one row, or more when one is too long.
    side, gap = SIDES[yard["side"]], v("unit_gap_m")
    cooler, chiller = size(v, "dry_cooler"), size(v, "chiller")
    kinds = [("DC", "dry cooler", v("dry_coolers"), cooler, {"gives": {"cooling": v("dry_cooler_kw")}, "needs": {"power": v("dry_cooler_power_kw")}}),
             ("CH", "chiller", v("chillers"), chiller, {"weight": v("chiller_weight_kg"), "gives": {"cooling": v("chiller_kw")},
                                                        "needs": {"power": v("chiller_power_kw")}})]
    lines = rows_that_fit(yard, side, [(count, unit) for _, _, count, unit, _ in kinds], gap)
    near = iter(ranks(yard, side, [kind[3][0] for kind, found in zip(kinds, lines) for _ in found], gap))
    items = []
    for (mark, kind, _, unit, fields), found in zip(kinds, lines):
        first = 1
        for count in found:
            items += row(yard, side[0], next(near), mark, kind, count, unit, gap, start=first, room=route["from"], **fields)
            first += count

    # The room: pumps along the wall across from where the pipes come up, then beside the pipes, clear of the doors.
    room, entry = inputs["rooms"][route["to"]], SIDES[route["enters"]]
    mains = {loop: pipe_for(v(f"{loop}_bore_m")) for loop in LOOPS if v(f"{loop}_load_kw") > 0}
    whole = sum(2 * (outside + 2 * v("insulation_m")) for _, outside in mains.values()) + (2 * len(mains) - 1) * route["working_space"]
    pipes = {"x": route["comes_up"]["x"] - whole / 2, "y": route["comes_up"]["y"] - whole / 2, "length": whole, "width": whole}
    pumps = along_walls(room, [(entry[0], 1 - entry[1]), entry], "P", "pump", v("chilled_pumps") + v("warm_pumps"), size(v, "pump"), v("pump_gap_m"),
                        v("pump_wall_gap_m"), v("pump_front_m"), [*door_fronts(inputs, route["to"]), grown(pipes, v("pump_gap_m"))],
                        room=route["to"], needs={"power": v("pump_power_kw")})
    for n, p in enumerate(pumps):
        loop = "chilled" if n < v("chilled_pumps") else "warm"
        p["id"] = f"{LOOPS[loop]}P-{n + 1 if loop == 'chilled' else n + 1 - v('chilled_pumps')}"
        p["assumption"] = f"{loop} water"

    # The last ones of each kind are the spares.
    marks = {"DC-": v("dry_coolers"), "CH-": v("chillers"), "CHWP-": v("chilled_pumps"), "WWP-": v("warm_pumps")}
    for i in [*items, *pumps]:
        mark, number = i["id"].rsplit("-", 1)
        if int(number) > marks[f"{mark}-"] - spares:
            i["spare"] = True

    runs = []
    for loop, mark in LOOPS.items():
        if loop not in mains:
            continue
        nominal, outside = mains[loop]
        for way, letter in (("supply", "S"), ("return", "R")):
            runs.append({"id": f"{mark}{letter}-1", "type": f"{loop} water {way}", "from": route["from"], "to": route["to"], "route": name,
                         "diameter": outside + 2 * v("insulation_m"), "assumption": f"{nominal} in steel pipe, with its insulation"}
                        | ({"carries": {"cooling": v(f"{loop}_load_kw")}} if way == "supply" else {}))
    # What each loop cools: the racks, and whatever electrical equipment says it needs cooling.
    feeds = [{"from": f"{LOOPS[loop]}S-1", "to": "data_hall", "cooling": heat}
             for loop, heat in (("chilled", v("air_load_kw")), ("warm", v("liquid_load_kw"))) if heat]
    feeds += [{"from": "CHWS-1", "to": i["id"], "cooling": i["needs"]["cooling"]}
              for i in inputs["electrical_equipment"].get("items", []) if i.get("needs", {}).get("cooling")]
    return {"discipline": "mechanical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "items": [*items, *pumps], "runs": runs, "feeds": feeds}

