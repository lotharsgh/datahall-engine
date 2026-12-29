"""Room and yard sizes as a table people can change: read from the files, applied to a design, and saved back.

Only lengths someone typed are changed, and only as measurements such as "24 ft", never as formulas. A size the
rule file works out from others (the data hall's, a corridor's) is shown but can't be typed over.
"""
import re

import yaml

from door_table import measurement
from units import to_internal

FIELDS = {"Length": "length", "Width": "width"}
MOST = 300.0                                         # m: longer than any room or yard, so a slip of the keys can't draw a mile of building
SIZE = re.compile(r"(.*\S)\s+([^\d\s]+)")            # "24 ft" as its number and its unit


def metres(text):
    """A typed length in m.

    Raises:
        ValueError: If it isn't a length, or no room could be that long.
    """
    number, unit = SIZE.fullmatch(measurement(text)).groups()
    value = to_internal(f"{number} {unit}", "m")
    if not 0 < value <= MOST:
        raise ValueError(f"'{text}' has to be more than 0 and at most {MOST:g} m")
    return value


def size_rows(g, files):
    """The table: a dict for each room and yard.

    Args:
        g: The Graph the files give.
        files: {list: its entries as the file has them}, for "rooms" and "yards", as listed() reads them.

    Returns:
        [{"list", "name", "Place", "Length", "Width"}, ...]. A length is the file's own text, or None for one it works out.
    """
    rows = []
    for name, places in (("rooms", g.layout.rooms.values()), ("yards", g.site.yards if g.site else [])):
        for p in places:
            typed = {label: _typed(files[name][p.name][field]) for label, field in FIELDS.items()}
            rows.append({"list": name, "name": p.name, "Place": p.label} | typed)
    return rows


def _typed(value):
    """A size as the file has it when it is a plain measurement; None for a formula."""
    text = f"{value:g} m" if isinstance(value, (int, float)) else str(value)
    try:
        metres(text)
    except ValueError:
        return None
    return text


def listed(path, name):
    """One list of a file, by name: {entry's name: the entry as written}; {} when the file or the list isn't there."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {e["name"]: e for e in data.get(name) or []}


def changes(rows, before):
    """What was typed over: {(list, name): {field: "24 ft"}}.

    Raises:
        ValueError: Naming the place and what is wrong with it.
    """
    found = {}
    for row, was in zip(rows, before):
        for label, field in FIELDS.items():
            if was[label] is None or row[label] == was[label]:
                continue
            try:
                metres(row[label])
            except ValueError as e:
                raise ValueError(f"{row['Place']}, {label.lower()}: {e}") from None
            found.setdefault((row["list"], row["name"]), {})[field] = measurement(row[label])
    return found


def resize(g, changed):
    """Put changed sizes into a design: rooms through their nodes, yards in its site layout."""
    for (kind, name), new in changed.items():
        if kind == "rooms":
            for field, text in new.items():
                g.set(f"{name}_{field}_m", metres(text))
    if g.site:
        yards = [y.model_copy(update={f: metres(t) for f, t in changed.get(("yards", y.name), {}).items()}) for y in g.site.yards]
        g.site = g.site.model_copy(update={"yards": yards})
    return g


def update_sizes(text, name, changed):
    """A file's text with only these sizes changed; every other character stays.

    Args:
        text: The file's text.
        name: The list, "rooms" or "yards".
        changed: As changes() gives it; entries of other lists are left alone.

    Raises:
        ValueError: If an entry isn't there, or the result doesn't read back as meant (nothing should be saved then).
    """
    text = text.replace("\r\n", "\n")
    wanted = yaml.safe_load(text)
    block = next((v for k, v in yaml.compose(text, Loader=yaml.SafeLoader).value if k.value == name), None)
    entries = {f["name"].value: f for f in ({k.value: v for k, v in e.value} for e in (block.value if block else []))}
    edits = []
    for (kind, entry), new in changed.items():
        if kind != name:
            continue
        for field, size in new.items():
            if field not in entries.get(entry, {}):
                raise ValueError(f"the file has no {field} for {entry}")
            node = entries[entry][field]
            edits.append((node.start_mark.index, node.end_mark.index, size))
            next(e for e in wanted[name] if e["name"] == entry)[field] = size
    for start, end, size in sorted(edits, reverse=True):
        text = text[:start] + size + text[end:]
    if yaml.safe_load(text) != wanted:
        raise ValueError("the updated file doesn't read back the same, so nothing was changed")
    return text
