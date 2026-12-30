"""The raised concrete pads that equipment stands on inside, worked out from the equipment.

An engineer lifts equipment off the floor by the pad's height; a pad goes under anything that stands that low.
It reaches a little past the equipment, stops at the room's walls, and neighbors share one.
"""
from dataclasses import dataclass

from site_plan import Rect

HIGHEST = 0.3                                        # m: equipment that stands higher than this off the floor hangs or has a frame, not a pad
MOSTLY = 1.25                                        # a shared pad may take this many times the floor of the ones it replaces
TOUCH = 1e-3


@dataclass(frozen=True)
class Pad:
    """One pad."""
    id: str
    room: str
    area: Rect
    high: float                                      # m
    under: tuple                                     # the ids of what stands on it


def _round(a, b):
    """The rectangle round two others."""
    x, y = min(a.x, b.x), min(a.y, b.y)
    return Rect(x, y, max(a.x + a.dx, b.x + b.dx) - x, max(a.y + a.dy, b.y + b.dy) - y)


def pads(standing, rooms, edge, join):
    """The pads for equipment inside: [Pad, ...].

    Args:
        standing: [(id, room, Rect, how high it stands above the floor in m), ...].
        rooms: {room: Rect}.
        edge: How far a pad reaches past its equipment, in m.
        join: Pads with less than this between them become one, in m.
    """
    found = []                                       # [[room, area, high, ids], ...]
    for key, room, r, high in standing:
        if room not in rooms or not TOUCH < high <= HIGHEST:
            continue
        w = rooms[room]
        x, y = max(r.x - edge, min(w.x, r.x)), max(r.y - edge, min(w.y, r.y))
        far_x, far_y = min(r.x + r.dx + edge, max(w.x + w.dx, r.x + r.dx)), min(r.y + r.dy + edge, max(w.y + w.dy, r.y + r.dy))
        found.append([room, Rect(x, y, far_x - x, far_y - y), high, [key]])
    again = True
    while again:
        again = False
        for i, a in enumerate(found):
            for b in found[i + 1:]:
                both = _round(a[1], b[1])
                if a[0] == b[0] and abs(a[2] - b[2]) < TOUCH and -a[1].overlap(b[1]) < join \
                        and both.dx * both.dy <= MOSTLY * (a[1].dx * a[1].dy + b[1].dx * b[1].dy):
                    a[1], a[3], again = both, a[3] + b[3], True
                    found.remove(b)
                    break
            if again:
                break
    return [Pad(f"PAD-{n}", room, area, high, tuple(ids)) for n, (room, area, high, ids) in enumerate(found, 1)]
