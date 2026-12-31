"""A stand-in for the electrical engineer's engine. SIMPLIFIED, NOT FOR DESIGN.

It reads the IT load, the power the cooling equipment needs, the site layout and the rooms, and sizes the
power by the rules in electrical.yaml. Power comes in blocks, one of them spare: a transformer, a generator
and outdoor switchgear in the yard, a duct bank to the building, UPS units with batteries, and a distribution
board. It says what feeds what, down to each chiller and pump, and writes the boards' panel schedule.
Everything it knows about the project comes from its inputs file.

Run with:  python -m engines electrical inputs.yaml [design.yaml]
"""
from functools import lru_cache
from pathlib import Path

from engines.common import along_walls, door_fronts, grown, ranks, row, says, size, sizing, slots, span
from rooms import SIDES
from units import read_yaml

RULES = Path(__file__).with_suffix(".yaml")
BREAKERS = Path(__file__).parent.parent / "catalog" / "breakers_us.yaml"
SOURCE = "Electrical stand-in engine: simplified, not for design"
UPS_ROOM = "ups_battery"


@lru_cache(maxsize=1)
def ratings():
    """Standard breaker ratings in A, smallest first."""
    return sorted(read_yaml(BREAKERS)["ratings_a"])


def breaker_for(amps):
    """The smallest standard breaker for a current; ValueError when none is big enough."""
    for rating in ratings():
        if rating >= amps:
            return rating
    raise ValueError(f"no breaker in {BREAKERS.name} carries {amps:,.0f} A")


def cooling_loads(inputs):
    """The cooling equipment's loads: ([(id, kW), ...] that run, the same for the spares); None for both until it has come."""
    sent = inputs["mechanical_equipment"]
    if "assumed" in sent:
        return None, None
    needs = [(i["id"], i["needs"]["power"], i.get("spare", False)) for i in sent.get("items", []) if i.get("needs", {}).get("power")]
    return [(k, kw) for k, kw, spare in needs if not spare], [(k, kw) for k, kw, spare in needs if spare]


def share_out(loads, boards):
    """Give each load to the board with the least on it, biggest loads first.

    Args:
        loads: [(id, kW), ...].
        boards: {board: [(id, kW), ...]}, what each has already; the loads are added to it.
    """
    for key, kw in sorted(loads, key=lambda load: -load[1]):
        min(boards.values(), key=lambda on: sum(k for _, k in on)).append((key, kw))


def design(data):
    """The electrical design, as plain data in the shared form.

    Args:
        data: The inputs file as plain data, as workflow.Workflow.inputs() gives it.

    Raises:
        ValueError: If the site layout has no route for a duct bank, or there is no UPS room.
        KeyError: If the inputs lack something.
    """
    inputs = data["inputs"]
    project, site, rooms = inputs["project_inputs"], inputs["site_layout"], inputs["rooms"]
    name = next((n for n, r in site["routes"].items() if "duct bank" in r["side_by_side"]), None)
    if name is None:
        raise ValueError("electrical stand-in: the site layout has no route for a duct bank")
    if UPS_ROOM not in rooms:
        raise ValueError(f"electrical stand-in: there is no {UPS_ROOM} room for the UPS units")
    route = site["routes"][name]
    running, spare = cooling_loads(inputs)
    if running is None:
        mechanical, whose = inputs["mechanical_equipment"]["assumed"]["power"], "assumed until mechanical sends its design"
    else:
        mechanical, whose = sum(kw for _, kw in running), "mechanical design"
    g = sizing(RULES, "electrical", {
        "it_load_kw": (project["it_load"], "kW", "project"), "spares": (project["spares"], "pieces", "project"),
        "utility_v": (project["utility_voltage"], "V", "project"), "mechanical_kw": (mechanical, "kW", whose)}, project.get("equipment"))
    v = g.get
    blocks, live = v("blocks"), v("running_blocks")

    # The yard: each block's switchgear nearest the building, then its transformer, then its generator.
    yard, side = site["yards"][route["from"]], SIDES[site["yards"][route["from"]]["side"]]
    generator, transformer, switchgear = (size(v, unit) for unit in ("generator", "transformer", "switchgear"))
    generator = [generator[0] + v("enclosure_adds_length_m"), generator[1], generator[2] + v("enclosure_adds_height_m")]
    pitch, gap = max(u[1] for u in (generator, transformer, switchgear)) + v("yard_gap_m"), v("yard_gap_m")
    near = ranks(yard, side, [switchgear[0], transformer[0], generator[0]], gap)
    full, place = {"power": v("block_kw")}, {"room": route["from"]}
    ranked = [row(yard, side[0], near[0], "SG", "switchgear", blocks, switchgear, gap, pitch, gives=full, needs=full, **says(g, "switchgear"), **place),
              row(yard, side[0], near[1], "TX", "transformer", blocks, transformer, gap, pitch, gives=full, **says(g, "transformer"), **place),
              row(yard, side[0], near[2], "GEN", "generator", blocks, generator, gap, pitch, gives=full,
                  **says(g, "generator"), **place)]

    # The UPS room: two rows that face each other across an aisle, each unit's batteries behind it, clear of the doors.
    room, each = rooms[UPS_ROOM], v("ups_per_block")
    axis, along = ("x", "y") if room["length"] <= room["width"] else ("y", "x")             # across the room's shorter way, and down it
    ups, battery, total = size(v, "ups"), v("battery_width_m"), blocks * each
    low, deep = span(room, axis)
    thick = battery + ups[1]
    first = low + (deep - 2 * thick - v("ups_aisle_m")) / 2
    starts, (begin, long) = (first, first + thick + v("ups_aisle_m")), span(room, along)
    on_pad = f"{project['pad_height']:.6f} m above floor"
    fronts = lambda place: [grown(f, project["pad_edge"]) for f in door_fronts(inputs, place)]      # their pads stay clear too
    doors = fronts(UPS_ROOM)
    blocked = [[(a, a + d) for f in doors for a, d in [span(f, along)] if span(f, axis)[0] < s + thick and s < sum(span(f, axis))] for s in starts]
    lines = [[at for at in slots(begin, begin + long, ups[0], v("ups_gap_m"), shut, total) if at + ups[0] <= begin + long + 1e-6] for shut in blocked]
    half = min(max((total + 1) // 2, total - len(lines[1])), max(len(lines[0]), (total + 1) // 2))
    heat, units, cells = {"power": v("ups_load_kw") + v("ups_heat_kw"), "cooling": v("ups_heat_kw")}, [], []

    def stand(mark, kind, number, across, at, thickness, **more):
        """One unit in the UPS room, `at` down it and `across` it."""
        x, y, dx, dy = (across, at, thickness, ups[0]) if axis == "x" else (at, across, ups[0], thickness)
        return {"id": f"{mark}-{number}", "type": kind, "room": UPS_ROOM, "bottom": on_pad, "position": {"x": x, "y": y},
                "size": {"length": dx, "width": dy, "height": ups[2]}} | more

    for line, count in enumerate((half, total - half)):
        for at in slots(begin, begin + long, ups[0], v("ups_gap_m"), blocked[line], count):
            back, face = (starts[0], starts[0] + battery) if line == 0 else (starts[1] + ups[1], starts[1])
            units.append(stand("UPS", "ups", len(units) + 1, face, at, ups[1], **says(g, "ups"), gives={"power": v("ups_kw")}, needs=heat))
            cells.append(stand("BAT", "battery", len(cells) + 1, back, at, battery))

    # The electrical room: a distribution board for each block, along the walls away from where the duct banks come up.
    home, entry = rooms[route["to"]], SIDES[route["enters"]]
    space = max(route["working_space"], project["duct_bank_spacing"])
    whole = blocks * v("bank_width_m") + (blocks - 1) * space
    banks = {"x": route["comes_up"]["x"] - v("bank_width_m") / 2, "y": route["comes_up"]["y"] - whole / 2, "length": v("bank_width_m"), "width": whole}
    if entry[0] == "y":
        banks = {"x": route["comes_up"]["x"] - whole / 2, "y": route["comes_up"]["y"] - v("bank_width_m") / 2, "length": whole, "width": v("bank_width_m")}
    beside = "y" if entry[0] == "x" else "x"
    boards = along_walls(home, [(entry[0], 1 - entry[1]), (beside, 1), (beside, 0)], "DB", "panel", blocks, size(v, "board"), v("board_gap_m"),
                         v("board_wall_gap_m"), v("board_front_m"), [*fronts(route["to"]), banks], room=route["to"], bottom=on_pad)

    # What feeds what. The last block is spare. Spare cooling units go on its board first, then wherever there is least.
    on = {b["id"]: [] for b in boards}
    share_out(running or [], {b["id"]: on[b["id"]] for b in boards[:live]})
    share_out(spare or [], on)
    feeds, rows = [], []
    link = lambda a, b, kw: feeds.append({"from": a, "to": b, "power": kw})
    for n in range(blocks):
        mark, idle = n + 1, n >= live
        for unit in (*(rank[n] for rank in ranked), boards[n], *units[n * each:(n + 1) * each], *cells[n * each:(n + 1) * each]):
            if idle:
                unit["spare"] = True
        link(f"TX-{mark}", f"SG-{mark}", v("block_kw"))
        link(f"GEN-{mark}", f"SG-{mark}", v("block_kw"))
        for u in units[n * each:(n + 1) * each]:
            link(f"SG-{mark}", u["id"], heat["power"])
            if not idle:
                link(u["id"], "data_hall", v("ups_load_kw"))
        served = on[f"DB-{mark}"] + ([] if idle else [("lights and controls", v("other_per_block_kw"))])
        boards[n]["needs"] = boards[n]["gives"] = {"power": sum(kw for _, kw in served)}
        link(f"SG-{mark}", f"DB-{mark}", sum(kw for _, kw in served))
        for circuit, (key, kw) in enumerate(served, 1):
            if key != "lights and controls":
                link(f"DB-{mark}", key, kw)
            amps = kw * v("watts_per_kilowatt") / (v("root_three") * v("service_v") * v("power_factor"))
            rows.append({"panel": f"DB-{mark}", "circuit": circuit, "serves": key, "breaker": breaker_for(amps * v("breaker_margin")),
                         "poles": 3, "voltage": v("service_v"), "load": kw})

    runs = [{"id": f"BANK-{n + 1}", "type": "duct bank", "from": f"SG-{n + 1}", "to": route["to"], "route": name, "width": v("bank_width_m"),
             "height": v("bank_height_m"), "assumption": f"{v('conduits')} conduits, 4 in"} for n in range(blocks)]
    return {"discipline": "electrical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "assumption": f"{v('total_kw'):,.0f} kW running; {v('site_a'):,.0f} A from the utility at {project['utility_voltage'] / 1000:g} kV",
            "items": [i for rank in ranked for i in rank] + units + cells + boards, "runs": runs, "feeds": feeds, "schedules": {"panel": rows}}
