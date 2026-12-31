"""The disciplines' engines: each reads one file of inputs from the platform and gives back its own design.

These are simplified stand-ins, not for design. A real engine takes a stand-in's place by sending its
own file in the same form: see "A discipline's design" in CLAUDE.md.
"""
import yaml

from coordination import read_design
from engines import electrical, mechanical
from workflow import Workflow, plain

ENGINES = {"mechanical": mechanical.design, "electrical": electrical.design}          # {discipline: a function of its inputs giving its design, both as plain data}
ROUNDS = 6                                           # engines that read each other run again until nothing changes


def design_text(data):
    """A design as the YAML file a discipline sends."""
    head = f"# {data['source']}. Lengths are in m, weights in kg, power and cooling in kW.\n"
    return head + yaml.safe_dump(plain(data), sort_keys=False, allow_unicode=True)


def _made(discipline, inputs):
    """An engine's design; when it can't make one, an empty design that says why, so the others can go on."""
    try:
        return ENGINES[discipline](inputs)
    except ValueError as e:
        return {"discipline": discipline, "source": f"{discipline.capitalize()} stand-in engine: simplified, not for design", "made_from": inputs["version"],
                "problems": [str(e)[:400]]}


def run(project, g, sent=()):
    """Run the stand-ins for every discipline that hasn't sent a design of its own.

    Args:
        project: The project.Project.
        g: The building's Graph.
        sent: Design objects that have arrived.

    Returns:
        Every design, the sent ones first: [Design, ...]. A stand-in that can't start yet gives none.

    Raises:
        ValueError: If the engines never settle.
    """
    sent, made = list(sent), {}
    turns = [d for d in project.template.order() if d in ENGINES and d not in {s.discipline for s in sent}]
    for _ in range(ROUNDS):
        before = {d: m.model_dump() for d, m in made.items()}
        for d in turns:
            work = Workflow(project, [*sent, *(m for k, m in made.items() if k != d)], g)
            if not work.waiting(d):
                made[d] = read_design(_made(d, work.inputs(d)), f"{d} stand-in", project.template)
        if {d: m.model_dump() for d, m in made.items()} == before:
            return [*sent, *made.values()]
    raise ValueError(f"the {' and '.join(turns)} engines keep changing each other's results")
