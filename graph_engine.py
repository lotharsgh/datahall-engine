import math
import ast


###FUNCS = {"ceil": math.ceil, "sqrt": math.sqrt, "g": 9.81}   	# names formulas may use
FUNCS = {"ceil": math.ceil, "sqrt": math.sqrt, "min": min, "max": max}   	# names formulas may use

CATEGORY_ORDER = {"constant": 0, "criterion": 1, "requirement": 2, "check": 3}


def fmt(x):
    """Format numbers for the report: thousands separators, no trailing zeros."""

    if isinstance(x, bool):
        return str(x)

    if isinstance(x, int):
        return f"{x:,}"

    if isinstance(x, float):
        return f"{x:,.3f}".rstrip("0").rstrip(".")

    return str(x)


def names_in(formula):
    """Node names a formula uses, read from its syntax tree (no duplicates)."""

    tree = ast.parse(formula, mode="eval")
    nodes = [n for n in ast.walk(tree)
                if isinstance(n, ast.Name) and n.id not in FUNCS]

    names = [n.id for n in sorted(nodes, key=lambda n: n.col_offset)]

    return list(dict.fromkeys(names))          # dedupe, keep order

def evaluate(formula, inputs):
    """Run a formula with its inputs bound by name. Formulas are our own code, not user input."""

    return eval(formula, {"__builtins__": {}, **FUNCS}, inputs)


class Node:
    def __init__(self, name, formula="", value=None,
                    units="", assumption="", category="", source="", message=""):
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
        self.inputs = {}				# dep name > the value used in the last computation


class Graph:
    def __init__(self):
        self.nodes = {}
        self.in_progress = []

    def add(self, name,formula="", value=None, **info):
        self.nodes[name] = Node(name, formula, value, **info)

    def dependents(self, name):
        """Nodes that list `name` as a dependency (the arrows out of it)."""
        return [n for n in self.nodes.values() if name in n.deps]

    def set(self, name, value):
        n = self.nodes[name]
        if n.formula:
            raise ValueError(f"'{name}' is calculated, not an input")
        if n.category == "constant":
            raise ValueError(f"'{name}' is a constant and can't be changed")
        n.value = value
        self._mark_dirty(name)

    def _mark_dirty(self, name):
        for n in self.dependents(name):
            if not n.dirty:
                n.dirty = True
                self._mark_dirty(n.name)

    def get(self, name):
        """Return a node's value, computing dependencies first if stale."""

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
                print(f"  recomputed {name} = {n.value}")

        finally:
            self.in_progress.remove(name)

        return n.value

    def explain(self, name):
        """A readable record of how a node got its value."""

        n = self.nodes[name]
        value = self.get(name)                       # make sure it's up to date
        lines = [f"{name} = {value} {n.units}"]
        if not n.formula:
            lines.append("  (input)")
        else:
            lines.append(f"  formula:    {n.formula}")
            ins = ", ".join(f"{k} = {v} {self.nodes[k].units}"
                            for k, v in n.inputs.items())
            lines.append(f"  inputs:     {ins}")

        if n.assumption:
            lines.append(f"  assumption: {n.assumption}")
        if n.source:
            lines.append(f"  source:     {n.source}")

        return "\n".join(lines)


    def order(self):
        """All node names, each after everything it depends on."""
        seen, result = set(), []
        def visit(name):
            if name in seen:
                return
            seen.add(name)
            for d in self.nodes[name].deps:
                if d not in self.nodes:
                    raise ValueError(f"'{name} uses unknown node '{d}' in formula: {self.nodes[name].formula}")
                visit(d)
            result.append(name)        # added only after all its deps
        for name in self.nodes:
            visit(name)
        return result


    def violations(self):
        """Checks that currently fail."""
        return [n for n in self.nodes.values() if n.category == "check" and not self.get(n.name)]


    def report(self, path, title="Data hall calculation report", changes=None):
        """Write every input and calculation, in dependency order, to a Markdown file."""
        from datetime import date
        names = self.order()

        inputs = [self.nodes[n] for n in names if not self.nodes[n].formula]
        inputs.sort(key=lambda n: (CATEGORY_ORDER.get(n.category, 99), n.name))

        calcs  = [self.nodes[n] for n in names if self.nodes[n].formula and self.nodes[n].category != "check"]
        checks = [self.nodes[n] for n in names if (self.nodes[n].category=="check")]

        lines = [f"# {title}", "",
                    f"Generated {date.today().isoformat()} by graph_engine.py.", ""]
        if changes:
            lines += ["## Changes from baseline", "",
                      "| Input | Baseline | This scenario | Units |",
                      "| --- | --- | --- | --- |"]
            for name, old, new, units in changes:
                lines.append(f"| `{name}` | {fmt(old)} | {fmt(new)} | {units} |")
            lines.append("")
        elif changes is not None:
            lines += ["## Changes from baseline", "", "None: this is the baseline design.", ""]

        lines += ["## Inputs", "",
                    "| Name | Value | Units | Assumption | Category | Source |",
                    "| --- | --- | --- | --- | --- | --- |"]
        for n in inputs:
            lines.append(f"| `{n.name}` | {fmt(n.value)} | {n.units or '-'} "
                        f"| {n.assumption} | {n.category} | {n.source} |")
        lines.append("")

        lines += ["## Calculations", ""]
        for i, n in enumerate(calcs, 1):
            value = self.get(n.name)
            lines += [f"### {i}. `{n.name}` = {fmt(value)} {n.units}", "",
                        f"- **Formula:** `{n.formula}`"]
            ins = ", ".join(f"`{k}` = {fmt(v)} {self.nodes[k].units}".rstrip()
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
            lines.append(f"| `{n.name}` | `{n.formula}` | {'PASS' if {self.get(n.name)} else 'FAIL'} | {'{n.message}' if not n.value else ''} |")
        lines.append("")


        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"wrote {path}")


def build_graph():
    """The data hall design: inputs, criteria and calculations."""

    g = Graph()

    #---- Constants

    g.add("g_accel", value=9.81, units="m/s²", category="constant",source="Gravity, standard")


    #---- Geometry Nodes

    g.add("rack_width_m", value=0.6, units="m", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("rack_depth_m", value=1.2, units="m", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("rack_height_m", value=2.2, units="m", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("cold_aisle_m", value=1.2, units="m", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("hot_aisle_m", value=1.2, units="m", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("max_racks_per_row", value=20, units="racks", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("end_clearance_m", value=1.5, units="m", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("side_clearance_m", value=1.5, units="m", category="criterion", source="TBD: OCP Open Data Center Spec")



    g.add("it_load_kw", value=10_000, units="kW", category="requirement",source="project requirement")
    g.add("density_kw", value=40, units="kW/rack", category="requirement", source="project requirement")
    g.add("pue", value=1.3, units="", assumption="design PUE", category="criterion", source="TBD: OCP Open Data Center Spec")
    g.add("rack_weight_kg", value=1200, units="kg", category="criterion", assumption="loaded rack weight",
            source="TBD: OCP Open Data Center Spec")
    g.add("slab_capacity_kpa", value=12.0, units="kPa", category="criterion",
            assumption="slab rated live load (illustrative)",
            source="TBD: structural engineer")
    

    #---- Calculations

    g.add("racks",          "ceil(it_load_kw / density_kw)", units="racks")
    g.add("racks_per_row",  "min(max_racks_per_row, racks)", units="racks")
    g.add("rows",           "ceil(racks / racks_per_row)")
    g.add("row_pairs",	    "ceil(rows / 2)")
    g.add("hall_length_m",  "racks_per_row * rack_width_m + 2 * end_clearance_m", units="m")
    g.add("hall_width_m",   "row_pairs * (2 * rack_depth_m + cold_aisle_m) + (row_pairs - 1) * hot_aisle_m + 2 * side_clearance_m", units="m")
    g.add("hall_area_m2",	"hall_length_m * hall_width_m", units="m²")

    g.add("facility_kw",    "it_load_kw * pue", units="kW")
    g.add("floor_load_kpa", "racks * rack_weight_kg * g_accel / 1000 / hall_area_m2", units="kPa",
            assumption="weight spread evenly over the hall floor")

    g.add("slab_ok", "floor_load_kpa <= slab_capacity_kpa",
            category="check",message="Floor load exceeds the slab rating")

    return g



if __name__ == "__main__":

    g = build_graph()

    print("First run:")
    g.get("hall_area_m2"); g.get("facility_kw");g.get("floor_load_kpa")

    print("Change density 40 -> 80 kW/rack:")
    g.set("density_kw", 80)
    g.get("hall_area_m2"); g.get("facility_kw");g.get("floor_load_kpa")


    g.set("density_kw", 0)
    try:
        g.get("hall_area_m2")
    except ZeroDivisionError:
        print("caught divide by zero")

    g.set("density_kw", 40)
    print(g.get("hall_area_m2"))

    print(g.explain("floor_load_kpa"))
    print()
    print(g.explain("facility_kw"))

    g.report("calc_report.md")
