"""The chiller yard for the mechanical stand-in: two rows of units facing an aisle, and the buried pipes under it.
SIMPLIFIED, NOT FOR DESIGN.

The aisle points at the building. The units stand across it on either side with their pipe ends toward it, so
they can be reached from the aisle and from their outer ends. Each loop's supply and return run the length of the
aisle underground, one lane each, in line with the mains so they go straight into the building when the yard allows. The returns lie deeper than the supplies. A branch leaves each unit at a
height people can work on, goes down beside the aisle to the level of its own long run, and lies flat to it: into a
90 for the farthest unit and a tee for the others. So it passes over or under the other pipe of the pair without a dip.

Everything here is in the yard's own directions: u along the building, w away from the yard's near edge, both in m.
"""
from dataclasses import dataclass

STEP = 0.1                                           # how far a branch's place on its unit is moved at a time to miss another
START = 0.4                                          # from the yard's edge to the first place a pipe may step sideways


@dataclass(frozen=True)
class Stand:
    """Where one unit stands."""
    kind: int                                        # which of the kinds it is
    number: int                                      # from 1, in its kind
    row: int                                         # 0 for the row nearer the yard's start along the building, 1 for the other
    u: float                                         # its low corner
    w: float
    long: float                                      # its length, along u
    wide: float

    def face(self):
        """Where its pipe end is along u."""
        return self.u + self.long if self.row == 0 else self.u


def two_rows(start, long, deep, clear, first, target, aisle, gap, kinds):
    """Stand units in two rows across an aisle: (units, the aisle's middle along u).

    The first kind has one row and the second the other, the way round that brings the aisle nearer to `target`.
    A kind on its own is shared between the rows. One with more than a row holds puts the rest in the other row,
    if there is room beside what is there. What fits in neither goes on past the far end. The platform's checks
    find that, and rows too long for the yard.

    Args:
        start, long: The yard along the building.
        deep: How far it reaches away from it.
        clear: Kept free inside its edge.
        first: From the edge facing the building to the first units: `clear`, or more when many pipes step sideways there.
        target: Where the pipes go into the building, along u.
        aisle: The aisle's width.
        gap: Between units side by side.
        kinds: [(how many, length, width), ...], two of them.
    """
    room = deep - first - clear
    widest = max((width for count, _, width in kinds if count), default=0.0)      # both rows are spaced alike, so units face each other
    holds = max(1, int((room + gap + 1e-6) // (widest + gap)))
    counts = [count for count, _, _ in kinds]
    if 0 in counts:                                  # one kind: half in each row
        k = counts.index(max(counts))
        rows = [[k] * ((counts[k] + 1) // 2), [k] * (counts[k] // 2)]
    else:
        rows = [[k] * min(counts[k], holds) for k in (0, 1)]
        for k in (0, 1):
            for _ in range(counts[k] - rows[k].count(k)):
                other = rows[1 - k]
                (other if len(other) < holds else rows[k]).append(k)
    reach = lambda row: max((kinds[k][1] for k in row), default=0.0)

    def middle(low, high):
        """The aisle's middle, as near the target as the rows on either side of it allow."""
        first, last = start + clear + reach(low) + aisle / 2, start + long - clear - reach(high) - aisle / 2
        return min(max(target, first), last) if first <= last else target

    if abs(middle(rows[1], rows[0]) - target) < abs(middle(*rows) - target) - 1e-6:
        rows.reverse()
    center, found, made = middle(*rows), [], {}
    for side, row in enumerate(rows):
        at, before = first, dict(made)               # numbered out along one row and back along the other, so a loop with units in both has them across from each other
        for place, k in enumerate(row):
            _, length, width = kinds[k]
            made[k] = made.get(k, 0) + 1
            number = before[k] + row[place:].count(k) if k in before else made[k]
            found.append(Stand(k, number, side, center - aisle / 2 - length if side == 0 else center + aisle / 2, at, length, width))
            at += widest + gap
    return found, center


def aisle_for(across, wide, off, close):
    """How wide an aisle has to be for pipes that take up `across` side by side under it, between the ones that come down along its edges."""
    return across + 2 * (off + wide / 2 + close)


def moved(center, aisle, begins, wide, off, close):
    """How far the pipes have to step sideways to lie under the aisle: 0 when they can go straight."""
    room = aisle / 2 - off - wide - close            # from the aisle's middle to the last lane on either side
    low, high = center - room - min(begins), center + room - max(begins)
    return min(max(0.0, low), high) if low <= high else (low + high) / 2


def strip_for(count, wide, close):
    """How much of the yard next to the building so many pipes need to step sideways, one behind the other."""
    return START + count * (wide + close)


def _steps(begins, lanes, gap):
    """How far in from the yard's edge each pipe steps sideways to its lane: None for one that is in it already.

    They step one behind the other, in the order that keeps each clear of the ones still on their first line.
    """
    right = sorted((n for n in range(len(begins)) if lanes[n] > begins[n] + 1e-3), key=lambda n: -begins[n])
    left = sorted((n for n in range(len(begins)) if lanes[n] < begins[n] - 1e-3), key=lambda n: begins[n])
    found = [None] * len(begins)
    for order in (right, left):
        for place, n in enumerate(order):
            found[n] = START + place * gap
    return found


def buried(units, bays, begins, loops, wide, off, close):
    """The pipes under the aisles, in plan.

    Args:
        units: {id: Stand}.
        bays: [(its aisle's middle along u, the aisle's width), ...].
        begins: Where each main starts along the yard's edge, in the order they lie.
        loops: [((its supply's place in `begins`, its return's), (unit id, ...), its bay), ...].
        wide: The widest pipe.
        off: From a unit's face to where its pipes go down.
        close: The least between a pipe that goes across, below the others, and the next one.

    Returns:
        [(supply's, return's), ...], one for each loop. Each is (its lane along u, where it steps over to it or None,
        where it ends, {unit id: where its branch goes across along w}).
    """
    lanes, pitch = list(begins), wide + close
    for b, (center, aisle) in enumerate(bays):       # each bay's pipes keep their spacing and move together
        ours = [n for mains, _, bay in loops if bay == b for n in mains]
        by = moved(center, aisle, [begins[n] for n in ours], wide, off, close) if ours else 0.0
        for n in ours:
            lanes[n] += by
    steps, taken, found = _steps(begins, lanes, wide + close), [], []

    def across(unit, want, lane):
        """A place along w where a branch meets no other: the nearest to where it is wanted, still on its unit."""
        a, b = sorted((lane, unit.face() + (off if unit.row == 0 else -off)))
        low, high = unit.w + wide / 2, unit.w + unit.wide - wide / 2
        free = lambda w: all(abs(w - other) >= wide + close - 1e-6 or b + pitch <= c or d + pitch <= a for other, c, d in taken)
        tries = sorted((low + n * STEP for n in range(int((high - low) / STEP) + 1)), key=lambda w: abs(w - want))
        place = next((w for w in [min(max(want, low), high), *tries] if free(w)), want)
        taken.append((place, a, b))
        return place

    for mains, ids, _ in loops:
        pair = []
        for way, n in enumerate(mains):
            # Four places on each pair of units that face each other, taken in turn, so their branches pass between one another.
            want = lambda u: u.w + u.wide / 2 + (2 * way + u.row - 1.5) * (wide + close)
            branches = {key: across(units[key], want(units[key]), lanes[n]) for key in ids}
            pair.append((lanes[n], steps[n], max(branches.values()), branches))
        found.append(tuple(pair))
    return found
