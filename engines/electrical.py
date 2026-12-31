"""A stand-in for the electrical engineer's engine. SIMPLIFIED, NOT FOR DESIGN.

It reads the IT load, the power the cooling equipment needs, the site layout and the rooms, and sizes the
power by the rules in electrical.yaml. Power comes in blocks, one of them spare: a transformer, a generator
and outdoor switchgear in the yard, a duct bank to the building, UPS units with batteries, and a distribution
board. It says what feeds what, down to each chiller and pump, and writes the boards' panel schedule.
Everything it knows about the project comes from its inputs file.

Run with:  python -m engines electrical inputs.yaml [design.yaml]
"""
import math
from functools import lru_cache
from pathlib import Path

from engines.common import along_walls, both_ways, door_fronts, fair, grown, ranks, rooms_for, row, says, size, sizing, slots, span
from rooms import SIDES
from units import in_mw, read_yaml

RULES = Path(__file__).with_suffix(".yaml")
TRIES = 10                                           # the most blocks to add when loads don't divide evenly
BESIDE_BANKS = 0.6                                   # m: between the outer duct banks and the side walls, clear of the footings
BREAKERS = Path(__file__).parent.parent / "catalog" / "breakers_us.yaml"
SOURCE = "Electrical stand-in engine: simplified, not for design"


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


def block_holds(v, other):
    """The most a block can send to the racks beside so much cooling equipment, in kW: what its rating leaves, or its UPS units'."""
    return min((v("block_kw") - v("other_per_block_kw") - other) / (1 + v("ups_loss_share")), v("ups_per_block") * v("ups_kw"))


def share_racks(v, others):
    """What each running block sends to the racks, in kW, or None when they can't carry it all.

    They share it alike. Where that is too much for a block with more cooling equipment on it, what is over goes
    to the blocks and UPS units with room for it: which racks a block feeds is ours to say, and a chiller can't be split.

    Args:
        others: The cooling equipment on each running block, in kW.
    """
    even, holds = v("it_per_block_kw"), [block_holds(v, kw) for kw in others]
    found = [min(even, most) for most in holds]
    over, spare = sum(even - kw for kw in found), sum(most - kw for most, kw in zip(holds, found))
    if min(found, default=0.0) < 0 or over > spare + 1e-6:
        return None
    return [kw + (over * (most - kw) / spare if over > 1e-9 else 0.0) for most, kw in zip(holds, found)]


def ups_rows(v, g, homes, fronts, total, on_pad, heat):
    """The UPS units and their batteries in rows down the rooms: ([UPS, ...], [battery, ...]), in the same order.

    A pair of rows faces each other across an aisle. A room takes as many pairs side by side as it needs and holds,
    and the next room takes the rest. Those with no place go on past the end of a row, where the platform's checks find them.

    Args:
        v, g: The rules' values, and their Graph.
        homes: [(room's name, area), ...].
        fronts: Gives the floor to keep clear at a room's doors.
        total: How many UPS units.
        on_pad: How high they stand.
        heat: What each one needs.
    """
    ups, battery, aisle, back = size(v, "ups"), v("battery_width_m"), v("ups_aisle_m"), v("ups_back_m")
    thick, lines, left = battery + ups[1], [], total                                       # lines: one for each row of units
    for name, room in homes:
        if left <= 0:
            break
        axis, along = ("x", "y") if room["length"] <= room["width"] else ("y", "x")         # across the room's shorter way, and down it
        (low, deep), (begin, long), doors = span(room, axis), span(room, along), fronts(name)
        pair = 2 * thick + aisle
        for pairs in range(1, max(1, int((deep + back + 1e-6) // (pair + back))) + 1):
            first, mine = low + (deep - pairs * pair - (pairs - 1) * back) / 2, []
            for start in (first + n * (pair + back) + far * (thick + aisle) for n in range(pairs) for far in (0, 1)):
                shut = [(a, a + d) for f in doors for a, d in [span(f, along)] if span(f, axis)[0] < start + thick and start < sum(span(f, axis))]
                fits = [at for at in slots(begin, begin + long, ups[0], v("ups_gap_m"), shut, total) if at + ups[0] <= begin + long + 1e-6]
                mine.append({"name": name, "axis": axis, "begin": begin, "long": long, "start": start, "shut": shut, "holds": len(fits), "count": 0, "far": len(mine) % 2})
            if sum(line["holds"] for line in mine) >= left:
                break
        while left > 0 and (free := [line for line in mine if line["count"] < line["holds"]]):
            min(free, key=lambda line: line["count"])["count"] += 1
            left -= 1
        lines += mine
    for _ in range(left):                            # no room for these
        min(lines, key=lambda line: line["count"] - line["holds"])["count"] += 1
    units, cells = [], []

    def stand(line, mark, kind, number, across, at, thickness, **more):
        """One unit, `at` down the room and `across` it."""
        x, y, dx, dy = (across, at, thickness, ups[0]) if line["axis"] == "x" else (at, across, ups[0], thickness)
        return {"id": f"{mark}-{number}", "type": kind, "room": line["name"], "bottom": on_pad, "position": {"x": x, "y": y},
                "size": {"length": dx, "width": dy, "height": ups[2]}} | more

    for line in lines:
        for at in slots(line["begin"], line["begin"] + line["long"], ups[0], v("ups_gap_m"), line["shut"], line["count"]):
            behind, face = (line["start"] + ups[1], line["start"]) if line["far"] else (line["start"], line["start"] + battery)
            units.append(stand(line, "UPS", "ups", len(units) + 1, face, at, ups[1], **says(g, "ups"), gives={"power": v("ups_kw")}, needs=heat))
            cells.append(stand(line, "BAT", "battery", len(cells) + 1, behind, at, battery))
    return units, cells


def blocks_in_yard(v):
    """(length, width, height) of a generator in its enclosure, a transformer and a switchgear lineup."""
    generator, transformer, switchgear = (size(v, unit) for unit in ("generator", "transformer", "switchgear"))
    return [generator[0] + v("enclosure_adds_length_m"), generator[1], generator[2] + v("enclosure_adds_height_m")], transformer, switchgear


def yard_rows(v):
    """How the blocks stand: from one to the next, the space between units, how deep each rank is, and the lane between rows."""
    generator, transformer, switchgear = blocks_in_yard(v)
    return max(u[1] for u in (generator, transformer, switchgear)) + v("yard_gap_m"), v("yard_gap_m"), [switchgear[0], transformer[0], generator[0]], v("yard_row_gap_m")


def grown_rules(read, g, by, extra):
    """The rules for so many times the load, with the units there are now, and `extra` blocks for loads that don't divide evenly."""
    more = {name: (value * (by if name in ("it_load_kw", "mechanical_kw") else 1), unit, source) for name, (value, unit, source) in read.items()}
    return sizing(RULES, "electrical", more, {kind: unit.name for kind, unit in g.picked.items()}, {"more_blocks": g.get("more_blocks") + extra})


def space_for(v, later, least, inputs, route, yard, counts, homes):
    """The least room the blocks need in the yard and the rooms, now and grown: entries for the design's `space`.

    Args:
        v, later: The rules' values now, and for the load the project may grow to.
        least: As later, with no block to spare for loads that don't divide evenly: fewer blocks may have more UPS units each.
        route: The duct banks', with the yard's name and the electrical room's.
        counts: How many blocks stand in each row of the yard; more blocks take more rows of as many.
        homes: The UPS rooms.
    """
    pitch, gap, depths, lane = yard_rows(v)
    deep = lambda rows: rows * (sum(depths) + 2 * gap) + (rows - 1) * lane + 2 * yard["clear_around"]
    long = max(counts) * pitch - gap + 2 * yard["clear_around"]
    found = [{"place": route["from"], "length": long, "width": deep(len(counts)), "later_length": long, "later_width": deep(max(len(counts), math.ceil(later("blocks") / max(counts)))),
              "why": f"{v('blocks'):.0f} blocks in {len(counts)} row{'s' * (len(counts) > 1)}, later {later('blocks'):.0f}"}]

    project, home, entry = inputs["project_inputs"], inputs["rooms"][route["to"]], SIDES[route["enters"]]
    apart = max(route["working_space"], project["duct_bank_spacing"])
    comes_up = abs(route["comes_up"][entry[0]] - (span(home, entry[0])[0] + entry[1] * span(home, entry[0])[1]))
    def electrical(v):
        """(along the wall the duct banks come in by, in from it): the banks side by side, and the boards on the far wall."""
        banks, boards = v("blocks") * v("bank_width_m") + (v("blocks") - 1) * apart + 2 * BESIDE_BANKS, v("blocks") * (v("board_width_m") + v("board_gap_m")) + 2 * v("board_wall_gap_m")
        return max(banks, boards), comes_up + v("bank_width_m") / 2 + v("board_front_m") + v("board_length_m") + v("board_wall_gap_m")
    found.append(both_ways(route["to"], entry[0] == "x", electrical(v), electrical(later), "the duct banks side by side and a row of boards facing them; doors take more"))

    if homes:                                        # all of them in the first room, in as many pairs of rows as it has now
        name, room = homes[0]
        thick, short = v("battery_width_m") + v("ups_width_m"), min(room["length"], room["width"])
        pair = 2 * thick + v("ups_aisle_m")
        long, holds = max(room["length"], room["width"]), max(1, int((short + v("ups_back_m") + 1e-6) // (pair + v("ups_back_m"))))
        row = max(1, int((long + v("ups_gap_m") + 1e-6) // (v("ups_length_m") + v("ups_gap_m"))))
        pairs = min(holds, max(1, math.ceil(v("blocks") * v("ups_per_block") / (2 * row))))                   # as many as it uses now
        def ups(v):
            """(down the room, across it)."""
            each = math.ceil(v("blocks") * v("ups_per_block") / (2 * pairs))
            wide = pairs * (pair + v("ups_back_m")) - v("ups_back_m")
            return max(each * (v("ups_length_m") + v("ups_gap_m")) - v("ups_gap_m"), wide), wide             # never shorter than wide, or the rows would run the other way
        found.append(both_ways(name, room["length"] <= room["width"], ups(v), max(ups(later), ups(least)),
                               f"{v('blocks') * v('ups_per_block'):.0f} UPS units with their batteries in {2 * pairs} rows, later {later('blocks') * later('ups_per_block'):.0f}; doors take more"))
    return found


def design(data):
    """The electrical design, as plain data in the shared form.

    Args:
        data: The inputs file as plain data, as workflow.Workflow.inputs() gives it.

    Raises:
        ValueError: If the site layout has no route for a duct bank.
        KeyError: If the inputs lack something.
    """
    inputs = data["inputs"]
    project, site, rooms = inputs["project_inputs"], inputs["site_layout"], inputs["rooms"]
    name = next((n for n, r in site["routes"].items() if "duct bank" in r["side_by_side"]), None)
    if name is None:
        raise ValueError("the site layout has no route for a duct bank")
    route = site["routes"][name]
    running, spare = cooling_loads(inputs)
    if running is None:
        mechanical, whose = inputs["mechanical_equipment"]["assumed"]["power"], "assumed until mechanical sends its design"
    else:
        mechanical, whose = sum(kw for _, kw in running), "mechanical design"
    read = {
        "it_load_kw": (project["it_load"], "kW", "project"), "spares": (project["spares"], "pieces", "project"),
        "utility_v": (project["utility_voltage"], "V", "project"), "mechanical_kw": (mechanical, "kW", whose)}
    for more in range(TRIES):                        # one more block each time, until none is overloaded
        g = sizing(RULES, "electrical", read, project.get("equipment"), {"more_blocks": more})
        v, served = g.get, {n: [] for n in range(int(g.get("blocks")))}
        live = [*served][:int(v("running_blocks"))]                         # the last block is spare: the spare cooling units go on its board first, then wherever there is least
        share_out(running or [], {n: served[n] for n in live})
        share_out(spare or [], served)
        racks_on = share_racks(v, [sum(kw for _, kw in served[n]) for n in live])                 # what each running block sends to the racks
        if racks_on:
            break
    else:
        racks_on = [v("it_per_block_kw")] * int(v("running_blocks"))
    # A spare block's UPS units take over a block's racks beside the spare cooling on its own board.
    racks_on += [max(0.0, min(v("it_per_block_kw"), block_holds(v, sum(kw for _, kw in served[n])))) for n in served if n not in live]
    blocks, live = int(v("blocks")), int(v("running_blocks"))
    racks = next((n for n, _ in rooms_for(inputs, "racks")), None)

    # The yard: each block's switchgear nearest the building, then its transformer, then its generator.
    yard, side = site["yards"][route["from"]], SIDES[site["yards"][route["from"]]["side"]]
    generator, transformer, switchgear = blocks_in_yard(v)
    pitch, gap, depths, lane = yard_rows(v)
    across, along = (span(yard, k)[1] - 2 * yard["clear_around"] for k in (side[0], "y" if side[0] == "x" else "x"))
    holds, deep = max(1, int((along + gap + 1e-6) // pitch)), max(1, int((across + lane + 1e-6) // (sum(depths) + 2 * gap + lane)))
    counts = fair(blocks, min(math.ceil(blocks / holds), deep))                             # more rows of blocks only when one is too long and there is depth for them
    near = ranks(yard, side, depths * len(counts), [gap, gap, lane] * len(counts))
    full, place = {"power": v("block_kw")}, {"room": route["from"]}
    kinds = [("SG", "switchgear", switchgear, {"gives": full, "needs": full}), ("TX", "transformer", transformer, {"gives": full}), ("GEN", "generator", generator, {"gives": full})]
    ranked = [[unit for n, count in enumerate(counts) for unit in row(yard, side[0], near[3 * n + k], mark, kind, count, of, gap, pitch, sum(counts[:n]) + 1,
                                                                      **fields, **says(g, kind), **place)]
              for k, (mark, kind, of, fields) in enumerate(kinds)]

    # The UPS rooms: pairs of rows that face each other across an aisle, each unit's batteries behind it, clear of the doors.
    on_pad = f"{project['pad_height']:.6f} m above floor"
    fronts = lambda place: [grown(f, project["pad_edge"]) for f in door_fronts(inputs, place)]      # their pads stay clear too
    each, heat = v("ups_per_block"), {"power": v("ups_load_kw") + v("ups_heat_kw"), "cooling": v("ups_heat_kw")}
    homes, problems = rooms_for(inputs, "ups"), []
    if not homes:
        problems.append(f"no room in the layout has the purpose ups, so its {blocks * each} UPS units and their batteries have no place")
    units, cells = ups_rows(v, g, homes, fronts, blocks * each if homes else 0, on_pad, heat)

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

    # What feeds what.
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
            if abs(racks_on[n] - v("it_per_block_kw")) > 1e-6:                 # it doesn't carry an even share
                lost = racks_on[n] / each * v("ups_loss_share")
                u["needs"] = {"power": racks_on[n] / each + lost, "cooling": lost}
            link(f"SG-{mark}", u["id"], u["needs"]["power"])
            if not idle and racks:
                link(u["id"], racks, racks_on[n] / each)
        circuits = served[n] + ([] if idle else [("lights and controls", v("other_per_block_kw"))])
        boards[n]["needs"] = boards[n]["gives"] = {"power": sum(kw for _, kw in circuits)}
        link(f"SG-{mark}", f"DB-{mark}", sum(kw for _, kw in circuits))
        for circuit, (key, kw) in enumerate(circuits, 1):
            if key != "lights and controls":
                link(f"DB-{mark}", key, kw)
            amps = kw * v("watts_per_kilowatt") / (v("root_three") * v("service_v") * v("power_factor"))
            rows.append({"panel": f"DB-{mark}", "circuit": circuit, "serves": key, "breaker": breaker_for(amps * v("breaker_margin")),
                         "poles": 3, "voltage": v("service_v"), "load": kw})

    runs = [{"id": f"BANK-{n + 1}", "type": "duct bank", "from": f"SG-{n + 1}", "to": route["to"], "route": name, "width": v("bank_width_m"),
             "height": v("bank_height_m"), "assumption": f"{v('conduits')} conduits, 4 in"} for n in range(blocks)]
    return {"discipline": "electrical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "assumption": f"{in_mw(v('total_kw'))} running; {v('site_a'):,.0f} A from the utility at {project['utility_voltage'] / 1000:g} kV",
            "items": [i for rank in ranked for i in rank] + units + cells + boards, "runs": runs, "feeds": feeds, "schedules": {"panel": rows},
            "space": space_for(v, *(grown_rules(read, g, project["power_growth"], more).get for more in (1, 0)), inputs, route, yard, counts, homes)} | ({"problems": problems} if problems else {})
