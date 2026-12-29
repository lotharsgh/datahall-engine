"""The disciplines' engines: each reads what others have sent and gives back its own design.

These are simplified stand-ins, not for design. A real engine takes a stand-in's place by sending its
own file in the same form: see "A discipline's design" in CLAUDE.md.
"""
import yaml

from engines import mechanical

ENGINES = {"mechanical": mechanical.design}          # {discipline: a function of (g, workflow) giving its design as plain data}
ROUNDS = 6                                           # engines that read each other run again until nothing changes


def design_text(data):
    """A design as the YAML file a discipline sends, its numbers to a tenth of a millimeter."""
    def plain(x):
        """Fresh lists and dicts, so the file repeats a value and never points back to it."""
        if isinstance(x, dict):
            return {k: plain(v) for k, v in x.items()}
        if isinstance(x, list):
            return [plain(v) for v in x]
        return round(x, 4) if isinstance(x, float) else x
    head = f"# {data['source']}. Lengths are in m, weights in kg, power and cooling in kW.\n"
    return head + yaml.safe_dump(plain(data), sort_keys=False, allow_unicode=True)


def run(project, g, sent=()):
    """Run the stand-ins for every discipline that hasn't sent a design of its own.

    Args:
        project: The project.Project.
        g: The building's Graph.
        sent: Design objects that have arrived.

    Returns:
        Every design, the sent ones first: [Design, ...]. A stand-in that can't start yet gives none.

    Raises:
        ValueError: If the engines never settle, or one can't make a design.
    """
    from coordination import read_design             # imported here: coordination is the platform, engines plug into it
    from workflow import Workflow
    sent, made = list(sent), {}
    turns = [d for d in project.template.order() if d in ENGINES and d not in {s.discipline for s in sent}]
    for _ in range(ROUNDS):
        before = {d: m.model_dump() for d, m in made.items()}
        for d in turns:
            work = Workflow(project, [*sent, *(m for k, m in made.items() if k != d)], g)
            if not work.waiting(d):
                made[d] = read_design(ENGINES[d](g, work), f"{d} stand-in", project.template)
        if {d: m.model_dump() for d, m in made.items()} == before:
            return [*sent, *made.values()]
    raise ValueError(f"the {' and '.join(turns)} engines keep changing each other's results")
