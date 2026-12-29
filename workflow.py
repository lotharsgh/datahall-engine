"""Who can start, what each discipline is working from, and what is still owed.

Nobody can design without someone else's results first. The template (templates/template.yaml)
says what each discipline reads and sends. This module compares that with what has arrived: a
discipline can start when everything it reads is here, or has something the template lets it
assume. Every output has a version made from its contents, and a design says which versions it
used, so when one changes, whoever used the old one is named.

Run with:  python workflow.py [folder of designs]
Without a folder it takes the designs in designs/, and runs a stand-in engine for the disciplines that have one.
"""
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from coordination import DESIGNS_DIR, Joined, load_designs
from project import PROJECT, load_project, load_schedules
from units import load_settings, show
from view import design_values, layout_boxes

ASSUMED = "assumed"                                  # what a design writes when it used the template's assumption
UNITS = {"length": "m", "weight": "kg", "power": "kW", "cooling": "kW", "current": "A", "voltage": "V"}


def version(content):
    """A short name for some content: the same content gives the same one, any change a new one."""
    def plain(x):
        """Numbers rounded, so the last digit of a sum doesn't count as a change."""
        if isinstance(x, dict):
            return {str(k): plain(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [plain(v) for v in x]
        return round(float(x), 6) if isinstance(x, (int, float)) else x if x is None else str(x)
    return "v" + hashlib.sha256(json.dumps(plain(content), sort_keys=True).encode()).hexdigest()[:8]


def _from_the_building(g):
    """What the building model sends: {output: its content}."""
    values = design_values(g)
    boxes = layout_boxes(values)
    site = {"site_layout": values["site"]} if values["site"] else {}
    rack = [g.get(n) for n in ("density_kw", "rack_weight_kg")]
    return {"rack_layout": [boxes["racks"], rack], "cooling_loads": [g.get("liquid_load_kw"), g.get("air_load_kw")],
            "rooms": dict(zip(g.layout.rooms, boxes["rooms"])),
            "doors": [boxes["doors"], values["door_swings"], boxes["open_sides"]],
            "windows": boxes["windows"], "building_outline": boxes["shell"], "footings": boxes["footings"]} | site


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
        here: {output: its version} for everything that has arrived.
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
        self.here = {PROJECT: version([project.given, usual])}
        if g is not None:
            built = _from_the_building(g)
            self.here |= {o: version(built[o]) for o in self.template.from_the_building_model if o in built}
        for d in self.designs.values():
            for output in self.template.disciplines[d.discipline].sends:
                kinds = self.template.made_of.get(output, [])
                made = [e.model_dump(by_alias=True) for e in [*d.items, *d.runs] if e.type in kinds]
                if made or output in d.not_needed:
                    self.here[output] = version(made)

    def used(self, discipline):
        """What a discipline's engine writes under `used`: {what it reads: its version now, or "assumed"}.

        Raises:
            ValueError: If it can't start yet.
        """
        waiting = self.waiting(discipline)
        if waiting:
            raise ValueError(f"{discipline} can't start: it needs {', '.join(f'{o} from {who}' for o, who in waiting)}")
        return {r: self.here.get(r, ASSUMED) for r in self.template.disciplines[discipline].reads}

    def waiting(self, discipline):
        """What a discipline reads that hasn't arrived and can't be assumed: [(output, who sends it), ...]."""
        d = self.template.disciplines[discipline]
        return [(r, self.template.sender(r)) for r in d.reads if r not in self.here and r not in d.assume]

    def to_confirm(self, discipline):
        """The inputs in a discipline's rule file that nobody has confirmed: their source starts with TBD."""
        return [n.name for n in self.g.nodes.values() if n.discipline == discipline and not n.formula and (n.source or "").startswith("TBD")]

    def _changed(self, design):
        """Why a design is out of date: what it used is not what is here now."""
        why = []
        for r in self.template.disciplines[design.discipline].reads:
            was, now = design.used.get(r), self.here.get(r)
            if was is None or was == now or (was == ASSUMED and now is None):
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
            unsaid = [r for r in does.reads if r not in design.used]
            state = "out of date" if changed else "sent" if unsaid else "up to date"
            assumes = [r for r in does.reads if design.used.get(r) == ASSUMED and r not in self.here]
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
        notes += ["doesn't say what it used"] if s.state == "sent" else []
        notes += [f"{len(s.to_confirm)} values still to confirm"] if s.to_confirm else []
        state = f"{s.state} ({s.status})" if s.status else s.state
        rows.append([s.discipline, state, "; ".join(notes) or "-", ", ".join(s.owes) or "-"])
    return table(["Discipline", "Stands at", "Why", "Still owes"], rows)


def schedule_rows(template, model, sent=()):
    """A schedule's rows, as {column: value} in internal units.

    Args:
        template: The ScheduleTemplate.
        model: The Joined designs, for a schedule made from their items or buried runs.
        sent: The rows a design sent, for one made from rows.

    Raises:
        ValueError: If the template asks for a column the designs don't hold.
    """
    if template.made_from == "rows":
        return list(sent)
    if template.made_from == "items":
        rows = [_item_row(e, model) for e in model.items]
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
            "source": entry.source or design.source, "assumption": entry.assumption}


def _item_row(item, model):
    """What a schedule can say about an item."""
    room = "yard" if item.room is None else model.rooms[item.room].label if item.room in model.rooms else item.room
    return _about(item, model) | {
        "room": room, "length": item.size.length, "width": item.size.width, "height": item.size.height,
        "weight": item.weight, "clearance": item.clearance, "gives_power": item.gives.power, "needs_power": item.needs.power,
        "gives_cooling": item.gives.cooling, "needs_cooling": item.needs.cooling}


def _run_row(run, model):
    """What a schedule can say about a run. Depths are below the ground outside."""
    points = model.points[run.id][:-1] if run.route else model.points[run.id]      # the trench, without the riser
    levels = [p[2] for p in points]
    return _about(run, model) | {
        "start": run.start, "end": run.end, "width": run.wide, "height": run.high,
        "long": sum(sum((a - b) ** 2 for a, b in zip(p, q)) ** 0.5 for p, q in zip(points, points[1:])),
        "top_depth": model.ground - max(levels) - run.high / 2, "bottom_depth": model.ground - min(levels) + run.high / 2}


def schedule_table(template, rows):
    """A schedule as a Markdown table, in the display units of settings.yaml."""
    display = load_settings().display

    def cell(value, kind):
        """One value as the schedule shows it."""
        if value is None or value == "":
            return "-"
        return show(value, UNITS[kind], display) if kind in UNITS else str(value)
    return table([c.label for c in template.columns], [[cell(r.get(c.name), c.is_) for c in template.columns] for r in rows])


def report(project, designs, g):
    """Everything about the joined designs as Markdown: who can start, the schedules, and what is wrong."""
    work, model = Workflow(project, designs, g), Joined(designs, g, project)
    parts = [f"# {project.name}", "## Who can start", standing_table(work)]
    for name, template in load_schedules().items():
        sent = [row for d in designs for row in d.schedules.get(name, [])]
        rows = schedule_rows(template, model, sent)
        if rows:
            parts += [f"## {template.title}", schedule_table(template, rows)]
    layout = model.plan.problems() if model.plan else []
    if layout:
        parts += ["## The site layout itself", "\n".join(f"- FAIL {p}" for p in layout)]
    problems = model.findings()
    parts += ["## Checks across disciplines",
              "\n".join(f"- FAIL {f.check}: {f.message} [{', '.join(f.disciplines)}]" for f in problems) or "Nothing wrong found."]
    waiting = [f"- {n} items, spares included, need {kw:,.0f} kW of {kind} from {who}, which hasn't sent a design yet" for who, kind, n, kw in model.waiting()]
    if waiting:
        parts += ["## Waiting", "\n".join(waiting)]
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    from engines import run
    from graph_engine import build_graph
    try:
        if len(sys.argv) > 1 and not Path(sys.argv[1]).is_dir():
            raise ValueError(f"There is no folder {sys.argv[1]}.")
        this = load_project()
        building = build_graph()
        if len(sys.argv) > 1:
            print(report(this, list(load_designs(sys.argv[1], this.template).values()), building))
        else:
            print(report(this, run(this, building, load_designs(DESIGNS_DIR, this.template).values()), building))
    except ValueError as e:
        sys.exit(f"Stopped: {e}")
