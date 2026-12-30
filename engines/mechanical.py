"""A stand-in for the mechanical engineer's engine. SIMPLIFIED, NOT FOR DESIGN.

It reads the racks' heat, the site layout and the mechanical room, sizes the cooling loops by the rules
in mechanical.yaml, and lays the equipment out: dry coolers and chillers in the yard, pumps in the room,
a supply and return main for each loop in the route the architect gave them, and buried pipes in the
yard from the mains to every unit (see piping.py), and the pipes through the room and the pumps to the data
hall (see pump_room.py). It writes no coordinates for the mains: the platform
works those out from the route. Everything it knows about the
project comes from its inputs, as it would for an engine outside this repo.

Run with:  python -m engines mechanical inputs.yaml [design.yaml]
"""
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from engines.common import door_fronts, grown, size, sizing, span
from engines.piping import aisle_for, buried, moved, strip_for, two_rows
from engines.pump_room import Room, Wall, hang_drives, move_row, room_pipes, stand_pumps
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
    running_pumps: int = 1                           # the ones that aren't spare

    def main(self, way):
        """The mark of its supply ("S") or return ("R") main."""
        return f"{LOOPS[self.kind]}{way}-{self.number}"

    @property
    def keys(self):
        """Its supply and return mains, as main_sizes() names them."""
        return [(f"{self.kind} water {way}", self.number) for way in ("supply", "return")]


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

    # The yard: dry coolers on one side of an aisle and chillers on the other, with the aisle pointing at the building.
    stands, items = {}, []
    kinds = [("DC", "dry_cooler", {"gives": {"cooling": v("dry_cooler_kw")}, "needs": {"power": v("dry_cooler_power_kw")}}),
             ("CH", "chiller", {"weight": v("chiller_weight_kg"), "gives": {"cooling": v("chiller_kw")}, "needs": {"power": v("chiller_power_kw")}})]
    ground = Ground(yard, SIDES[yard["side"]])
    mains = main_sizes(v, route)
    center, whole = lies(ground, route, mains)
    wide, reach = max(mains.values(), default=0.0), (whole - min(mains.values(), default=0.0)) / 2         # to the outermost, in whatever order they lie
    ours = [center - reach, center + reach] if mains else []
    aisle = max(v("aisle_m"), aisle_for(2 * reach + wide, wide, v("riser_off_m"), v("cross_gap_m")))
    put = lambda first: two_rows(ground.start, ground.long, ground.deep, yard["clear_around"], first, center, aisle,
                                 v("unit_gap_m"), [(v(f"{kind}s"), *size(v, kind)[:2]) for _, kind, _ in kinds])
    units, middle = put(yard["clear_around"])
    if ours and abs(moved(middle, aisle, ours, wide, v("riser_off_m"), v("cross_gap_m"))) > 1e-6:      # the pipes have to step sideways: leave them room
        units, middle = put(max(yard["clear_around"], strip_for(len(mains), wide, v("cross_gap_m"))))
    for u in sorted(units, key=lambda u: (u.kind, u.number)):
        mark, kind, fields = kinds[u.kind]
        stands[f"{mark}-{u.number}"] = u
        x, y, dx, dy = ground.box(u.u, u.w, u.long, u.wide)
        items.append({"id": f"{mark}-{u.number}", "type": kind.replace("_", " "), "position": {"x": x, "y": y},
                      "size": {"length": dx, "width": dy, "height": size(v, kind)[2]}, "clearance": v("unit_gap_m"), "room": route["from"]} | fields
                     | ({"spare": True} if u.number > v(f"{kind}s") - spares else {}))      # the last ones of each kind
    loops = side_by_side(make_loops(v, items, inputs), stands, route)
    mains = {key: mains[key] for l in loops for key in l.keys}
    begins = lie(ground, route, mains)

    # The room: pumps along the inner wall, each return line with its own, and their drives on the walls beside it.
    project = inputs["project_inputs"]
    room, pumps, drives, theirs = Room(inputs["rooms"][route["to"]], route["enters"]), [], [], {}
    lanes, comes_up = room.lanes(route, mains)
    size_of = lambda l, flow: pipe_for(bore(v, flow))[1] + 2 * v(f"{l.kind}_insulation_m")
    if loops:
        fronts = [grown(f, project["pad_edge"]) for f in door_fronts(inputs, route["to"])]      # their pads stay clear too
        theirs, pumps = stand_pumps(v, room, loops, lanes, size(v, "pump"), fronts, spares, LOOPS,
                                    {"room": route["to"], "bottom": f"{project['pad_height']:.6f} m above floor", "note": "on vibration isolators"})
        wall = Wall(v, room, inputs["rooms"].get("data_hall"), max(size_of(l, l.flow) for l in loops))
        move_row(v, room, wall, loops, lanes, theirs, fronts, size_of)
        risers = [{"x": x - w / 2, "y": y - w / 2, "length": w, "width": w} for (x, y), w in ((room.point(lanes[k], comes_up), w) for k, w in mains.items())]
        drives = hang_drives(v, room, pumps, inputs, [*fronts, *risers], route["to"])

    runs, rows = [], []

    def pipe(key, loop, way, start, end, flow, cooling, where, note=""):
        """Add one pipe and its row in the schedule, sized for its flow."""
        nominal, outside, inside = pipe_for(bore(v, flow))
        wrap, kind = v(f"{loop.kind}_insulation_m"), f"{loop.kind} water {way}"
        runs.append({"id": key, "type": kind, "from": start, "to": end, "diameter": outside + 2 * wrap,
                     "assumption": f"{nominal} in steel pipe, " + ("with its insulation" if wrap else "not insulated")} | where
                    | ({"carries": {"cooling": cooling}} if cooling else {}) | ({"note": note} if note else {}))
        rows.append({"id": key, "service": kind, "start": start, "end": end, "size": f"{nominal} in", "material": "steel, standard weight",
                     "insulation": wrap, "flow": flow, "speed": flow / (math.pi * inside ** 2 / 4)} | ({"note": note} if note else {}))

    for l in loops:
        for way, letter in (("supply", "S"), ("return", "R")):
            pipe(l.main(letter), l, way, route["from"], route["to"], l.flow, l.load if way == "supply" else None,
                 {"route": name, "comes_up": way == "supply", "top": f"{levels(v, route, mains)[way]:.6f} m below ground"})
    if loops:
        yard_pipes(v, ground, route, stands, middle, aisle, loops, begins, levels(v, route, mains), pipe)
        room_pipes(v, room, route["to"], inputs["rooms"].get("data_hall"), loops, lanes, comes_up, theirs, levels(v, route, mains), size_of, pipe)
    feeds = [{"from": l.main("S"), "to": what, "cooling": kw} for l in loops for what, kw in l.cools]
    return {"discipline": "mechanical", "source": SOURCE, "status": "preliminary", "made_from": data["version"],
            "items": [*items, *pumps, *drives], "runs": runs, "feeds": feeds, "schedules": {"pipe": rows}}


def bore(v, flow):
    """The least inside diameter for a flow, in m, at the most speed allowed."""
    return math.sqrt(4 * flow / (math.pi * v("water_speed_m_per_s")))


def make_loops(v, items, inputs):
    """The loops, each with its units and what it cools: chillers a few to a loop, and every dry cooler on one."""
    found, heat = [], lambda load, kind: load / (v("water_heat_kj_per_m3_k") * v(f"{kind}_rise_k"))
    chillers, coolers = ([i for i in items if i["type"] == kind] for kind in ("chiller", "dry cooler"))
    each, running, count = int(v("chillers_in_loop")), [i["id"] for i in chillers if not i.get("spare")], int(v("chilled_loops"))
    for n in range(count):
        mine = running[n * each:(n + 1) * each]
        load = v("chilled_load_kw") * len(mine) / len(running)
        spare = [i["id"] for i in chillers if i.get("spare")] if n == count - 1 else []
        found.append(Loop("chilled", n + 1, mine + spare, mine, load, heat(load, "chilled"), int(v("chilled_pumps")), running_pumps=int(v("chilled_pumps") - v("spares"))))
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
                          int(v("warm_pumps")), [("data_hall", load)], int(v("warm_pumps") - v("spares"))))
    return found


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
        shares = [1.0]                               # each loop's flow against a full one's: the last may have fewer chillers
        if loop == "chilled":
            running, full = v("chillers_running"), min(v("chillers_in_loop"), v("chillers_running"))
            shares = [min(full, running - n * full) / full for n in range(int(v("chilled_loops")))]
        found |= {(kind, n): pipe_for(bore(v, v(f"{loop}_flow_m3_per_s") * share))[1] + 2 * v(f"{loop}_insulation_m") for n, share in enumerate(shares, 1)}
    return found


def side_by_side(loops, stands, route):
    """The loops in the order their mains lie, a supply and return together, so that no loop has to pass under another.

    A loop lies on the side of the aisle its units are on, and one with units on both sides lies between. The one
    whose units are nearest the building is closest to them: it ends before the others' branches come across.
    """
    def place(loop):
        """How far toward the second row a loop belongs."""
        units = [stands[key] for key in loop.units]
        second = sum(u.row for u in units) / len(units)
        last = max(u.w for u in units)
        return second, last if second < 0.5 else -last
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


def yard_pipes(v, ground, route, stands, middle, aisle, loops, begins, tops, pipe):
    """Add the yard's pipes, from every unit to its loop's mains.

    Args:
        v: The rules' values.
        ground: The yard as a Ground.
        stands, middle: Where the units stand, {id: piping.Stand}, and the aisle's middle; then its width.
        begins: Where each main starts along the yard's edge, as lie() gives it.
        tops: How deep each way lies, as levels() gives it.
        pipe: Adds a pipe: see design().
    """
    ours = [key for l in loops for key in l.keys]
    size_of = lambda l, flow: pipe_for(bore(v, flow))[1] + 2 * v(f"{l.kind}_insulation_m")
    wide = max(size_of(l, l.flow) for l in loops)
    laid = buried(stands, middle, aisle, [begins[key] for key in ours], [((2 * n, 2 * n + 1), l.units) for n, l in enumerate(loops)],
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
