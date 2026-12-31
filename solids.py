"""Solid shapes and the space between them: boxes, and pipes or ducts along a path.

Only geometry here: plain numbers in metres. A solid is a box in any direction, or a line with a
radius for a round pipe. gap() is exact for two solids that are apart. For two that overlap it
is minus the shortest move that would separate them.
"""
import math
from dataclasses import dataclass
from functools import cached_property
from itertools import product

TINY = 1e-9


def _add(p, q, k=1.0):
    return tuple(a + k * b for a, b in zip(p, q))


def _dot(p, q):
    return sum(a * b for a, b in zip(p, q))


def _cross(p, q):
    return (p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0])


def _unit(p):
    long = math.sqrt(_dot(p, p))
    return tuple(a / long for a in p) if long > TINY else None


@dataclass(frozen=True)
class Solid:
    """A centre, up to three (direction, half size) pairs at right angles, and a radius round all of it."""
    centre: tuple
    sides: tuple                                     # ((unit vector, half size), ...): three for a box, one for a pipe
    radius: float = 0.0

    def corners(self):
        """The corner points: 8 for a box, 2 for a pipe's centreline."""
        found = []
        for signs in product((-1, 1), repeat=len(self.sides)):
            p = self.centre
            for s, (way, half) in zip(signs, self.sides):
                p = _add(p, way, s * half)
            found.append(p)
        return found

    def edges(self):
        """The straight edges, as pairs of points: 12 for a box, 1 for a pipe."""
        points, n = self.corners(), len(self.sides)
        return [(points[i], points[i | (1 << b)]) for b in range(n) for i in range(len(points)) if not i & (1 << b)]

    def bounds(self):
        """The upright box round it: ((low x, y, z), (high x, y, z)). Worked out once: the checks ask for it thousands of times."""
        return self._bounds

    @cached_property
    def _bounds(self):
        points = self.corners()
        return (tuple(min(p[i] for p in points) - self.radius for i in range(3)),
                tuple(max(p[i] for p in points) + self.radius for i in range(3)))


def box(x, y, z, dx, dy, dz):
    """An upright box from its low corner and its size, as the viewer's boxes are written."""
    return Solid((x + dx / 2, y + dy / 2, z + dz / 2),
                 (((1.0, 0.0, 0.0), dx / 2), ((0.0, 1.0, 0.0), dy / 2), ((0.0, 0.0, 1.0), dz / 2)))


def pipe(p, q, diameter):
    """A round pipe between two points on its centreline."""
    return Solid(tuple((a + b) / 2 for a, b in zip(p, q)), ((_unit(_add(q, p, -1)), math.dist(p, q) / 2),), diameter / 2)


def duct(p, q, width, height, before=0.0, after=0.0, turned=None):
    """A rectangular duct between two points on its centreline, made longer at either end to fill a bend.

    `turned` is the way the level leg beside a straight-up one runs: the bend keeps the duct's width across it.
    """
    way = _unit(_add(q, p, -1))
    p, q = _add(p, way, -before), _add(q, way, after)
    side = _unit(_cross((0.0, 0.0, 1.0), way)) or (_unit(_cross((0.0, 0.0, 1.0), turned)) if turned else None) or (1.0, 0.0, 0.0)      # straight up on its own: its width is along x
    return Solid(tuple((a + b) / 2 for a, b in zip(p, q)),
                 ((way, math.dist(p, q) / 2), (side, width / 2), (_cross(way, side), height / 2)))


def _reach(solid, way):
    """How far a solid's straight parts reach from its centre in one direction."""
    return sum(half * abs(_dot(side, way)) for side, half in solid.sides)


def _overlap(a, b):
    """How deep two solids' straight parts are in each other, or None when some direction separates them."""
    ways = [w for s in (a, b) if len(s.sides) == 3 for w, _ in s.sides]
    ways += [c for u, _ in a.sides for v, _ in b.sides if (c := _unit(_cross(u, v)))]
    between, best = _add(b.centre, a.centre, -1), math.inf
    for way in ways:
        depth = _reach(a, way) + _reach(b, way) - abs(_dot(between, way))
        if depth <= 0:
            return None
        best = min(best, depth)
    return best if ways else None


def _point_to(p, solid):
    """The distance from a point to a solid's straight parts."""
    left = _add(p, solid.centre, -1)
    for way, half in solid.sides:
        left = _add(left, way, -max(-half, min(half, _dot(left, way))))
    return math.sqrt(_dot(left, left))


def _edge_to_edge(p0, p1, q0, q1):
    """The distance between two line segments."""
    u, v, w = _add(p1, p0, -1), _add(q1, q0, -1), _add(p0, q0, -1)
    a, b, c, d, e = _dot(u, u), _dot(u, v), _dot(v, v), _dot(u, w), _dot(v, w)
    clamp = lambda t: max(0.0, min(1.0, t))
    square = a * c - b * b
    s = clamp((b * e - c * d) / square) if square > TINY * a * c else 0.0
    t = clamp((b * s + e) / c)
    s = clamp((b * t - d) / a)
    return math.dist(_add(p0, u, s), _add(q0, v, t))


def gap(a, b):
    """The space between two solids in metres; negative when they overlap, by how far one must move to clear."""
    around = a.radius + b.radius
    depth = _overlap(a, b)
    if depth is not None and len(a.sides) + len(b.sides) > 2:            # two centrelines have no depth, only a distance
        return -depth - around
    apart = min([_edge_to_edge(*e, *f) for e in a.edges() for f in b.edges()]
                + [_point_to(p, b) for p in a.corners()] + [_point_to(p, a) for p in b.corners()])
    return apart - around


def near(a, b, reach=0.0):
    """False when the boxes round two solids are more than `reach` apart: a quick test before gap()."""
    (low_a, high_a), (low_b, high_b) = a.bounds(), b.bounds()
    return all(low_a[i] - reach <= high_b[i] and low_b[i] - reach <= high_a[i] for i in range(3))


def meeting(a, b):
    """Roughly where two solids meet or come closest: the middle of what the boxes round them share."""
    (low_a, high_a), (low_b, high_b) = a.bounds(), b.bounds()
    return tuple((max(low_a[i], low_b[i]) + min(high_a[i], high_b[i])) / 2 for i in range(3))
