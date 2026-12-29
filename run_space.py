"""Where a pipe, duct bank or cable tray goes in the building: the floor it takes, and the walls and floors it passes through.

Worked out from its centerline, so it is the same for a path an engineer wrote and one the site layout gives.
"""
import math
from dataclasses import dataclass

from openings import opening_box
from site_plan import Rect

WALL = 1.0                                           # m: rooms no further apart than this along a run have just a wall between them
MOST_PIECES = 500                                    # that one leg is cut into


@dataclass(frozen=True)
class Opening:
    """A hole a run needs."""
    run: str
    through: str                                     # "wall", "floor" or "ceiling"
    start: str                                       # the room it leaves, or "outside", "space in no room", "below the floor" or "above the ceiling"
    end: str                                         # the room it goes into, or the same
    at: tuple                                        # the middle of the hole, in m


def pieces(points, wide, high):
    """A run as upright boxes: [(Rect, bottom, top), ...]. A leg that slants is cut into short ones, so its box isn't far too big."""
    found = []
    for p, q in zip(points, points[1:]):
        slants = sum(abs(a - b) > 1e-6 for a, b in zip(p, q)) > 1
        count = min(math.ceil(math.dist(p, q) / max(wide, 0.1)), MOST_PIECES) if slants else 1
        upright = math.dist(p[:2], q[:2]) < 1e-6
        for n in range(count):
            a, b = ([u + (v - u) * t / count for u, v in zip(p, q)] for t in (n, n + 1))
            low = [min(u, v) for u, v in zip(a, b)]
            half = 0.0 if upright else high / 2      # a riser ends where its centerline does
            found.append((Rect(low[0] - wide / 2, low[1] - wide / 2, abs(a[0] - b[0]) + wide, abs(a[1] - b[1]) + wide),
                          low[2] - half, max(a[2], b[2]) + half))
    return found


def _inside(p, q, low, high):
    """The part of a leg inside a box: (from, to, the axis it goes in by, the axis it leaves by), as shares of the leg; None when it misses."""
    first, last, enter, leave = 0.0, 1.0, None, None
    for axis in range(3):
        a, far = p[axis], q[axis] - p[axis]
        if abs(far) < 1e-9:
            if not low[axis] <= a <= high[axis]:
                return None
            continue
        near, away = sorted(((low[axis] - a) / far, (high[axis] - a) / far))
        if near > first:
            first, enter = near, axis
        if away < last:
            last, leave = away, axis
    return (first, last, enter, leave) if last - first > 1e-9 else None


def openings(g, key, points):
    """The holes one run needs, in the order it meets them: [Opening, ...]. One it goes through a doorway by isn't a hole.

    Args:
        g: The building's Graph.
        key: The run's id.
        points: Its centerline.
    """
    if g is None or not g.layout:
        return []
    boxes = {r: ([g.get(f"{r}_x_m"), g.get(f"{r}_y_m"), 0.0],
                 [g.get(f"{r}_x_m") + g.get(f"{r}_length_m"), g.get(f"{r}_y_m") + g.get(f"{r}_width_m"), g.get(f"{r}_height_m")])
             for r in g.layout.rooms}
    ends, stays = [0.0], []                          # how far along each leg ends; [[from, to, room, how in, how out], ...]
    for p, q in zip(points, points[1:]):
        so_far, long = ends[-1], math.dist(p, q)
        ends.append(so_far + long)
        for room, (low, high) in boxes.items():
            part = _inside(p, q, low, high)
            if not part:
                continue
            first, last, enter, leave = part
            up = q[2] > p[2]
            how = lambda axis, comes_in: None if axis is None else "wall" if axis < 2 else "floor" if up == comes_in else "ceiling"
            stays.append([so_far + first * long, so_far + last * long, room, how(enter, True), how(leave, False)])
    stays.sort()
    rooms = []                                       # one entry for each time it is in a room, legs joined
    for s in stays:
        if rooms and rooms[-1][2] == s[2] and s[0] - rooms[-1][1] < 1e-6:
            rooms[-1][1], rooms[-1][4] = s[1], s[4]
        else:
            rooms.append(s)

    def spot(far):
        """The point so far along the run."""
        n = next((i for i in range(len(points) - 1) if ends[i + 1] >= far - 1e-9), len(points) - 2)
        share = (far - ends[n]) / ((ends[n + 1] - ends[n]) or 1.0)
        return tuple(a + (b - a) * share for a, b in zip(points[n], points[n + 1]))

    def beyond(through, far):
        """What is on the other side of a room's wall, floor or ceiling when it isn't a room; `far` is a point there."""
        if through != "wall":
            return {"floor": "below the floor", "ceiling": "above the ceiling"}[through]
        x, y, _ = spot(min(max(far, 0.0), ends[-1]))
        return "space in no room" if 0 < x < g.get("slab_length_m") and 0 < y < g.get("slab_width_m") else "outside"

    found, joined = [], False
    for n, (start, end, room, enter, leave) in enumerate(rooms):
        if enter and not joined:
            found.append(Opening(key, enter, beyond(enter, start - WALL), room, spot(start)))
        after = rooms[n + 1] if n + 1 < len(rooms) else None
        joined = bool(after and leave == after[3] == "wall" and after[0] - end <= WALL)
        if joined:
            found.append(Opening(key, "wall", room, after[2], spot((end + after[0]) / 2)))
        elif leave:
            found.append(Opening(key, leave, room, beyond(leave, end + WALL), spot(end)))
    return [o for o in found if o.through != "wall" or not _in_a_doorway(g, o.at)]


def _in_a_doorway(g, at):
    """True when a point is in the opening of a door."""
    for key, d in (g.access.doors if g.access else {}).items():
        for x, y, z, dx, dy, dz in opening_box(g, key, d)[:1]:
            if x - 0.01 <= at[0] <= x + dx + 0.01 and y - 0.01 <= at[1] <= y + dy + 0.01 and z <= at[2] <= z + dz:
                return True
    return False
