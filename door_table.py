"""The studio's door table: rows a person edits, turned into doors the engine checks.

One row per door, in the words the drawing uses. The studio is public and formulas run
as code, so a cell takes a plain measurement ("3 ft", "90 in", 7'-6") and nothing else; a
formula already in the rule file is kept as long as nobody retypes it. app.py draws the
table; everything it needs to decide is here.
"""
import re

import yaml
from pydantic import ValidationError

from doors import Door
from graph_engine import room_gap, shared_wall
from rooms import SIDES, TOLERANCE, room_rect
from units import to_internal

COLUMNS = ["From", "To", "Width", "Height", "From wall's near end", "One way", "Way out", "Name", "Source", "Assumption"]
MOST_DOORS = 100                                     # a public page: keep one visitor from stalling it
UNITS = r"(ft|in|m|cm|mm)"
_NUMBER = r"\d{1,6}(?:\.\d{1,6})?"
_FRACTION = r"(?:(\d{1,6})\s+)?(\d{1,3})/(\d{1,3})"
# What the table's cells let a person type, checked in the browser as they leave the cell. It is
# measurement() as one pattern, plus an empty cell; a test keeps the two in step.
_N, _F, _IN, _FT = r"\d{1,6}(\.\d{1,6})?", r"(\d{1,6}\s+)?\d{1,3}/\d{1,3}", "[\"\u201d\u2033]", "['\u2019\u2032]"
LENGTH = (rf"^\s*({_N}\s*(ft|in|m|cm|mm|{_IN})|{_F}\s*(in|{_IN})"
          rf"|\d{{1,6}}\s*({_FT}|ft)(\s*-?\s*({_N}|{_F})\s*({_IN}|in))?)?\s*$")


def places(layout):
    """What a door can join: {text in the table: room name or outside edge}."""
    labels = [r.label for r in layout.rooms.values()]
    found = {r.label if labels.count(r.label) == 1 else f"{r.label} ({n})": n for n, r in layout.rooms.items()}
    return found | {f"Outside ({side[-2:]} side)": side for side in SIDES}


def _edge_rect(side, L, W):
    """An outside edge as a flat rectangle on the slab's edge, as room_gap() takes it."""
    return {"outside_x0": (0, 0, 0, W), "outside_x1": (L, 0, 0, W), "outside_y0": (0, 0, L, 0), "outside_y1": (0, W, L, 0)}[side]


def neighbours(g):
    """Which places share a wall in the design as it stands, and the biggest door that fits there.

    Args:
        g: The design graph, with rooms.

    Returns:
        {place: {place next to it: (widest door in m, tallest door in m)}}, both ways
        round, by the names places() gives them.
    """
    tol, text = g.get(TOLERANCE), {name: label for label, name in places(g.layout).items()}
    rects = {n: room_rect(g, n) for n in g.layout.rooms}
    rects |= {s: _edge_rect(s, g.get("slab_length_m"), g.get("slab_width_m")) for s in SIDES}
    names, found = list(rects), {label: {} for label in text.values()}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a in SIDES:                                         # two outside edges
                continue
            pair = (*rects[a], *rects[b])
            wall = shared_wall(*pair)
            if room_gap(*pair) - g.get(g.layout.wall(a, b)) <= tol and wall > tol:
                tall = min(g.get(f"{r}_height_m") for r in (a, b) if r not in SIDES)
                found[text[a]][text[b]] = found[text[b]][text[a]] = (wall, tall)
    return {place: near for place, near in found.items() if near}


def entry_problem(typed, most, shown):
    """What is wrong with a length as soon as it is typed; "" when it is fine or still empty.

    Args:
        typed: The text in the field.
        most: The largest length that fits, in m.
        shown: A function giving a length in m as display text.
    """
    if not typed or not typed.strip():
        return ""
    try:
        value = to_internal(measurement(typed), "m")
    except ValueError as e:
        return str(e)
    return f"at most {shown(most)} fits here" if value > most + 1e-3 else ""


def rows_from_doors(access):
    """The doors as table rows: a list of dicts with COLUMNS as keys, values as the rule file writes them."""
    text = {name: label for label, name in places(access.layout).items()}
    rows = []
    for d in access.doors.values():
        written = lambda v: "" if v is None else v if isinstance(v, str) else f"{v:g} m"   # a bare number is metres
        rows.append(dict(zip(COLUMNS, [text[d.between[0]], text[d.between[1]], written(d.width), written(d.height),
                                       written(d.offset), d.one_way, d.egress, d.name or "", d.source, d.assumption])))
    return rows


def measurement(text):
    """A typed length, as a value the rule files accept.

    Args:
        text: Such as "3 ft", "90 in", "0.9 m", "7 1/2 in", "7'-6\\"" or "7' 6 1/2\\"".

    Returns:
        A number and its unit, such as "90 in".

    Raises:
        ValueError: If it is anything else, a formula included.
    """
    text = text.strip().replace("\u2019", "'").replace("\u2032", "'").replace("\u201d", '"').replace("\u2033", '"')
    if re.fullmatch(rf"{_NUMBER}\s*{UNITS}", text):
        return re.sub(rf"\s*{UNITS}$", r" \1", text)
    part = re.fullmatch(rf"{_FRACTION}\s*(in|\")", text)
    feet = re.fullmatch(rf"(\d{{1,6}})\s*(?:'|ft)(?:\s*-?\s*(?:({_NUMBER})|{_FRACTION})\s*(?:\"|in))?", text)
    inches = re.fullmatch(rf"({_NUMBER})\s*\"", text)
    try:
        if inches:
            return f"{float(inches[1]):g} in"
        if part:
            return f"{int(part[1] or 0) + int(part[2]) / int(part[3]):.6g} in"
        if feet:
            extra = float(feet[2]) if feet[2] else int(feet[3] or 0) + int(feet[4]) / int(feet[5]) if feet[4] else 0
            return f"{int(feet[1]) * 12 + extra:.6g} in"
    except ZeroDivisionError:
        pass
    raise ValueError(f"can't read '{text[:40]}' as a length; write it like 3 ft, 90 in or 7'-6\"")


def _cell(row, column):
    """A cell's text; empty for None and for the NaN pandas puts in a cleared cell."""
    v = row.get(column)
    return "" if v is None or v != v else " ".join(str(v)[:300].replace("|", "/").split())


def _flag(row, column, default):
    """A checkbox; None when nobody has touched it."""
    v = row.get(column)
    return default if v is None or v != v or v == "" else bool(v)


def doors_from_rows(rows, access):
    """Read the edited table back into doors.

    Args:
        rows: Dicts with COLUMNS as keys, as the table gives them.
        access: The rule file's doors: the places a door can join, and the formulas already in use.

    Returns:
        (doors, waiting): a list of Door, and the numbers of rows missing From, To, Width
        or Height, which are left out.

    Raises:
        ValueError: Naming the row and what is wrong with it.
    """
    if len(rows) > MOST_DOORS:
        raise ValueError(f"the table takes at most {MOST_DOORS} doors")
    known = places(access.layout)
    formulas = {v for d in access.doors.values() for v in (d.width, d.height, d.offset) if isinstance(v, str)}
    doors, waiting = [], []
    for i, row in enumerate(rows, 1):
        if not all(_cell(row, c) for c in ("From", "To", "Width", "Height")):
            if any(_cell(row, c) for c in ("From", "To", "Width", "Height")):
                waiting.append(i)
            continue
        try:
            for c in ("From", "To"):
                if _cell(row, c) not in known:
                    raise ValueError(f"'{_cell(row, c)[:40]}' is not a room or an outside edge")
            size = {}
            for field, c in (("width", "Width"), ("height", "Height"), ("offset", "From wall's near end")):
                text = _cell(row, c)
                if text:                             # the rule file's own text is safe; anything typed must be a length
                    size[field] = text if text in formulas else measurement(text)
            doors.append(Door(between=(known[_cell(row, "From")], known[_cell(row, "To")]), name=_cell(row, "Name") or None,
                              one_way=_flag(row, "One way", False), egress=_flag(row, "Way out", True),
                              source=_cell(row, "Source") or "studio table, not confirmed",
                              assumption=_cell(row, "Assumption"), **size))
        except ValidationError as e:
            problem = e.errors()[0]
            raise ValueError(f"door table, row {i}: {problem['loc'][0]}: {problem['msg']}") from e
        except ValueError as e:
            raise ValueError(f"door table, row {i}: {e}") from e
    return doors, waiting


def new_row(cells):
    """A complete table row from the Add form's cells.

    Args:
        cells: Text and checkbox values by column; the form leaves some columns out.

    Returns:
        A dict with every column.

    Raises:
        ValueError: Naming the cells still empty.
    """
    empty = [c for c in ("From", "To", "Width", "Height") if not _cell(cells, c)]
    if empty:
        raise ValueError(f"Fill in {', '.join(empty)} first.")
    row = {c: _cell(cells, c) for c in COLUMNS}
    return row | {"One way": _flag(cells, "One way", False), "Way out": _flag(cells, "Way out", True)}


def doors_yaml(doors):
    """The doors as the `doors:` list of a rule file, ready to paste over the one that is there."""
    lines = ["# Doors from the studio's table. Replaces the doors: list in rules/architectural.yaml.", "doors:"]
    for d in doors:
        entry = d.model_dump(exclude_defaults=True)
        entry["between"] = list(d.between)
        text = yaml.safe_dump(entry, default_flow_style=True, sort_keys=False, allow_unicode=True, width=float("inf"))
        lines.append(f"  - {text.strip()}")
    return "\n".join(lines) + "\n"
