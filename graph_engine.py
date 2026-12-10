import math
import ast

FUNCS = {"ceil": math.ceil, "sqrt": math.sqrt, "g": 9.81}   	# names formulas may use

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
                          units="", assumption="", source=""):
        self.name = name
        self.formula = formula
        self.deps = names_in(formula) if formula else []   # derived, not listed
        self.value = value
        self.dirty = bool(formula)
        self.units = units
        self.assumption = assumption
        self.source = source			# where the rule /number came from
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
        """Change an input and mark everything downstream as stale."""
        self.nodes[name].value = value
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


g = Graph()
g.add("it_load_kw", value=10_000, units="kW", source="project requirement")
g.add("density_kw", value=40, units="kW/rack", source="project requirement")
g.add("pue", value=1.3, assumption="design PUE", source="TBD: OCP Open Data Center Spec")
g.add("rack_weight_kg", value=1200, units="kg", assumption="loaded rack weight",
      source="TBD: OCP Open Data Center Spec")

g.add("racks",          "ceil(it_load_kw / density_kw)", units="racks")
g.add("hall_area_m2",   "racks * 3.0", units="m²",
      assumption="3.0 m² per rack including aisles (illustrative)")
g.add("facility_kw",    "it_load_kw * pue", units="kW")
g.add("floor_load_kpa", "racks * rack_weight_kg * g / 1000 / hall_area_m2", units="kPa",
      assumption="weight spread evenly over the hall floor")


# cycle test
g.add("a", "b + 1")
g.add("b", "a + 1")


print("First run:")
g.get("hall_area_m2"); g.get("facility_kw");g.get("floor_load_kpa")

print("Change density 40 -> 80 kW/rack:")
g.set("density_kw", 80)
g.get("hall_area_m2"); g.get("facility_kw");g.get("floor_load_kpa")

#g.add("a", lambda b: b + 1, ["b"])
#g.add("b", lambda a: a + 1, ["a"])

try:
  g.get("a")
except ValueError as e:
  print(f"Caught: {e}")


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

g.add("oops", "racks * rack_wieght_kg")
try:
	g.get("oops")
except ValueError as e:
	print(f"Caught: {e}")

		