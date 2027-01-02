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

from engines.common import along_walls, both_ways, door_fronts, fair, grown, inside, least_room, ranks, resized, rooms_for, row, says, size, sizing, slots, span
from engines.wiring import NoRoom, Unit, dc, in_line, spread_places, way_out, wire
from rooms import SIDES
from units import in_mw, read_yaml

RULES = Path(__file__).with_suffix(".yaml")
TRIES = 10                                           # the most blocks to add when loads don't divide evenly
LONGER = 15.0                                        # m: the most that doors can add to a room
BESIDE_BANKS = 0.6                                   # m: between the outer duct banks and the side walls, clear of the footings
BREAKERS = Path(__file__).parent.parent / "catalog" / "breakers_us.yaml"
TIE = ("how the spare block takes over another's load: nothing joins the blocks yet. Every generator starts at once, the spare too, and a controller in the switchgear moves the load; "
       "the electrical engineer chooses between a tie at 480 V, one at medium voltage, or racks fed from two blocks")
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
    needs = [(i["id"], i["needs"]["power"], i.get("spare", False)) for i in sent.get("items", []) if i.get("needs", {}).get("power") and not i.get("keeps_running")]
    return [(k, kw) for k, kw, spare in needs if not spare], [(k, kw) for k, kw, spare in needs if spare]


def kept_running(inputs):
    """The other disciplines' equipment that may not stop when the utility is lost, and so runs from the UPS units: [(id, kW, whether it is a spare), ...]."""
    return [(i["id"], i["needs"]["power"], i.get("spare", False)) for i in inputs["mechanical_equipment"].get("items", []) if i.get("keeps_running") and i.get("needs", {}).get("power")]


def share_out(loads, boards):
    """Give each load to the board with the least on it, biggest loads first.

    Args:
        loads: [(id, kW), ...].
        boards: {board: [(id, kW), ...]}, what each has already; the loads are added to it.
    """
    for key, kw in sorted(loads, key=lambda load: -load[1]):
        min(boards.values(), key=lambda on: sum(k for _, k in on)).append((key, kw))


def block_holds(v, other):
    """The most a block can send to the racks beside so much cooling equipment, in kW: what its share of its rating leaves, or its UPS units'."""
    return min((v("block_load_kw") - v("other_per_block_kw") - other) / (1 + v("ups_loss_share")), v("ups_per_block") * v("ups_most_kw"))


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


def ups_rows(v, g, homes, fronts, total, on_pad, heat, across=None):
    """The UPS units and their batteries in rows down the rooms: ([UPS, ...], [batteries, ...], [battery disconnects, ...]), in the same order.

    Each row of UPS units faces its own batteries across an aisle, so that both can be worked on from the front. The
    next row is the other way round, back to back with it. A room takes as many rows side by side as it needs and
    holds, with a walk between their aisles at the door's end, and the next room takes the rest. Those with no place
    go on past the end of a row, where the platform's checks find them. A battery's disconnect stands at its end.

    Args:
        v, g: The rules' values, and their Graph.
        homes: [(room's name, area), ...].
        fronts: Gives the floor to keep clear at a room's doors.
        total: How many UPS units.
        on_pad: How high they stand.
        heat: What each one needs.
        across: "x" or "y", the way across the rows, where the busways have to pass over them; None for across the room's shorter way.
    """
    ups, battery, aisle, back = size(v, "ups"), size(v, "battery"), v("ups_aisle_m"), v("ups_back_m")
    wide, each = ups[1] + aisle + battery[1], v("ups_pitch_m") - v("ups_gap_m")                 # one row across the room, and one UPS down it
    lines, left = [], total                          # lines: one for each row
    for name, room in homes:
        if left <= 0:
            break
        axis, along = (across, "y" if across == "x" else "x") if across else ("x", "y") if room["length"] <= room["width"] else ("y", "x")         # across the room's shorter way, and down it
        (low, deep), (begin, long), doors = span(room, axis), span(room, along), fronts(name)
        at_end = sum(sum(span(f, along)) - f_low / 2 for f in doors for f_low in [span(f, along)[1]]) > len(doors) * (begin + long / 2)      # the doors are nearer the far end
        for rows in range(1, max(1, int((deep + back + 1e-6) // (wide + back))) + 1):
            first, mine = low + (deep - rows * wide - (rows - 1) * back) / 2, []
            walk = [(begin + long - v("ups_walk_m"), begin + long) if at_end else (begin, begin + v("ups_walk_m"))] if rows > 1 else []
            def stretch(n, kind):
                """What a row's units of one kind take across the room, with those back to back with them in the next row: they share a pad."""
                other, unit = n + (1 if (n % 2 == 0) == (kind == "battery") else -1), (ups if kind == "ups" else battery)[1]
                begins = first + n * (wide + back) + (0.0 if (n % 2 == 0) == (kind == "ups") else wide - unit)
                if not 0 <= other < rows:
                    return begins, unit
                return (begins if other > n else begins - back - unit), 2 * unit + back
            for n in range(rows):
                start = first + n * (wide + back)
                here = {"ups": start, "battery": start + ups[1] + aisle} if n % 2 == 0 else {"battery": start, "ups": start + battery[1] + aisle}
                stands = [stretch(n, "ups"), stretch(n, "battery")]                 # a door's floor may reach into the aisle, but not under them
                shut = walk + [(a, a + d) for f in doors for a, d in [span(f, along)] if any(span(f, axis)[0] < s + t and s < sum(span(f, axis)) for s, t in stands)]
                fits = [at for at in slots(begin, begin + long, each, v("ups_gap_m"), shut, total) if at + each <= begin + long + 1e-6]
                mine.append({"name": name, "axis": axis, "begin": begin, "long": long, "at": here, "shut": shut, "holds": len(fits), "count": 0, "toward": 1 - n % 2})
            if sum(line["holds"] for line in mine) >= left:
                break
        while left > 0 and (free := [line for line in mine if line["count"] < line["holds"]]):
            min(free, key=lambda line: line["count"])["count"] += 1
            left -= 1
        lines += mine
    for _ in range(left):                            # no room for these
        min(lines, key=lambda line: line["count"] - line["holds"])["count"] += 1
    units, cells, cuts = [], [], []

    def stand(line, mark, kind, number, at, unit, toward, **more):
        """One unit, `at` down the room, facing the aisle: the way its axis runs for a `toward` of 1, or the other for 0."""
        axis, across = line["axis"], line["at"]["ups" if kind == "ups" else "battery"]
        x, y, dx, dy = (across, at, unit[1], unit[0]) if axis == "x" else (at, across, unit[0], unit[1])
        return {"id": f"{mark}-{number}", "type": kind, "room": line["name"], "bottom": on_pad, "position": {"x": x, "y": y},
                "size": {"length": dx, "width": dy, "height": unit[2]}, "front": {"side": f"{axis}{toward}", "space": v("ups_front_m")}} | more

    cabinets = int(v("battery_cabinets"))
    lineup, cut, told = [cabinets * battery[0], *battery[1:]], size(v, "disconnect"), says(g, "battery") | {"lasts": v("battery_needed_time")}
    told |= {"weight": told["weight"] * cabinets} if "weight" in told else {}
    for line in lines:
        for at in slots(line["begin"], line["begin"] + line["long"], each, v("ups_gap_m"), line["shut"], line["count"]):
            units.append(stand(line, "UPS", "ups", len(units) + 1, at + (each - ups[0]) / 2, ups, line["toward"], **says(g, "ups"), gives={"power": v("ups_kw")}, needs=heat, headroom=v("ups_headroom_m")))
            begins = at + (each - v("battery_row_m")) / 2
            cells.append(stand(line, "BAT", "battery", len(cells) + 1, begins, lineup, 1 - line["toward"], count=cabinets, **told,
                               note=f"{cabinets} cabinets side by side, {v('battery_lasts'):g} minutes at their rating, for UPS-{len(units)}"))
            cuts.append(stand(line, "DS", "battery disconnect", len(cuts) + 1, begins + lineup[0], cut, 1 - line["toward"], note=f"for the batteries of UPS-{len(units)}"))
            if line["toward"] == 0:                  # its front is in line with the batteries', on the aisle
                cuts[-1]["position"][line["axis"]] += battery[1] - cut[1]
    return units, cells, cuts


def put_in_order(units, cells, cuts, order):
    """Number the UPS units, with their batteries and disconnects, in this order: the three lists again."""
    found = [], [], []
    for number, n in enumerate(order, 1):
        old = units[n]["id"].split("-")[1]
        for kept, of in zip(found, (units, cells, cuts)):
            kept.append(of[n] | {"id": f"{of[n]['id'].split('-')[0]}-{number}"} | ({"note": of[n]["note"].replace(f"UPS-{old}", f"UPS-{number}")} if "note" in of[n] else {}))
    return found


def first_bank_low(inputs, route):
    """True when the first duct bank lies at the low end of the floor where they come up."""
    inward = lambda side: (1 - 2 * side[1], 0) if side[0] == "x" else (0, 1 - 2 * side[1])                 # going into the building by a side
    dot = lambda a, b: a[0] * b[0] + a[1] * b[1]
    to_left = lambda way: (-way[1], way[0])
    (a, b), last = inward(SIDES[route["leaves"]["first_toward"]]), to_left(inward(SIDES[route["enters"]]))
    on_left = dot((-a, -b), to_left(inward(SIDES[inputs["site_layout"]["yards"][route["from"]]["side"]]))) > 0           # the first bank stays on the same hand round a corner
    return (sum(last) > 0) != on_left


def row_by_row(g, inputs, units, cells, cuts, each, homes, route, banks, apart):
    """As nearest_last(), for a UPS room between the electrical room and the racks: number the units in the order their busways come up, so each goes straight on."""
    racks, room = next(r for _, r in rooms_for(inputs, "racks")), homes[0][1]
    out, way = way_out(racks, room)
    stand = [Unit(n, 0, {**u["position"], **u["size"]}, 0.0, 1.0) for n, u in enumerate(units)]
    low = first_bank_low(inputs, route)
    try:
        spread_places(stand, room, out, way, g.get("busway_width_m") + g.get("busway_gap_m"))
    except NoRoom:
        return units, cells, cuts, 1
    order = [u.number for u in sorted(stand, key=lambda u: u.places[0], reverse=not low)]
    return (*put_in_order(units, cells, cuts, order), -1 if low else 1)


def nearest_last(g, inputs, units, cells, cuts, each, homes, route, banks, apart):
    """Number the UPS units so that their busways in don't cross, the farthest from the electrical room first: ([UPS, ...], [batteries, ...], [disconnects, ...], sides).

    `sides` is the side of its duct bank that a block's first UPS comes from, 1 or -1. Both ways round are tried for the
    blocks and for each bank, row by row too where the busways come down between two rows, and the one with the fewest crossings wins.
    """
    home, room, count = inputs["rooms"][route["to"]], homes[0][1], len(units) // each
    axis = "y" if room["length"] <= room["width"] else "x"                   # the way the rows of UPS units run
    middle = lambda area, k: sum(span(area, k)) - span(area, k)[1] / 2
    far = lambda n: abs(units[n]["position"][axis] - middle(home, axis))
    across = "x" if axis == "y" else "y"
    order = sorted(range(len(units)), key=lambda n: (-round(far(n), 3), n))
    short = [n for n in order if units[n]["position"][across] < middle(home, across)]                 # a row to one side of the busways' way down the room: its nearest first
    orders = [order] + ([short[::-1] + [n for n in order if n not in short], [n for n in order if n not in short][::-1] + short] if 0 < len(short) < len(order) else [])
    best = None
    for blocks, turned in [([o[n * each:(n + 1) * each] for n in range(count)], turned) for o in orders for turned in (False, True)]:
        found = put_in_order(units, cells, cuts, [n for block in (blocks[::-1] if turned else blocks) for n in block])
        for side in (1, -1):
            try:
                crossed = busway(g, inputs, found[0], each, [0.0] * count, 0, next(n for n, _ in rooms_for(inputs, "racks")), homes, route, banks, apart, {}, side, trial=True)
            except NoRoom:
                return units, cells, cuts, 1
            if best is None or crossed < best[0]:
                best = crossed, (*found, side)
    return best[1]


def blocks_in_yard(v):
    """(length, width, height) of a generator in its enclosure, a transformer and a switchgear lineup."""
    generator, transformer, switchgear = (size(v, unit) for unit in ("generator", "transformer", "switchgear"))
    return [generator[0] + v("enclosure_adds_length_m"), generator[1], generator[2] + v("enclosure_adds_height_m")], transformer, switchgear


def round_tank(v):
    """What a generator's tank adds round it: (on every side, for the walls round a single-walled one; past its far end, for where it is filled), in m."""
    if not v("fuel_time"):
        return 0.0, 0.0
    return 0.0 if v("tank_double_flag") else v("curb_gap_m") + v("curb_thick_m"), v("fill_length_m")


def yard_rows(v):
    """How the blocks stand: from one to the next, the space between units, how deep each rank is, and the lane between rows."""
    generator, transformer, switchgear = blocks_in_yard(v)
    walls, fill = round_tank(v)
    return max(generator[1] + 2 * walls, transformer[1], switchgear[1]) + v("yard_gap_m"), v("yard_gap_m"), [switchgear[0], transformer[0], generator[0] + 2 * walls + fill], v("yard_row_gap_m")


def with_fuel(v, generators, side):
    """Lift each generator onto its tank, and add the tank, where it is filled, the stair to its doors and the walls a single-walled tank needs: [item, ...].

    Args:
        v: The rules' values.
        generators: The items, as the design holds them; each gets its tank's height under it.
        side: (axis, end) of the building's side the yard is on. The tank is filled at the end away from the building.
    """
    axis, out = side
    size_, other, over = ("length", "y", "width") if axis == "x" else ("width", "x", "length")
    walls, _ = round_tank(v)
    high, deep, made = v("tank_height_m"), v("fill_length_m"), []
    for gen in generators:
        number, at, has = gen["id"].split("-")[1], gen["position"], gen["size"]
        gen["bottom"] = f"{high:.6f} m above ground"
        about = {"room": gen["room"], "part_of": gen["id"]}
        def box(mark, kind, near, along, thick, wide, tall, **more):
            """A box `near` along the yard's depth and `along` its length."""
            return {"id": f"{mark}-{number}", "type": kind, "position": {axis: near, other: along}, "bottom": "0 m above ground", "size": {size_: thick, over: wide, "height": tall}} | about | more
        gallons = v("tank_m3") / 0.003785411784
        made.append(box("TANK", "fuel tank", at[axis], at[other], has[size_], has[over], high,
                        note=f"{gallons:,.0f} gallons, {v('fuel_time'):g} hours at {v('tank_load_share'):.0%} load; {'double-walled, with a leak sensor, a high-level alarm and a shutoff' if v('tank_double_flag') else 'single-walled, inside walls that hold all of it'}"))
        end = at[axis] + has[size_] + walls if out else at[axis] - walls - deep
        middle, row_ = at[other] + has[over] / 2, v("fill_width_m") + v("stair_width_m")
        made.append(box("FILL", "fill point", end, middle - row_ / 2, deep, v("fill_width_m"), v("fill_height_m"), front={"side": f"{axis}{out}", "space": v("truck_front_m")}, note="on a small curbed pad, for what drips from the hose"))
        made.append(box("STAIR", "access stair", end, middle - row_ / 2 + v("fill_width_m"), deep, v("stair_width_m"), max(high, v("curb_height_m") if walls else 0.0), note="steps and a landing up to the generator's doors"))
        if walls:
            thick, gap = v("curb_thick_m"), v("curb_gap_m")
            long, wide = has[size_] + 2 * gap, has[over] + 2 * gap
            a, b = at[axis] - gap, at[other] - gap
            for mark, *where in (("WALLA", a - thick, b - thick, thick, wide + 2 * thick), ("WALLB", a + long, b - thick, thick, wide + 2 * thick), ("WALLC", a, b - thick, long, thick), ("WALLD", a, b + wide, long, thick)):
                made.append(box(mark, "containment wall", *where, v("curb_height_m"), note="holds the whole tank, and rain"))
    return made


def fuel_in(project):
    """What the project says about fuel, for the rules' inputs."""
    wall = project.get("fuel_tank_wall")
    if wall not in (None, "double", "single"):
        raise ValueError("fuel_tank_wall is double or single")
    return {"fuel_time": project.get("fuel_hours", 0)} | ({} if wall is None else {"tank_double_flag": int(wall == "double")})


def grown_rules(read, g, by, extra):
    """The rules for so many times the load, with the units there are now, and `extra` blocks for loads that don't divide evenly."""
    more = {name: (value * (by if name in ("it_load_kw", "kept_kw", "mechanical_kw") else 1), unit, source) for name, (value, unit, source) in read.items()}
    return sizing(RULES, "electrical", more, {kind: unit.name for kind, unit in g.picked.items()}, {"more_blocks": g.get("more_blocks") + extra, **{n: g.get(n) for n in ("fuel_time", "tank_double_flag")}})


def space_for(v, later, least, inputs, route, yard, counts, homes, boards_in, ups_in, short, one_way=None):
    """The least room the blocks need in the yard and the rooms, now and grown: entries for the design's `space`.

    Args:
        v, later: The rules' values now, and for the load the project may grow to.
        least: As later, with no block to spare for loads that don't divide evenly: fewer blocks may have more UPS units each.
        route: The duct banks', with the yard's name and the electrical room's.
        counts: How many blocks stand in each row of the yard; more blocks take more rows of as many.
        homes: The UPS rooms.
        boards_in, ups_in: Whether the boards, and the UPS units, all go in a room with these doors: called with (room, its doors).
        short: How much longer than it is the electrical room has to be for the busways, in m.
        one_way: The way across the UPS rows, as ups_rows() takes `across`.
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
    now, then, size = electrical(v), electrical(later), "length" if entry[0] == "x" else "width"
    other = "y" if entry[0] == "x" else "x"
    narrow = resized(home, door_fronts(inputs, route["to"]), other, min(now[0], span(home, other)[1]))
    deep = least_room(*narrow, entry[0], now[1], now[1] + LONGER, boards_in)
    now = now[0], max(deep, home[size] + short if short > 0 else 0.0)
    found.append(both_ways(route["to"], entry[0] == "x", now, tuple(max(pair) for pair in zip(now, then)), "the duct banks side by side and a row of boards facing them, clear of the doors, and the busways over them; later, doors take more"))

    if homes:                                        # all of them in the first room
        name, room = homes[0]
        down_way = {"x": "y", "y": "x"}
        runs = down_way[one_way] if one_way else "y" if room["length"] <= room["width"] else "x"                        # the way the rows go
        wide, long = span(room, down_way[runs])[1], span(room, runs)[1]
        def ups(v, rows):
            """(down the room, across it) for so many rows, with the walk between their aisles; never shorter than wide, or the rows would run the other way."""
            across = rows * (v("ups_width_m") + v("ups_aisle_m") + v("battery_width_m") + v("ups_back_m")) - v("ups_back_m")
            down = math.ceil(v("blocks") * v("ups_per_block") / rows) * v("ups_pitch_m") - v("ups_gap_m") + (v("ups_walk_m") if rows > 1 else 0.0)
            return down if one_way else max(down, across), across
        def rows_for(v):
            """As many rows as leave the room longer than it is wide; where the busways pass over them, as few as the room is long enough for."""
            if one_way:
                return next((r for r in range(1, 100) if ups(v, r)[0] <= long + 1e-6), 1)
            rows = 1
            while (size := ups(v, rows + 1))[0] > size[1] + 1e-6:
                rows += 1
            return rows
        fits = [r for r in range(1, 100) if ups(v, r)[1] <= wide + 1e-6 and ups(v, r)[0] <= long + 1e-6]
        now, then = fits[0] if fits else rows_for(v), max(rows_for(later), rows_for(least))
        as_wide = lambda across: resized(room, door_fronts(inputs, name), "x" if runs == "y" else "y", across)
        down = lambda rows: least_room(*as_wide(ups(v, rows)[1]), runs, ups(v, rows)[0], ups(v, rows)[0] + LONGER, ups_in)
        if fits and down(now) > long + 1e-6 and now + 1 in fits:                       # the doors leave too little of each row
            now += 1
        needs = down(now), ups(v, now)[1]
        found.append(both_ways(name, runs == "y", needs, tuple(max(pair) for pair in zip(ups(later, then), ups(least, then))),
                               f"{v('blocks') * v('ups_per_block'):.0f} UPS units in {now} row{'s' * (now > 1)} facing their batteries, clear of the doors, later {later('blocks') * later('ups_per_block'):.0f} in {then}; doors take more"))
    return found


def _power_way(inputs, used, most):
    """The strip the ways out turn in: as wide as their lanes, and long enough for whatever it stands beside; `most` is its width while they can't be laid."""
    name, area = next(iter(rooms_for(inputs, "power way")), (None, None))
    if name is None:
        return []
    across = "length" if way_out(next(r for _, r in rooms_for(inputs, "racks")), area)[0] == "x" else "width"
    return [{"place": name, "length": 1.0, "width": 1.0, "why": "the busways from the UPS room turn here, side by side"} | {across: used.get("lanes", most)}]


def busway(g, inputs, units, each, racks_on, live, racks, homes, route, banks, apart, kept, side, trial=False, used=None):
    """The overhead busway from the duct banks to every UPS and on to the racks: [run, ...], as wiring.wire() lays it out.

    Args:
        g, inputs: The rules' Graph, and what the engine read.
        units: The UPS units as the design holds them, `each` for every block.
        racks_on: What each block sends to the racks, in kW; the first `live` of them run.
        racks, homes: The data hall's name, and the UPS rooms.
        route, banks, apart: The duct banks' route, the floor they come up through, and the space between them.
        kept: {UPS: [(what else it feeds, kW), ...]}.
        side: The side of its duct bank that a block's first UPS comes from, 1 or -1.
        trial: Only count how many of the ways in cross.
        used: As wiring.wire() takes it.
    """
    v, rooms, layout = g.get, inputs["rooms"], inputs["rack_layout"]
    name, room = homes[0]
    if any(u["room"] != name for u in units):
        raise NoRoom("there is more than one UPS room")
    first_low = first_bank_low(inputs, route)
    beside, pad = "y" if route["enters"].startswith("outside_x") else "x", inputs["project_inputs"]["pad_height"]
    made, risers = [], {}
    for n, u in enumerate(units):
        block, kth = n // each, n % each
        start, pitch = span(banks, beside)[0] + v("bank_width_m") / 2 + (block if first_low else len(units) // each - 1 - block) * (v("bank_width_m") + apart), min(v("busway_width_m") + v("busway_gap_m"), v("bank_width_m") / each)
        middle = {beside: start + side * ((each - 1) / 2 - kth) * pitch}
        across = "x" if beside == "y" else "y"
        middle[across] = span(banks, across)[0] + v("bank_width_m") / 2
        risers[n + 1] = middle["x"], middle["y"]
        made.append(Unit(n + 1, block, {**u["position"], **u["size"]}, pad + v("ups_height_m"), (racks_on[block] / each - sum(kw for _, kw in kept.get(u["id"], []))) / layout["kw_per_rack"] if block < live else 0.0))
    way = next((area for _, area in rooms_for(inputs, "power way")), None)
    return wire(v, made, rooms[racks], [room, rooms[racks], rooms[route["to"]], *([way] if way else [])], layout | {"hall": racks}, risers, rooms[route["to"]], beside, lambda m: g.shown(m, "m"), trial, way, used)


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
    critical = kept_running(inputs)
    read = {
        "it_load_kw": (project["it_load"], "kW", "project"), "kept_kw": (sum(kw for _, kw, spare in critical if not spare), "kW", "mechanical design"), "spares": (project["spares"], "pieces", "project"),
        "utility_v": (project["utility_voltage"], "V", "project"), "battery_time": (project["battery_time"], "", "project"),
        "most_loaded": (project["most_loaded"], "", "project"), "mechanical_kw": (mechanical, "kW", whose)}
    for more in range(TRIES):                        # one more block each time, until none is overloaded
        g = sizing(RULES, "electrical", read, project.get("equipment"), {"more_blocks": more} | fuel_in(project))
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
    on_block = [racks_on[n] * (1 + v("ups_loss_share")) + sum(kw for _, kw in served[n]) + (v("other_per_block_kw") if n < live else 0.0) for n in served]
    g.set("busiest_kw", max(on_block))
    near = ranks(yard, side, depths * len(counts), [gap, gap, lane] * len(counts))
    place = {"room": route["from"]}
    holds_kw = {"power": v("switchgear_a") * v("root_three") * v("service_v") / v("watts_per_kilowatt")}       # power factor 1
    kinds = [("SG", "switchgear", switchgear, {"gives": holds_kw}), ("TX", "transformer", transformer, {"gives": {"power": v("transformer_kva")}}), ("GEN", "generator", generator, {"gives": {"power": v("generator_kw")}, "ready_in": v("ready_time")})]
    walls, fill = round_tank(v)
    stands = [0.0, 0.0, walls + (0.0 if side[1] else fill)]                        # from the low end of its rank to the unit's own
    ranked = [[unit for n, count in enumerate(counts) for unit in row(yard, side[0], near[3 * n + k] + stands[k], mark, kind, count, of, gap, pitch, sum(counts[:n]) + 1,
                                                                      **fields, **says(g, kind), **place)]
              for k, (mark, kind, of, fields) in enumerate(kinds)]

    fuel = with_fuel(v, ranked[2], side) if v("fuel_time") else []

    # The UPS rooms: pairs of rows that face each other across an aisle, each unit's batteries behind it, clear of the doors.
    on_pad = f"{project['pad_height']:.6f} m above floor"
    fronts = lambda place: [grown(f, project["pad_edge"]) for f in door_fronts(inputs, place)]      # their pads stay clear too
    each, heat = v("ups_per_block"), {"power": v("ups_load_kw") + v("ups_heat_kw"), "cooling": v("ups_heat_kw")}
    homes, problems = rooms_for(inputs, "ups"), []
    through = way_out(rooms[racks], homes[0][1])[0] if racks and homes and in_line(rooms[racks], homes[0][1], rooms[route["to"]]) else None
    if not homes:
        problems.append(f"no room in the layout has the purpose ups, so its {blocks * each} UPS units and their batteries have no place")
    units, cells, cuts = ups_rows(v, g, homes, fronts, blocks * each if homes else 0, on_pad, heat, through)

    # The electrical room: a distribution board for each block, along the walls away from where the duct banks come up.
    home, entry = rooms[route["to"]], SIDES[route["enters"]]
    space = max(route["working_space"], project["duct_bank_spacing"])
    whole = blocks * v("bank_width_m") + (blocks - 1) * space
    banks = {"x": route["comes_up"]["x"] - v("bank_width_m") / 2, "y": route["comes_up"]["y"] - whole / 2, "length": v("bank_width_m"), "width": whole}
    if entry[0] == "y":
        banks = {"x": route["comes_up"]["x"] - whole / 2, "y": route["comes_up"]["y"] - v("bank_width_m") / 2, "length": whole, "width": v("bank_width_m")}
    beside = "y" if entry[0] == "x" else "x"
    boarded = lambda doors, banks: ([(entry[0], 1 - entry[1]), (beside, 1), (beside, 0)], "DB", "panel", blocks, size(v, "board"), v("board_gap_m"),
                             v("board_wall_gap_m"), v("board_front_m"), [*doors, banks])
    boards = along_walls(home, *boarded(fronts(route["to"]), banks), room=route["to"], bottom=on_pad)

    side = 1
    if racks and len(homes) == 1 and units and all(u["room"] == homes[0][0] for u in units):
        units, cells, cuts, side = (row_by_row if through else nearest_last)(g, inputs, units, cells, cuts, each, homes, route, banks, space)

    # What feeds what. What may not stop is shared among the UPS units that run, and its spares among the ones that stand by.
    kept = {}
    for idle in (False, True):
        ups = units[live * each:] if idle and blocks > live else units[:live * each]
        for n, (key, kw) in enumerate((key, kw) for key, kw, spare in critical if spare is idle):
            if ups:
                kept.setdefault(ups[n % len(ups)]["id"], []).append((key, kw))
    feeds, rows = [], []
    link = lambda a, b, kw: feeds.append({"from": a, "to": b, "power": kw})
    for n in range(blocks):
        mark, idle = n + 1, n >= live
        for unit in (*(rank[n] for rank in ranked), boards[n], *(u for of in (units, cells, cuts) for u in of[n * each:(n + 1) * each])):
            if idle:
                unit["spare"] = True
        for unit in (u for u in fuel if idle and u["part_of"] == f"GEN-{mark}"):
            unit["spare"] = True
        ranked[0][n]["needs"] = {"power": on_block[n]}
        link(f"TX-{mark}", f"SG-{mark}", on_block[n])        # either one carries it all
        link(f"GEN-{mark}", f"SG-{mark}", on_block[n])
        for u in units[n * each:(n + 1) * each]:
            if abs(racks_on[n] - v("it_per_block_kw")) > 1e-6:                 # it doesn't carry an even share
                lost = racks_on[n] / each * v("ups_loss_share")
                u["needs"] = {"power": racks_on[n] / each + lost, "cooling": lost}
            link(f"SG-{mark}", u["id"], u["needs"]["power"])
            ours = kept.get(u["id"], [])
            for key, kw in ours:
                link(u["id"], key, kw)
            if not idle and racks:
                link(u["id"], racks, racks_on[n] / each - sum(kw for _, kw in ours))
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
    wiring, left_out, short, used = [], [], 0.0, {}
    for battery, cut, ups in zip(cells, cuts, units):
        wiring += dc(v, battery, cut, ups, ups["front"]["side"][0], project["pad_height"] + v("ups_height_m"))
    if homes and racks:
        try:
            wiring += busway(g, inputs, units, each, racks_on, live, racks, homes, route, banks, space, kept, side, used=used)
        except NoRoom as e:
            short = e.short
            left_out.append(f"the busway from the duct banks to the UPS units and the racks isn't drawn: {e}")
    times = project["power_growth"]
    later = [grown_rules(read, g, times, extra).get for extra in (1, 0)] if times > 1 else [v, v]
    more = int(later[0]("blocks") - blocks)
    with_pads = lambda doors: [grown(f, project["pad_edge"]) for f in doors]
    along = "y" if entry[0] == "x" else "x"
    def boards_in(room, doors):
        """The boards all go in, with the duct banks in the middle of their wall again."""
        low, long = span(room, along)
        at = banks | {along: low + long / 2 - whole / 2}
        return inside(along_walls(room, *boarded(with_pads(doors), at)), room)
    ups_in = lambda room, doors: inside([i for of in ups_rows(v, g, [(homes[0][0], room)], lambda _: with_pads(doors), blocks * each, on_pad, heat, through) for i in of], room)
    return {"discipline": "electrical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "assumption": f"{in_mw(v('total_kw'))} running; {v('site_a'):,.0f} A from the utility at {project['utility_voltage'] / 1000:g} kV",
            "items": [i for rank in ranked for i in rank] + fuel + units + cells + cuts + boards, "runs": runs + wiring, "feeds": feeds, "schedules": {"panel": rows},
            "space": space_for(v, *later, inputs, route, yard, counts, homes, boards_in, ups_in, short, through) + _power_way(inputs, used, blocks * each * (v("busway_width_m") + v("busway_gap_m")))} | ({"later": [{"kind": "duct banks", "more": more, "like": [r["id"] for r in runs], "note": f"from {route['from']} to {route['to']}"}]} if more > 0 else {}) | ({"problems": problems} if problems else {}) | ({"left_out": left_out} if left_out else {}) | ({"unsettled": [TIE]} if blocks > live and v("fuel_time") else {})
