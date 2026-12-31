"""Windows: sizes from a catalog, placed in walls like doors.

catalog/windows.yaml lists the sizes there are to choose from, by type (W1, W2, ...), and
A project's windows.yaml says which wall each window is in, its type and its sill height.
Changing a type's size changes every window of that type. This module writes the formulas
those lists imply; the sizes and sills are the architect's.
"""
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from openings import listed_openings, opening_box, place_label, place_nodes, side_problem, side_rule
from rooms import TOLERANCE, Value, item_node, least, most
from units import to_internal

SECTION = "Windows"                                  # the report section that lists the nodes made here
NAME = r"^[a-z][a-z0-9_]*$"
TYPE = r"^[A-Za-z][A-Za-z0-9_]{0,19}$"
SILL = "default_window_sill_m"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class WindowSize(Strict):
    """One size in the catalog."""
    width: int | float | str                         # a number in metres, or "3 ft"; never a formula
    height: int | float | str
    source: str = ""                                 # when it isn't the catalog's own

    @model_validator(mode="after")
    def _lengths(self):
        """Both must be lengths, and more than nothing."""
        if min(to_internal(self.width, "m"), to_internal(self.height, "m")) <= 0:
            raise ValueError("a window needs a width and a height")
        return self


class WindowCatalog(Strict):
    """catalog/windows.yaml: the sizes to choose from, by type."""
    catalog: Literal["windows"]
    source: str = Field(min_length=1)
    sizes: dict[str, WindowSize]

    @model_validator(mode="after")
    def _types(self):
        """Types are short names, and differ by more than capitals."""
        import re
        for name in self.sizes:
            if not re.fullmatch(TYPE, name):
                raise ValueError(f"'{name}': a type is a letter, then letters, digits or underscores")
        if len({n.lower() for n in self.sizes}) != len(self.sizes):
            raise ValueError("two types differ only in capitals")
        return self


class Window(Strict):
    """A window in the wall between a room and an outside edge, or between two rooms."""
    between: tuple[str, str]
    type: str                                        # a type in the catalog, such as W1
    name: str | None = Field(default=None, pattern=NAME)   # needed when a wall has more than one
    sill: Value | None = None                        # floor to the opening's bottom; none: default_window_sill_m
    offset: Value | None = None                      # from the shared wall's near end; none: centred
    source: str = Field(min_length=1)
    assumption: str = ""


class Glazing:
    """The windows of a layout, checked against its rooms and the catalog.

    Attributes:
        layout: The rooms.Layout they belong to.
        windows: The Window entries, by node prefix ("window_kitchen_outside_x1").
        catalog: The WindowCatalog.
    """

    def __init__(self, layout, windows, catalog):
        """Check every place and type the list names.

        Raises:
            ValueError: Naming the entry that is wrong.
        """
        self.layout, self.catalog = layout, catalog
        self.windows = listed_openings(layout, "window", windows)
        for w in windows:
            if w.type not in catalog.sizes:
                a, b = w.between
                raise ValueError(f"windows: {a} to {b}: type '{w.type}' isn't in catalog/windows.yaml ({', '.join(catalog.sizes)})")

    def used(self):
        """The types in use, in catalog order: {type: how many windows}."""
        count = Counter(w.type for w in self.windows.values())
        return {t: count[t] for t in self.catalog.sizes if count[t]}


def window_nodes(glazing):
    """Every node the windows make, as keyword arguments for Graph.add().

    Each type T in use has window_type_<t>_width_m and _height_m; each window has its own
    _width_m, _height_m and _sill_m, and the nodes openings.place_nodes() makes.
    """
    made = []

    def node(name, value, units="", about=None):
        """Add one node: an input for a number, a calculation for a formula."""
        source, assumption = (about.source, getattr(about, "assumption", "")) if about else ("", "")
        made.append(item_node(name, value, units, source=source, assumption=assumption, schedule=SECTION))

    def check(name, rule, message, detail):
        """Add one pass/fail check."""
        made.append({"name": name, "formula": rule, "category": "check", "message": message, "detail": detail, "schedule": SECTION})

    for t in glazing.used():
        size = glazing.catalog.sizes[t]
        about = size if size.source else glazing.catalog
        node(f"window_type_{t.lower()}_width_m", size.width, "m", about)
        node(f"window_type_{t.lower()}_height_m", size.height, "m", about)
    for key, w in glazing.windows.items():
        node(f"{key}_width_m", f"window_type_{w.type.lower()}_width_m", "m")
        node(f"{key}_height_m", f"window_type_{w.type.lower()}_height_m", "m")
        node(f"{key}_sill_m", w.sill if w.sill is not None else SILL, "m", w)
        place_nodes(glazing.layout, key, w, node, sill=True)
    if glazing.windows:
        check("windows_join_ok", f"{most([f'{k}_gap_m' for k in glazing.windows])} <= {TOLERANCE}",
              "A window is between places that don't share a wall", _apart)
        check("windows_fit_ok", f"{least([f'{k}_spare_m' for k in glazing.windows])} >= -{TOLERANCE}",
              "A window doesn't fit in its wall", _too_big)
        check("windows_side_ok", side_rule(list(glazing.windows)), "A window is too close to a side wall", _crowded)
    return made


def window_label(g, key):
    """A window in words: "Kitchen to outside (x1 side)", with its name when it has one."""
    w = g.glazing.windows[key]
    a, b = (place_label(g.layout, p) for p in w.between)
    return f"{a} to {b}" + (f" ({w.name})" if w.name else "")


def window_boxes(g):
    """Every window as a box filling its wall, from its sill up."""
    return [box for key, w in (g.glazing.windows if g.glazing else {}).items()
            for box in opening_box(g, key, w, g.get(f"{key}_sill_m"))]


def _apart(g):
    """Which windows fail windows_join_ok."""
    return "; ".join(window_label(g, k) for k in g.glazing.windows if g.get(f"{k}_gap_m") > g.get(TOLERANCE))


def _too_big(g):
    """Which windows fail windows_fit_ok."""
    return "; ".join(window_label(g, k) for k in g.glazing.windows if g.get(f"{k}_spare_m") < -g.get(TOLERANCE))


def _crowded(g):
    """Which windows fail windows_side_ok, and by how much."""
    return "; ".join(f"{window_label(g, k)}, {side_problem(g, k)}" for k in g.glazing.windows if side_problem(g, k))


def windows_section(g):
    """The window schedule for the calculation package: only the types in use, then each window."""
    m, glazing = lambda name: g.shown(g.get(name), "m"), g.glazing
    lines = ["Types in use. catalog/windows.yaml has every size there is to choose from.", "",
             "| Type | Width | Height | How many | Source |", "| --- | --- | --- | --- | --- |"]
    for t, count in glazing.used().items():
        size = glazing.catalog.sizes[t]
        lines.append(f"| {t} | {m(f'window_type_{t.lower()}_width_m')} | {m(f'window_type_{t.lower()}_height_m')} | {count} "
                     f"| {size.source or glazing.catalog.source} |")
    lines += ["", "| Window | Type | Sill | Shared wall | From its near end | Assumption | Source |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for k, w in glazing.windows.items():
        lines.append(f"| {window_label(g, k)} | {w.type} | {m(f'{k}_sill_m')} | {m(f'{k}_wall_m')} | {m(f'{k}_offset_m')} "
                     f"| {w.assumption} | {w.source} |")
    return SECTION, lines
