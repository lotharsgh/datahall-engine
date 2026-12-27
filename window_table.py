"""The studio's window schedule: rows a person edits, turned into windows and sizes the engine checks.

Like door_table.py, whose reading of cells it shares: a cell takes a plain measurement,
never a formula, because formulas run as code and the studio is public.
"""
from pydantic import ValidationError

from door_table import MOST_DOORS, _cell, measurement, places
from openings import in_wall
from rooms import SIDES
from schedule_file import written
from units import to_internal
from windows import Window, WindowCatalog, WindowSize

NEAR = "From wall's near end"
COLUMNS = ["Room", "Other side", "Type", "Sill", NEAR, "Name", "Source", "Assumption"]
SIZE_COLUMNS = ["Type", "Width", "Height", "Source"]


def window_rows(windows, layout):
    """The windows as table rows: dicts with COLUMNS as keys, values as the file writes them."""
    text = {name: label for label, name in places(layout).items()}
    return [dict(zip(COLUMNS, [text[w.between[0]], text[w.between[1]], w.type, written(w.sill), written(w.offset),
                               w.name or "", w.source, w.assumption])) for w in windows]


def size_rows(catalog):
    """The catalog's sizes as table rows."""
    return [dict(zip(SIZE_COLUMNS, [t, written(s.width), written(s.height), s.source])) for t, s in catalog.sizes.items()]


def _problem(e):
    """The first thing pydantic found wrong, in few words."""
    first = e.errors()[0]
    where = ".".join(str(p) for p in first["loc"])
    return f"{where}: {first['msg']}" if where else first["msg"].removeprefix("Value error, ")


def catalog_from_rows(rows, catalog):
    """Read the edited sizes back into a catalog.

    Args:
        rows: Dicts with SIZE_COLUMNS as keys.
        catalog: The WindowCatalog the table started from.

    Raises:
        ValueError: Naming the type and what is wrong with it.
    """
    sizes = {}
    for row in rows:
        name = _cell(row, "Type")
        try:
            if name in sizes:
                raise ValueError("there is already a size with this name")
            sizes[name] = WindowSize(width=measurement(_cell(row, "Width")), height=measurement(_cell(row, "Height")),
                                     source=_cell(row, "Source"))
        except ValidationError as e:
            raise ValueError(f"window size {name}: {_problem(e)}") from e
        except ValueError as e:
            raise ValueError(f"window size {name}: {e}") from e
    try:
        return WindowCatalog(catalog=catalog.catalog, source=catalog.source, sizes=sizes)
    except ValidationError as e:
        raise ValueError(f"window sizes: {_problem(e)}") from e


def windows_from_rows(rows, layout, listed, catalog):
    """Read the edited table back into windows.

    Args:
        rows: Dicts with COLUMNS as keys, as the table gives them.
        layout: The rooms a window can be in the wall of.
        listed: The file's own windows: a formula already in use there is kept, never a new one.
        catalog: The WindowCatalog to take types from.

    Returns:
        (windows, waiting): a list of Window, and the numbers of rows missing a room, the
        other side or a type, which are left out.

    Raises:
        ValueError: Naming the row and what is wrong with it.
    """
    if len(rows) > MOST_DOORS:
        raise ValueError(f"the table takes at most {MOST_DOORS} windows")
    known, formulas = places(layout), {v for w in listed for v in (w.sill, w.offset) if isinstance(v, str)}
    windows, waiting, needed = [], [], ("Room", "Other side", "Type")
    for i, row in enumerate(rows, 1):
        if not all(_cell(row, c) for c in needed):
            waiting.append(i)
            continue
        try:
            for c in needed[:2]:
                if _cell(row, c) not in known:
                    raise ValueError(f"'{_cell(row, c)[:40]}' is not a room or an outside edge")
            if _cell(row, "Type") not in catalog.sizes:
                raise ValueError(f"there is no size '{_cell(row, 'Type')[:40]}'; add it to the sizes or pick another")
            lengths = {f: text if text in formulas else measurement(text)
                       for f, text in (("sill", _cell(row, "Sill")), ("offset", _cell(row, NEAR))) if text}
            windows.append(Window(between=(known[_cell(row, "Room")], known[_cell(row, "Other side")]), type=_cell(row, "Type"),
                                  name=_cell(row, "Name") or None, source=_cell(row, "Source") or "studio table, not confirmed",
                                  assumption=_cell(row, "Assumption"), **lengths))
        except ValidationError as e:
            raise ValueError(f"window table, row {i}: {_problem(e)}") from e
        except ValueError as e:
            raise ValueError(f"window table, row {i}: {e}") from e
    return windows, waiting


def fitting(catalog, wide, tall):
    """The types that fit a wall, smallest first: [type, ...].

    Args:
        catalog: The WindowCatalog.
        wide: The longest stretch a window may fill, in m.
        tall: The lower room's height, in m.
    """
    size = {t: (to_internal(s.width, "m"), to_internal(s.height, "m")) for t, s in catalog.sizes.items()}
    return sorted((t for t, (w, h) in size.items() if w <= wide + 1e-3 and h <= tall + 1e-3), key=lambda t: size[t])


def next_type(taken):
    """The first name in W1, W2, W3, ... not among `taken` (in lower case)."""
    return next(f"W{n}" for n in range(1, len(taken) + 2) if f"w{n}" not in taken)


def free_stretches(g, a, b, wall, bottom, height, skip=None, margin=0):
    """Where a shared wall is clear for an opening of this height at this sill: [(from, to), ...] in m from the near end.

    Args:
        g: The design graph as it stands.
        a, b: The two places.
        wall: The shared wall's length, in m.
        bottom, height: The new opening's sill and height, in m.
        skip: The prefix of an opening to leave out, such as the one being edited.
        margin: How far the opening must stay from both ends of the wall, in m.
    """
    taken = sorted((o, o + w) for _, o, w, low, tall in in_wall(g, a, b, skip) if low < bottom + height - 1e-3 and bottom < low + tall - 1e-3)
    free, at = [], margin
    for start, end in taken:
        if min(start, wall - margin) > at + 1e-3:
            free.append((at, min(start, wall - margin)))
        at = max(at, end)
    return free + [(at, wall - margin)] * (wall - margin > at + 1e-3)


def rooms_first(near):
    """The places a window's Room list offers: rooms only, since an outside edge is always the other side."""
    edges = {f"Outside ({side[-2:]} side)" for side in SIDES}
    return [p for p in near if p not in edges]
