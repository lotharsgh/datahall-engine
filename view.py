"""3D view of the building: rows of racks, hot and cold aisles, the rooms, slab and shell.

The view only displays values the engine computed; it holds no engineering rules.
"""
from collections import Counter
from pathlib import Path
import json
import math
import re
import webbrowser

import graph_engine
from doors import door_boxes, open_boxes, swing_lines
from site_plan import SitePlan, path_boxes
from windows import window_boxes
from units import in_mw, load_settings
from standards import load_drawing
from symbols import name_box, symbol

DRAWING = load_drawing()            # colours, opacity, outlines: standards/drawing.yaml

# Values the view reads from the graph.
CEILING = 0.02                                       # m: how thick a false ceiling is drawn
VIEW_NODES = ["racks", "racks_per_row", "rows", "row_pairs",
              "rack_width_m", "rack_depth_m", "rack_height_m", "rack_gap_m", "row_length_m", "row_blocks", "cross_aisle_m",
              "cold_aisle_m", "hot_aisle_m", "end_clearance_m", "door_end_clearance_m", "side_clearance_m",
              "hall_length_m", "hall_width_m", "slab_length_m", "slab_width_m",
              "data_hall_x_m", "data_hall_y_m", "clear_height_m", "slab_thickness_m",
              "floor_load_kpa", "slab_ok",
              "footing_width_m", "footing_depth_m",
              "slab_cover_m", "footing_bottom_cover_m", "footing_side_cover_m",
              "footing_bars_bottom", "footing_bars_top", "footing_top_bar_depth_used_m",
              "footing_top_bar_offset_m", "corner_detail",
              "slab_bars_x", "slab_bars_y", "slab_bar_pitch_x_m", "slab_bar_pitch_y_m",
              "slab_bar_depth_m", "slab_bar_run_x_m", "slab_bar_run_y_m",
              "slab_lap_m", "slab_piece_reach_m", "footing_bottom_lap_m", "footing_top_lap_m",
              "slab_bar_dia_m", "footing_bottom_bar_dia_m", "footing_top_bar_dia_m", "bend_diameters",
              "footing_bottom_corner_lap_m", "footing_top_corner_lap_m", "tie_bar_dia_m",
              "corner_ties_x_start_m", "corner_ties_x_spacing_m", "corner_ties_x_count",
              "corner_ties_y_start_used_m", "corner_ties_y_spacing_used_m", "corner_ties_y_count_used",
              "corner_tie_type", "corner_tie_levels_used", "corner_tie_on_top_flag",
              "tie_hook_135_ext_m", "tie_hook_90_ext_m"]


def footing_boxes(v):
    """The footing round the building, below the slab, as four boxes. `v` holds the slab's and the footing's sizes."""
    L, W = v["slab_length_m"], v["slab_width_m"]
    fw, fd = v["footing_width_m"], v["footing_depth_m"]
    ring = fd - v["slab_thickness_m"]
    return [(0.0, 0.0, -fd, L, fw, ring),             # along y = 0
            (0.0, W - fw, -fd, L, fw, ring),          # along y = W
            (0.0, fw, -fd, fw, W - 2 * fw, ring),     # along x = 0, between the two above
            (L - fw, fw, -fd, fw, W - 2 * fw, ring)]  # along x = L


def layout_boxes(v):
    """Turn computed values into boxes (x0, y0, z0, dx, dy, dz), grouped by layer.

    x runs along the rows, y across them. Rows come in front-to-front pairs
    across a cold aisle; hot aisles sit between pairs. The first row, and the last when
    its pair is complete, blow at the side wall, so the clearance there is hot too.
    Everything is measured from the slab's corner; the racks and aisles start from the data hall's.
    """
    w, d, h = v["rack_width_m"], v["rack_depth_m"], v["rack_height_m"]
    cold, hot = v["cold_aisle_m"], v["hot_aisle_m"]
    per_row, blocks = int(v["racks_per_row"]), int(v.get("row_blocks", 1))
    filled = -(-int(v["racks"]) // (per_row * blocks))      # rows with racks in them; the hall may have floor for more
    pairs, whole = -(-filled // 2), filled >= int(v["rows"])
    x0 = v["data_hall_x_m"] + v["end_clearance_m"]
    pitch = w + v["rack_gap_m"]              # rack centre to rack centre along a row
    row_len = v["row_length_m"]
    starts = [x0 + b * (row_len + v.get("cross_aisle_m", 0.0)) for b in range(blocks)]          # where each block of rows begins
    pair_pitch = 2 * d + cold + hot

    def pair_y(p):
        return v["data_hall_y_m"] + v["side_clearance_m"] + p * pair_pitch

    racks, remaining = [], int(v["racks"])
    for r in range(filled):
        p, side = divmod(r, 2)
        y = pair_y(p) if side == 0 else pair_y(p) + d + cold
        for x in starts:
            n = min(per_row, remaining)
            remaining -= n
            racks += [(x + i * pitch, y, 0.0, w, d, h) for i in range(n)]

    cold_t = DRAWING.layers["cold_aisles"].thickness_m
    hot_t = DRAWING.layers["hot_aisles"].thickness_m
    cold_aisles = [(x, pair_y(p) + d, 0.0, row_len, cold, cold_t) for p in range(pairs) for x in starts]
    hot_aisles = [(x, pair_y(p) + 2 * d + cold, 0.0, row_len, hot, hot_t)
                  for p in range(pairs - 1) for x in starts]
    side = v["side_clearance_m"]
    hot_aisles = [(x, v["data_hall_y_m"], 0.0, row_len, side, hot_t) for x in starts] + hot_aisles
    if filled == 2 * pairs:                          # with an odd number of rows, no row backs onto the far side
        hot_aisles += [(x, pair_y(pairs - 1) + 2 * d + cold, 0.0, row_len, side if whole else hot, hot_t) for x in starts]

    L, W = v["slab_length_m"], v["slab_width_m"]
    slab_t, ceiling = v["slab_thickness_m"], v["clear_height_m"]

    return {"footings": footing_boxes(v),
            "racks": racks,
            "cold_aisles": cold_aisles,
            "hot_aisles": hot_aisles,
            "slab": [(0.0, 0.0, -slab_t, L, W, slab_t)],
            "rooms": v["rooms"],
            "ceilings": v.get("ceilings", []),
            "pads": [], "work_fronts": [],
            "doors": v["doors"],
            "open_sides": v["open_sides"],
            "windows": v["windows"],
            "shell": [(0.0, 0.0, 0.0, L, W, ceiling)],
            **{name: v.get("site", {}).get(name, []) for name in ("yards", "roads", "keep_clear", "routes")}}


def room_boxes(g):
    """Every room's clear inside space as a box (x0, y0, z0, dx, dy, dz), in the rule file's order."""
    return [(*(g.get(f"{n}_{p}_m") for p in ("x", "y")), 0.0,
             *(g.get(f"{n}_{p}_m") for p in ("length", "width", "height"))) for n in g.layout.rooms]


def ceiling_boxes(g):
    """Every false ceiling as a thin sheet (x0, y0, z0, dx, dy, dz)."""
    return [(*(g.get(f"{n}_{p}_m") for p in ("x", "y", "ceiling")), *(g.get(f"{n}_{p}_m") for p in ("length", "width")), CEILING)
            for n, r in g.layout.rooms.items() if r.ceiling is not None]


def _pieces(run, lap, reach, staggered):
    """Stock pieces along one bar run: [(start, end), ...] in m from the run's start.

    Each piece reaches `reach` farther than the last (its stock length less one lap).
    A staggered bar starts half a reach early, so its first piece is cut short.
    """
    shift = reach / 2 if staggered else 0.0
    pieces, start = [], -shift
    while True:
        end = start + reach + lap
        pieces.append((max(start, 0.0), min(end, run)))
        if end >= run:
            return pieces
        start += reach


def _corner_frames(L, W):
    """Each corner's outer point and the unit directions of its x side and y side, away from it."""
    return [((0, 0), (1, 0), (0, 1)), ((L, 0), (-1, 0), (0, 1)),
            ((L, W), (-1, 0), (0, -1)), ((0, W), (1, 0), (0, -1))]


def _corner_paths(detail, offsets, d, cover, lap):
    """How one layer of footing bars meets at a corner, in the corner's own (a, b) frame.

    a runs along the x side away from the corner, b along the y side; both are measured
    from the footing's outer edges. offsets[0] is the outer bar.

    Args:
        detail: 1 L clamp, 2 overlap clamp, 3 U clamp.
        offsets: Bar centres from the outer edge, outer first, in m.
        d: Bar diameter, in m.
        cover: Side cover, in m: where a bar that stops at cover ends.
        lap: Corner lap, in m: the length of each leg.

    Returns:
        (x_ends, y_ends, extra): for each x-side bar, its path from where the straight run
        ends to the tip of any turned leg, as (a, b) points; the same for each y-side bar;
        and the added corner bars as ("x" or "y" level, path). Turned legs and corner bars
        sit one bar diameter beside the bars they lap, so the laps touch.
    """
    o0, n = offsets[0], len(offsets)
    x_ends, y_ends, extra = [], [], []
    for k, o in enumerate(offsets):
        if k == 0:                                     # the outer bars
            if detail == 2:                            # the x side's turns and laps the y side's ...
                x_ends.append([(o0 + d, o), (o0 + d, o + lap)])
                y_ends.append([(o, cover)])            # ... which stops at cover
            else:
                x_ends.append([(cover, o)])
                y_ends.append([(o, cover)])
        elif detail == 3:                              # U clamp: every bar runs to cover
            x_ends.append([(cover, o)])
            y_ends.append([(o, cover)])
        else:                                          # inner bars turn and lap the other side's outer bar
            t = o0 + (k + 1) * d                       # beside it, inside, clear of the legs before it
            x_ends.append([(t, o), (t, o + lap)])
            y_ends.append([(o, t), (o + lap, t)])
    if detail == 1 or (detail == 3 and n == 1):        # an L bar laps both outer bars
        p = o0 + d
        extra.append(("x", [(p + lap, p), (p, p), (p, p + lap)]))
    elif detail == 3:                                  # two U bars, one lapping each side's bars
        p, q = o0 + d, offsets[-1] - d
        extra.append(("x", [(p + lap, p), (p, p), (p, q), (p + lap, q)]))
        extra.append(("y", [(p, p + lap), (p, p), (q, p), (q, p + lap)]))
    return x_ends, y_ends, extra


def _layer_offsets(count, first, alone, fw, side):
    """Bar centres from the outer edge: spread from `first` to the inner cover, or `alone` for one bar."""
    if count == 1:
        return [alone]
    return [first + k * (fw - side - first) / (count - 1) for k in range(count)]


def _footing_paths(v):
    """The footing's steel as 3D paths: straight runs with their turned ends, corner bars and ties.

    Bars running along y sit one diameter above those along x, resting on them where they
    cross in the corner square, as the two layers of a slab mat do.

    Args:
        v: Computed values by node name (see VIEW_NODES).

    Returns:
        {"footing_rebar": [...], "corner_bars": [...], "footing_ties": [...]}, each a list of
        (points, diameter): points are (x, y, z) in m. A loop tie's path is closed (last =
        first) and followed by its two hook tails; a two-piece tie is the open U, its two
        tails, then the cap tie and its two tails; straight ties are one path per level,
        touching the bars they cross.
    """
    L, W = v["slab_length_m"], v["slab_width_m"]
    fw, side = v["footing_width_m"], v["footing_side_cover_m"]
    detail = int(v["corner_detail"])
    frames = _corner_frames(L, W)
    world = lambda f, a, b, z: (f[0][0] + a * f[1][0] + b * f[2][0], f[0][1] + a * f[1][1] + b * f[2][1], z)
    bars, corner_bars, ties = [], [], []
    layers = []
    for count, z, first, alone, lap, d in [
            (int(v["footing_bars_bottom"]), -v["footing_depth_m"] + v["footing_bottom_cover_m"], side, fw / 2,
             v["footing_bottom_corner_lap_m"], v["footing_bottom_bar_dia_m"]),
            (int(v["footing_bars_top"]), -v["footing_top_bar_depth_used_m"], v["footing_top_bar_offset_m"],
             v["footing_top_bar_offset_m"], v["footing_top_corner_lap_m"], v["footing_top_bar_dia_m"])]:
        if count < 1:
            continue
        offsets = _layer_offsets(count, first, alone, fw, side)
        layers.append((offsets, z, d))
        x_ends, y_ends, extra = _corner_paths(detail, offsets, d, side, lap)
        zx, zy = z, z + d
        for k in range(count):
            for c1, c2 in ((0, 1), (3, 2)):            # south and north: x sides, corner to corner
                start = [world(frames[c1], a, b, zx) for a, b in x_ends[k]][::-1]
                end = [world(frames[c2], a, b, zx) for a, b in x_ends[k]]
                bars.append((start + end, d))
            for c1, c2 in ((0, 3), (1, 2)):            # west and east: y sides
                start = [world(frames[c1], a, b, zy) for a, b in y_ends[k]][::-1]
                end = [world(frames[c2], a, b, zy) for a, b in y_ends[k]]
                bars.append((start + end, d))
        for f in frames:
            for level, path in extra:
                corner_bars.append(([world(f, a, b, zx if level == "x" else zy) for a, b in path], d))

    dt = v["tie_bar_dia_m"]
    lo = min(o for offs, _, _ in layers for o in offs) - max(dd for _, _, dd in layers) / 2 - dt / 2
    hi = max(o for offs, _, _ in layers for o in offs) + max(dd for _, _, dd in layers) / 2 + dt / 2
    zlo = min(z - dd / 2 for _, z, dd in layers) - dt / 2
    zhi = max(z + dd + dd / 2 for _, z, dd in layers) + dt / 2       # over the y bars, a diameter up
    on_top = 1 if int(v["corner_tie_on_top_flag"]) == 1 else -1
    levels = layers[:int(v["corner_tie_levels_used"])]                    # bottom, then top

    e135, e90 = v["tie_hook_135_ext_m"], v["tie_hook_90_ext_m"]
    d135 = e135 / 2 ** 0.5                                         # a 135 degree tail heads diagonally into the core

    def tie(across_x, at):
        """The steel at one tie position: a loop, a U stirrup and its cap tie, or straight bars across.

        Hooks are drawn as their straight tails from the corner they wrap; a second piece at
        the same position (the other hook of a loop, a cap tie) sits one tie diameter along.
        """
        place = lambda pts, shift=0.0: [(at + shift, q, z) if across_x else (q, at + shift, z) for q, z in pts]
        kind = int(v["corner_tie_type"])
        if kind == 1:                                              # closed, both ends hooked at one top corner
            loop = [(lo, zlo), (hi, zlo), (hi, zhi), (lo, zhi), (lo, zlo)]
            tail = [(lo, zhi), (lo + d135, zhi - d135)]
            return [place(loop), place(tail), place(tail, dt)]
        if kind == 3:                                              # open U round the bottom, closed by a cap tie
            u = [(lo, zhi), (lo, zlo), (hi, zlo), (hi, zhi)]
            cap = [(lo, zhi), (hi, zhi)]
            return [place(u), place([(lo, zhi), (lo + d135, zhi - d135)]), place([(hi, zhi), (hi - d135, zhi - d135)]),
                    place(cap, dt), place([(lo, zhi), (lo + d135, zhi - d135)], dt),     # 135 degrees at one end
                    place([(hi, zhi), (hi, zhi - e90)], dt)]                             # 90 degrees at the other
        out = []                                                   # a bar resting on (or under) each level
        for _, z, dd in levels:
            zt = (z if across_x else z + dd) + on_top * (dd / 2 + dt / 2)   # touching the bars it crosses
            out.append([(at, side, zt), (at, fw - side, zt)] if across_x else [(side, at, zt), (fw - side, at, zt)])
        return out

    for f in frames:
        for j in range(int(v["corner_ties_x_count"])):               # across the x sides
            a = v["corner_ties_x_start_m"] + j * v["corner_ties_x_spacing_m"]
            ties += [([world(f, p, q, z) for p, q, z in pts], dt) for pts in tie(True, a)]
        for j in range(int(v["corner_ties_y_count_used"])):          # across the y sides
            b = v["corner_ties_y_start_used_m"] + j * v["corner_ties_y_spacing_used_m"]
            ties += [([world(f, p, q, z) for p, q, z in pts], dt) for pts in tie(False, b)]
    return {"footing_rebar": bars, "corner_bars": corner_bars, "footing_ties": ties}


def _segments(paths):
    """Paths as straight segments (x0, y0, z0, x1, y1, z1), for the line view."""
    return [(*p, *q) for pts, _ in paths for p, q in zip(pts, pts[1:])]


def layout_lines(v):
    """Turn computed values into line segments (x0, y0, z0, x1, y1, z1), grouped by layer.

    Args:
        v: Computed values by node name (lengths in m, counts as numbers,
            corner_detail 1 to 3).

    Returns:
        A dict of layer name to segments:
        slab_rebar: one mat each way at slab_bar_depth_m, each bar cut into stock
            pieces; every other bar staggered by half a piece.
        footing_rebar: bottom bars near the footing bottom, spread across its
            width; top bars at footing_top_bar_depth_used_m, the first on the anchor
            bolt line footing_top_bar_offset_m in from the outer edge. One run per
            side, with the turned ends of the corner detail (see _corner_paths).
        rebar_laps: where slab pieces overlap.
        corner_bars: the footing's added corner bars (L bars or U bars).
        footing_ties: closed loops round the footing bars at each corner.
        door_swings: as doors.swing_lines() gives them.
    """
    L, W, c = v["slab_length_m"], v["slab_width_m"], v["slab_cover_m"]
    lap, reach = v["slab_lap_m"], v["slab_piece_reach_m"]
    z = -v["slab_bar_depth_m"]
    bars, laps = [], []
    for i in range(int(v["slab_bars_x"])):            # run along x, spaced across y
        y = c + i * v["slab_bar_pitch_x_m"]
        pieces = _pieces(v["slab_bar_run_x_m"], lap, reach, staggered=i % 2 == 1)
        bars += [(c + a, y, z, c + b, y, z) for a, b in pieces]
        laps += [(c + nxt[0], y, z, c + cur[1], y, z) for cur, nxt in zip(pieces, pieces[1:])]
    for j in range(int(v["slab_bars_y"])):            # run along y, spaced along x
        x = c + j * v["slab_bar_pitch_y_m"]
        pieces = _pieces(v["slab_bar_run_y_m"], lap, reach, staggered=j % 2 == 1)
        bars += [(x, c + a, z, x, c + b, z) for a, b in pieces]
        laps += [(x, c + nxt[0], z, x, c + cur[1], z) for cur, nxt in zip(pieces, pieces[1:])]

    footing = _footing_paths(v)
    return {"slab_rebar": bars, "footing_rebar": _segments(footing["footing_rebar"]),
            "rebar_laps": laps, "corner_bars": _segments(footing["corner_bars"]),
            "footing_ties": _segments(footing["footing_ties"]), "door_swings": v["door_swings"]}


def _rounded(points, radius, segments, closed):
    """A path with its right-angle corners bent round, as bars are on site.

    Args:
        points: Corner points, 2D or 3D; for a closed loop the last equals the first.
        radius: Bend radius to the bar's centreline, in m.
        segments: Straight pieces per quarter circle.
        closed: True for a loop (every corner bends), False for an open bar (ends stay).

    Returns:
        The path as points, each corner replaced by an arc tangent to both sides.
    """
    pts = points[:-1] if closed else points
    n = len(pts)
    corners = range(n) if closed else range(1, n - 1)
    out = [] if closed else [tuple(pts[0])]
    unit = lambda p, q: tuple((qi - pi) / math.dist(p, q) for pi, qi in zip(p, q))
    for i in corners:
        p, a, b = pts[i], pts[i - 1], pts[(i + 1) % n]
        din, dout = unit(a, p), unit(p, b)
        start = tuple(pi - di * radius for pi, di in zip(p, din))            # where the bend starts
        centre = tuple(si + oi * radius for si, oi in zip(start, dout))
        s_vec = tuple(si - ci for si, ci in zip(start, centre))             # centre to the bend's start
        e_vec = tuple(di * radius for di in din)                            # centre to its end
        for k in range(segments + 1):
            t = k / segments * math.pi / 2
            out.append(tuple(ci + si * math.cos(t) + ei * math.sin(t) for ci, si, ei in zip(centre, s_vec, e_vec)))
    out.append(out[0] if closed else tuple(pts[-1]))
    return out


def layout_tubes(v, bend_segments=6, lap_sleeve=1.06):
    """Bars as solid round bars at their true diameter: the 3D detail behind layout_lines().

    Same bars as layout_lines(), placed as they sit in the concrete: the two layers of
    the slab mat touch (one bar diameter apart vertically), lapped pieces lie side by
    side in contact (every other piece one diameter over), and footing bars bend round
    their corners, the corner bars and the ties on the bend diameter from the rules.

    Args:
        v: Computed values by node name, as for layout_lines(), plus the bar diameters
            and bend_diameters.
        bend_segments: Straight pieces drawn per quarter-circle bend.
        lap_sleeve: Lap highlights are drawn this much fatter than the bar, so they
            show over it.

    Returns:
        A dict of rebar layer name to {"tubes": [(x0, y0, z0, x1, y1, z1, diameter), ...],
        "joints": [(x, y, z, diameter), ...]}; joints round off where pieces of a bend meet.
    """
    L, W, c = v["slab_length_m"], v["slab_width_m"], v["slab_cover_m"]
    lap, reach, d = v["slab_lap_m"], v["slab_piece_reach_m"], v["slab_bar_dia_m"]
    z = -v["slab_bar_depth_m"]
    slab, laps, joints, lap_joints = [], [], [], []
    for axis, count, pitch, run, zm, span in [
            ("x", v["slab_bars_x"], v["slab_bar_pitch_x_m"], v["slab_bar_run_x_m"], z + d / 2, W),
            ("y", v["slab_bars_y"], v["slab_bar_pitch_y_m"], v["slab_bar_run_y_m"], z - d / 2, L)]:
        for i in range(int(count)):                   # x bars sit on the y bars: the mat's two layers touch
            across = c + i * pitch
            inward = 1 if across <= span / 2 else -1  # lapped pieces move toward the middle, never past the cover
            pieces = _pieces(run, lap, reach, staggered=i % 2 == 1)
            for k, (a, b) in enumerate(pieces):
                off = across + inward * (k % 2) * d   # every other piece beside the last: contact laps
                if axis == "x":
                    slab.append((c + a, off, zm, c + b, off, zm, d))
                else:
                    slab.append((off, c + a, zm, off, c + b, zm, d))
            for k, (cur, nxt) in enumerate(zip(pieces, pieces[1:])):
                off = across + inward * ((k + 1) % 2) * d   # the lap highlights the piece that was moved over
                a, b = nxt[0], cur[1]
                seg = (c + a, off, zm, c + b, off, zm) if axis == "x" else (off, c + a, zm, off, c + b, zm)
                laps.append((*seg, d * lap_sleeve))

    out = {"slab_rebar": {"tubes": slab, "joints": joints}, "rebar_laps": {"tubes": laps, "joints": lap_joints},
           "footing_rebar": {"tubes": [], "joints": []}, "corner_bars": {"tubes": [], "joints": []},
           "footing_ties": {"tubes": [], "joints": []}}
    for layer, paths in _footing_paths(v).items():
        for pts, dia in paths:                         # bends on the bend diameter, to the bar's centreline
            radius = v["bend_diameters"] * dia / 2 + dia / 2
            closed = pts[0] == pts[-1]
            path = _rounded(pts, radius, bend_segments, closed) if len(pts) > 2 else pts
            out[layer]["tubes"] += [(*p, *q, dia) for p, q in zip(path, path[1:])]
            inner = path[:-1] if closed else path[1:-1]
            out[layer]["joints"] += [(*p, dia) for p in inner]
    return out


def layout_dimensions(v):
    """Dimension strings for the drawing, drafting style: outside the hall, in tiers.

    Returns a list of dicts: node name, the dimension line (start, end) whose length
    equals that node's value, and two extension lines from the measured features out
    to just past the dimension line. Inner tier: a chain of the parts (one typical row
    pair across the hall, clearances and row along it). Middle tier: the hall, inside
    face to inside face. Outer tier: the slab, which is the building's outside.
    x runs along the rows, y across them; everything sits on the floor plane, and the
    tiers are measured from the slab's edges.
    """
    w, d = v["rack_width_m"], v["rack_depth_m"]
    cold, hot = v["cold_aisle_m"], v["hot_aisle_m"]
    end, side = v["end_clearance_m"], v["side_clearance_m"]
    L, W, row = v["hall_length_m"], v["hall_width_m"], v["row_length_m"]
    hx, hy, far = v["data_hall_x_m"], v["data_hall_y_m"], v["slab_width_m"]
    st = DRAWING.dimensions
    off, gap, over, z = st.offset_m, st.extension_gap_m, st.extension_overshoot_m, 0.05

    def across(name, y0, y1, tier, x0, x1):
        """A dimension measured across the hall (along y), drawn beyond the x = 0 edge.
        x0 and x1 are where the two measured features begin (0 = the slab's edge)."""
        xd = -tier * off
        return {"name": name, "start": (xd, y0, z), "end": (xd, y1, z),
                "extensions": [((x0 - gap, y0, z), (xd - over, y0, z)),
                               ((x1 - gap, y1, z), (xd - over, y1, z))]}

    def along(name, x0, x1, tier, y0, y1):
        """A dimension measured along the hall (along x), drawn beyond the far y edge, where the hall
        reaches the building's side and no buried route comes in. y0 and y1 are where the features end."""
        yd = far + tier * off
        return {"name": name, "start": (x0, yd, z), "end": (x1, yd, z),
                "extensions": [((x0, y0 + gap, z), (x0, yd + over, z)),
                               ((x1, y1 + gap, z), (x1, yd + over, z))]}

    # Across the hall: the first row pair as the typical bay, then the overall width.
    ys = [hy + y for y in (0, side, side + d, side + d + cold, side + 2 * d + cold)]
    names = ["side_clearance_m", "rack_depth_m", "cold_aisle_m", "rack_depth_m"]
    if v["row_pairs"] > 1:                           # a single pair has no hot aisle
        ys.append(ys[-1] + hot)
        names.append("hot_aisle_m")
    dims = [across(n, y0, y1, 1, hx if y0 == hy else hx + end, hx + end)
            for n, y0, y1 in zip(names, ys, ys[1:])]
    dims.append(across("hall_width_m", hy, hy + W, 2, hx, hx))
    dims.append(across("slab_width_m", 0, v["slab_width_m"], 3, 0, 0))

    # Along the hall: clearance, row, clearance, then the overall length.
    split = [v["cross_aisle_m"]] if v.get("row_blocks", 1) > 1 else []       # the first block of rows stands for them all
    xs = [hx, hx + end, hx + end + row, *([hx + end + row + split[0]] if split else [hx + L])]
    wall, rows = hy + W, hy + W - side
    dims += [along(n, x0, x1, 1, wall if x0 == hx else rows, wall if x1 == hx + L else rows)
             for n, x0, x1 in zip(["end_clearance_m", "row_length_m", "cross_aisle_m" if split else "door_end_clearance_m"], xs, xs[1:])]
    dims.append(along("hall_length_m", hx, hx + L, 2, wall, wall))
    dims.append(along("slab_length_m", 0, v["slab_length_m"], 3, far, far))
    return tidy_extensions(dims, st.min_extension_m)


def tidy_extensions(dims, min_len):
    """Drafting rules for extension lines, applied after the dimensions are placed:

    1. One line per feature: where dimensions share a boundary (a chain, or an inner
       and an outer tier), keep only the longest extension from that point.
    2. No stubs: drop an extension shorter than min_len; the dimension line is
       already close enough to the feature to show what it measures.
    """
    def key(a, b):                                   # where it starts, and which way it runs
        n = math.dist(a, b) or 1.0
        return (tuple(round(c, 4) for c in a),
                tuple(round((q - p) / n, 3) for p, q in zip(a, b)))

    longest = {}
    for i, dim in enumerate(dims):
        for j, (a, b) in enumerate(dim["extensions"]):
            k, length = key(a, b), math.dist(a, b)
            if k not in longest or length > longest[k][0]:
                longest[k] = (length, i, j)
    keep = {(i, j) for _, i, j in longest.values()}
    for i, dim in enumerate(dims):
        dim["extensions"] = [e for j, e in enumerate(dim["extensions"])
                             if (i, j) in keep and math.dist(*e) >= min_len]
    return dims


def design_values(g):
    """The computed values the drawing is made from: {name: value}, with the rooms and openings as boxes and lines."""
    return {name: g.get(name) for name in VIEW_NODES} | {
        "rooms": room_boxes(g), "ceilings": ceiling_boxes(g), "doors": door_boxes(g), "windows": window_boxes(g),
        "door_swings": swing_lines(g), "open_sides": open_boxes(g),
        "site": SitePlan(g).boxes() if g.site else {}}


def in_words(label):
    """A layer's label inside a sentence: "pump drives (VFDs)", with initials such as UPS as they are."""
    return re.sub(r"\b[A-Z](?=[a-z]+\b)", lambda m: m[0].lower(), label)


def _tip(model, key, reasons):
    """What hovering a unit or run says: (before its size, after it)."""
    entry, us = model.entries[key], load_settings().display.system == "us"
    kind = entry.type.upper() if DRAWING.equipment[entry.type].label.isupper() else entry.type
    head = f"{key} ({kind}{f', {entry.model}' if getattr(entry, 'model', '') else ''}{', spare' if getattr(entry, 'spare', False) else ''})"
    does = ["for the future: laid now and capped, connected to nothing"] if key in model.stubs else []
    for says in ("gives", "needs"):
        for what, kw in (getattr(entry, says).amounts() if hasattr(entry, says) else {}).items():
            tons = f" ({kw / KW_PER_TON:,.0f} tons)" if us and what == "cooling" and says == "gives" else ""
            does.append(f"{says} {in_mw(kw)}{tons} of {what}")
    if hasattr(entry, "gives") and not entry.gives.amounts() and entry.assumption:
        does.insert(0, entry.assumption)
    return head + (f": {', '.join(does)}" if does else ""), "".join(f"\n{r}" for r in reasons[:3]) + (f"\nand {len(reasons) - 3} more" if len(reasons) > 3 else "")


def equipment_layers(model):
    """The disciplines' designs as layers, one for each kind of item or run, with the units' names on them.

    Args:
        model: A coordination.Joined.

    Returns:
        (layers, groups): the layers as scene() gives them, and their sections of the layer panel. The units
        with something wrong are in a layer of their own, in the fail style.
    """
    g, wrong = model.g, {}                           # {id: what is wrong with it, ...}
    for f in model.findings():
        for i in f.ids:
            wrong.setdefault(i, []).append(f.message)
    layers, marks = {}, {}
    ends = Counter(tuple(round(c, 3) for c in p) for r in model.runs if r.diameter for p in (model.points[r.id][0], model.points[r.id][-1]))
    for key, entry in model.entries.items():
        style, group = DRAWING.equipment[entry.type], model.owner[key].replace("_", " ").capitalize()
        failed, later = key in wrong, key in model.stubs and key not in wrong
        layer = layers.setdefault((entry.type, failed, later), {
            "name": entry.type.replace(" ", "_") + "_failing" * failed + "_later" * later,
            "label": style.label + DRAWING.fail.label_suffix * failed + DRAWING.later.label_suffix * later,
            "color": DRAWING.fail.color if failed else DRAWING.later.color if later else style.color, "group": group,
            "opacity": DRAWING.later.opacity if later else 1.0, "failed": failed,
            "outline": {"color": "#2C2C2A", "width": 1}, "boxes": [], "names": [], "tips": []})
        tip = _tip(model, key, wrong.get(key, []))
        if key in model.points and entry.diameter:   # a round one: a cylinder for each leg, and a ball at each bend and where two meet
            path = model.points[key]
            layer.setdefault("tubes", []).extend((*p, *q, entry.wide) for p, q in zip(path, path[1:]))
            met = [p for p in (path[0], path[-1]) if ends[tuple(round(c, 3) for c in p)] > 1]      # where it meets the end of another
            layer.setdefault("joints", []).extend((*p, entry.wide) for p in [*path[1:-1], *met])
            layer.setdefault("tube_tips", []).extend(tip for _ in path[1:])
            continue
        if key in model.points:
            legs = path_boxes(model.points[key], entry.wide, entry.high)
            layer["boxes"] += legs
            layer["tips"] += [tip] * len(legs)
            continue
        box = (*entry.corner(model.ground), *entry.sides())
        layer["boxes"].append(box)
        layer["tips"].append(tip)
        gives = [in_mw(v) for v in entry.gives.amounts().values()]
        layer["names"].append({"label": key, "size": gives[0] if gives else entry.assumption or " ", "box": name_box(box)})
        if style.symbol:
            marks.setdefault(group, []).extend(symbol(style.symbol, box))
    found = list(layers.values())
    for group, lines in marks.items():
        found.append({"name": f"{group.lower().replace(' ', '_')}_symbols", "label": "Symbols", "color": "#2C2C2A", "group": group,
                      "opacity": 1.0, "failed": False, "outline": None, "lines": lines})
    for layer in found:
        for kind in ("boxes", "lines", "tubes", "joints"):
            if kind in layer:
                layer[kind] = [[round(c, 4) for c in item] for item in layer[kind]]
        for name in layer.get("names", []):
            name["box"] = [round(c, 4) for c in name["box"]]
    return found, list(dict.fromkeys(l["group"] for l in found))


def scene(g, model=None):
    """The design as plain data: every layer's style and boxes, ready for any viewer.

    Args:
        g: The building's Graph.
        model: The disciplines' designs as a coordination.Joined, or None for the building alone.

    web/index.html (three.js) draws it, embedded by viewer_html() or read from
    the JSON that write_scene() saves. x along the rows, y across, z up, metres.
    """
    v = design_values(g)
    shapes = {**layout_boxes(v), **layout_lines(v)}
    if model is not None and model.plan is not None:
        shapes["routes"] = model.plan.boxes(sent=model.settled)["routes"]
    if model is not None:
        shapes["pads"] = [p.area.box(0.0, p.high) for p in model.pads]
        shapes["work_fronts"] = [(*low, 0.0, *(b - a for a, b in zip(low, high)), MARKING) for low, high in model.fronts().values()]
    rb = DRAWING.rebar
    tubes = layout_tubes(v, rb.bend_segments, rb.lap_sleeve) if rb and rb.draw == "tubes" else {}
    layers = []
    for name, style in DRAWING.layers.items():       # YAML order is draw order, and order within a panel group
        items = shapes[name]
        if not items:
            continue                                 # e.g. a single row pair has no hot aisle
        failed = bool(style.check) and not g.get(style.check)
        color, label = style.color, style.label
        if failed:
            color, label = DRAWING.fail.color, label + DRAWING.fail.label_suffix
        layers.append({"name": name, "label": label, "color": color, "group": style.group,
                       "opacity": style.opacity, "failed": failed,
                       "outline": style.outline.model_dump() if style.outline else None,
                       style.kind: [[round(c, 4) for c in item] for item in items]})
        if name in tubes:                            # the same bars as solid round bars, for close views
            layers[-1]["tubes"] = [[round(c, 5) for c in t] for t in tubes[name]["tubes"]]
            layers[-1]["joints"] = [[round(c, 5) for c in j] for j in tubes[name]["joints"]]

    more, groups = equipment_layers(model) if model is not None else ([], [])
    layers += more

    slab_ok = v["slab_ok"]
    title = (f"{v['racks']} racks in {v['rows']} rows | hall "
             f"{g.shown(v['hall_length_m'], 'm')} x {g.shown(v['hall_width_m'], 'm')} | building "
             f"{g.shown(v['slab_length_m'], 'm')} x {g.shown(v['slab_width_m'], 'm')} | hall floor load "
             f"{g.shown(v['floor_load_kpa'], 'kPa')}, slab check {'PASS' if slab_ok else 'FAIL'}")
    def pt(p):
        return [round(c, 4) for c in p]

    # On the drawing a dimension shows its value; hovering it shows the node it comes from.
    dimensions = [{"name": dim["name"], "text": g.shown(v[dim["name"]], "m"),
                   "label": f"{dim['name']} = {g.text(v[dim['name']], 'm')}",
                   "start": pt(dim["start"]), "end": pt(dim["end"]),
                   "extensions": [[pt(a), pt(b)] for a, b in dim["extensions"]]}
                  for dim in layout_dimensions(v)]
    display = load_settings().display
    return {"title": title, "units": "m", "up": "z",
            "length_display": {"ft_in": display.system == "us" and display.us.get("m") == "ft-in",
                               "fraction": display.fraction},
            "hall": {"length_m": round(v["hall_length_m"], 4),
                     "width_m": round(v["hall_width_m"], 4),
                     "height_m": round(v["clear_height_m"], 4)},
            "building": {"length_m": round(v["slab_length_m"], 4),
                         "width_m": round(v["slab_width_m"], 4),
                         "height_m": round(max(b[5] for b in v["rooms"]), 4)},
            "rooms": [{"label": r.label, "size": f"{g.shown(b[3], 'm')} x {g.shown(b[4], 'm')}",
                       "box": pt(b)} for r, b in zip(g.layout.rooms.values(), v["rooms"])],
            "yards": [{"label": a.label, "size": f"{g.shown(b[3], 'm')} x {g.shown(b[4], 'm')}", "box": pt(b)}
                      for name, areas in (("yards", g.site.yards), ("keep_clear", SitePlan(g).site.keep_clear)) for a, b in zip(areas, shapes[name])]
                     + [{"label": r.label, "size": f"{g.shown(r.width, 'm')} wide", "box": pt(strips[0].box(0.0, 0.02))} for r in g.site.roads for strips in [SitePlan(g).roads[r.name]]]
                     if g.site else [],
            "layers": layers,
            "groups": [*DRAWING.groups, *(x for x in groups if x not in DRAWING.groups)],                # the layer panel's sections, in order
            "dimension_style": DRAWING.dimensions.model_dump(),
            "rebar_style": DRAWING.rebar.model_dump() if DRAWING.rebar else None,
            "wireframe": DRAWING.wireframe.model_dump() if DRAWING.wireframe else None,
            "default_theme": DRAWING.default_theme,
            "dimensions": dimensions}


MARKING = 0.02                                       # m: how thick a marking on the floor is drawn
KW_PER_TON = 3.516853                                # of cooling: 12,000 BTU/h
VIEWER_PAGE = Path(__file__).parent / "web" / "index.html"
_SCENE_SLOT = '<script id="loader">'          # the scene goes in just before this tag


THREE_FILES = "app/static/three/"                    # where Streamlit serves static/three, from the studio's own address


def viewer_html(scene_data, page=VIEWER_PAGE):
    """The three.js viewer page with the scene built in, for the studio to embed.

    The page reads window.SCENE before it tries scene.json, so this one line
    is all it needs. "</" is escaped so no text in the data can close the
    <script> tag early and turn the rest of it into HTML.
    """
    html = Path(page).read_text(encoding="utf-8")
    if html.count(_SCENE_SLOT) != 1:
        raise ValueError(f"{Path(page).name}: expected one {_SCENE_SLOT} to put the scene before")
    data = json.dumps(scene_data).replace("</", "<\\/")
    return html.replace(_SCENE_SLOT, f'<script>window.THREE_FILES = "{THREE_FILES}"; window.SCENE = {data};</script>\n{_SCENE_SLOT}')


def write_scene(g, path="web/scene.json"):
    """Save the scene as JSON for the three.js viewer."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(scene(g)), encoding="utf-8")
    return path


def render(g, path="view.html", open_browser=True):
    """Write the three.js viewer, with the current design built in, to an HTML file.

    Args:
        g: The design graph.
        path: The HTML file to write (generated; not committed).
        open_browser: Open the page in the default browser.

    Returns:
        The path written.
    """
    Path(path).write_text(viewer_html(scene(g)), encoding="utf-8")
    if open_browser:
        webbrowser.open(Path(path).resolve().as_uri())
    return path


if __name__ == "__main__":
    g = graph_engine.build_graph()
    print("wrote", write_scene(g))
    render(g)
