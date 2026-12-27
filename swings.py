"""How doors swing: the quarter circle each leaf sweeps, whether two of them meet, and the door's hand.

Only geometry here: plain numbers in metres, in the plan's x and y. doors.py says which
way each door opens, and graph_engine.py lets formulas call swing_gap() and wall_side().
"""
import math

ARC_PIECES = 16                                      # straight pieces a quarter circle is measured and drawn with


def wall_side(ax, ay, al, aw, bx, by, bl, bw):
    """1 when the second rectangle is past the first along the way through their wall, -1 when it is before it."""
    if min(ay + aw, by + bw) - max(ay, by) >= min(ax + al, bx + bl) - max(ax, bx):
        return 1 if bx + bl / 2 > ax + al / 2 else -1
    return 1 if by + bw / 2 > ay + aw / 2 else -1


def leaves(axis, x, y, width, wall, hinge, count, way):
    """What each leaf of a door sweeps, as a polygon: the hinge, then the arc from closed to open.

    Args:
        axis: 0 when you walk through the door along x, 1 along y.
        x, y: The door's centre, in the middle of its wall.
        width: The clear opening.
        wall: The wall's thickness; a leaf hangs on the face it swings away from.
        hinge: 0 for the near end of the wall, 1 for the far end; a double door has one leaf at each.
        count: 1 leaf or 2.
        way: 1 when it opens toward larger x or y, -1 toward smaller.

    Returns:
        [[(x, y), ...], ...], one list for each leaf.
    """
    across, along = (x, y) if axis == 0 else (y, x)
    face, reach, found = across + way * wall / 2, width / count, []
    for end in ((0, 1) if count == 2 else (hinge,)):
        toward = -1 if end else 1                    # from the hinge to the other side of the opening
        pin = along - toward * width / 2
        turn = [math.pi / 2 * i / ARC_PIECES for i in range(ARC_PIECES + 1)]
        points = [(face, pin)] + [(face + way * reach * math.sin(t), pin + toward * reach * math.cos(t)) for t in turn]
        found.append(points if axis == 0 else [(q, p) for p, q in points])
    return found


def _apart(p, q):
    """How far apart two convex polygons are along the line that separates them best; negative when they overlap."""
    best = -math.inf
    for shape in (p, q):
        for (x0, y0), (x1, y1) in zip(shape, [*shape[1:], shape[0]]):
            long = math.hypot(x1 - x0, y1 - y0)
            if long < 1e-9:
                continue
            nx, ny = (y1 - y0) / long, (x0 - x1) / long
            a, b = ([nx * x + ny * y for x, y in s] for s in (p, q))
            best = max(best, min(b) - max(a), min(a) - max(b))
    return best


def swing_gap(*numbers):
    """The least space between what two doors sweep; negative when they can hit each other.

    Args:
        numbers: The eight numbers leaves() takes for the first door, then for the second.
    """
    first, second = leaves(*numbers[:8]), leaves(*numbers[8:])
    return min(_apart(p, q) for p in first for q in second)


def hand(axis, way, hinge, key_side_first, double=False):
    """A door's hand as US drawings write it, read standing on the key side and facing the wall.

    Args:
        axis, way, hinge: As leaves() takes them; for a double door the hinge of its active leaf.
        key_side_first: True when the key side is the one with the smaller x or y.
        double: True for a pair, whose hand is its active leaf's.

    Returns:
        LH or RH, with R when it swings toward the key side and A for a pair: "LH", "RHR", "RHRA".
    """
    facing = 1 if key_side_first else -1
    left_is_far = facing == 1 if axis == 0 else facing == -1     # facing +x, larger y is on your left; facing +y, on your right
    left = bool(hinge) == left_is_far
    return ("LH" if left else "RH") + ("" if way == facing else "R") + ("A" if double else "")
