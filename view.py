"""3D view of the data hall: rows of racks, hot and cold aisles, slab and hall shell.

The view only displays values the engine computed; it holds no engineering rules.
"""
from pathlib import Path
import webbrowser

import graph_engine

# Values the view reads from the graph.
VIEW_NODES = ["racks", "racks_per_row", "rows", "row_pairs",
              "rack_width_m", "rack_depth_m", "rack_height_m",
              "cold_aisle_m", "hot_aisle_m", "end_clearance_m", "side_clearance_m",
              "hall_length_m", "hall_width_m", "floor_load_kpa", "slab_ok"]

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
    row_len = per_row * w
    pair_pitch = 2 * d + cold + hot

    def pair_y(p):
        return v["side_clearance_m"] + p * pair_pitch

    racks, remaining = [], int(v["racks"])
    for r in range(int(v["rows"])):
        p, side = divmod(r, 2)
        y = pair_y(p) if side == 0 else pair_y(p) + d + cold
        n = min(per_row, remaining)
        remaining -= n
        racks += [(x0 + i * w, y, 0.0, w * 0.95, d, h) for i in range(n)]

    cold_aisles = [(x0, pair_y(p) + d, 0.0, row_len, cold, 0.02) for p in range(pairs)]
    hot_aisles = [(x0, pair_y(p) + 2 * d + cold, 0.0, row_len, hot, 0.02)
                  for p in range(pairs - 1)]

    L, W = v["hall_length_m"], v["hall_width_m"]
    return {"racks": racks,
            "cold_aisles": cold_aisles,
            "hot_aisles": hot_aisles,
            "slab": [(0.0, 0.0, -0.2, L, W, 0.2)],
            "shell": [(0.0, 0.0, 0.0, L, W, h + 2.0)]}


def boxes_mesh(boxes, color, name, opacity=1.0):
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
                     name=name, showlegend=True, flatshading=True)


def make_figure(g):
    """Build the 3D figure for the current design (used by render() and the studio app)."""
    import plotly.graph_objects as go
    v = {name: g.get(name) for name in VIEW_NODES}
    b = layout_boxes(v)

    slab_ok = v["slab_ok"]
    traces = [
        boxes_mesh(b["slab"], "#B4B2A9" if slab_ok else "#E24B4A",
                   "Slab" if slab_ok else "Slab (fails load check)"),
        boxes_mesh(b["racks"], "#444441", "Racks"),
        boxes_mesh(b["cold_aisles"], "#378ADD", "Cold aisles"),
        boxes_mesh(b["shell"], "#D3D1C7", "Hall shell", opacity=0.15),
    ]
    if b["hot_aisles"]:
        traces.insert(3, boxes_mesh(b["hot_aisles"], "#E24B4A", "Hot aisles"))

    title = (f"{v['racks']} racks in {v['rows']} rows | hall "
             f"{v['hall_length_m']:.1f} x {v['hall_width_m']:.1f} m | floor load "
             f"{v['floor_load_kpa']:.2f} kPa, slab check {'PASS' if slab_ok else 'FAIL'}")

    fig = go.Figure(traces)
    fig.update_layout(title=title,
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
    render(graph_engine.build_graph())
