"""The studio's door table: rows a person edits, turned into doors the engine checks.

One row per door, in the words the drawing uses. The studio is public and formulas run
as code, so a cell takes a plain measurement ("3 ft", "90 in", 7'-6") and nothing else; a
formula already in the rule file is kept as long as nobody retypes it. app.py draws the
table; everything it needs to decide is here.
"""
import re
from html import escape
from pathlib import Path

import yaml
from pydantic import ValidationError

from doors import Door
from graph_engine import room_gap, shared_wall, wall_axis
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
        {place: {place next to it: (widest door in m, tallest door in m, near end)}}, both
        ways round, by the names places() gives them. The near end is "left" or "top": the
        end of the shared wall that offsets start from, as the plan view shows it.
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
                end = "left" if wall_axis(*pair) == 0 else "top"        # in plan, y runs right and x runs down
                found[text[a]][text[b]] = found[text[b]][text[a]] = (wall, tall, end)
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


def length_or_none(typed):
    """A typed length in m, or None while it is empty or can't be read."""
    try:
        return to_internal(measurement(typed or ""), "m")
    except ValueError:
        return None


def wall_sketch(wall, width, offset, end, shown):
    """A small picture of the shared wall, with the door in it and the distance from the near end.

    Args:
        wall: The shared wall's length, in m.
        width: The door's clear width, in m.
        offset: From the near end to the opening, in m; None for a centred door.
        end: The near end in the plan view, "left" or "top", from neighbours().
        shown: A function giving a length in m as display text.

    Returns:
        SVG text; "" when the door doesn't fit the wall.
    """
    start = (wall - width) / 2 if offset is None else offset
    if wall <= 0 or width <= 0 or start < 0 or start + width > wall + 1e-3:
        return ""
    left, scale = 20, 400 / wall
    a, b = left + start * scale, left + (start + width) * scale
    label = f"{shown(start)}{' (centred)' if offset is None else ''}"
    line = 'stroke="#808080" stroke-width="1"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="440" height="96" viewBox="0 0 440 96" font-family="sans-serif" '
            f'font-size="12" fill="#808080">'
            f'<rect x="{left}" y="40" width="400" height="12" fill="#B8B5AC"/>'
            f'<rect x="{a:.1f}" y="38" width="{b - a:.1f}" height="16" fill="#B5793A"/>'
            f'<line x1="{left}" y1="24" x2="{a:.1f}" y2="24" {line}/><line x1="{left}" y1="18" x2="{left}" y2="36" {line}/>'
            f'<line x1="{a:.1f}" y1="18" x2="{a:.1f}" y2="36" {line}/>'
            f'<text x="{left}" y="13">{escape(label)}</text>'
            f'<text x="{left}" y="72">near end ({end} in the plan view)</text>'
            f'<text x="420" y="72" text-anchor="end">far end</text>'
            f'<text x="{left}" y="90">shared wall {escape(shown(wall))}</text></svg>')


def table_rows(records):
    """The table's rows as plain values, so two states of the table can be compared: a cleared cell is always None."""
    return [{c: None if v is None or v != v else v for c, v in r.items()} for r in records]


def _written(v):
    """A length as the table shows it: the file's own text; a bare number is metres."""
    return "" if v is None else v if isinstance(v, str) else f"{v:g} m"


def rows_from_doors(access):
    """The doors as table rows: a list of dicts with COLUMNS as keys, values as the rule file writes them."""
    text = {name: label for label, name in places(access.layout).items()}
    rows = []
    for d in access.doors.values():
        rows.append(dict(zip(COLUMNS, [text[d.between[0]], text[d.between[1]], _written(d.width), _written(d.height),
                                       _written(d.offset), d.one_way, d.egress, d.name or "", d.source, d.assumption])))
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


def _entry(door):
    """One door as a schedule file writes it, on one line."""
    entry = door.model_dump(exclude_defaults=True) | {"between": list(door.between)}
    return yaml.safe_dump(entry, default_flow_style=True, sort_keys=False, allow_unicode=True, width=float("inf")).strip()


def _key(door):
    """What makes a door the same door after an edit: its name, or the two places it joins."""
    return door.name or door.between


def _as_written(door):
    """A door's fields with lengths as text, so 2 (metres) in the file equals "2 m" in the table."""
    lengths = {f: _written(getattr(door, f)) for f in ("width", "height", "offset")}
    return door.model_dump() | lengths


def _end(node):
    """Where an entry's own text ends: a block entry's end mark runs on into the blank lines and comments after it."""
    if isinstance(node, yaml.ScalarNode) or node.flow_style:
        return node.end_mark.index
    parts = [n for pair in node.value for n in pair] if isinstance(node, yaml.MappingNode) else node.value
    return max(_end(n) for n in parts)


def _comments(text, start, end):
    """The comments inside an entry. YAML's own tokens say what is text and what isn't, so a # in quotes is safe."""
    marks = [(t.start_mark.index, t.end_mark.index) for t in yaml.scan(text, Loader=yaml.SafeLoader)]
    found = []
    for (_, a), (b, _) in zip(marks, marks[1:]):
        if start <= a <= b <= end:
            found += [line[line.index("#"):].rstrip() for line in text[a:b].split("\n") if "#" in line]
    return found


def update_schedule(text, doors):
    """A door schedule file's text with its list brought up to date, and everything else left as it is.

    Doors that didn't change keep their lines to the character. An edited door is
    rewritten on one line and keeps its comments. A deleted door's lines go, with a
    comment on them; comments on lines of their own stay. New doors go at the end.

    Args:
        text: The file's text, with a `doors:` list.
        doors: The Door entries it should hold.

    Returns:
        The new text.

    Raises:
        ValueError: If the text has no doors list, or the result doesn't read back as
            these doors (nothing should be saved then).
    """
    text = text.replace("\r\n", "\n")
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    pairs = root.value if isinstance(root, yaml.MappingNode) else []
    key, listed = next(((k, v) for k, v in pairs if k.value == "doors"), (None, None))
    if not isinstance(listed, yaml.SequenceNode):
        raise ValueError("the schedule file has no doors: list")
    old = [Door.model_validate(d) for d in yaml.safe_load(text)["doors"]]
    wanted = {_key(d): d for d in doors}
    known = {_key(d) for d in old}
    lines_for = lambda some: "".join(f"  - {_entry(d)}\n" for d in some)
    lines = lines_for(d for d in doors if _key(d) not in known)
    edits = []                                       # (start, end, new text)
    if listed.flow_style:                            # doors: [] or doors: [{..}, {..}]
        edits.append((listed.start_mark.index, listed.end_mark.index, "\n" + lines_for(doors).rstrip("\n") if doors else "[]"))
    else:
        for node, was in zip(listed.value, old):
            start, end = node.start_mark.index, _end(node)
            now = wanted.get(_key(was))
            first = text.rfind("\n", 0, start) + 1     # the line it starts on, and the end of its last line
            last = text.find("\n", end) + 1 or len(text)
            if now is None:
                edits.append((first, last, ""))
            elif _as_written(now) != _as_written(was):
                inside = "".join(f"  {c}\n" for c in _comments(text, start, end))
                edits.append((first, end, f"{inside}{text[first:start]}{_entry(now)}"))
        if lines:                                    # after the last entry's line
            stop = text.find("\n", _end(listed.value[-1])) + 1
            edits.append((stop or len(text), stop or len(text), lines if stop else "\n" + lines))
        if not doors:                                # an empty list has to say so
            colon = key.end_mark.index + 1
            edits.append((colon, colon, " []"))
    for start, end, new in sorted(edits, key=lambda e: e[:2], reverse=True):
        text = text[:start] + new + text[end:]
    back = {_key(d): _as_written(d) for d in (Door.model_validate(e) for e in yaml.safe_load(text)["doors"])}
    if back != {k: _as_written(d) for k, d in wanted.items()} or len(wanted) != len(doors):
        raise ValueError("the updated file doesn't read back as these doors, so nothing was changed")
    return text


def save_schedule(path, doors):
    """Bring a door schedule file up to date with update_schedule(), keeping its line endings.

    Args:
        path: The file, such as schedules/doors.yaml.
        doors: The Door entries it should hold.

    Raises:
        ValueError: As update_schedule(); the file is then untouched.
    """
    path = Path(path)
    was = path.read_bytes().decode("utf-8")
    text = update_schedule(was, doors)
    path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in was else text).encode("utf-8"))


def saving_allowed(setting, host):
    """Whether this studio may write to the project's files: only when it is asked to, and only on this computer.

    Args:
        setting: The STUDIO_CAN_SAVE secret.
        host: The address in the visitor's browser, such as "localhost:8501".
    """
    return setting is True and (host or "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1")
