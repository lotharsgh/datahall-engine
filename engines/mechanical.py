"""A stand-in for the mechanical engineer's engine. SIMPLIFIED, NOT FOR DESIGN.

It reads the racks' heat, the site layout and the mechanical room, sizes the cooling loops by the rules
in mechanical.yaml, and lays the equipment out: dry coolers and chillers in the yard, pumps in the room,
a supply and return main for each loop in the route the architect gave them, and overhead pipes in the
yard from the mains to every unit (see piping.py). It writes no coordinates for the mains: the platform
works those out from the route. Everything it knows about the
project comes from its inputs, as it would for an engine outside this repo.

Run with:  python -m engines mechanical inputs.yaml [design.yaml]
"""
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from engines.common import along_walls, door_fronts, grown, in_yard, size, sizing, span
from engines.piping import yard_pipes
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
    """The smallest pipe at least `bore` m inside: (nominal size, outside diameter in m, inside diameter in m).

    Raises:
        ValueError: If none in the catalog is big enough.
    """
    for nominal, outside, inside in pipe_sizes():
        if inside >= bore:
            return nominal, outside, inside
    raise ValueError(f"no pipe in {PIPES.name} is {bore:.2f} m inside; the loop needs more than one main")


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

    def main(self, way):
        """The mark of its supply ("S") or return ("R") main."""
        return f"{LOOPS[self.kind]}{way}-{self.number}"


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

    # The yard: dry coolers nearest the building and chillers behind them, in as many rows as it takes to fit.
    side, gap = SIDES[yard["side"]], v("unit_gap_m")
    cooler, chiller = size(v, "dry_cooler"), size(v, "chiller")
    kinds = [("DC", "dry cooler", v("dry_coolers"), cooler, {"gives": {"cooling": v("dry_cooler_kw")}, "needs": {"power": v("dry_cooler_power_kw")}}),
             ("CH", "chiller", v("chillers"), chiller, {"weight": v("chiller_weight_kg"), "gives": {"cooling": v("chiller_kw")},
                                                        "needs": {"power": v("chiller_power_kw")}})]
    items = in_yard(yard, side, kinds, gap, v("row_gap_m"), room=route["from"])
    for i in items:
        mark, number = i["id"].split("-")
        if int(number) > {"DC": v("dry_coolers"), "CH": v("chillers")}[mark] - spares:
            i["spare"] = True                        # the last ones of each kind
    loops = make_loops(v, items, inputs)

    # The room: pumps along the wall across from where the pipes come up, then beside the pipes and
    # along the other two, clear of the doors.
    room, entry = inputs["rooms"][route["to"]], SIDES[route["enters"]]
    around = lambda flow: pipe_for(bore(v, flow))[1] + 2 * v("insulation_m")
    mains = []                                       # as the route puts them side by side; it keeps a place for a kind that isn't sent
    for kind in route["side_by_side"]:
        mains += [(kind, around(l.flow)) for l in loops if kind.startswith(l.kind)] or [(kind, route["assumed_width"])]
    whole, deep = sum(w for _, w in mains) + (len(mains) - 1) * route["working_space"], max([w for _, w in mains], default=0.0)
    along, away = ("y", "x") if entry[0] == "x" else ("x", "y")
    up = {along: whole, away: deep}
    pipes = {"x": route["comes_up"]["x"] - up["x"] / 2, "y": route["comes_up"]["y"] - up["y"] / 2, "length": up["x"], "width": up["y"]}
    project = inputs["project_inputs"]
    fronts = [grown(f, project["pad_edge"]) for f in door_fronts(inputs, route["to"])]      # their pads stay clear too
    pumps = along_walls(room, [(entry[0], 1 - entry[1]), entry, (along, 0), (along, 1)], "P", "pump", sum(l.pumps for l in loops), size(v, "pump"), v("pump_gap_m"),
                        v("pump_wall_gap_m"), v("pump_front_m"), [*fronts, grown(pipes, v("pump_gap_m"))],
                        room=route["to"], bottom=f"{project['pad_height']:.6f} m above floor", note="on vibration isolators")
    whose = [(l, n) for l in loops for n in range(l.pumps)]
    count = {}
    for p, (loop, n) in zip(pumps, whose):
        count[loop.kind] = count.get(loop.kind, 0) + 1
        power = loop.flow / (loop.pumps - spares) * v("pump_head_kpa") / v("pump_efficiency")
        p |= {"id": f"{LOOPS[loop.kind]}P-{count[loop.kind]}", "assumption": f"{loop.kind} water, loop {loop.number}", "needs": {"power": power}}
        if n >= loop.pumps - spares:
            p["spare"] = True

    runs, rows = [], []

    def pipe(key, kind, start, end, flow, cooling, where):
        """Add one pipe and its row in the schedule, sized for its flow."""
        nominal, outside, inside = pipe_for(bore(v, flow))
        runs.append({"id": key, "type": kind, "from": start, "to": end, "diameter": outside + 2 * v("insulation_m"),
                     "assumption": f"{nominal} in steel pipe, with its insulation"} | where | ({"carries": {"cooling": cooling}} if cooling else {}))
        rows.append({"id": key, "service": kind, "start": start, "end": end, "size": f"{nominal} in", "material": "steel, standard weight",
                     "insulation": v("insulation_m"), "flow": flow, "speed": flow / (math.pi * inside ** 2 / 4)})

    for l in loops:
        for way, letter in (("supply", "S"), ("return", "R")):
            pipe(l.main(letter), f"{l.kind} water {way}", route["from"], route["to"], l.flow, l.load if way == "supply" else None, {"route": name})
    if loops:
        overhead(v, inputs, yard, side, route, items, loops, mains, whole, pipe)
    feeds = [{"from": l.main("S"), "to": what, "cooling": kw} for l in loops for what, kw in l.cools]
    return {"discipline": "mechanical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "items": [*items, *pumps], "runs": runs, "feeds": feeds, "schedules": {"pipe": rows}}


def bore(v, flow):
    """The least inside diameter for a flow, in m, at the most speed allowed."""
    return math.sqrt(4 * flow / (math.pi * v("water_speed_m_per_s")))


def make_loops(v, items, inputs):
    """The loops, each with its units and what it cools: chillers a few to a loop, and every dry cooler on one."""
    found, heat = [], lambda load, kind: load / (v("water_heat_kj_per_m3_k") * v(f"{kind}_rise_k"))
    chillers, coolers = ([i for i in items if i["type"] == kind] for kind in ("chiller", "dry cooler"))
    each, running, count = int(v("chillers_per_loop")), [i["id"] for i in chillers if not i.get("spare")], int(v("chilled_loops"))
    for n in range(count):
        mine = running[n * each:(n + 1) * each]
        load = v("chilled_load_kw") * len(mine) / len(running)
        spare = [i["id"] for i in chillers if i.get("spare")] if n == count - 1 else []
        found.append(Loop("chilled", n + 1, mine + spare, mine, load, heat(load, "chilled"), int(v("chilled_pumps"))))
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
        if part > 1e-6:
            l.cools.append(("data_hall", part))
            air -= part
    if coolers:
        load = v("warm_load_kw")
        found.append(Loop("warm", 1, [i["id"] for i in coolers], [i["id"] for i in coolers if not i.get("spare")], load, heat(load, "warm"),
                          int(v("warm_pumps")), [("data_hall", load)]))
    return found


def overhead(v, inputs, yard, side, route, items, loops, mains, whole, pipe):
    """Add the yard's pipes, from every unit to its loop's mains.

    Args:
        v: The rules' values.
        side: (axis, end) of the building's side the yard is on.
        mains: [(kind, outside diameter), ...] as the route puts them side by side, and `whole`, how much room they take.
        pipe: Adds a pipe: see design().
    """
    axis, far = side
    along = "y" if axis == "x" else "x"
    low, deep = span(yard, axis)
    edge, out = (low, 1) if far else (low + deep, -1)
    start, long = span(yard, along)

    # Where each main starts, along the yard's edge: side by side from the first one's end.
    leaves = route["leaves"]
    middle = min(max(leaves[along], start + whole / 2), start + long - whole / 2)
    toward = 1 if leaves["first_toward"].endswith("1") else -1
    at, begins, seen = middle + toward * whole / 2, {}, {}
    for kind, wide in mains:
        seen[kind] = seen.get(kind, 0) + 1
        begins[kind, seen[kind]] = at - toward * wide / 2
        at -= toward * (wide + route["working_space"])

    def place(i):
        """A unit in the yard's own directions: (id, along from, along to, away from, away to)."""
        x, y, s = i["position"]["x"], i["position"]["y"], i["size"]
        (a, da), (b, db) = ((y, s["width"]), (x, s["length"])) if along == "y" else ((x, s["length"]), (y, s["width"]))
        nearer = (b - edge) if out > 0 else edge - b - db
        return i["id"], round(a, 6), round(a + da, 6), round(nearer, 6), round(nearer + db, 6)

    wide = max(pipe_for(bore(v, l.flow))[1] for l in loops) + 2 * v("insulation_m")
    lanes = yard_pipes(tuple(place(i) for i in items), (start, start + long),
                       tuple((tuple(begins[f"{l.kind} water {way}", l.number] for way in ("supply", "return")), tuple(l.units)) for l in loops),
                       wide, wide + v("pipe_lane_gap_m"))
    clear = inputs["project_inputs"]["pipe_headroom"]
    level = lambda n: clear + wide / 2 + n * (wide + v("pipe_lane_gap_m"))
    height = lambda z: f"{abs(z):.6f} m {'below' if z < 0 else 'above'} ground"
    faces = {key: near for key, _, _, near, _ in map(place, items)}

    def line(points, wide):
        """A run's path from points (along, away from the yard's edge, height above the ground of its center)."""
        kept = []
        for p in points:
            if kept and math.dist(p, kept[-1]) < 1e-6:
                continue
            if len(kept) > 1 and sum(abs(a - b) > 1e-6 for a, b in zip(p, kept[-2])) == 1:
                kept[-1] = p                         # straight on
            else:
                kept.append(p)
        spot = lambda u, w: {axis: edge + out * w, along: u}
        return {"path": [{"x": spot(u, w)["x"], "y": spot(u, w)["y"], "bottom": height(z - wide / 2)} for u, w, z in kept]}

    for loop, pair in zip(loops, lanes):
        for way, letter, (headers, branches) in zip(("supply", "return"), "SR", pair):
            kind, main = f"{loop.kind} water {way}", loop.main(letter)
            parents, share = [p for p, _ in headers], loop.flow / len(loop.running)
            on = [{key for key, (h, _) in branches.items() if h == n} for n in range(len(headers))]
            for n in reversed(range(1, len(headers))):
                on[parents[n]] |= on[n]              # a header carries what the ones that join it do
            names = [f"{main}-H{n + 1}" for n in range(len(headers))]
            size_of = lambda flow: pipe_for(bore(v, flow))[1] + 2 * v("insulation_m")
            for n, (parent, points) in enumerate(headers):
                flow = share * min(len(on[n]), len(loop.running))
                kw = loop.load * sum(key in loop.running for key in on[n]) / len(loop.running)
                points = [(u, w, level(z)) for u, w, z in points]
                if parent is None:                   # down to the main, which starts at the yard's edge below the ground
                    begin = begins[kind, loop.number]
                    main_z = -(route["leaves"]["top_below_ground"][kind] + size_of(loop.flow) / 2)
                    u, w, _ = points[0]
                    points = [(begin, 0.0, main_z), (begin, w, main_z), (u, w, main_z), *points]
                end = main if parent is None else names[parent]
                go = (route["from"], end, points[::-1]) if way == "supply" else (end, route["from"], points)
                pipe(names[n], kind, go[0], go[1], flow, kw if way == "supply" else None, line(go[2], size_of(flow)))
            for key, (h, points) in branches.items():
                u, w, _ = points[-1]
                points = [*((a, b, level(z)) for a, b, z in points), (u, w, v("pipe_nozzle_m")), (u, faces[key], v("pipe_nozzle_m"))]
                go = (key, names[h], points[::-1]) if way == "supply" else (names[h], key, points)
                pipe(f"{main}-{key}", kind, go[0], go[1], share, loop.load / len(loop.running) if way == "supply" and key in loop.running else None,
                     line(go[2], size_of(share)))
