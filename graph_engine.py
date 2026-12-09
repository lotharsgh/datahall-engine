import ast, math

FUNCS = {"ceil": math.ceil, "sqrt": math.sqrt, "g": 9.81}   # allowed names

def names_in(formula):
    """Variable names a formula uses, read from its syntax tree."""
    tree = ast.parse(formula, mode="eval")
    return [n.id for n in ast.walk(tree)
            if isinstance(n, ast.Name) and n.id not in FUNCS]

def evaluate(formula, inputs):
    return eval(formula, {"__builtins__": {}, **FUNCS}, inputs)



class Node:
    def __init__(self, name, func=None, deps=(), value=None,
                          formula="", units="", assumption="", source=""):
        self.name = name
        self.func = func            # the calculation (None for inputs)
        self.deps = list(deps)      # names of nodes this one needs
        self.value = value
        self.dirty = func is not None   # calculated nodes start "stale"
	
        #auditing
        self.formula = formula
        self.units = units
        self.assumption = assumption
        self.source = source			# where the rule /number came from
        self.inputs = {}				# dep name > the value used in the last computation
        

class Graph:
    def __init__(self):
        self.nodes = {}
        self.in_progress = []

    def add(self, name, func=None, deps=(), value=None, **info):
        self.nodes[name] = Node(name, func, deps, value, **info)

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

        self.in_progress.append(name)

        try:
            if n.dirty:
              args = [self.get(d) for d in n.deps]   # recursion = dependency order
              n.inputs = dict(zip(n.deps, args))
              n.value = n.func(*args)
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
        if n.func is None:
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
g.add("pue", value=1.3, units="", assumption="design PUE",
      source="TBD: OCP Open Data Center Spec")
g.add("rack_weight_kg", value=1200, units="kg", assumption="loaded rack weight",
      source="TBD: OCP Open Data Center Spec")

g.add("racks", lambda load, d: math.ceil(load / d), ["it_load_kw", "density_kw"],
      formula="ceil(it_load_kw / density_kw)", units="racks")
g.add("hall_area_m2", lambda r: r * 3.0, ["racks"],
      formula="racks * 3.0", units="m²",
      assumption="3.0 m² per rack including aisles (illustrative)")
g.add("facility_kw", lambda load, p: load * p, ["it_load_kw", "pue"],
      formula="it_load_kw * pue", units="kW")
g.add("floor_load_kpa", lambda r, w, a: r * w * 9.81 / 1000 / a,
      ["racks", "rack_weight_kg", "hall_area_m2"],
      formula="racks * rack_weight_kg * g / 1000 / hall_area_m2", units="kPa",
      assumption="weight spread evenly over the hall floor")


print("First run:")
g.get("hall_area_m2"); g.get("facility_kw");g.get("floor_load_kpa")

print("\nChange density 40 -> 80 kW/rack:")
g.set("density_kw", 80)
g.get("hall_area_m2"); g.get("facility_kw");g.get("floor_load_kpa")

g.add("a", lambda b: b + 1, ["b"])
g.add("b", lambda a: a + 1, ["a"])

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
