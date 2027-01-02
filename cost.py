"""A rough cost and schedule for a design, to compare layouts and loads. NOT A QUOTE.

It counts what the engines drew and multiplies by catalog/costs.yaml, which anyone may update. Time is the longer of
two paths, getting the building up and getting the equipment delivered, and then installing and testing. What the
project loses while it waits for equipment is a price for each month, which a project can change, or set to 0.

Run with:  python cost.py [project] [MW ...]
"""
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from units import read_yaml

FILE = Path(__file__).parent / "catalog" / "costs.yaml"
FT, SQ_FT, INCH, KW_PER_TON, WEEKS_A_MONTH = 0.3048, 0.09290304, 0.0254, 3.516853, 52 / 12
STEP_SQ_FT = 20000                                   # shell_months is for a building of this size, shell_more for each as big again
GROUPS = {"electrical": "Electrical", "mechanical": "Mechanical"}
Money = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Price(Strict):
    """What one kind of thing costs."""
    price: Money
    per: Literal["each", "kW", "ton", "ft", "inch ft", "sq ft"]
    install: Annotated[float, Field(ge=1, le=10)] = 1.0
    bend: Money = 0.0
    weeks: Annotated[float, Field(ge=0, le=520)] = 0.0
    source: str = Field(min_length=1)


class Setting(Strict):
    """Something a project can change."""
    label: str = Field(min_length=1)
    value: Money
    unit: Literal["%", "months", "$"]
    source: str = Field(min_length=1)


class Costs(Strict):
    """catalog/costs.yaml."""
    as_of: str
    items: dict[str, Price]
    places: dict[Literal["building", "data hall", "yards"], Price]
    models: dict[str, Price] = {}
    settings: dict[str, Setting]
    not_counted: list[str] = []


def load_costs(path=FILE):
    """Read the prices; ValueError, naming what is wrong, when they can't be used."""
    try:
        return Costs.model_validate(read_yaml(path))
    except ValidationError as e:
        from project import first_problem
        raise ValueError(f"{Path(path).name}: {first_problem(e)}") from e


@dataclass
class Row:
    """One kind of thing in the estimate."""
    group: str
    what: str
    count: float
    unit: str
    cost: float
    bends: float = 0.0
    weeks: float = 0.0
    source: str = ""


@dataclass
class Estimate:
    """What a design costs, and how long it takes."""
    mw: float
    rows: list
    added: dict                                      # {label: $} on top of them
    total: float
    months: float
    ready: float                                     # the month the building could take its equipment
    equipment: float                                 # the month the last of it is delivered
    waits_for: str                                   # what comes last
    by_month: dict                                   # {label: $} that a month of waiting costs
    interest: float                                  # $ a month, shown apart
    used: dict                                       # {setting: its value}

    @property
    def per_mw(self):
        return self.total / self.mw

    @property
    def waiting(self):
        """Months the building stands ready with equipment still to come."""
        return max(0.0, self.equipment - self.ready)

    @property
    def delay(self):
        """What that waiting costs, in $."""
        return self.waiting * sum(self.by_month.values())


def settings_for(project, costs, changed=None):
    """{setting: value}: the usual ones, the project's own in their place, and then any changed for a look.

    Raises:
        ValueError: If the project names one that isn't there.
    """
    own = {**getattr(project, "costs", {}), **(changed or {})}
    for name in own:
        if name not in costs.settings:
            raise ValueError(f"costs: '{name}' is not one of the settings in {FILE.name} ({', '.join(costs.settings)})")
    return {name: float(own.get(name, s.value)) for name, s in costs.settings.items()}


def _size(price, entry, model):
    """How many of `per` one thing is."""
    if price.per == "each":
        return getattr(entry, "count", 1)
    if price.per in ("kW", "ton"):
        gives = entry.gives.cooling or entry.gives.power or 0.0
        return gives / KW_PER_TON if price.per == "ton" else gives
    points = model.points[entry.id]
    long = sum(sum((b - a) ** 2 for a, b in zip(p, q)) ** 0.5 for p, q in zip(points, points[1:])) / FT
    return long * (entry.wide / INCH if price.per == "inch ft" else 1)


def estimate(model, costs=None, changed=None):
    """Work out an Estimate.

    Args:
        model: The joined designs: a coordination.Joined with its Graph.
        costs: The prices; None for catalog/costs.yaml.
        changed: {setting: value} to try in place of the project's.
    """
    costs, g = costs or load_costs(), model.g
    used, rows, unpriced = settings_for(model.project, costs, changed), {}, set()
    on_hand, wanted = dict(getattr(model.project, "on_hand", {})), Counter(i.type for i in model.items)
    for key, entry in model.entries.items():
        if key in model.stubs:
            continue
        price = costs.models.get(getattr(entry, "model", "")) or costs.items.get(entry.type)
        if price is None:
            unpriced.add(entry.type)
            continue
        owner = model.owner[key]
        row = rows.setdefault(entry.type, Row(GROUPS.get(owner, owner.replace("_", " ").capitalize()), entry.type, 0.0, "ft" if "ft" in price.per else "", 0.0, source=price.source))
        size, bends = _size(price, entry, model), model.bends(entry) if key in model.points else 0.0
        row.count += _size(price.model_copy(update={"per": "ft"}), entry, model) if "ft" in price.per else 1
        row.bends += bends
        row.cost += size * price.price * price.install + bends * price.bend * (entry.wide / INCH if price.per == "inch ft" else 1)
        if wanted[entry.type] > on_hand.get(entry.type, 0) or entry.type not in wanted:
            row.weeks = max(row.weeks, price.weeks)
    area, hall = g.get("slab_length_m") * g.get("slab_width_m") / SQ_FT, next((n for n, r in g.layout.rooms.items() if r.purpose == "racks"), None)
    ground = {"building": area, "data hall": g.get(f"{hall}_area_m2") / SQ_FT if hall else 0.0,
              "yards": sum(r.dx * r.dy for r in model.plan.yards.values()) / SQ_FT if model.plan else 0.0}
    for name, price in costs.places.items():
        rows[name] = Row("Building and site", name, ground[name], "sq ft", ground[name] * price.price, source=price.source)
    found = list(rows.values()) + [Row("No price", kind, 0, "", 0.0, source="add it to catalog/costs.yaml") for kind in sorted(unpriced)]
    base = sum(r.cost for r in found)
    added, total = {}, base
    for name in ("small_items", "contractor", "design_fees", "contingency"):
        added[costs.settings[name].label] = total * used[name] / 100
        total += added[costs.settings[name].label]

    mw = g.get("it_load_kw") / 1000
    ready = used["design_months"] + used["shell_months"] + max(0.0, area / STEP_SQ_FT - 1) * used["shell_more"]
    last = max(found, key=lambda r: r.weeks)
    equipment = used["order_month"] + last.weeks / WEEKS_A_MONTH
    label = lambda name: costs.settings[name].label.split(",")[0]
    by_month = {label("rent"): used["rent"] * mw * 1000, label("overhead"): used["overhead"] * mw, label("penalties"): used["penalties"] * mw, label("electric_minimum"): used["electric_minimum"]}
    return Estimate(mw, found, added, total, max(ready, equipment) + used["install_months"] + used["test_months"], ready, equipment,
                    last.what, by_month, total * used["interest"] / 100 / 12, used)


def dollars(value):
    """$ as people say them: $1.23 million, $45,000."""
    return f"${value / 1e6:,.2f} million" if abs(value) >= 999500 else f"${value:,.0f}"


def cost_table(e):
    """The estimate as a Markdown table."""
    from workflow import table
    rows = [[r.group, r.what.capitalize(), f"{r.count:,.0f} {r.unit}".strip(), f"{r.bends:,.0f}" if r.bends >= 0.5 else "-", dollars(r.cost), f"{r.weeks:.0f} weeks" if r.weeks else "-", r.source]
            for r in sorted(e.rows, key=lambda r: (r.group, -r.cost))]
    rows += [["Added", label, "", "-", dollars(v), "-", ""] for label, v in e.added.items()] + [["**Total**", "", "", "", f"**{dollars(e.total)}**", "", ""]]
    return table(["Group", "What", "How much", "90s", "Cost", "To come", "Where the price is from"], rows)


def words(e, costs):
    """The estimate in a few sentences, as Markdown."""
    month = sum(e.by_month.values())
    lines = [f"**{dollars(e.total)}** to build, **{dollars(e.per_mw)} per MW**, and **{e.months:.0f} months** from the start of design to ready.",
             f"The building could take its equipment in month {e.ready:.0f}. The last of it, {e.waits_for}, comes in month {e.equipment:.0f}"
             + (f", so the project waits **{e.waiting:.0f} months**, worth **{dollars(e.delay)}** at {dollars(month)} a month ({', '.join(f'{k.lower()} {dollars(v)}' for k, v in e.by_month.items() if v) or 'nothing'})." if e.waiting > 0.05 else ", so nothing waits for it."),
             f"Loan interest would be up to {dollars(e.interest)} a month with all of it borrowed; that is apart from the above, as rent normally pays it.",
             f"A rough estimate to compare layouts, with prices as of {costs.as_of}, not a quote. Not counted: {'; '.join(costs.not_counted)}."]
    return "\n\n".join(lines)


def at_loads(project_name, loads, changed=None, prepare=None):
    """Estimates of one project at several loads, to see where the price or the time jumps: [(Estimate, problems, what more it took than the one before), ...].

    Args:
        project_name: Its folder in projects/; None for the sample.
        loads: In MW.
        changed: As for estimate().
        prepare: Called with each Graph before it is used, to put the studio's other settings in.
    """
    from coordination import Joined
    from engines import run
    from graph_engine import build_graph
    found, before, costs = [], None, load_costs()
    for mw in sorted(loads):
        g = build_graph(project=project_name)
        if prepare:
            prepare(g)
        g.set("it_load_kw", mw * 1000)
        g.project.given["it_load"] = mw * 1000
        model = Joined(run(g.project, g), g, g.project)
        units = Counter(i.type for i in model.items)
        more = ", ".join(f"{units[k] - before[k]:+d} {k}" for k in units if before is not None and units[k] != before[k])
        found.append((estimate(model, costs, changed), len(model.findings()) + len(g.violations()), more))
        before = units
    return found


def loads_table(found):
    """What at_loads() gives, as a Markdown table."""
    from workflow import table
    return table(["IT load", "To build", "Per MW", "Months", "Waiting for equipment costs", "Checks failed", "What was added"],
                 [[f"{e.mw:g} MW", dollars(e.total), dollars(e.per_mw), f"{e.months:.0f}", dollars(e.delay), wrong or "-", more or "-"] for e, wrong, more in found])


def main(argv):
    """Print an estimate, or one for each load given."""
    loads = [float(a) for a in argv if a.replace(".", "", 1).isdigit()]
    name = next((a for a in argv if not a.replace(".", "", 1).isdigit()), None)
    if loads:
        print(loads_table(at_loads(name, loads)))
        return
    from coordination import Joined
    from engines import run
    from graph_engine import build_graph
    g, costs = build_graph(project=name), load_costs()
    e = estimate(Joined(run(g.project, g), g, g.project), costs)
    print(words(e, costs) + "\n\n" + cost_table(e))


if __name__ == "__main__":
    main(sys.argv[1:])
