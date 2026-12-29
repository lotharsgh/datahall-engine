"""The marks drawn on top of equipment, so its kind shows at a glance in plan and in 3D.

Each is a list of line segments (x0, y0, z0, x1, y1, z1) on the top of the unit's box: fans on a chiller
or a dry cooler, a circle with a triangle on a pump, a circle with a G on a generator, and two rings on a
transformer, as one-line diagrams and flow diagrams show them. They say what a unit is, not how it's built.
"""
import math

NAME_SHARE = 0.35                                    # of a unit's length, kept clear for its name


def _arc(x, y, r, z, start=0.0, end=360.0, steps=20):
    """Part of a circle, from one angle to another in degrees."""
    at = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
    points = [(x + r * math.cos(a), y + r * math.sin(a), z) for a in at]
    return [(*p, *q) for p, q in zip(points, points[1:])]


def _split(box):
    """A box's top in two: (name end, symbol end), each (x, y, dx, dy), along its longer side."""
    x, y, _, dx, dy, _ = box
    if dx >= dy:
        return (x, y, dx * NAME_SHARE, dy), (x + dx * NAME_SHARE, y, dx * (1 - NAME_SHARE), dy)
    return (x, y, dx, dy * NAME_SHARE), (x, y + dy * NAME_SHARE, dx, dy * (1 - NAME_SHARE))


def fans(area, z):
    """Two rows of fans, each a ring with three blades."""
    x, y, dx, dy = area
    cell = min(dx, dy) / 2
    across, along = max(1, round(dx / cell)), max(1, round(dy / cell))
    lines = []
    for i in range(across):
        for j in range(along):
            cx, cy, r = x + (i + 0.5) * dx / across, y + (j + 0.5) * dy / along, 0.42 * min(dx / across, dy / along)
            lines += _arc(cx, cy, r, z, steps=12)
            lines += [(cx, cy, z, cx + r * math.cos(a), cy + r * math.sin(a), z) for a in (0.5, 0.5 + 2 * math.pi / 3, 0.5 + 4 * math.pi / 3)]
    return lines


def pump(area, z):
    """A ring with a triangle in it, pointing the way the water goes."""
    x, y, dx, dy = area
    cx, cy, r = x + dx / 2, y + dy / 2, 0.45 * min(dx, dy)
    corners = [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in (math.pi / 2, math.pi / 2 + 2 * math.pi / 3, math.pi / 2 + 4 * math.pi / 3)]
    return _arc(cx, cy, r, z) + [(*p, z, *q, z) for p, q in zip(corners, corners[1:] + corners[:1])]


def generator(area, z):
    """A ring with a G in it, upright in the studio's plan view."""
    x, y, dx, dy = area
    cx, cy, r = x + dx / 2, y + dy / 2, 0.45 * min(dx, dy)
    g = 0.55 * r                                     # in plan, screen-right is +y and screen-up is -x
    turn = lambda right, up: (cx - up, cy + right, z)
    points = [turn(g * math.cos(math.radians(a)), g * math.sin(math.radians(a))) for a in range(45, 361, 15)] + [turn(0.2 * g, 0.0)]
    return _arc(cx, cy, r, z) + [(*p, *q) for p, q in zip(points, points[1:])]


def transformer(area, z):
    """Two rings that overlap."""
    x, y, dx, dy = area
    cx, cy, r = x + dx / 2, y + dy / 2, min(0.45 * min(dx, dy), 0.28 * max(dx, dy))
    ox, oy = (0.6 * r, 0.0) if dx >= dy else (0.0, 0.6 * r)
    return _arc(cx - ox, cy - oy, r, z) + _arc(cx + ox, cy + oy, r, z)


SYMBOLS = {"fans": fans, "pump": pump, "generator": generator, "transformer": transformer}


def symbol(kind, box):
    """A symbol's line segments, on top of a unit's box (x0, y0, z0, dx, dy, dz)."""
    return SYMBOLS[kind](_split(box)[1], box[2] + box[5] + 0.03)


def name_box(box):
    """The end of a unit's top where its name goes, as a box."""
    x, y, dx, dy = _split(box)[0]
    return x, y, box[2], dx, dy, box[5]
