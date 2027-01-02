"""A dependency graph that computes engineering values and records where each one came from.

Every value is a node. An input node holds a value a person set; a calculated
node holds a formula naming other nodes. The graph works out the dependencies
from the formulas, computes only what is stale, keeps the inputs each result
used, and writes it all out as a calculation package. The engine knows nothing
about data centers: the rule files in rules/ define the nodes (see rules.py).
"""
import math
import ast
from functools import lru_cache

from swings import swing_gap, wall_side


def grid_gap(a0, da, na, b0, db, nb):
    """Smallest distance between two rows of evenly spaced points.

    The rows are a0 + i * da for i < na, and b0 + j * db for j < nb: for example
    ties along a footing and the bars they pass. Plain arithmetic, so it works on
    numbers and on quantities with units alike.

    Args:
        a0, da, na: First point, spacing and count of one row.
        b0, db, nb: The same for the other row.

    Returns:
        The least |a - b| over every pair; infinity if either row is empty.
    """
    gaps = [abs(a0 + i * da - (b0 + j * db)) for i in range(int(na)) for j in range(int(nb))]
    return min(gaps) if gaps else math.inf


def room_gap(ax, ay, al, aw, bx, by, bl, bw):
    """Shortest distance between two rectangles in plan, such as two rooms.

    Plain arithmetic, so it works on numbers and on quantities with units alike.

    Args:
        ax, ay: The first rectangle's near corner.
        al, aw: Its size along x and along y.
        bx, by, bl, bw: The same for the other rectangle.

    Returns:
        The distance between their nearest points; negative when they overlap, by
        the least distance that would separate them.
    """
    dx = max(ax - (bx + bl), bx - (ax + al))
    dy = max(ay - (by + bw), by - (ay + aw))
    if dx > 0 and dy > 0:                              # corner to corner
        return (dx * dx + dy * dy) ** 0.5
    return max(dx, dy)


def wall_axis(ax, ay, al, aw, bx, by, bl, bw):
    """Which way you walk from one rectangle to the other: 0 along x, 1 along y. Arguments as room_gap()."""
    dx = max(ax - (bx + bl), bx - (ax + al))
    dy = max(ay - (by + bw), by - (ay + aw))
    return 0 if dx >= dy else 1


def shared_wall(ax, ay, al, aw, bx, by, bl, bw):
    """Length of the wall two rectangles face each other across; negative when they don't. Arguments as room_gap()."""
    if wall_axis(ax, ay, al, aw, bx, by, bl, bw) == 0:
        return min(ay + aw, by + bw) - max(ay, by)
    return min(ax + al, bx + bl) - max(ax, bx)


def door_x(ax, ay, al, aw, bx, by, bl, bw, offset, width):
    """The x of a door's centre: mid-wall, or `offset` along the shared wall to the opening's near side.

    Args:
        ax, ay, al, aw, bx, by, bl, bw: The two rectangles, as room_gap() takes them.
        offset: From the near end of the shared wall to the opening.
        width: The opening's width.
    """
    if wall_axis(ax, ay, al, aw, bx, by, bl, bw) == 1:
        return max(ax, bx) + offset + width / 2
    return (ax + al + bx) / 2 if bx - (ax + al) >= ax - (bx + bl) else (bx + bl + ax) / 2


def door_y(ax, ay, al, aw, bx, by, bl, bw, offset, width):
    """The y of a door's centre: door_x() with the axes swapped."""
    if wall_axis(ax, ay, al, aw, bx, by, bl, bw) == 0:
        return max(ay, by) + offset + width / 2
    return (ay + aw + by) / 2 if by - (ay + aw) >= ay - (by + bw) else (by + bw + ay) / 2


def turn_spare(axis1, x1, y1, w1, axis2, x2, y2, w2, room_l, room_w, load_w, load_l):
    """What is left of a room as a load crosses it from one door to another; negative when it can't.

    Doors in opposite walls that line up let the load go straight through, so only its
    width counts. Otherwise the room must be wide enough both ways to spin the load.

    Args:
        axis1, x1, y1, w1: The way in: wall_axis(), its centre and its clear width.
        axis2, x2, y2, w2: The way out.
        room_l, room_w: The room's size along x and y.
        load_w, load_l: The load's width and length.
    """
    if axis1 == axis2:
        a1, a2, b1, b2, deep, wide = (y1, y2, x1, x2, room_l, room_w) if axis1 == 0 else (x1, x2, y1, y2, room_w, room_l)
        lined_up = min(a1 + w1 / 2, a2 + w2 / 2) - max(a1 - w1 / 2, a2 - w2 / 2) >= load_w
        if lined_up and abs(b1 - b2) > deep / 2:       # not two doors in the same wall
            return wide - load_w
    return min(room_l, room_w) - (load_w * load_w + load_l * load_l) ** 0.5


FUNCS = {"ceil": math.ceil, "sqrt": math.sqrt, "min": min, "max": max,   # names formulas may use
         "grid_gap": grid_gap, "room_gap": room_gap,
         "wall_axis": wall_axis, "shared_wall": shared_wall, "door_x": door_x, "door_y": door_y, "turn_spare": turn_spare,
         "swing_gap": swing_gap, "wall_side": wall_side}

CATEGORY_ORDER = {"constant": 0, "criterion": 1, "requirement": 2, "check": 3}


def fmt(x):
    """Format numbers for the report: thousands separators, no trailing zeros.

    Args:
        x: A number, bool or anything else.

    Returns:
        The text: 13000.0 gives "13,000", 3.92400001 gives "3.924", True gives
        "True"; anything else goes through str().
    """

    if isinstance(x, bool):
        return str(x)

    if isinstance(x, int):
        return f"{x:,}"

    if isinstance(x, float):
        return f"{x:,.3f}".rstrip("0").rstrip(".")

    return str(x)


@lru_cache(maxsize=20_000)
def _parsed(formula):
    """A formula's names, in order. Kept, because the studio builds the same formulas again on every change."""
    tree = ast.parse(formula, mode="eval")
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id not in FUNCS]
    return tuple(dict.fromkeys(n.id for n in sorted(nodes, key=lambda n: n.col_offset)))      # each name once, in order


@lru_cache(maxsize=20_000)
def _compiled(formula):
    """A formula ready to run, kept for the same reason. eval() skips leading spaces; compile() doesn't."""
    return compile(formula.lstrip(" \t"), "<string>", "eval")


def names_in(formula):
    """Node names a formula uses, read from its syntax tree (no duplicates).

    Args:
        formula: A formula string, such as "ceil(it_load_kw / density_kw)".

    Returns:
        The names in the order they appear, without the allowed functions:
        ["it_load_kw", "density_kw"].

    Raises:
        SyntaxError: If the formula isn't a valid Python expression.
    """
    return list(_parsed(formula))

def evaluate(formula, inputs):
    """Run a formula with its inputs bound by name. Formulas are our own code, not user input.

    Args:
        formula: A formula string.
        inputs: Values by node name, for every name the formula uses.

    Returns:
        The formula's result.

    Raises:
        NameError: If the formula uses a name not in `inputs` or FUNCS.
        ZeroDivisionError: If the formula divides by zero for these inputs.
    """

    return eval(_compiled(formula), {"__builtins__": {}, **FUNCS}, inputs)


class Node:
    """One value in the graph: an input someone set, or a calculation from other nodes.

    Attributes:
        name: Unique name, ending in its unit where it has one (hall_width_m).
        formula: The calculation, or "" for an input.
        deps: Node names the formula uses, read from the formula.
        value: The current value; for a calculation, the last result.
        dirty: True when a calculation must be recomputed before it is read.
        units: The declared (internal) unit, such as "m"; "" for none.
        assumption: What the value or formula assumes.
        category: requirement, criterion, constant or check.
        source: Where the value or rule came from.
        message: For a check, what it means when it fails.
        discipline: Which rule file defined the node.
        schedule: The report section that lists this node, for nodes a loader made
            from a list (such as rooms); "" gives it an entry of its own.
        detail: For a check, a function of the graph saying what failed (which
            rooms overlap), or None.
        inputs: The dependency values used in the last computation.
    """

    def __init__(self, name, formula="", value=None,
                    units="", assumption="", category="", source="", message="",
                    discipline="", schedule="", detail=None):
        """Make a node; a node with a formula starts dirty.

        Args:
            name: Unique node name.
            formula: The calculation, or "" for an input.
            value: The value of an input; ignored until computed for a calculation.
            units: The declared unit.
            assumption: What it assumes.
            category: requirement, criterion, constant or check.
            source: Where it came from.
            message: For a check, the failure message.
            discipline: The rule file that defined it.
            schedule: The report section that lists it, or "" for its own entry.
            detail: For a check, a function of the graph saying what failed.
        """
        self.name = name
        self.formula = formula
        self.deps = names_in(formula) if formula else []   # derived, not listed
        self.value = value
        self.dirty = bool(formula)
        self.units = units
        self.assumption = assumption
        self.category = category
        self.source = source			# where the rule /number came from
        self.message = message
        self.discipline = discipline		# which rule file defined it
        self.schedule = schedule
        self.detail = detail
        self.inputs = {}				# dep name > the value used in the last computation


class Graph:
    """Nodes by name, computed lazily in dependency order, with their provenance.

    Attributes:
        nodes: Every Node, by name.
        in_progress: Names being computed right now, to detect dependency cycles.
        show: A function (value, units) -> text for display units, or None to
            show internal units. build_graph() sets it from settings.yaml.
        bars: Catalog picks by name, such as a bar size: the rule loader fills
            it, and rules.set_bar() changes a pick. Empty for a hand-built graph.
        bar_list: Lines of a bar list (bending schedule) the loader read; see rules.py.
        layout: The rooms the loader read (see rooms.py), or None.
        access: Their doors, exits and delivery routes (see doors.py), or None.
        glazing: Their windows and the window catalog (see windows.py), or None.
        site: The site layout (see site_plan.py), or None.
        project: The project.Project the rules ran on, or None.
        openings: Every door and window: {prefix: (between, True when it has a sill)}.
        schedules: Extra report sections, each a function of the graph giving
            (heading, Markdown lines); report() adds them after the checks.
    """

    def __init__(self):
        """Start an empty graph that shows internal units."""
        self.nodes = {}
        self.in_progress = []
        self.show = None
        self.bars = {}
        self.bar_list = []
        self.layout = None
        self.access = None
        self.site = None
        self.project = None
        self.place = None                            # the project's folder
        self.glazing = None
        self.openings = {}
        self.schedules = []

    def add(self, name,formula="", value=None, **info):
        """Add an input (a value) or a calculation (a formula) to the graph.

        Args:
            name: Unique node name; adding a name again replaces the node.
            formula: The calculation, or "" for an input.
            value: The value of an input.
            **info: The other Node fields: units, assumption, category, source,
                message, discipline, schedule, detail.

        Raises:
            SyntaxError: If the formula isn't a valid expression.
        """
        self.nodes[name] = Node(name, formula, value, **info)

    def dependents(self, name):
        """Nodes that list `name` as a dependency (the arrows out of it).

        Args:
            name: A node name.

        Returns:
            The Nodes whose formulas use it directly.
        """
        return [n for n in self.nodes.values() if name in n.deps]

    def set(self, name, value):
        """Change an input and mark everything downstream of it stale.

        Args:
            name: An input node's name.
            value: The new value, in the node's declared unit.

        Raises:
            KeyError: If there is no such node.
            ValueError: If the node is a calculation or a constant.
        """
        n = self.nodes[name]
        if n.formula:
            raise ValueError(f"'{name}' is calculated, not an input")
        if n.category == "constant":
            raise ValueError(f"'{name}' is a constant and can't be changed")
        n.value = value
        self._mark_dirty(name)

    def fix(self, name, value, source):
        """Give a node a value of its own in place of its formula, as when a person types a size that follows from others.

        Args:
            name: The node's name.
            value: Its value, in its declared unit.
            source: Where the value comes from.
        """
        n = self.nodes[name]
        if n.formula:
            n.formula, n.deps, n.inputs, n.category, n.source = "", [], {}, "criterion", source
            n.dirty = False
        self.set(name, value)

    def _mark_dirty(self, name):
        """Mark every node downstream of `name` for recomputation."""
        for n in self.dependents(name):
            if not n.dirty:
                n.dirty = True
                self._mark_dirty(n.name)

    def get(self, name):
        """Return a node's value, computing dependencies first if stale.

        Args:
            name: A node name.

        Returns:
            The node's current value, in its declared unit.

        Raises:
            KeyError: If there is no such node.
            ValueError: If the node's dependencies form a cycle, or its formula
                uses a name that isn't a node.
        """

        if name in self.in_progress:                       # check FIRST
            start = self.in_progress.index(name)
            path = self.in_progress[start:] + [name]       # just the loop part

##            self.in_progress.clear()
            raise ValueError(f"Dependency cycle: {' -> '.join(path)}")

        n = self.nodes[name]

        for d in n.deps:
            if d not in self.nodes:
                raise ValueError(f"'{name}' uses unknown node '{d}' in formula: {n.formula}")

        self.in_progress.append(name)

        try:
            if n.dirty:
                n.inputs = {d: self.get(d) for d in n.deps}   	# recursion = dependency order
                n.value = evaluate(n.formula, n.inputs)
                n.dirty = False

        finally:
            self.in_progress.remove(name)

        return n.value

    def shown(self, value, units):
        """A value in display units: '8"' in US display, "0.203 m" with no display set.

        Args:
            value: A value in its declared unit.
            units: The declared unit.

        Returns:
            The text a person reads.
        """
        if self.show is None:
            return f"{fmt(value)} {units}".rstrip()
        return self.show(value, units)

    def text(self, value, units):
        """A value in display units, with the internal value after it when they differ.

        Args:
            value: A value in its declared unit.
            units: The declared unit.

        Returns:
            Text such as '8" (0.203 m)', or "250 racks" when display and internal agree.
        """
        internal = f"{fmt(value)} {units}".rstrip()
        shown = self.shown(value, units)
        return shown if shown == internal else f"{shown} ({internal})"

    def explain(self, name):
        """A readable record of how a node got its value.

        Args:
            name: A node name.

        Returns:
            Several lines: the value, then the formula and the inputs it used
            (or "(input)"), then its assumption and source when it has them.
        """

        n = self.nodes[name]
        value = self.get(name)                       # make sure it's up to date
        lines = [f"{name} = {self.text(value, n.units)}"]
        if not n.formula:
            lines.append("  (input)")
        else:
            lines.append(f"  formula:    {n.formula}")
            ins = ", ".join(f"{k} = {self.text(v, self.nodes[k].units)}"
                            for k, v in n.inputs.items())
            lines.append(f"  inputs:     {ins}")

        if n.assumption:
            lines.append(f"  assumption: {n.assumption}")
        if n.source:
            lines.append(f"  source:     {n.source}")

        return "\n".join(lines)


    def order(self):
        """All node names, each after everything it depends on.

        Returns:
            Node names in dependency order (a topological sort).

        Raises:
            ValueError: If a formula uses a name that isn't a node.
        """
        seen, result = set(), []
        def visit(name):
            """Add `name` after its dependencies, once."""
            if name in seen:
                return
            seen.add(name)
            for d in self.nodes[name].deps:
                if d not in self.nodes:
                    raise ValueError(f"'{name}' uses unknown node '{d}' in formula: {self.nodes[name].formula}")
                visit(d)
            result.append(name)        # added only after all its deps
        for name in self.nodes:
            visit(name)
        return result


    def violations(self):
        """Checks that currently fail.

        Returns:
            The check Nodes whose rule is False.
        """
        return [n for n in self.nodes.values() if n.category == "check" and not self.get(n.name)]


    def failure(self, name):
        """What a failing check means: its message, plus what failed when the check can say.

        Args:
            name: A check node's name.

        Returns:
            Text such as "Rooms overlap: Storage and Kitchen overlap by 6\"".
        """
        n = self.nodes[name]
        detail = n.detail(self) if n.detail else ""
        return f"{n.message}: {detail}" if detail else n.message


    def report(self, path, title="Data hall calculation report", changes=None):
        """Write every input and calculation, in dependency order, to a Markdown file.

        Values are in display units, with the internal value beside them when
        they differ.

        Args:
            path: The Markdown file to write.
            title: The report's heading.
            changes: For a scenario, (name, baseline, new, units) for each input
                that differs from the baseline, with None where the input doesn't
                exist (such as an added door's width); [] for a scenario with no
                changes; None for the baseline report (no changes section).

        Raises:
            ValueError: If a formula uses a name that isn't a node, or the
                graph has a dependency cycle.
        """
        from datetime import date
        names = self.order()

        inputs = [self.nodes[n] for n in names if not self.nodes[n].formula and not self.nodes[n].schedule]
        inputs.sort(key=lambda n: (CATEGORY_ORDER.get(n.category, 99), n.name))

        calcs  = [self.nodes[n] for n in names if self.nodes[n].formula and self.nodes[n].category != "check"
                  and not self.nodes[n].schedule]      # a schedule lists its own nodes, below the checks
        checks = [self.nodes[n] for n in names if (self.nodes[n].category=="check")]

        lines = [f"# {title}", "",
                    f"Generated {date.today().isoformat()} by graph_engine.py.", ""]
        if changes:
            lines += ["## Changes from baseline", "",
                      "| Input | Baseline | This scenario |",
                      "| --- | --- | --- |"]
            for name, old, new, units in changes:
                was, now = ("none" if v is None else self.text(v, units) for v in (old, new))
                lines.append(f"| `{name}` | {was} | {now} |")
            lines.append("")
        elif changes is not None:
            lines += ["## Changes from baseline", "", "None: this is the baseline design.", ""]

        lines += ["## Inputs", "",
                    "| Name | Value | Internal value | Assumption | Category | Source |",
                    "| --- | --- | --- | --- | --- | --- |"]
        for n in inputs:
            lines.append(f"| `{n.name}` | {self.shown(n.value, n.units)} | {fmt(n.value)} {n.units or ''}".rstrip()
                        + f" | {n.assumption} | {n.category} | {n.source} |")
        lines.append("")

        lines += ["## Calculations", ""]
        for i, n in enumerate(calcs, 1):
            value = self.get(n.name)
            lines += [f"### {i}. `{n.name}` = {self.text(value, n.units)}", "",
                        f"- **Formula:** `{n.formula}`"]
            ins = ", ".join(f"`{k}` = {self.text(v, self.nodes[k].units)}"
                            for k, v in n.inputs.items())
            lines.append(f"- **Inputs:** {ins}")
            if n.assumption:
                lines.append(f"- **Assumption:** {n.assumption}")
            if n.category:
                lines.append(f"- **Category:** {n.category}")
            if n.source:
                lines.append(f"- **Source:** {n.source}")
            lines.append("")

        lines += ["## Checks", "",
                    "| Name | Formula | PASS/FAIL | Message |",
                    "| --- | --- | --- | --- |"]
        for n in checks:
            ok = self.get(n.name)
            status = "PASS" if ok else "FAIL"
            msg = "" if ok else self.failure(n.name)
            lines.append(f"| `{n.name}` | `{n.formula}` | {status} | {msg} |")
        lines.append("")

        for schedule in self.schedules:              # such as a bar list, from the loader
            heading, body = schedule(self)
            lines += [f"## {heading}", "", *body, ""]

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"wrote {path}")


def build_graph(doors=None, windows=None, catalog=None, project=None):
    """One project's design, from the rule files in rules/ and its folder in projects/, shown per settings.yaml.

    Args:
        doors, windows, catalog: Doors, windows and window sizes to use in place of
            the files' (see rules.load_rules), or None.
        project: The name of its folder in projects/; None for the sample project.

    Returns:
        A Graph with every rule file's nodes, its `show` set from the display settings, and its rooms and yards that
        size themselves sized for the project's own load.

    Raises:
        ValueError: If there is no such project, a rule file or the settings file is
            invalid, or two files define the same name.
    """
    from project import project_folder
    from rules import load_rules        # imported here: rules.py imports Graph from this file
    g = load_rules(doors=doors, place=project_folder(project) if project else None, windows=windows, catalog=catalog)
    if g.project and g.layout:
        from engines import fit_sizes
        fit_sizes(g.project, g)
    return g



if __name__ == "__main__":
    build_graph().report("calc_report.md")
