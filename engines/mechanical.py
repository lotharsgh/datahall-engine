"""A stand-in for the mechanical engineer's engine. SIMPLIFIED, NOT FOR DESIGN.

It reads the racks' heat, the site layout and the mechanical room, sizes the cooling loops by the rules
in mechanical.yaml, and lays the equipment out: dry coolers and chillers in the yard, pumps in the room,
a supply and return main for each loop in the route the architect gave them, and buried pipes in the
yard from the mains to every unit (see piping.py), and the pipes through the room and the pumps to the data
hall (see pump_room.py), and from there to the cooling units and the racks (see rack_water.py). It writes no coordinates for the mains: the platform
works those out from the route. Everything it knows about the
project comes from its inputs, as it would for an engine outside this repo.

Run with:  python -m engines mechanical inputs.yaml [design.yaml]
"""
import math
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

from engines.common import both_ways, door_fronts, grown, rooms_for, says, size, sizing, span
from engines import rack_water
from engines.piping import aisle_for, buried, moved, strip_for, two_rows
from engines.pump_room import Room, Wall, hang_drives, headroom, move_row, room_pipes, stand_pumps
from rooms import SIDES
from equipment import catalog
from units import read_yaml, to_internal

RULES = Path(__file__).with_suffix(".yaml")
PIPES = Path(__file__).parent.parent / "catalog" / "pipe_us.yaml"
SOURCE = "Mechanical stand-in engine: simplified, not for design"
ENDLESS = 1e4                                        # m: a yard with no far edge
SMALLEST_MAIN = 0.2                                  # m inside: smaller ones than this are not worth another loop
LOOPS = {"chilled": "CHW", "warm": "WW"}             # a loop's name in the rules, and in its pipes' marks
UNITS = {"warm": ("DC", "dry_cooler"), "chilled": ("CH", "chiller")}                # its units' mark, and their name in the rules


@lru_cache(maxsize=1)
def pipe_sizes():
    """Steel pipe sizes, smallest first: [(nominal size, outside m, inside m), ...]."""
    sizes = read_yaml(PIPES)["sizes"]
    return sorted(((n, to_internal(s["outside"], "m"), to_internal(s["inside"], "m")) for n, s in sizes.items()), key=lambda s: s[2])


def pipe_for(bore):
    """The smallest pipe at least `bore` m inside: (nominal size, outside diameter in m, inside diameter in m).

    Raises:
        ValueError: If none in the catalog is big enough.
    """
    for nominal, outside, inside in pipe_sizes():
        if inside >= bore:
            return nominal, outside, inside
    raise ValueError(f"no pipe in {PIPES.name} is {bore:.2f} m inside; the rules give the loop too much flow")


@dataclass
class Loop:
    """One cooling loop."""
    kind: str                                        # "chilled" or "warm"
    number: int
    units: list                                      # the ids of its chillers or dry coolers
    running: list                                    # the ones that aren't spare
    load: float                                      # kW
    flow: float                                      # m³/s
    pumps: int                                       # spares included
    cools: list = field(default_factory=list)        # [(what, kW), ...]
    running_pumps: int = 1                           # the ones that aren't spare

    def main(self, way):
        """The mark of its supply ("S") or return ("R") main."""
        return f"{LOOPS[self.kind]}{way}-{self.number}"

    @property
    def keys(self):
        """Its supply and return mains, as main_sizes() names them."""
        return [(f"{self.kind} water {way}", self.number) for way in ("supply", "return")]


def reads(inputs, grown=1):
    """What sizing() takes from the inputs, or for `grown` times the load."""
    heat, whose = inputs["electrical_equipment"], "electrical design"
    if "assumed" in heat:
        cooling, whose = heat["assumed"]["cooling"], "assumed until electrical sends its design"
    else:
        cooling = sum(i.get("needs", {}).get("cooling", 0.0) for i in heat.get("items", []) if not i.get("spare"))
    loads = inputs["cooling_loads"]
    return {"air_load_kw": (loads["air"] * grown, "kW", "white space"), "liquid_load_kw": (loads["liquid"] * grown, "kW", "white space"),
            "electrical_heat_kw": (cooling * grown, "kW", whose), "spares": (inputs["project_inputs"]["spares"], "pieces", "project"),
            "busway_zone": (inputs["project_inputs"]["busway_zone"], "m", "project")}


def sized(inputs, height, wanted=None, grown=1):
    """The rules' Graph with the biggest mains whose pipes pass over the pumps in a room this high; the smallest there are when none do.

    Args:
        wanted: {kind: the unit's name}, in place of the ones the project names.
        grown: How many times the load.
    """
    read = reads(inputs, grown)
    most, wanted = sizing(RULES, "mechanical", read).get("main_bore_most_m"), wanted or inputs["project_inputs"].get("equipment")
    for _, _, inside in reversed([s for s in pipe_sizes() if SMALLEST_MAIN <= s[2] <= most + 1e-6]):
        g = sizing(RULES, "mechanical", read, wanted, {"main_bore_most_m": inside})
        flows = [(k, g.get(f"{k}_flow_m3_per_s")) for k in LOOPS]
        wide = max((pipe_for(bore(g.get, flow))[1] + 2 * g.get(f"{k}_insulation_m") for k, flow in flows if flow > 0), default=0.0)
        if headroom(g.get, height, wide, inputs["project_inputs"]["pad_height"]) >= 0:
            break
    return g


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
        raise ValueError("the site layout has no route for chilled water supply")
    route = site["routes"][name]
    g = sized(inputs, inputs["rooms"][route["to"]]["height"])
    v, yard = g.get, site["yards"][route["from"]]
    spares = inputs["project_inputs"]["spares"]

    # The yard: dry coolers on one side of an aisle and chillers on the other, with the aisle pointing at the building.
    stands, items = {}, []
    kinds = [(mark, kind, says(g, kind) | {"gives": {"cooling": v(f"{kind}_kw")}, "needs": {"power": v(f"{kind}_power_kw")}})
             for mark, kind in UNITS.values()]
    ground = Ground(yard, SIDES[yard["side"]])
    mains = main_sizes(v, route)
    units, bays, bay_of = stand_units(v, ground, route, yard["clear_around"], mains)
    for u in sorted(units, key=lambda u: (u.kind, u.number)):
        mark, kind, fields = kinds[u.kind]
        stands[f"{mark}-{u.number}"] = u
        x, y, dx, dy = ground.box(u.u, u.w, u.long, u.wide)
        items.append({"id": f"{mark}-{u.number}", "type": kind.replace("_", " "), "position": {"x": x, "y": y},
                      "size": {"length": dx, "width": dy, "height": size(v, kind)[2]}, "clearance": v("unit_gap_m"), "room": route["from"]} | fields
                     | ({"spare": True} if u.number > v(f"{kind}s") - spares else {}))      # the last ones of each kind
    racks = next(iter(rooms_for(inputs, "racks")), (None, None))
    loops = side_by_side(make_loops(v, items, inputs, racks[0]), stands, route, bay_of)
    mains = {key: mains[key] for l in loops for key in l.keys}
    begins = lie(ground, route, mains)

    # The room: pumps along the inner wall, each return line with its own, and their drives on the walls beside it.
    project = inputs["project_inputs"]
    room, pumps, drives, theirs = Room(inputs["rooms"][route["to"]], route["enters"]), [], [], {}
    lanes, comes_up = room.lanes(route, mains)
    size_of = lambda l, flow: pipe_for(bore(v, flow))[1] + (2 * v(f"{l.kind}_insulation_m") if l else 0.0)
    if loops:
        fronts = [grown(f, project["pad_edge"]) for f in door_fronts(inputs, route["to"])]      # their pads stay clear too
        theirs, pumps = stand_pumps(v, room, loops, lanes, size(v, "pump"), fronts, spares, LOOPS,
                                    {"room": route["to"], "bottom": f"{project['pad_height']:.6f} m above floor", "note": "on vibration isolators"} | says(g, "pump"))
        wall = Wall(v, room, racks[1], max(size_of(l, l.flow) for l in loops))
        move_row(v, room, wall, loops, lanes, theirs, fronts, size_of)
        risers = [{"x": x - w / 2, "y": y - w / 2, "length": w, "width": w} for (x, y), w in ((room.point(lanes[k], comes_up), w) for k, w in mains.items())]
        drives = [d | says(g, "drive") for d in hang_drives(v, room, pumps, inputs, [*fronts, *risers], route["to"])]

    runs, rows = [], []

    def pipe(key, loop, way, start, end, flow, cooling, where, note=""):
        """Add one pipe and its row in the schedule, sized for its flow. Without a loop, it is the racks' own water."""
        nominal, outside, inside = pipe_for(bore(v, flow))
        wrap, kind = (v(f"{loop.kind}_insulation_m"), f"{loop.kind} water {way}") if loop else (0.0, f"rack water {way}")
        made_of = "steel" if loop else "stainless steel"
        runs.append({"id": key, "type": kind, "from": start, "to": end, "diameter": outside + 2 * wrap,
                     "assumption": f"{nominal} in {made_of} pipe, " + ("with its insulation" if wrap else "not insulated")} | where
                    | ({"carries": {"cooling": cooling}} if cooling else {}) | ({"note": note} if note else {}))
        rows.append({"id": key, "service": kind, "start": start, "end": end, "size": f"{nominal} in", "material": f"{made_of}, standard weight",
                     "insulation": wrap, "flow": flow, "speed": flow / (math.pi * inside ** 2 / 4)} | ({"note": note} if note else {}))

    for l in loops:
        for way, letter in (("supply", "S"), ("return", "R")):
            pipe(l.main(letter), l, way, route["from"], route["to"], l.flow, l.load if way == "supply" else None,
                 {"route": name, "comes_up": way == "supply", "top": f"{levels(v, route, mains)[way]:.6f} m below ground"})
    if loops:
        yard_pipes(v, ground, route, stands, bays, bay_of, loops, begins, levels(v, route, mains), pipe)
        room_pipes(v, room, route["to"], racks, loops, lanes, comes_up, theirs, levels(v, route, mains), size_of, pipe)
    cdus, unsettled, warm = [], [], [l for l in loops if l.kind == "warm"]
    if warm and racks[0] and inputs["rack_layout"]["rows"]:
        wanted = project.get("equipment") or {}
        low_side = room.area["y"] < racks[1]["y"] + racks[1]["width"] / 2
        bigger = [] if "cdu" in wanted else [u.name for u in catalog("cdus") if u.rating > g.picked["cdu"].rating]
        for name_ in bigger[:]:                      # fewer and bigger ones when they don't all fit
            try:
                rack_water.stand(v, {}, racks[1], inputs["rack_layout"], racks[0], project["pad_height"], [grown(f, project["pad_edge"]) for f in door_fronts(inputs, racks[0])], size_of, loops, low_side)
                break
            except rack_water.NoRoom:
                g = sizing(RULES, "mechanical", reads(inputs), wanted | {"cdu": name_}, {"main_bore_most_m": v("main_bore_most_m")})
                v = g.get
        try:
            cdus = rack_water.stand(v, says(g, "cdu"), racks[1], inputs["rack_layout"], racks[0], project["pad_height"],
                                    [grown(f, project["pad_edge"]) for f in door_fronts(inputs, racks[0])], size_of, loops, low_side)
            kept = len(runs), len(rows)
            rack_water.lay(v, cdus, loops, racks[1], inputs["rack_layout"], racks[0], runs, size_of, pipe, racks[1].get("ceiling"))
        except rack_water.NoRoom as e:
            if cdus:
                del runs[kept[0]:], rows[kept[1]:]
            unsettled.append(f"the {'pipes to the cooling units and the racks are' if cdus else 'cooling units for the racks (CDUs) are'}n't drawn: {e}")
    running = [c for c in cdus if not c.get("spare")]
    if running:                                      # the loops cool the CDUs, and those the racks
        each = v("cdu_load_kw") / len(running)
        left = {c["id"]: each for c in running}
        for l in warm:
            l.cools, due = [], l.load
            for key in left:
                part = min(due, left[key])
                if part > 1e-6:
                    l.cools.append((key, part))
                    left[key], due = left[key] - part, due - part
    more = sized(inputs, inputs["rooms"][route["to"]]["height"], {kind: unit.name for kind, unit in g.picked.items()}, project["power_growth"])
    more_loops = {k: math.ceil(v(f"{k}_loops") * (project["power_growth"] - 1) - 1e-9) for k in LOOPS}            # for what is added, as big as today's
    later = [{"kind": "pipes", "more": 2 * n, "like": [r["id"] for r in runs if r.get("route") and r["type"].startswith(k)],
              "note": f"{k} water supply and return mains, from {route['from']} to {route['to']}"} for k, n in more_loops.items() if n > 0]
    told = [f"{u.title} is rated for water no colder than {u.coldest_water:g} °F, and the chillers must send in {v('coldest_supply'):g} °F" for u in [g.picked["chiller"]]
            if v("chillers") and u.coldest_water and u.coldest_water > v("coldest_supply")]
    feeds = [{"from": l.main("S"), "to": what, "cooling": kw} for l in loops for what, kw in l.cools] + [{"from": c["id"], "to": racks[0], "cooling": each} for c in running]
    return {"discipline": "mechanical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "items": [*items, *pumps, *drives, *cdus], "runs": runs, "feeds": feeds, "schedules": {"pipe": rows}, "space": space_for(v, more, inputs, route, yard, units, bays)} | ({"later": later} if later else {}) | ({"problems": told} if told else {}) | ({"unsettled": unsettled} if unsettled else {})


def space_for(v, more, inputs, route, yard, units, bays):
    """The least room the equipment needs in the yard and the pump room, now and grown: entries for the design's `space`.

    Args:
        v: The rules' values.
        more: The rules' Graph for the load the project may grow to.
        units, bays: As stand_units() gives them.
    """
    clear, room, project = yard["clear_around"], inputs["rooms"][route["to"]], inputs["project_inputs"]
    ground = Ground(yard, SIDES[yard["side"]])
    ground.deep = ENDLESS                            # it grows away from the building, in as many bays as it has
    later, later_bays, _ = stand_units(more.get, ground, route, clear, main_sizes(more.get, route), len(bays))

    def extent(v, units, bays):
        """(along the building, away from it), with the clear space round them, and by the building as much as its pipes need to step sideways."""
        mains = main_sizes(v, route)
        near = max(clear, strip_for(len(mains), max(mains.values()), v("cross_gap_m")))
        low = min([u.u for u in units] + [middle - aisle / 2 for middle, aisle in bays])
        high = max([u.u + u.long for u in units] + [middle + aisle / 2 for middle, aisle in bays])
        straight = bays[0][0] - low + clear if len(bays) == 1 else None                       # where the aisle is, with the mains under it
        return high - low + 2 * clear, max(u.w for u in units) + max(u.wide for u in units) - min(u.w for u in units) + near + clear, straight      # units are spaced for the widest
    if not units:
        return []
    (a, b, straight), (c, d, _) = extent(v, units, bays), extent(more.get, later, later_bays)
    tell = lambda v: f"{v('dry_coolers'):.0f} dry coolers and {v('chillers'):.0f} chillers"
    found = [{"place": route["from"], "length": a, "width": b, "later_length": c, "later_width": d, "why": f"{tell(v)}, later {tell(more.get)}"} | ({"runs_leave": straight} if straight else {})]

    axis, end = SIDES[route["enters"]]
    comes_up = Room(room, route["enters"]).place(route["comes_up"]["x"], route["comes_up"]["y"])[1]
    def pumps(v):
        """(along the wall the mains come in by, in from it): a row of pumps, the mains, and the drives on the two side walls."""
        count, mains = sum(v(f"{k}_pumps") * v(f"{k}_loops") for k in LOOPS), main_sizes(v, route)
        wide, front = max(mains.values()), v("drive_length_m") + v("drive_front_m")
        row = count * (v("pump_width_m") + v("pump_gap_m")) + 2 * front
        lanes = sum(mains.values()) + (len(mains) - 1) * route["working_space"] + 2 * (wide + v("cross_gap_m"))
        side = math.ceil(count / 2) * (v("drive_width_m") + v("drive_gap_m"))
        return max(row, lanes), comes_up + wide / 2 + max(v("pump_front_m"), 2 * wide) + v("pump_length_m") + v("pump_wall_gap_m"), side, wide
    now, then = pumps(v), pumps(more.get)
    deep = lambda p: max(p[1], p[2] + v("pump_length_m") + v("pump_wall_gap_m") + v("pump_gap_m"))
    high = room["height"] - headroom(v, room["height"], now[3], project["pad_height"])
    count = lambda v: sum(v(f"{k}_pumps") * v(f"{k}_loops") for k in LOOPS)
    return [*found, both_ways(route["to"], axis == "x", (now[0], deep(now)), (then[0], deep(then)),
                              f"{count(v):.0f} pumps in a row and their drives, later {count(more.get):.0f}; doors take more", height=high)]


def bore(v, flow):
    """The least inside diameter for a flow, in m, at the most speed allowed."""
    return math.sqrt(4 * flow / (math.pi * v("water_speed_m_per_s")))


def loop_units(v, kind):
    """The numbers of the units on each loop of a kind: [(running, spare), ...]. The spares are the last ones, on the last loop."""
    name = UNITS[kind][1]
    count, running, each, loops = (int(v(n)) for n in (f"{name}s", f"{name}s_running", f"{name}s_in_loop", f"{kind}_loops"))
    if not count:
        return []
    return [([*range(n * each + 1, min((n + 1) * each, running) + 1)], [*range(running + 1, count + 1)] if n == loops - 1 else []) for n in range(loops)]


def make_loops(v, items, inputs, racks):
    """The loops, each with its units and what it cools. `racks` is the name of the room the racks are in."""
    made = {"chilled": [], "warm": []}
    for kind, (mark, name) in UNITS.items():
        for n, (running, spare) in enumerate(loop_units(v, kind), 1):
            load = v(f"{kind}_load_kw") * len(running) / v(f"{name}s_running")
            mine, more = ([f"{mark}-{k}" for k in part] for part in (running, spare))
            made[kind].append(Loop(kind, n, mine + more, mine, load, load / (v("water_heat_kj_per_m3_k") * v(f"{kind}_rise_k")),
                                   int(v(f"{kind}_pumps")), running_pumps=int(v(f"{kind}_pumps") - v("spares"))))
    found = made["chilled"]
    # What the chilled loops cool: electrical equipment that says it needs it, then the racks' air. Spares get theirs besides.
    left = {l.number: l.load for l in found}
    for i in inputs["electrical_equipment"].get("items", []):
        need = i.get("needs", {}).get("cooling", 0.0)
        while need > 1e-6 and found:
            loop = max(found, key=lambda l: (round(left[l.number], 6), -l.number))
            part = need if i.get("spare") else min(need, left[loop.number])
            if part <= 1e-6:
                break
            loop.cools.append((i["id"], part))
            left[loop.number] -= 0.0 if i.get("spare") else part
            need -= part
    air = v("air_load_kw")
    for l in found:
        part = min(left[l.number], air)
        if part > 1e-6 and racks:
            l.cools.append((racks, part))
            air -= part
    for l in made["warm"]:
        l.cools += [(racks, l.load)] if racks else []
    return [*found, *made["warm"]]


def stand_units(v, ground, route, clear, mains, only=None):
    """Stand the dry coolers and chillers in bays: two rows across an aisle, with their own loops' pipes under it.

    There is one bay, or as many side by side as it takes for the rows to fit the yard's depth. When no number
    fits, it is the one that goes least past the yard's edges, where the platform's checks find it.

    Args:
        clear: Kept free inside the yard's edge.
        mains: As main_sizes() gives them.
        only: How many bays to have; None to choose.

    Returns:
        ([piping.Stand, ...], [(its aisle's middle along u, the aisle's width), ...] for each bay, {(kind, loop's number): its bay}).
    """
    names, sizes = list(UNITS), {kind: size(v, name)[:2] for kind, (_, name) in UNITS.items()}
    loops = {kind: [len(a) + len(b) for a, b in loop_units(v, kind)] for kind in names}
    wide, close, off = max(mains.values(), default=0.0), v("cross_gap_m"), v("riser_off_m")

    def aisle(share):
        """The aisle over some loops' mains, and how far the outermost lie from their middle, in whatever order they lie."""
        ours = [w for (kind, n), w in mains.items() if (kind.split()[0], n) in share]
        reach = (sum(ours) + max(0, len(ours) - 1) * route["working_space"] - min(ours, default=0.0)) / 2
        return max(v("aisle_m"), aisle_for(2 * reach + wide, wide, off, close)), reach

    def one():
        """Everything in one bay, as near to straight out from where the pipes go in as the yard allows."""
        every = {(kind, n + 1) for kind in names for n in range(len(loops[kind]))}
        center, (across, reach) = lies(ground, route, mains)[0], aisle(every)
        put = lambda first: two_rows(ground.start, ground.long, ground.deep, clear, first, center, across, v("unit_gap_m"),
                                     [(sum(loops[kind]), *sizes[kind]) for kind in names])
        units, middle = put(clear)
        if mains and abs(moved(middle, across, [center - reach, center + reach], wide, off, close)) > 1e-6:      # the pipes have to step sideways: leave them room
            units, middle = put(max(clear, strip_for(len(mains), wide, close)))
        return units, [(middle, across)], dict.fromkeys(every, 0)

    def several(count):
        """So many bays side by side, each with its share of the loops of each kind."""
        units, bays, bay_of, at, done = [], [], {}, 0.0, dict.fromkeys(names, 0)
        for b in range(count):
            share = {kind: range(len(loops[kind]) * b // count, len(loops[kind]) * (b + 1) // count) for kind in names}
            ours = {(kind, n + 1) for kind in names for n in share[kind]}
            holds = [sum(loops[kind][n] for n in share[kind]) for kind in names]
            if not any(holds):
                continue
            across, _ = aisle(ours)
            mine, middle = two_rows(0.0, 0.0, ground.deep, clear, max(clear, strip_for(len(mains), wide, close)), 0.0, across, v("unit_gap_m"),
                                    [(n, *sizes[kind]) for n, kind in zip(holds, names)])
            low, high = min(u.u for u in mine), max(u.u + u.long for u in mine)
            low, high = min(low, middle - across / 2), max(high, middle + across / 2)
            units += [replace(u, u=u.u - low + at, number=u.number + done[names[u.kind]]) for u in mine]
            bay_of |= dict.fromkeys(ours, len(bays))
            bays.append((middle - low + at, across))
            at += high - low + v("unit_gap_m")
            done = {kind: done[kind] + n for kind, n in zip(names, holds)}
        whole = at - v("unit_gap_m")
        first, last = ground.start + clear, ground.start + ground.long - clear - whole
        start = min(max(route["leaves"][ground.along] - whole / 2, first), last) if first <= last else ground.start + (ground.long - whole) / 2
        return [replace(u, u=u.u + start) for u in units], [(middle + start, across) for middle, across in bays], bay_of

    def past(units):
        """How far the units go past the yard's clear edges, in all."""
        edges = [(clear, u.w, u.w + u.wide, ground.deep - clear) for u in units] + [(ground.start + clear, u.u, u.u + u.long, ground.start + ground.long - clear) for u in units]
        return max((max(low - a, 0.0) + max(b - high, 0.0) for low, a, b, high in edges), default=0.0)

    if only:
        return one() if only == 1 else several(only)
    tries = [one(), *(several(n) for n in range(2, max(map(len, loops.values()), default=0) + 1))]
    return min(tries, key=lambda t: round(past(t[0]), 3))


class Ground:
    """A yard in its own directions: u along the building, w away from the yard's near edge."""

    def __init__(self, yard, side):
        """Take a yard, as the inputs give it, and (axis, end) of the building's side it is on."""
        self.axis, far = side
        self.along = "y" if self.axis == "x" else "x"
        low, self.deep = span(yard, self.axis)
        self.edge, self.out = (low, 1) if far else (low + self.deep, -1)
        self.start, self.long = span(yard, self.along)

    def point(self, u, w):
        """(x, y) of a point."""
        a, b = u, self.edge + self.out * w
        return (b, a) if self.axis == "x" else (a, b)

    def box(self, u, w, du, dw):
        """(x, y, length, width) of a rectangle from its low corner and size."""
        (x0, y0), (x1, y1) = self.point(u, w), self.point(u + du, w + dw)
        return min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)


def main_sizes(v, route):
    """Every main and its outside diameter: {(kind, loop's number): m}."""
    found = {}
    for kind in route["side_by_side"]:
        loop = kind.split()[0]
        if loop not in LOOPS or v(f"{loop}_load_kw") <= 0:
            continue
        running = [len(units) for units, _ in loop_units(v, loop)]
        shares = [n / running[0] for n in running]   # each loop's flow against a full one's: the last may have fewer units
        found |= {(kind, n): pipe_for(bore(v, v(f"{loop}_flow_m3_per_s") * share))[1] + 2 * v(f"{loop}_insulation_m") for n, share in enumerate(shares, 1)}
    return found


def side_by_side(loops, stands, route, bay_of):
    """The loops in the order their mains lie, a supply and return together, so that no loop has to pass under another.

    A loop lies on the side of the aisle its units are on, and one with units on both sides lies between. The one
    whose units are nearest the building is closest to them: it ends before the others' branches come across.
    A bay's loops lie together, and the bays' in the order they stand.
    """
    def place(loop):
        """How far toward the second row a loop belongs."""
        units = [stands[key] for key in loop.units]
        second = sum(u.row for u in units) / len(units)
        last = max(u.w for u in units)
        return bay_of[loop.kind, loop.number], second, last if second < 0.5 else -last
    return sorted(loops, key=place, reverse=route["leaves"]["first_toward"].endswith("1"))


def lies(ground, route, mains):
    """The middle of the mains along the yard's edge, and how much of it they take, with the route's working space between them."""
    whole = sum(mains.values()) + max(0, len(mains) - 1) * route["working_space"]
    return min(max(route["leaves"][ground.along], ground.start + whole / 2), ground.start + ground.long - whole / 2), whole


def lie(ground, route, mains):
    """Where each main starts along the yard's edge, in the order given: {(kind, number): u}."""
    center, whole = lies(ground, route, mains)
    toward = 1 if route["leaves"]["first_toward"].endswith("1") else -1
    at, found = center + toward * whole / 2, {}
    for key, w in mains.items():
        found[key] = at - toward * w / 2
        at -= toward * (w + route["working_space"])
    return found


def levels(v, route, mains):
    """How far below the ground the tops of the supplies and of the returns are, in m: {way: m}.

    The returns lie under the supplies, so every branch runs level with the long run it joins and passes over or under the other one.
    """
    cover = max(route["leaves"]["top_below_ground"][kind] for kind, _ in mains)
    return {"supply": cover, "return": cover + max(w for (kind, _), w in mains.items() if kind.endswith("supply")) + v("cross_gap_m")}


def yard_pipes(v, ground, route, stands, bays, bay_of, loops, begins, tops, pipe):
    """Add the yard's pipes, from every unit to its loop's mains.

    Args:
        v: The rules' values.
        ground: The yard as a Ground.
        stands: Where the units stand, {id: piping.Stand}.
        bays, bay_of: As stand_units() gives them.
        begins: Where each main starts along the yard's edge, as lie() gives it.
        tops: How deep each way lies, as levels() gives it.
        pipe: Adds a pipe: see design().
    """
    ours = [key for l in loops for key in l.keys]
    size_of = lambda l, flow: pipe_for(bore(v, flow))[1] + 2 * v(f"{l.kind}_insulation_m")
    wide = max(size_of(l, l.flow) for l in loops)
    laid = buried(stands, bays, [begins[key] for key in ours], [((2 * n, 2 * n + 1), l.units, bay_of[l.kind, l.number]) for n, l in enumerate(loops)],
                  wide, v("riser_off_m"), v("cross_gap_m"))
    height = lambda z: f"{abs(z):.6f} m {'below' if z < 0 else 'above'} ground"

    def line(points, wide):
        """A run's path from points (u, w, height of its center above the ground)."""
        kept = []
        for p in points:
            if not kept or math.dist(p, kept[-1]) > 1e-6:
                kept.append(p)
        return {"path": [dict(zip("xy", ground.point(u, w))) | {"bottom": height(z - wide / 2)} for u, w, z in kept]}

    for loop, pair in zip(loops, laid):
        for way, letter, (lane, step, last, branches) in zip(("supply", "return"), "SR", pair):
            main, header = loop.main(letter), f"{loop.main(letter)}-H"
            key = f"{loop.kind} water {way}", loop.number
            share, big = loop.flow / len(loop.running), size_of(loop, loop.flow)
            level = -(tops[way] + big / 2)                                                   # one level all the way, branches and all
            turn = [] if step is None else [(begins[key], step, level), (lane, step, level)]
            points = [(begins[key], 0.0, level), *turn, (lane, last, level)]
            ends = (route["from"], main, points[::-1]) if way == "supply" else (main, route["from"], points)
            pipe(header, loop, way, *ends[:2], loop.flow, loop.load if way == "supply" else None, line(ends[2], big))
            for unit, w in branches.items():
                u = stands[unit]
                face, small = u.face(), size_of(loop, share)
                down = face + (v("riser_off_m") if u.row == 0 else -v("riser_off_m"))
                points = [(face, w, v("pipe_nozzle_m")), (down, w, v("pipe_nozzle_m")), (down, w, level), (lane, w, level)]
                ends = (unit, header, points) if way == "supply" else (header, unit, points[::-1])
                note = f"{'90' if w == last else 'tee'} at the long run; isolation valve and temperature and pressure ports at the riser"
                pipe(f"{main}-{unit}", loop, way, *ends[:2], share, loop.load / len(loop.running) if way == "supply" and unit in loop.running else None,
                     line(ends[2], small), note)
