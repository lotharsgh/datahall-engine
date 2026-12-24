import json
import anthropic
import os, re
from datetime import datetime 
import graph_engine
from units import to_internal


MODEL = "claude-haiku-5-5"
client = anthropic.Anthropic()
g = graph_engine.build_graph()
BASELINE = {n.name: n.value for n in g.nodes.values() if not n.formula}

SYSTEM = """You are a data hall design assistant working on a parametric engineering model.
Rules:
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
    {"name": "list_violations",
     "description": ("List every design check that currently fails, with its message, "
                     "the rule it checks and the input values that caused the failure. "
                     "Returns an empty list when all checks pass."),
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


def chat():
    messages = []                         # the whole conversation, kept across questions
    print("Data hall design agent. Type 'quit' to exit.")
    while True:
        q = input("\nyou> ").strip()
        if q.lower() in ("quit", "exit"):
            break
        if not q:
            continue
        messages.append({"role": "user", "content": q})

        while True:                       # the agent loop, same as agent.py
            reply = client.messages.create(model=MODEL, max_tokens=1500, system=SYSTEM,
                                           tools=tools, messages=messages)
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
    chat()