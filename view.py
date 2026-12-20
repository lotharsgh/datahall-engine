"""3D view of the data hall: rows of racks, hot and cold aisles, slab and hall shell.

The view only displays values the engine computed; it holds no engineering rules.
"""
from pathlib import Path
import json
import math
import webbrowser

import graph_engine
from units import load_settings
from standards import load_drawing

DRAWING = load_drawing()            # colours, opacity, outlines: standards/drawing.yaml

# Values the view reads from the graph.
VIEW_NODES = ["racks", "racks_per_row", "rows", "row_pairs",
              "rack_width_m", "rack_depth_m", "rack_height_m", "rack_gap_m", "row_length_m",
              "cold_aisle_m", "hot_aisle_m", "end_clearance_m", "side_clearance_m",
              "hall_length_m", "hall_width_m", "clear_height_m", "slab_thickness_m",
              "floor_load_kpa", "slab_ok",
              "footing_width_m", "footing_depth_m",
              "slab_cover_m", "footing_bottom_cover_m", "footing_side_cover_m",
              "footing_bars_bottom", "footing_bars_top", "footing_top_bar_depth_m",
              "footing_top_bar_offset_m", "corner_detail",
              "slab_bars_x", "slab_bars_y", "slab_bar_pitch_x_m", "slab_bar_pitch_y_m",
              "slab_bar_depth_m", "slab_bar_run_x_m", "slab_bar_run_y_m",
              "slab_lap_m", "slab_piece_reach_m", "footing_bottom_lap_m", "footing_top_lap_m"]

# One box as 8 corners and 12 triangles (2 per face), as Plotly's Mesh3d expects.
_I = [7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2]
_J = [3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3]
_K = [0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6]


def layout_boxes(v):
    """Turn computed values into boxes (x0, y0, z0, dx, dy, dz), grouped by layer.

    x runs along the rows, y across them. Rows come in front-to-front pairs
    across a cold aisle; hot aisles sit between pairs.
    """
    w, d, h = v["rack_width_m"], v["rack_depth_m"], v["rack_height_m"]
    cold, hot = v["cold_aisle_m"], v["hot_aisle_m"]
    per_row, pairs = int(v["racks_per_row"]), int(v["row_pairs"])
    x0 = v["end_clearance_m"]
    pitch = w + v["rack_gap_m"]              # rack centre to rack centre along a row
    row_len = v["row_length_m"]
    pair_pitch = 2 * d + cold + hot

    def pair_y(p):
        return v["side_clearance_m"] + p * pair_pitch

    racks, remaining = [], int(v["racks"])
    for r in range(int(v["rows"])):
        p, side = divmod(r, 2)
        y = pair_y(p) if side == 0 else pair_y(p) + d + cold
        n = min(per_row, remaining)
        remaining -= n
        racks += [(x0 + i * pitch, y, 0.0, w, d, h) for i in range(n)]

    cold_t = DRAWING.layers["cold_aisles"].thickness_m
    hot_t = DRAWING.layers["hot_aisles"].thickness_m
    cold_aisles = [(x0, pair_y(p) + d, 0.0, row_len, cold, cold_t) for p in range(pairs)]
    hot_aisles = [(x0, pair_y(p) + 2 * d + cold, 0.0, row_len, hot, hot_t)
                  for p in range(pairs - 1)]

    L, W = v["hall_length_m"], v["hall_width_m"]
    slab_t, ceiling = v["slab_thickness_m"], v["clear_height_m"]
    fw, fd = v["footing_width_m"], v["footing_depth_m"]
    ring = fd - slab_t                                # the footing below the slab
    footings = [(0.0, 0.0, -fd, L, fw, ring),         # along y = 0
                (0.0, W - fw, -fd, L, fw, ring),      # along y = W
                (0.0, fw, -fd, fw, W - 2 * fw, ring),     # along x = 0, between the two above
                (L - fw, fw, -fd, fw, W - 2 * fw, ring)]  # along x = L

    return {"footings": footings,
            "racks": racks,
            "cold_aisles": cold_aisles,
            "hot_aisles": hot_aisles,
            "slab": [(0.0, 0.0, -slab_t, L, W, slab_t)],
            "shell": [(0.0, 0.0, 0.0, L, W, ceiling)]}


def _pieces(run, lap, reach, staggered):
    """Stock pieces along one bar run: [(start, end), ...] in m from the run's start.

    Each piece reaches `reach` further than the last (its stock length less one lap).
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


def _ring_corners(L, W, offsets):
    """Corner points of one footing bar loop. offsets: in from the S, E, N, W edges, in m."""
    s, e, n, w = offsets
    return [(w, s), (L - e, s), (L - e, W - n), (w, W - n), (w, s)]


def layout_lines(v):
    """Turn computed values into line segments (x0, y0, z0, x1, y1, z1), grouped by layer.

    Args:
        v: Computed values by node name (lengths in m, counts as numbers,
            corner_detail 1 or 2).

    Returns:
        A dict of layer name to segments:
        slab_rebar: one mat each way at slab_bar_depth_m, each bar cut into stock
            pieces; every other bar staggered by half a piece.
        footing_rebar: bottom bars near the footing bottom, spread across its
            width; top bars at footing_top_bar_depth_m, the first on the anchor
            bolt line footing_top_bar_offset_m in from the outer edge. Detail 1: bars swap inner and outer at each
            corner (one long bar bent round). Detail 2: concentric loops.
        rebar_laps: where pieces overlap (slab laps), plus the pre-bent L corner
            bars of detail 2, which are all lap.
    """
    L, W, c = v["hall_length_m"], v["hall_width_m"], v["slab_cover_m"]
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

    fw, side = v["footing_width_m"], v["footing_side_cover_m"]
    detail = int(v["corner_detail"])
    rings = []
    top = v["footing_top_bar_offset_m"]              # on the anchor bolt line, from the outer edge
    for count, zf, first, alone, flap in [
            (int(v["footing_bars_bottom"]), -v["footing_depth_m"] + v["footing_bottom_cover_m"],
             side, fw / 2, v["footing_bottom_lap_m"]),                      # a lone bottom bar: mid-width
            (int(v["footing_bars_top"]), -v["footing_top_bar_depth_m"],
             top, top, v["footing_top_lap_m"])]:                            # a lone top bar: on its line
        if count == 1:
            offsets = [alone]
        else:
            offsets = [first + k * (fw - side - first) / (count - 1) for k in range(count)]
        for k, o in enumerate(offsets):
            swapped = offsets[count - 1 - k]          # the middle bar stays in the middle
            sides = (o, swapped, o, swapped) if detail == 1 else (o, o, o, o)
            corners = _ring_corners(L, W, sides)
            rings += [(x0, y0, zf, x1, y1, zf) for (x0, y0), (x1, y1) in zip(corners, corners[1:])]
            if detail == 2:                           # an L bar at each corner, legs one lap long
                for (cx, cy), (dx, dy), (ex, ey) in [((o, o), (1, 0), (0, 1)),
                                                     ((L - o, o), (-1, 0), (0, 1)),
                                                     ((L - o, W - o), (-1, 0), (0, -1)),
                                                     ((o, W - o), (1, 0), (0, -1))]:
                    laps += [(cx + dx * flap, cy + dy * flap, zf, cx, cy, zf),
                             (cx, cy, zf, cx + ex * flap, cy + ey * flap, zf)]
    return {"slab_rebar": bars, "footing_rebar": rings, "rebar_laps": laps}


def layout_dimensions(v):
    """Dimension strings for the drawing, drafting style: outside the hall, in tiers.

    Returns a list of dicts: node name, the dimension line (start, end) whose length
    equals that node's value, and two extension lines from the measured features out
    to just past the dimension line. Inner tier: a chain of the parts (one typical row
    pair across the hall, clearances and row along it). Outer tier: the overall size.
    x runs along the rows, y across them; everything sits on the floor plane.
    """
    w, d = v["rack_width_m"], v["rack_depth_m"]
    cold, hot = v["cold_aisle_m"], v["hot_aisle_m"]
    end, side = v["end_clearance_m"], v["side_clearance_m"]
    L, W, row = v["hall_length_m"], v["hall_width_m"], v["row_length_m"]
    st = DRAWING.dimensions
    off, gap, over, z = st.offset_m, st.extension_gap_m, st.extension_overshoot_m, 0.05

    def across(name, y0, y1, tier, x0, x1):
        """A dimension measured across the hall (along y), drawn beyond the x = 0 edge.
        x0 and x1 are where the two measured features begin (0 = the hall wall)."""
        xd = -tier * off
        return {"name": name, "start": (xd, y0, z), "end": (xd, y1, z),
                "extensions": [((x0 - gap, y0, z), (xd - over, y0, z)),
                               ((x1 - gap, y1, z), (xd - over, y1, z))]}

    def along(name, x0, x1, tier, y0, y1):
        """A dimension measured along the hall (along x), drawn beyond the y = 0 edge."""
        yd = -tier * off
        return {"name": name, "start": (x0, yd, z), "end": (x1, yd, z),
                "extensions": [((x0, y0 - gap, z), (x0, yd - over, z)),
                               ((x1, y1 - gap, z), (x1, yd - over, z))]}

    # Across the hall: the first row pair as the typical bay, then the overall width.
    ys = [0, side, side + d, side + d + cold, side + 2 * d + cold]
    names = ["side_clearance_m", "rack_depth_m", "cold_aisle_m", "rack_depth_m"]
    if v["row_pairs"] > 1:                           # a single pair has no hot aisle
        ys.append(ys[-1] + hot)
        names.append("hot_aisle_m")
    dims = [across(n, y0, y1, 1, 0 if y0 == 0 else end, end)
            for n, y0, y1 in zip(names, ys, ys[1:])]
    dims.append(across("hall_width_m", 0, W, 2, 0, 0))

    # Along the hall: clearance, row, clearance, then the overall length.
    xs = [0, end, end + row, L]
    dims += [along(n, x0, x1, 1, 0 if x0 == 0 else side, 0 if x1 == L else side)
             for n, x0, x1 in zip(["end_clearance_m", "row_length_m", "end_clearance_m"], xs, xs[1:])]
    dims.append(along("hall_length_m", 0, L, 2, 0, 0))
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


def boxes_mesh(boxes, color, name, opacity=1.0, group=None):
    """One Mesh3d trace holding many boxes (one trace per layer keeps it fast)."""
    import plotly.graph_objects as go
    xs, ys, zs, i, j, k = [], [], [], [], [], []
    for bx, by, bz, dx, dy, dz in boxes:
        base = len(xs)
        x1, y1, z1 = bx + dx, by + dy, bz + dz
        xs += [bx, bx, x1, x1, bx, bx, x1, x1]
        ys += [by, y1, y1, by, by, y1, y1, by]
        zs += [bz, bz, bz, bz, z1, z1, z1, z1]
        i += [base + n for n in _I]
        j += [base + n for n in _J]
        k += [base + n for n in _K]
    return go.Mesh3d(x=xs, y=ys, z=zs, i=i, j=j, k=k, color=color, opacity=opacity,
                     name=name, showlegend=True, flatshading=True, legendgroup=group)


def boxes_edges(boxes, color, width, name, group):
    """Outline every box with its 12 edges, in one line trace.
    A None between points lifts the pen, so many boxes fit in one trace."""
    import plotly.graph_objects as go
    xs, ys, zs = [], [], []
    for x, y, z, dx, dy, dz in boxes:
        X, Y, Z = x + dx, y + dy, z + dz
        bottom = [(x, y, z), (X, y, z), (X, Y, z), (x, Y, z), (x, y, z)]
        top = [(x, y, Z), (X, y, Z), (X, Y, Z), (x, Y, Z), (x, y, Z)]
        verticals = [[(x, y, z), (x, y, Z)], [(X, y, z), (X, y, Z)],
                     [(X, Y, z), (X, Y, Z)], [(x, Y, z), (x, Y, Z)]]
        for path in [bottom, top, *verticals]:
            for px, py, pz in path:
                xs.append(px); ys.append(py); zs.append(pz)
            xs.append(None); ys.append(None); zs.append(None)
    return go.Scatter3d(x=xs, y=ys, z=zs, mode="lines",
                        line=dict(color=color, width=width),
                        name=name, legendgroup=group, showlegend=False,
                        hoverinfo="skip")


def lines_trace(lines, color, name, group):
    """Draw line segments (such as rebar) as one Plotly line trace, with a legend entry.

    Args:
        lines: Segments as (x0, y0, z0, x1, y1, z1), in m.
        color: Line colour, "#RRGGBB".
        name: Legend label.
        group: Legend group, so the legend toggles the layer.

    Returns:
        A plotly Scatter3d trace.
    """
    import plotly.graph_objects as go
    xs, ys, zs = [], [], []
    for x0, y0, z0, x1, y1, z1 in lines:
        xs += [x0, x1, None]; ys += [y0, y1, None]; zs += [z0, z1, None]   # None lifts the pen
    return go.Scatter3d(x=xs, y=ys, z=zs, mode="lines", line=dict(color=color, width=2),
                        name=name, legendgroup=group, showlegend=True, hoverinfo="skip")


def scene(g):
    """The design as plain data: every layer's style and boxes, ready for any viewer.

    Both viewers draw this: make_figure() here, and web/index.html (three.js)
    from the JSON that write_scene() saves. x along the rows, y across, z up, metres.
    """
    v = {name: g.get(name) for name in VIEW_NODES}
    shapes = {**layout_boxes(v), **layout_lines(v)}
    layers = []
    for name, style in DRAWING.layers.items():       # YAML order is draw and legend order
        items = shapes[name]
        if not items:
            continue                                 # e.g. a single row pair has no hot aisle
        failed = bool(style.check) and not g.get(style.check)
        color, label = style.color, style.label
        if failed:
            color, label = DRAWING.fail.color, label + DRAWING.fail.label_suffix
        layers.append({"name": name, "label": label, "color": color,
                       "opacity": style.opacity, "failed": failed,
                       "outline": style.outline.model_dump() if style.outline else None,
                       style.kind: [[round(c, 4) for c in item] for item in items]})

    slab_ok = v["slab_ok"]
    title = (f"{v['racks']} racks in {v['rows']} rows | hall "
             f"{g.shown(v['hall_length_m'], 'm')} x {g.shown(v['hall_width_m'], 'm')} | floor load "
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
            "layers": layers,
            "dimension_style": DRAWING.dimensions.model_dump(),
            "dimensions": dimensions}


VIEWER_PAGE = Path(__file__).parent / "web" / "index.html"
_SCENE_SLOT = '<script type="importmap">'          # the scene goes in just before this tag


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
    return html.replace(_SCENE_SLOT, f"<script>window.SCENE = {data};</script>\n{_SCENE_SLOT}")


def write_scene(g, path="web/scene.json"):
    """Save the scene as JSON for the three.js viewer."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(scene(g)), encoding="utf-8")
    return path


def make_figure(g):
    """Build the 3D figure for the current design (used by render() and the studio app)."""
    import plotly.graph_objects as go
    s = scene(g)
    traces = []
    for layer in s["layers"]:
        name = layer["name"]
        if "lines" in layer:
            traces.append(lines_trace(layer["lines"], layer["color"], layer["label"], group=name))
            continue
        boxes = layer["boxes"]
        traces.append(boxes_mesh(boxes, layer["color"], layer["label"],
                                 opacity=layer["opacity"], group=name))
        if layer["outline"]:
            traces.append(boxes_edges(boxes, layer["outline"]["color"], layer["outline"]["width"],
                                      f"{layer['label']} outlines", group=name))

    fig = go.Figure(traces)
    fig.update_layout(title=s["title"],
                      scene=dict(aspectmode="data",
                                 xaxis_title="Length (m)",
                                 yaxis_title="Width (m)",
                                 zaxis_title="Height (m)"))
    return fig


def render(g, path="view.html", open_browser=True):
    """Write an interactive 3D view of the current design to an HTML file."""
    make_figure(g).write_html(path, include_plotlyjs="cdn")
    if open_browser:
        webbrowser.open(Path(path).resolve().as_uri())
    return path


if __name__ == "__main__":
    g = graph_engine.build_graph()
    print("wrote", write_scene(g))
    render(g)
