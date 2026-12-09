import math

class Node:
    def __init__(self, name, func=None, deps=(), value=None):
        self.name = name
        self.func = func            # the calculation (None for inputs)
        self.deps = list(deps)      # names of nodes this one needs
        self.value = value
        self.dirty = func is not None   # calculated nodes start "stale"

class Graph:
    def __init__(self):
        self.nodes = {}
        self.in_progress = []

    def add(self, name, func=None, deps=(), value=None):
        self.nodes[name] = Node(name, func, deps, value)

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
            raise ValueError(f"\nDependency cycle: {' -> '.join(path)}")

        n = self.nodes[name]

        self.in_progress.append(name)

        try:
            if n.dirty:
              args = [self.get(d) for d in n.deps]   # recursion = dependency order
              n.value = n.func(*args)
              n.dirty = False
              print(f"  recomputed {name} = {n.value}")
         
        finally:
            self.in_progress.remove(name)

        return n.value


g = Graph()
g.add("it_load_kw", value=10_000)
g.add("density_kw", value=40)
g.add("pue",        value=1.3)
g.add("racks",        lambda load, d: math.ceil(load / d), ["it_load_kw", "density_kw"])
g.add("hall_area_m2", lambda r: r * 3.0,                   ["racks"])   # illustrative m² per rack
g.add("facility_kw",  lambda load, p: load * p,            ["it_load_kw", "pue"])

g.add("rack_weight_kg", value=1200)
g.add("floor_load_kpa",
      lambda r, w, a: r * w * 9.81 / 1000 / a,
      ["racks", "rack_weight_kg", "hall_area_m2"])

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

