"""Overhead piping in a yard for the mechanical stand-in. SIMPLIFIED, NOT FOR DESIGN.

Each loop's supply and return is a header with a branch to every unit. Pipes going along the building run at
one level and pipes going away from it at another, so two that cross never meet. Within a level each keeps to
its own lane. The way from one point to the next is the shortest that is still free, with a cost for each
change of level, so most go straight.

Everything here is in the yard's own directions: u along the building, w away from the yard's near edge.
"""
import heapq
from functools import lru_cache
from itertools import product

CHANGE = 3.0                                         # m of extra length that a change of level counts for
OFF = 0.35                                           # m from a unit's face to where its pipes come down
ARM = 4.0                                            # m along the building past which a branch is a header of its own
NOZZLES = 1.0                                        # m between a unit's supply and return, about


def _lines(units, wide, long, first, pitch):
    """The lanes: (every u, every w, the w where pipes come down to each row of units, how far each row reaches).

    Lanes away from the building may only pass between units. Lanes along it are in front of each row.
    """
    us = [first + n * pitch for n in range(-int((first - long[0]) // pitch), int((long[1] - first) // pitch) + 1)]
    rows = {}
    for _, _, _, near, far in units:
        rows[near] = max(rows.get(near, near), far)
    ws, faces, behind = [], {}, 0.0
    for near, far in sorted(rows.items()):
        at = near - OFF
        faces[near] = at
        front = []
        while at >= behind + wide / 2:
            front.append(at)
            at -= pitch
        ws += front[::-1] or [near - OFF]
        behind = max(behind, far)
    return us, ws, faces


def _route(starts, goal, size, free, along, across, us, ws):
    """The cheapest way through the lanes: [(level, i, j), ...] from one of the starts to the goal at either level; None when there is none.

    Args:
        starts: Nodes to start from.
        goal: (i, j).
        size: (how many u lanes, how many w lanes).
        free: Says whether a node may be used.
        along, across: Say whether the step from lane i to i + 1 at w lane j, or from j to j + 1 at u lane i, may be used.
        us, ws: The lanes.
    """
    best, came, line = {s: 0.0 for s in starts}, {}, [(0.0, s) for s in starts]
    heapq.heapify(line)
    while line:
        far, here = heapq.heappop(line)
        if far > best[here]:
            continue
        level, i, j = here
        if (i, j) == goal:
            way = [here]
            while here in came:
                here = came[here]
                way.append(here)
            return way[::-1]
        steps = [((1 - level, i, j), CHANGE)]
        if level == 0:
            steps += [((0, k, j), abs(us[k] - us[i])) for k in (i - 1, i + 1) if 0 <= k < size[0] and along(min(i, k), j)]
        else:
            steps += [((1, i, k), abs(ws[k] - ws[j])) for k in (j - 1, j + 1) if 0 <= k < size[1] and across(i, min(j, k))]
        for there, more in steps:
            if there not in starts and not free(there):
                continue
            if far + more < best.get(there, float("inf")) - 1e-9:
                best[there], came[there] = far + more, here
                heapq.heappush(line, (far + more, there))
    return None


@lru_cache(maxsize=32)
def yard_pipes(units, long, loops, wide, pitch):
    """Headers and branches for every loop, in the order that leaves the fewest pipes without a free way.

    Args:
        units: ((id, u from, u to, w from, w to), ...).
        long: (from, to): the yard along the building.
        loops: (((where its supply main starts along u, its return's), (unit id, ...)), ...).
        wide: The biggest pipe's outside diameter.
        pitch: From one lane to the next.

    Returns:
        [(supply's, return's), ...], one for each loop. Each is (headers, {unit id: (which header, its line)}), and a
        header is (which header it joins, its line): None for the first, which starts over the main. A line is
        [(u, w, level), ...], where level 0 is the lower of the two and 1 the higher. A branch starts at its header
        and ends over the place it comes down at its unit.
    """
    count, best = len(loops), None
    orders = dict.fromkeys((tuple(range(count)), tuple(reversed(range(count))), (count - 1, *range(count - 1)), (*range(1, count), 0)))
    for order, ways in product(orders, ((0, 1), (1, 0))):
        missed, found = _laid(units, long, loops, wide, pitch, order, ways)
        if best is None or missed < best[0]:
            best = missed, found
        if not missed:
            break
    return best[1]


def _laid(units, long, loops, wide, pitch, order, ways):
    """The pipes with the loops, and each loop's supply (0) and return (1), laid in one order: (how many found no free way, what yard_pipes() returns)."""
    us, ws, faces = _lines(units, wide, long, loops[0][0][0], pitch)
    size, box = (len(us), len(ws)), {u[0]: u for u in units}
    nearest = lambda u, among: min(among, key=lambda i: abs(us[i] - u))
    landing = {}                                     # {(unit, 0 for supply or 1 for return): the lanes where its pipe comes down}
    for key, u0, u1, near, _ in units:
        inside = [i for i in range(len(us)) if u0 + wide / 2 <= us[i] <= u1 - wide / 2]
        s = nearest((u0 + u1 - NOZZLES) / 2, inside)
        r = nearest((u0 + u1 + NOZZLES) / 2, [i for i in inside if i != s])
        for way, i in enumerate((s, r)):
            landing[key, way] = i, ws.index(faces[near])
    mains, left = {}, set(range(len(us)))
    for n, (starts, _) in enumerate(loops):
        for way, u in enumerate(starts):
            mains[n, way] = nearest(u, left)
            left.discard(mains[n, way])
    kept = {(i, j): key for key, (i, j) in landing.items()} | {(i, 0): key for key, i in mains.items()}      # places only one pipe may use
    used, down, missed = {}, set(faces.values()), []

    def along(i, j):
        """Lanes along the building are clear of units; the one where pipes come down is left for that."""
        return ws[j] not in down

    def across(i, j):
        """A lane away from the building may cross a row only between its units."""
        return not any(u0 - wide / 2 < us[i] < u1 + wide / 2 and ws[j] < far and near < ws[j + 1] for _, u0, u1, near, far in units)

    def go(starts, key, name):
        """Route to a landing and take the lanes; straight there when no way is free, and the platform's checks find what it hits."""
        goal = landing[key]
        way = _route(starts, goal, size, lambda n: n not in used and kept.get(n[1:], key) in (key, name), along, across, us, ws)
        if way is None:
            missed.append(name)
            _, i, j = first = min(starts, key=lambda s: (abs(us[s[1]] - us[goal[0]]) + abs(ws[s[2]] - ws[goal[1]]), s))
            way = [first, (1, i, j), (1, i, goal[1]), (0, i, goal[1]), (0, *goal)]
        return way

    found = [None] * len(loops)
    for n in order:
        ids, pair = loops[n][1], []
        for way in ways:
            start = (mains[n, way], 0)
            place = lambda key: (abs(us[landing[key, way][0]] - us[start[0]]) + 2 * abs(ws[landing[key, way][1]] - ws[0]), key)
            arms, part_of, tees = [], {}, {}         # [(its lanes, the unit at its end), ...]; {node: arm}; {arm: the furthest place something joins it}
            taken = set()                            # the places something joins a header: one pipe at each
            joins = []                               # [(arm, unit or arm that joins it, its lanes), ...]
            for key in sorted(ids, key=place, reverse=True):
                path = go({node for node in part_of if node[1:] not in taken} or {(0, *start), (1, *start)}, (key, way), (n, way))
                here = part_of.get(path[0])
                along_it = sum(abs(us[a[1]] - us[b[1]]) for a, b in zip(path, path[1:]))
                if here is not None:
                    taken.add(path[0][1:])
                    tees[here] = max(tees.get(here, 0), arms[here][0].index(path[0]))
                if here is None or along_it > ARM:   # far from every header so far: the next ones can join it here
                    arms.append((path, key))
                    joins.append((here, len(arms) - 1, None))
                    for node in path[:-1]:
                        part_of.setdefault(node, len(arms) - 1)
                else:
                    joins.append((here, key, path))
                used.update(dict.fromkeys(path, (n, way)))
                used.update({(level, *spot): (n, way) for level in (0, 1) for spot in (landing[key, way], start)})
            spot = lambda path: [(us[i], ws[j], level) for level, i, j in path]
            headers, branches, number = [], {}, {}
            for a, (path, key) in enumerate(arms):   # what is past the last thing to join is that unit's own branch
                parent = next(p for p, what, _ in joins if what == a)
                if a and a not in tees:
                    branches[key] = (number[parent], spot(path))
                    continue
                number[a] = len(headers)
                last = tees.get(a, 0) + 1            # a step past it, so the unit's own branch doesn't start in another
                while last < len(path) - 1 and path[last][1:] == path[last - 1][1:]:
                    last += 1
                last = min(last, len(path) - 1)
                headers.append((None if parent is None else number[parent], spot(path[:last + 1])))
                branches[key] = (number[a], spot(path[last:]))
            branches |= {what: (number[p], spot(path)) for p, what, path in joins if path}
            pair.append((headers, branches))
        found[n] = tuple(pair[ways.index(way)] for way in (0, 1))
    return len(missed), found
