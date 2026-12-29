"""Room to use the doors: the floor in front of each one, and a clear way through a room for a delivery.

The door schedule says where doors are and how they swing (see doors.py). This module says what floor
that takes, so equipment can be kept off it, and finds whether a load can still get from one door to the
next past everything standing in the room.
"""
from collections import deque

from openings import opening_box
from site_plan import Rect

STEP = 0.15                                          # m: how finely a way through a room is looked for


def fronts(g, clear):
    """The floor to keep clear at each door: {door: {room: Rect}}, for the rooms on either side of it.

    Args:
        g: The building's Graph.
        clear: The least depth to keep clear in front of a door, in m. A door that swings into the room
            needs its leaf's width when that is more.
    """
    found = {}
    for key, d in (g.access.doors if g.access else {}).items():
        boxes = opening_box(g, key, d)
        if not boxes:
            continue                                 # rooms that don't share a wall: another check names it
        x, y, _, dx, dy, _ = boxes[0]
        through_x, found[key] = g.get(f"{key}_axis") == 0, {}
        for room in d.between:
            if room not in g.layout.rooms:
                continue
            swings = d.kind == "swing" and g.access.into[key] == room
            deep = max(clear, g.get(f"{key}_leaf_m") if swings else 0.0)
            middle = g.get(f"{room}_{'x' if through_x else 'y'}_m") + g.get(f"{room}_{'length' if through_x else 'width'}_m") / 2
            if through_x:
                found[key][room] = Rect(x + dx if middle > x else x - deep, y, deep, dy)
            else:
                found[key][room] = Rect(x, y + dy if middle > y else y - deep, dx, deep)
    return found


def way_through(room, a, b, wide, blocks):
    """True when something `wide` can move across a room from one door's front to another's.

    Args:
        room: The room's Rect.
        a, b: The two doors' fronts, as Rects.
        wide: The load's width in m. Its length and its turns are doors.py's to check.
        blocks: What stands in the room: [Rect, ...].
    """
    half = wide / 2
    low_x, low_y, high_x, high_y = room.x + half, room.y + half, room.x + room.dx - half, room.y + room.dy - half
    if high_x < low_x or high_y < low_y:
        return False
    over, up = int((high_x - low_x) / STEP) + 1, int((high_y - low_y) / STEP) + 1
    shut = [(r.x - half, r.y - half, r.x + r.dx + half, r.y + r.dy + half) for r in blocks]
    free = lambda i, j: not any(x0 + 1e-6 < low_x + i * STEP < x1 - 1e-6 and y0 + 1e-6 < low_y + j * STEP < y1 - 1e-6 for x0, y0, x1, y1 in shut)
    cell = lambda r: (min(max(round((r.x + r.dx / 2 - low_x) / STEP), 0), over - 1), min(max(round((r.y + r.dy / 2 - low_y) / STEP), 0), up - 1))
    start, end = cell(a), cell(b)
    if not free(*start) or not free(*end):
        return False
    seen, waiting = {start}, deque([start])
    while waiting:
        i, j = waiting.popleft()
        if (i, j) == end:
            return True
        for step in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= step[0] < over and 0 <= step[1] < up and step not in seen and free(*step):
                seen.add(step)
                waiting.append(step)
    return False
