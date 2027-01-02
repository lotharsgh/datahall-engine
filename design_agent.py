"""An agent that answers questions about one project by using tools. It needs ANTHROPIC_API_KEY, and runs on your own PC only.

The model never touches the design. It asks for a tool, the loop in chat() runs it, and the answer goes back. So the agent
knows only what its tools return: with --blind it gets the tools it had before it could see what the engines draw, and
will say a design is sound while its racks have no power.

Run with:  python design_agent.py [project] [--blind]
"""
import json
import os, re
import sys
from datetime import datetime 
import graph_engine
from units import in_mw, to_internal


MODEL = "claude-haiku-5-5"
MOST_TOLD = 25                                       # failures given in full; the rest are only counted
g, BASELINE = None, {}


def open_project(name=None):
    """Load a project for the tools to work on; None for the sample."""
    global g, BASELINE
    g = graph_engine.build_graph(project=name)
    BASELINE = {n.name: n.value for n in g.nodes.values() if not n.formula}


SYSTEM = """You are a data hall design assistant working on a parametric engineering model.
Rules:
- A design works only when check_design gives no failures. Never say that one works, or fits,
  without calling it after the last change. Something not drawn is a failure.
- Say what is still to settle, apart from the failures.
- Only state numbers that a tool returned. Never estimate or calculate numbers yourself.
- For a what-if, call set_param once. Its result already lists every calculated value
  that changed (before and after) and those that didn't, so don't re-read them.
- Say which inputs you changed and what changed downstream.
- If the tools can't answer a question, say so.
- Quote values as their "shown" text (the user's display units, e.g. 8" or 115.7 psf),
  not the internal "value". Give set_param a value with its unit, e.g. "10 in" or "2600 lb";
  a bare number is taken in the internal unit (m, kg, kPa).
- Write scenario reports with short labels, max 5 words, e.g. '80 kW racks'"""

def name_schema(desc):
    return {"type": "object",
            "properties": {"name": {"type": "string", "description": desc}},
            "required": ["name"]}

tools = [
    {"name": "list_inputs",
     "description": "List all input parameters (things that can be changed) with value, units, category and source.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "list_calculations",
     "description": "List all calculated values with their current results, units and formulas.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "check_design",
     "description": ("Run every discipline's engine on the design as it is now and check the whole of it: "
                     "whether the racks have power and cooling, everything fits and is drawn, rooms and yards hold "
                     "what stands in them, and what the Master Plan asks for that isn't drawn. Returns the failures, what is "
                     "still to settle, the sizes of the rooms and yards, the equipment, the cost and the time. "
                     "The only tool that can say whether a design works. Takes a few seconds."),
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "list_violations",
     "description": ("List the checks in the rule files that fail, such as floor load and door sizes, with the rule and "
                     "the input values. It doesn't see the equipment, pipes or power: an empty list does NOT "
                     "mean the design works. Use check_design for that."),
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "set_param",
     "description": ("Change an input parameter. Returns every calculated value that "
                     "changed, with before and after values, plus a list of those unchanged. "
                     "Calculated values and constants cannot be set."),
     "input_schema": {"type": "object",
                      "properties": {"name": {"type": "string"},
                                     "value": {"type": ["number", "string"],
                                               "description": "a number in the node's units, or a value with its unit: '10 in', '2600 lb'"}},
                      "required": ["name", "value"]}},
    {"name": "get",
     "description": "Current value and units of any input or calculated node.",
     "input_schema": name_schema("node name")},
    {"name": "explain",
     "description": "How a value was derived: formula, inputs used, assumption and source.",
     "input_schema": name_schema("node name")},
    {"name": "write_report",
     "description": ("Write the calculation package for the current scenario to a new "
                     "Markdown file. Every call creates a new file; nothing is overwritten. "
                     "Returns the file name."),
     "input_schema": {"type": "object",
                      "properties": {"scenario": {"type": "string",
                                                  "description": "Short label, e.g. '80 kW, 1800 kg racks'"}},
                      "required": ["scenario"]}},
]


BLIND = {"list_violations": ("List every design check that currently fails, with its message, the rule it checks and the input values that caused the failure. "
                             "Returns an empty list when all checks pass.")}                  # what it was told before it had check_design


def offered(blind=False):
    """The system prompt and the tools the model gets; blind, as they were before check_design."""
    if not blind:
        return SYSTEM, tools
    rules = SYSTEM.split("- A design works only")[0] + "- Only state" + SYSTEM.split("- Only state", 1)[1]
    return rules, [t | {"description": BLIND.get(t["name"], t["description"])} for t in tools if t["name"] != "check_design"]


def check_design():
    """Run the engines and check everything, as plain data for the model."""
    from collections import Counter
    from coordination import Joined
    from cost import dollars, estimate
    from engines import run
    g.project.given["it_load"] = g.get("it_load_kw")
    try:
        model = Joined(run(g.project, g), g, g.project)
    except (ValueError, ArithmeticError) as e:
        return {"works": False, "failures": [f"the engines stopped: {e}"]}
    size = lambda a: f"{g.shown(a.dx, 'm')} (x) by {g.shown(a.dy, 'm')} (y)"
    failures = [f"{f.check}: {f.message}" for f in model.findings()] + [g.failure(n.name) for n in g.violations()] + (model.plan.problems() if model.plan else [])
    cost = estimate(model)
    return {"project": g.project.name, "compute": in_mw(g.get("it_load_kw")), "works": not failures, "failures": failures[:MOST_TOLD],
            "more_failures": max(0, len(failures) - MOST_TOLD), "still_to_settle": [f.message for f in model.to_settle()],
            "rooms": {model.rooms[n].label: size(a) for n, a in model.room_of.items() if model.rooms[n].purpose}, "yards": {n: size(a) for n, a in model.plan.yards.items()} if model.plan else {},
            "equipment": dict(Counter(i.type for i in model.items)), "to_build": dollars(cost.total), "per_MW": dollars(cost.per_mw), "months": round(cost.months)}


def unique_report_path(scenario):
    """reports/20261210-153045_80-kw-1800-kg-racks.md, never overwriting."""
    os.makedirs("reports", exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", scenario.lower()).strip("-")
    if len(slug) > 40:
        slug = slug[:40].rsplit("-", 1)[0]      # drop the partial last word
    slug = slug or "scenario"

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join("reports", f"{stamp}_{slug}.md")
    n = 2
    while os.path.exists(path):          # two reports in the same second
        path = os.path.join("reports", f"{stamp}_{slug}-{n}.md")
        n += 1
    return path


def run_tool(name, args):
    if name == "list_inputs":
        return [{"name": n.name, "value": n.value, "units": n.units, "shown": g.shown(n.value, n.units),
                 "category": n.category, "source": n.source}
                for n in g.nodes.values() if not n.formula]
    if name == "list_calculations":
        return [{"name": n.name, "value": g.get(n.name), "units": n.units,
                 "shown": g.shown(g.get(n.name), n.units), "formula": n.formula}
                for n in g.nodes.values() if n.formula]
    if name == "check_design":
        return check_design()
    if name == "list_violations":
        return [{"check": n.name, "message": g.failure(n.name), "rule": n.formula,
                 "values": n.inputs}
                for n in g.violations()]
    if name == "set_param":
        n = g.nodes.get(args["name"])
        if n is None:
            raise ValueError(f"no node named '{args['name']}'")
        if n.formula:
            raise ValueError(f"'{args['name']}' is calculated, not an input")
        if n.category == "constant":
            raise ValueError(f"'{args['name']}' is a physical constant and can't be changed")
        calcs = [m.name for m in g.nodes.values() if m.formula]
        before = {c: g.get(c) for c in calcs}

        old = n.value
        new = to_internal(args["value"], n.units)           # "10 in" -> 0.254 m; numbers pass through
        g.set(args["name"], new)
        after = {c: g.get(c) for c in calcs}
        changed = {c: {"before": g.shown(before[c], g.nodes[c].units),
                       "after": g.shown(after[c], g.nodes[c].units)}
                   for c in calcs if before[c] != after[c]}
        for c in changed:
            if g.nodes[c].category == "check" and not after[c]:
                changed[c]["message"] = g.failure(c)

        return {"input": args["name"], "old": g.shown(old, n.units), "new": g.shown(new, n.units),
                "changed": changed,
                "unchanged": {c: g.shown(after[c], g.nodes[c].units) for c in calcs if before[c] == after[c]}}

    if name == "get":
        n = g.nodes[args["name"]]
        return {"name": args["name"], "value": g.get(args["name"]), "units": n.units,
                "shown": g.shown(g.get(args["name"]), n.units)}
    
    if name == "explain":
        return g.explain(args["name"])
    
    if name == "write_report":
        changes = [(nm, BASELINE[nm], n.value, n.units)
                   for nm, n in g.nodes.items()
                   if not n.formula and n.value != BASELINE[nm]]
        path = unique_report_path(args["scenario"])
        g.report(path, title=f"Data hall calculation report: {args['scenario']}",
                 changes=changes)
        return {"written": path,
                "changes_from_baseline": [{"input": c[0], "baseline": g.shown(c[1], c[3]),
                                           "scenario": g.shown(c[2], c[3])} for c in changes]}
        
    raise ValueError(f"unknown tool: {name}")


def chat(blind=False):
    """Talk to the agent until told to quit."""
    import anthropic
    client, (system, offers) = anthropic.Anthropic(), offered(blind)
    messages = []                         # the whole conversation, kept across questions
    print(f"Data hall design agent, on {g.project.name}{', without check_design' if blind else ''}. Type 'quit' to exit.")
    while True:
        q = input("\nyou> ").strip()
        if q.lower() in ("quit", "exit"):
            break
        if not q:
            continue
        messages.append({"role": "user", "content": q})

        while True:                       # the agent loop, same as agent.py
            reply = client.messages.create(model=MODEL, max_tokens=1500, system=system,
                                           tools=offers, messages=messages)
            messages.append({"role": "assistant", "content": reply.content})
            if reply.stop_reason != "tool_use":
                print("\nagent> " + "".join(b.text for b in reply.content if b.type == "text"))
                break
            results = []
            for b in reply.content:
                if b.type == "tool_use":
                    print(f"  [tool] {b.name}({b.input})")
                    try:
                        out = run_tool(b.name, b.input)
                        text = out if isinstance(out, str) else json.dumps(out)
                        results.append({"type": "tool_result", "tool_use_id": b.id, "content": text})
                    except Exception as e:
                        results.append({"type": "tool_result", "tool_use_id": b.id,
                                        "content": f"{type(e).__name__}: {e}", "is_error": True})
            messages.append({"role": "user", "content": results})

if __name__ == "__main__":
    words = [a for a in sys.argv[1:] if a != "--blind"]
    try:
        open_project(words[0] if words else None)
    except ValueError as e:
        sys.exit(f"Stopped: {e}")
    chat("--blind" in sys.argv[1:])