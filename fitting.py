"""Rooms and yards that size themselves to what stands in them.

The architect's layout leaves a room's size to its equipment with `width: electrical_needs_width_m`, and the site
layout a yard's with `width: needed`. Nobody types those: each starts at the most it may be, the engines design for
that, and it shrinks to what they say they need. Where doors or anything else take more, units go past the end of
their row, and the place grows until they don't. Every size is a multiple of size_step_m. Starting over each time
means the same project always gives the same building, whatever was tried before.

A size the files give as a measurement stays as it is, and the platform's checks say when things don't fit it.
"""
import math
from collections import OrderedDict

from rooms import START, adjusting

PASSES = 40                                          # engines run at most this many times before giving up
CLOSE = 0.01                                         # how near the least a long place has to come where its engine's own number falls short
KEPT = 200                                           # sizes remembered, so an unchanged project isn't worked out again
SMALL = 1e-6
_known = OrderedDict()


def places(g):
    """What sizes itself: [(room or yard, "length" or "width"), ...]."""
    if not g.layout:
        return []
    return [(p, s) for p, s in adjusting(g.layout) if g.dependents(f"{p}_needs_{s}_m")] + [(y.name, s) for y in (g.site.yards if g.site else []) for s in y.needed]


def sizes(g):
    """The needs as they stand: {(place, size): m}."""
    yards = {y.name: y for y in g.site.yards} if g.site else {}
    return {(p, s): getattr(yards[p], s) if p in yards else g.get(f"{p}_needs_{s}_m") for p, s in places(g)}


def put(g, needs):
    """Give the places these sizes: {(place, size): m}."""
    yards = {y.name for y in g.site.yards} if g.site else set()
    for (place, size), value in needs.items():
        if place not in yards:
            g.set(f"{place}_needs_{size}_m", value)
    if yards:
        new = {n: {s: v for (p, s), v in needs.items() if p == n} for n in yards}
        g.site = g.site.model_copy(update={"yards": [y.model_copy(update=new[y.name]) for y in g.site.yards]})


def _most(g, place, size):
    """The size a place starts from: the most it may be, or else a generous one that leaves the longer way the longer."""
    yards = {y.name: y for y in g.site.yards} if g.site else {}
    if place in yards:
        return yards[place].at_most.get(size, 3 * START)
    limits = {s: g.get(f"{place}_most_{s}_m") for s in g.layout.rooms[place].at_most}
    return limits.get(size) or min([START, *limits.values()])


def _slide(g, lines):
    """Slide the yards so their runs leave them in line with the room they go to: {yard: how far along it, or None for halfway}."""
    if g.site:
        g.site = g.site.model_copy(update={"yards": [y.model_copy(update={"line_up": lines.get(y.name)}) for y in g.site.yards]})


def _line_up(g, designs):
    """Slide the yards to where the designs say their runs leave them: True when one moved. One with a size someone gave stays centered."""
    if not g.site:
        return False
    want = {s.place: s.runs_leave for d in designs for s in d.space if s.runs_leave}
    lines = {y.name: want.get(y.name) if "length" in y.needed else None for y in g.site.yards}
    moved = any(abs((lines[y.name] or 0.0) - (y.line_up or 0.0)) > 1e-3 for y in g.site.yards)
    _slide(g, lines)
    return moved


def _past(g, designs):
    """How far what stands in each place goes past its end, along x and along y: {place: [m, m]}."""
    from site_plan import SitePlan
    plan, yards = SitePlan(g) if g.site else None, {y.name: y for y in g.site.yards} if g.site else {}
    found = {}
    for item in (i for d in designs for i in d.items if i.room):
        if item.room in yards:
            area, by = plan.yards[item.room], yards[item.room].clear_around
        elif item.room in g.layout.rooms:
            area, by = None, 0.0
        else:
            continue
        for k, axis, size, long in ((0, "x", "length", item.size.length), (1, "y", "width", item.size.width)):
            low, has = ((area.x, area.dx), (area.y, area.dy))[k] if area else (g.get(f"{item.room}_{axis}_m"), g.get(f"{item.room}_{size}_m"))
            at = getattr(item.position, axis)
            out = max(low + by - at, at + long + by - low - has)
            kept = found.setdefault(item.room, [0.0, 0.0])
            kept[k] = max(kept[k], out)
    return found


def _ways(g, place):
    """(size along x, size along y) of a room or a yard; a yard's length runs along the building."""
    from rooms import SIDES
    yard = next((y for y in g.site.yards if y.name == place), None) if g.site else None
    return ("width", "length") if yard and SIDES[yard.side][0] == "x" else ("length", "width")


def _key(project, g, sent):
    """What the sizes depend on: every input, the layouts, the project and the designs that arrived."""
    ours = {f"{p}_needs_{s}_m" for p, s in places(g)}
    yards = [y.model_dump(exclude={*y.needed, "line_up"}) for y in g.site.yards] if g.site else None
    site = g.site.model_dump(exclude={"yards"}) if g.site else None
    doors = {k: repr(d) for k, d in g.access.doors.items()} if g.access else None
    nodes = tuple((n, node.formula or repr(node.value)) for n, node in g.nodes.items() if n not in ours)
    return repr((project.name, project.given, project.equipment, project.future, project.template, yards, site, doors, [d.model_dump() for d in sent])), nodes


def fit(project, g, sent, design_all):
    """Size every place that sizes itself, and leave the sizes in the Graph and its site layout.

    Args:
        project: The project.Project.
        g: The building's Graph.
        sent: Designs that have arrived; they size the places as the stand-ins' do.
        design_all: engines.design_all.
    """
    todo = places(g)
    if not todo:
        return
    key = _key(project, g, sent)
    if key in _known:
        _known.move_to_end(key)
        needs, lines = _known[key]
        put(g, needs)
        _slide(g, lines)
        return
    step = g.get("size_step_m")
    fine = lambda metres: max(step, CLOSE * metres)
    up = lambda metres: math.ceil(metres / step - SMALL) * step
    _slide(g, {})
    for _ in range(3):                               # where one starts may hang on another: a room's most may end where another does
        put(g, {(p, s): _most(g, p, s) for p, s in todo})
    low, fits, more = {}, {}, {}                       # {(place, size): the most that was too small, the least that was enough}
    for _ in range(PASSES):
        designs, now = design_all(project, g, sent), sizes(g)
        space = {}
        for s in (s for d in designs for s in d.space):
            for size in ("length", "width"):
                space[s.place, size] = max(space.get((s.place, size), 0.0), getattr(s, size))
        moved = _line_up(g, designs)
        past, new = _past(g, designs), {}
        for place, size in todo:
            at = now[place, size]
            least = up(space[place, size]) if (place, size) in space else at             # nobody has said yet
            out = past.get(place, [0.0, 0.0])[_ways(g, place).index(size)]
            if out > 1e-3:                           # too small: a step more, then two, then four, or halfway to a size that was enough
                low[place, size] = at
                more[place, size] = more.get((place, size), 0.5) * 2
                enough = fits.get((place, size))
                new[place, size] = up((at + enough) / 2) if enough and enough > at + SMALL else up(at + min(out, more[place, size] * fine(at)))
                continue
            fits[place, size] = at
            tried = low.get((place, size), 0.0)
            least = max(least, up(tried + step / 2)) if tried else least
            new[place, size] = min(at, least) if not tried else max(least, up((tried + at) / 2)) if at - tried > fine(at) * 1.5 else at
            if least > at + SMALL:                   # its engine asks for more than it has
                low[place, size], new[place, size] = at, least
                fits.pop((place, size), None)
        if not moved and all(abs(new[k] - now[k]) < SMALL for k in todo):
            break
        put(g, new)
    _known[key] = sizes(g), {y.name: y.line_up for y in g.site.yards} if g.site else {}
    while len(_known) > KEPT:
        _known.popitem(last=False)
