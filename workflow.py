"""Who can start, what each discipline is working from, and what is still owed.

Nobody can design without someone else's results first. The template (templates/template.yaml)
says what each discipline reads and sends. This module compares that with what has arrived: a
discipline can start when everything it reads is here, or has something the template lets it
assume. A discipline's engine gets one file with everything it reads (Workflow.inputs()) and sends one
file back. The inputs carry a code made from their contents, which the design repeats as made_from, so
when something changes, whoever worked from the old one is named, with what changed.

Run with:  python workflow.py [folder of designs]
Without a folder it takes the designs in designs/, and runs a stand-in engine for the disciplines that have one.
Or, to write what one discipline's engine reads:  python workflow.py --inputs mechanical [file]
"""
import hashlib
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from coordination import DESIGNS_DIR, ENOUGH, Joined, load_designs
from doorways import fronts
from project import PROJECT, load_schedules
from units import load_settings, show
from rooms import SIDES
from site_plan import SitePlan
from view import design_values, layout_boxes

ASSUMED = "assumed"                                  # in a code, for what was assumed because it hadn't arrived
PLACES = 6                                           # letters and digits for each thing in a code
UNITS = {"length": "m", "weight": "kg", "power": "kW", "cooling": "kW", "current": "A", "voltage": "V", "flow": "m³/s", "speed": "m/s"}


def version(content):
    """A short name for some content: the same content gives the same one, any change a new one."""
    def plain(x):
        """Numbers rounded, so the last digit of a sum doesn't count as a change."""
        if isinstance(x, dict):
            return {str(k): plain(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [plain(v) for v in x]
        return round(float(x), 6) if isinstance(x, (int, float)) else x if x is None else str(x)
    return hashlib.sha256(json.dumps(plain(content), sort_keys=True).encode()).hexdigest()[:PLACES]


def plain(x):
    """Content as a file holds it: fresh lists and dicts, and numbers to a tenth of a millimeter."""
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    return round(x, 4) if isinstance(x, float) else x


def _box(b):
    """A box (x0, y0, z0, dx, dy, dz) as a design writes one."""
    return {"x": b[0], "y": b[1], "length": b[3], "width": b[4], "height": b[5]}


def _racks(g, boxes):
    """The rack layout: the rack, and each row from its first rack to its last."""
    rows = {}
    for b in boxes:
        rows.setdefault(b[1], []).append(b)
    return {"racks": len(boxes), "kw_per_rack": g.get("density_kw"), "rack_weight": g.get("rack_weight_kg"),
            "rack": {"length": g.get("rack_width_m"), "width": g.get("rack_depth_m"), "height": g.get("rack_height_m")},
            "rows": [{"x": min(b[0] for b in row), "y": y, "length": max(b[0] + b[3] for b in row) - min(b[0] for b in row), "racks": len(row)}
                     for y, row in rows.items()]}


def _flat(r):
    """A Rect as an input file writes it."""
    return {"x": r.x, "y": r.y, "length": r.dx, "width": r.dy}


def _site(g, project):
    """The site layout: yards and areas to keep clear where they are, and the routes that can be used."""
    plan = SitePlan(g, project)
    comes_up = lambda r: dict(zip("xy", plan.lands(r.name)))

    def leaves(r):
        """Where a route starts at its yard's edge, how deep, and which way its services lie."""
        (x, y), first = plan.leaves(r.name)
        return {"x": x, "y": y, "first_toward": first, "top_below_ground": {l.kind: plan.depth(l.kind, l.points) for l in plan.lanes(r.name)}}
    return {"yards": {y.name: {"side": y.side, **_flat(plan.yards[y.name]), "clear_around": y.clear_around} for y in plan.site.yards},
            "keep_clear": {k.name: _flat(plan.clear[k.name]) for k in plan.site.keep_clear},
            "routes": {r.name: {"from": r.start, "to": r.end, "enters": r.enters, "side_by_side": r.side_by_side,
                                "working_space": r.working_space, "assumed_width": r.assumed_width, "leaves": leaves(r), "comes_up": comes_up(r)} for r in plan.site.routes}}


def _from_the_building(g, project):
    """What the building model sends: {output: its content}."""
    values = design_values(g)
    boxes = layout_boxes(values)
    sent = {"rack_layout": _racks(g, boxes["racks"]), "cooling_loads": {"liquid": g.get("liquid_load_kw"), "air": g.get("air_load_kw")},
            "rooms": {name: {"label": r.label, **_box(b)} | ({"purpose": r.purpose} if r.purpose else {}) | ({} if r.ceiling is None else {"ceiling": g.get(f"{name}_ceiling_m")}) for (name, r), b in zip(g.layout.rooms.items(), boxes["rooms"])},
            "doors": {key: {"between": list(g.access.doors[key].between), "kind": g.access.doors[key].kind, "opens_into": g.access.into[key],
                            "keep_clear": {room: _flat(r) for room, r in clear.items()}}
                      for key, clear in fronts(g, project.value("door_clear")).items()},
            "windows": [_box(b) for b in boxes["windows"]], "building_outline": _box(boxes["shell"][0]),
            "footings": [_box(b) | {"bottom": b[2]} for b in boxes["footings"]]}
    return sent | ({"site_layout": _site(g, project)} if g.site else {})


@dataclass
class Standing:
    """Where one discipline stands."""
    discipline: str
    state: str                                       # "up to date", "out of date", "sent", "can start" or "waiting"
    status: str = ""                                 # its design's: preliminary or confirmed
    waiting_for: list = field(default_factory=list)  # [(output, who sends it), ...]
    assumes: list = field(default_factory=list)      # outputs it works without for now
    changed: list = field(default_factory=list)      # why it is out of date, in words
    owes: list = field(default_factory=list)         # outputs and schedules not here yet
    to_confirm: list = field(default_factory=list)   # inputs in its rule file whose source is still TBD


class Workflow:
    """One project's disciplines, and what has arrived from each.

    Attributes:
        project: The Project.
        designs: {discipline: Design}.
        content: {output: what it holds, as plain data} for everything that has arrived.
        here: {output: the code for its content}.
    """

    def __init__(self, project, designs, g=None):
        """Take stock.

        Args:
            project: The Project.
            designs: Design objects, at most one for each discipline.
            g: The building's Graph; None when there is no building yet.

        Raises:
            ValueError: If a discipline has two designs.
        """
        self.project, self.template, self.designs, self.g = project, project.template, {}, g
        for d in designs:
            if d.discipline in self.designs:
                raise ValueError(f"there are two {d.discipline} designs; send one file for each discipline")
            self.designs[d.discipline] = d
        usual = {n: project.value(n) for n in self.template.defaults}
        self.content = {PROJECT: {**project.given, **usual, "equipment": project.equipment, "power_growth": project.future.power}}
        if g is not None:
            built = _from_the_building(g, project)
            self.content[PROJECT]["battery_time"] = g.get("battery_run_time")           # as the rules have it: the project's, or the usual
            self.content |= {o: built[o] for o in self.template.from_the_building_model if o in built}
        for d in self.designs.values():
            sent = d.as_sent()
            for output in self.template.disciplines[d.discipline].sends:
                kinds = self.template.made_of.get(output, [])
                made = {part: [e for e in sent.get(part, []) if e["type"] in kinds] for part in ("items", "runs")}
                if any(made.values()) or output in d.not_needed:
                    self.content[output] = {part: entries for part, entries in made.items() if entries}
        self.content = plain(self.content)
        self.here = {output: version(content) for output, content in self.content.items()}

    def code(self, discipline):
        """One code for everything a discipline reads, as it is now: a part for each thing, in the template's order."""
        return "v" + "-".join(self.here.get(r, ASSUMED) for r in self.template.disciplines[discipline].reads)

    def inputs(self, discipline):
        """Everything a discipline's engine reads, as plain data to write to a file.

        Returns:
            A dict: who it is for, the code to send back, and under `inputs` each thing it reads. One that hasn't
            arrived holds what to assume for now: {"assumed": {"cooling": kW}}.

        Raises:
            ValueError: If the discipline isn't in the template, or can't start yet.
        """
        if discipline not in self.template.disciplines:
            raise ValueError(f"'{discipline}' is not a discipline in the template ({', '.join(self.template.disciplines)})")
        waiting = self.waiting(discipline)
        if waiting:
            raise ValueError(f"{discipline} can't start: it needs {', '.join(f'{o} from {who}' for o, who in waiting)}")
        found = {}
        for r in self.template.disciplines[discipline].reads:
            guess = {what: kw for what in ("power", "cooling") if (kw := self.project.assumed(discipline, r, what)) is not None}
            found[r] = self.content[r] if r in self.content else {"assumed": plain(guess)}
        return {"for": discipline, "project": self.project.name, "version": self.code(discipline), "inputs": found}

    def waiting(self, discipline):
        """What a discipline reads that hasn't arrived and can't be assumed: [(output, who sends it), ...]."""
        d = self.template.disciplines[discipline]
        return [(r, self.template.sender(r)) for r in d.reads if r not in self.here and r not in d.assume]

    def to_confirm(self, discipline):
        """The inputs in a discipline's rule file that nobody has confirmed: their source starts with TBD."""
        return [n.name for n in self.g.nodes.values() if n.discipline == discipline and not n.formula and (n.source or "").startswith("TBD")]

    def _parts(self, design):
        """What a design was made from: {what it read: its code then}; None when it doesn't say."""
        if design.made_from is None:
            return None
        reads, parts = self.template.disciplines[design.discipline].reads, design.made_from.removeprefix("v").split("-")
        return dict(zip(reads, parts)) if len(parts) == len(reads) else {}

    def _changed(self, design):
        """Why a design is out of date: what it was made from is not what is here now."""
        parts, why = self._parts(design), []
        if parts is None:
            return []
        if not parts:
            return ["what it reads has changed since its inputs were made"]
        for r, was in parts.items():
            now = self.here.get(r)
            if was == now or (was == ASSUMED and now is None):
                continue
            why.append(f"{r} has arrived; it was assumed" if was == ASSUMED else f"{r} is gone" if now is None else f"{r} has changed")
        return why

    def standings(self):
        """Every discipline, in the order they can work: [Standing, ...]."""
        found = []
        for name in self.template.order():
            does, design = self.template.disciplines[name], self.designs.get(name)
            waiting = self.waiting(name)
            owes = [o for o in does.sends if o not in self.here]
            if design is None:
                built = not owes and not does.schedules
                assumes = [] if built else [r for r in does.reads if r in does.assume and r not in self.here]
                owes += [f"{s} schedule" for s in does.schedules]
                unsure = self.to_confirm(name) if built else []
                status = "" if not built else "preliminary" if unsure else "confirmed"
                found.append(Standing(name, "up to date" if built else "waiting" if waiting else "can start", status, waiting, assumes,
                                      [], owes, unsure))
                continue
            owes += [f"{s} schedule" for s in does.schedules if s not in design.schedules and s not in design.not_needed]
            changed = self._changed(design)
            parts = self._parts(design)
            state = "out of date" if changed else "sent" if parts is None else "up to date"
            assumes = [r for r, was in (parts or {}).items() if was == ASSUMED and r not in self.here]
            found.append(Standing(name, state, design.status, waiting, assumes, changed, owes))
        return found

    def assumption(self, discipline, output):
        """What a discipline assumes for an output, in words, such as "cooling 500 kW (5% of it_load)"."""
        given = self.template.disciplines[discipline].assume[output]
        return ", ".join(f"{what} {self.project.assumed(discipline, output, what):,.0f} kW ({getattr(given, what)})"
                         for what in ("power", "cooling") if getattr(given, what))


def table(headings, rows):
    """A Markdown table."""
    clean = lambda v: str(v).replace("|", "/").replace("\n", " ")
    return "\n".join([f"| {' | '.join(headings)} |", f"|{' --- |' * len(headings)}", *(f"| {' | '.join(map(clean, r))} |" for r in rows)])


def standing_table(work):
    """Who can start and what is owed, as a Markdown table."""
    rows = []
    for s in work.standings():
        notes = [f"needs {o} from {who}" for o, who in s.waiting_for] + s.changed
        notes += [f"assumes {o}: {work.assumption(s.discipline, o)}" for o in s.assumes]
        notes += ["doesn't say which inputs it was made from"] if s.state == "sent" else []
        notes += [f"{len(s.to_confirm)} values still to confirm"] if s.to_confirm else []
        state = f"{s.state} ({s.status})" if s.status else s.state
        rows.append([s.discipline, state, "; ".join(notes) or "-", ", ".join(s.owes) or "-"])
    return table(["Discipline", "Stands at", "Why", "Still owes"], rows)


def schedule_rows(template, model, sent=()):
    """A schedule's rows, as {column: value} in internal units.

    Args:
        template: The ScheduleTemplate.
        model: The Joined designs, for a schedule made from their items, their pads, their buried runs or the holes their runs need.
        sent: The rows a design sent, for one made from rows.

    Raises:
        ValueError: If the template asks for a column the designs don't hold.
    """
    if template.made_from == "rows":
        rows, runs = list(sent), {r.id for r in model.runs}
        if "long" in {c.name for c in template.columns}:                 # the platform knows how long a run is, whoever placed it
            rows = [r | {"long": _long(model.points[r["id"]])} if r.get("id") in runs else r for r in rows]
        return rows
    if template.made_from == "items":
        rows = [_item_row(e, model) for e in model.items]
    elif template.made_from == "pads":
        rows = [_pad_row(p, model) for p in model.pads]
    elif template.made_from == "openings":
        rows = [_opening_row(o, model) for o in model.openings()]
    else:
        rows = [_run_row(e, model) for e in model.runs if e.route or model.buried(e.id)]
    for c in template.columns:
        if rows and c.name not in rows[0]:
            raise ValueError(f"{template.title}: there is no '{c.name}' to show; use {', '.join(rows[0])}")
    return rows


def _about(entry, model):
    """The columns items and runs share."""
    design = next(d for d in model.designs if d.discipline == model.owner[entry.id])
    return {"id": entry.id, "type": entry.type, "discipline": design.discipline, "status": design.status,
            "source": entry.source or design.source, "assumption": entry.assumption, "note": entry.note, "model": getattr(entry, "model", ""), "spare": "yes" if getattr(entry, "spare", False) else ""}


def _item_row(item, model):
    """What a schedule can say about an item."""
    room = "yard" if item.room is None else model.rooms[item.room].label if item.room in model.rooms else item.room
    return _about(item, model) | {
        "room": room, "length": item.size.length, "width": item.size.width, "height": item.size.height,
        "weight": item.weight, "clearance": item.clearance, "gives_power": item.gives.power, "needs_power": item.needs.power,
        "gives_cooling": item.gives.cooling, "needs_cooling": item.needs.cooling}


def _long(points):
    """The length of a centerline, in m."""
    return sum(math.dist(p, q) for p, q in zip(points, points[1:]))


def _run_row(run, model):
    """What a schedule can say about a run. Depths are below the ground outside."""
    points = model.points[run.id][:-1] if run.rises else model.points[run.id]      # the trench, without the riser
    levels = [p[2] for p in points]
    return _about(run, model) | {
        "start": run.start, "end": run.end, "width": run.wide, "height": run.high,
        "long": _long(points),
        "top_depth": model.ground - max(levels) - run.high / 2, "bottom_depth": model.ground - min(levels) + run.high / 2}


def _pad_row(pad, model):
    """What a schedule can say about a pad. Its weight is left out when some equipment on it doesn't give one."""
    weights = [model.entries[key].weight for key in pad.under]
    return {"id": pad.id, "room": model.label(pad.room), "under": ", ".join(pad.under), "length": pad.area.dx, "width": pad.area.dy, "height": pad.high,
            "x": pad.area.x, "y": pad.area.y, "weight": None if None in weights else sum(weights)}


def _opening_row(hole, model):
    """What a schedule can say about a hole a run needs; its place is the middle of the hole."""
    run = model.entries[hole.run]
    x, y, z = hole.at
    return _about(run, model) | {"through": hole.through, "start": model.label(hole.start), "end": model.label(hole.end),
                                 "width": run.wide, "height": run.high, "x": x, "y": y, "z": z}


def schedule_table(template, rows):
    """A schedule as a Markdown table, in the display units of settings.yaml."""
    display = load_settings().display

    def cell(value, kind):
        """One value as the schedule shows it."""
        if value is None or value == "":
            return "-"
        return show(value, UNITS[kind], display) if kind in UNITS else str(value)
    return table([c.label for c in template.columns], [[cell(r.get(c.name), c.is_) for c in template.columns] for r in rows])


def inputs_text(data):
    """A discipline's inputs as the YAML file its engine reads."""
    head = (f"# What the {data['for']} engine reads. Lengths are in m, weights in kg, power and cooling in kW. x runs along the rack rows\n"
            "# and y across them, from the building's corner; length is along x and width along y. Send `version` back in\n"
            "# the design as `made_from`, and the platform can say when the design is out of date, and why.\n")
    return head + yaml.safe_dump(plain(data), sort_keys=False, allow_unicode=True)


def space_table(model):
    """What each discipline's equipment needs of the yards and rooms, now and when the project has grown, as a Markdown table; "" for nothing.

    What stands in a place now without going past its edges shows that it is big enough, whatever its engine reckons.
    """
    g, project = model.g, model.project
    if g is None or not g.layout:
        return ""
    yards = {y.name: (y.label, y.length, y.width, None) for y in g.site.yards} if g.site else {}
    rooms = {n: (r.label, g.get(f"{n}_length_m"), g.get(f"{n}_width_m"), g.get(f"{n}_height_m")) for n, r in g.layout.rooms.items()}
    places, rows = rooms | yards, []
    by = lambda a, b, h=None: f"{g.shown(a, 'm')} x {g.shown(b, 'm')}" + (f", {g.shown(h, 'm')} high" if h else "")
    fits = lambda has, need: all(n is None or n <= h + ENOUGH for h, n in zip(has, need))
    grows, blocked = project.future.power_and_cooling, {i for f in model.findings() if f.check == "no room to grow" for i in f.ids}
    past = {getattr(model.entries.get(i), "room", None) for f in model.findings() if f.check in ("outside its yard", "outside its room") for i in f.ids}
    for d in model.designs:
        for s in d.space:
            if s.place not in places:
                continue
            label, *has = places[s.place]
            now, later = (s.length, s.width, s.height), (s.later_length or s.length, s.later_width or s.width)
            if s.place not in past:
                now = [min(h, n) if h and n else n for h, n in zip(has, now)]
            verdict = "too small now" if not fits(has, now) else "fits" if not grows else "fits, with room to grow" if fits(has, later) else (
                "fits now, too small later" if grows.how == "built now" else "in the way when it grows" if s.place in blocked else
                "fits now, open ground for the rest" if s.place in yards else "fits now, to be built onto later")
            rows.append([label, d.discipline, by(*has[:2], has[2] if s.height else None), by(*now), by(*later) if grows else "-", verdict, s.why])
    racks, hall = next((n for n, r in g.layout.rooms.items() if r.purpose == "racks"), None), project.future.data_hall
    if rows and racks:
        label, long, wide, _ = rooms[racks]
        later, verdict, why = "-", "fits", f"{g.get('racks'):,.0f} racks"
        if hall:
            along = hall.toward and SIDES[hall.toward][0] == "x"
            later = by(long * hall.open_ground if along else long, wide if along else wide * hall.open_ground)
            verdict = "open ground kept beside it" if hall.open_ground > 1 else "built with room to grow"
            why += f", and floor for {g.get('rack_places') - g.get('racks'):,.0f} more" * (hall.empty_space > 1)
        rows.append([label, "white_space", by(long, wide), by(g.get("hall_length_m"), g.get("hall_width_m")), later, verdict, why])
    return table(["Place", "Discipline", "Has", "Needs now", "Needs later", "Verdict", "For"], rows) if rows else ""


def future_words(model):
    """What the project says about growth, and what that means for what is buried, as Markdown."""
    future, more = model.project.future, [(d.discipline, l) for d in model.designs for l in d.later]
    lines = [future.words()]
    for who, l in more if future.power_and_cooling else []:
        where = "Lay now" if l.kind in future.stubbed_in else "Not laid now, so to be dug in later"
        lines.append(f"- {where}: {l.more} more {l.kind}{f', {l.note}' if l.note else ''} [{who}]")
    if model.stubs:
        lines.append(f"- Drawn under today's, capped below the floor: {len(model.stubs)}. Where they come up is for whoever designs the growth.")
    return lines[0] + ("\n\n" + "\n".join(lines[1:]) if lines[1:] else "")


def report(project, designs, g):
    """Everything about the joined designs as Markdown: who can start, the schedules, and what is wrong."""
    work, model = Workflow(project, designs, g), Joined(designs, g, project)
    parts = [f"# {project.name}", "## Who can start", standing_table(work)]
    for name, template in load_schedules().items():
        sent = [row for d in designs for row in d.schedules.get(name, [])]
        rows = schedule_rows(template, model, sent)
        if rows:
            parts += [f"## {template.title}", schedule_table(template, rows)]
    space = space_table(model)
    if space:
        parts += ["## Design for the future", future_words(model), "## Space the equipment needs", "The least that works: a room's doors take more.", space]
    if g is not None and g.layout and designs:
        from cost import cost_table, estimate, load_costs, words
        costs = load_costs()
        found = estimate(model, costs)
        parts += ["## Cost and time", words(found, costs), cost_table(found)]
    layout = model.plan.problems() if model.plan else []
    if layout:
        parts += ["## The site layout itself", "\n".join(f"- FAIL {p}" for p in layout)]
    problems = model.findings()
    parts += ["## Checks across disciplines",
              "\n".join(f"- FAIL {f.check}: {f.message} [{', '.join(f.disciplines)}]" for f in problems) or "Nothing wrong found."]
    unsettled = model.to_settle()
    if unsettled:
        parts += ["## Still to settle", "\n".join(f"- {f.check}: {f.message} [{', '.join(f.disciplines)}]" for f in unsettled)]
    waiting = [f"- {n} items, spares included, need {kw:,.0f} kW of {kind} from {who}, which hasn't sent a design yet" for who, kind, n, kw in model.waiting()]
    if waiting:
        parts += ["## Waiting", "\n".join(waiting)]
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    from engines import run
    from graph_engine import build_graph
    words, name = sys.argv[1:], None
    if words[:1] == ["--project"]:
        name, words = "".join(words[1:2]), words[2:]
    try:
        building = build_graph(project=name)
        this = building.project
        if words[:1] == ["--inputs"]:
            sent = load_designs(DESIGNS_DIR, this.template).values()
            others = [d for d in run(this, building, sent) if d.discipline != "".join(words[1:2])]
            text = inputs_text(Workflow(this, others, building).inputs("".join(words[1:2])))
            if len(words) > 2:
                Path(words[2]).write_text(text, encoding="utf-8")
                text = f"wrote {words[2]}"
            print(text)
        elif words:
            if not Path(words[0]).is_dir():
                raise ValueError(f"There is no folder {words[0]}.")
            print(report(this, list(load_designs(words[0], this.template).values()), building))
        else:
            print(report(this, run(this, building, load_designs(DESIGNS_DIR, this.template).values()), building))
    except ValueError as e:
        sys.exit(f"Stopped: {e}")
