"""Flow and transition diagrams: Sankey, Chord, Alluvial, Parallel Sets, Circular Sankey, Geographic Flow Map."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from flowviz import geometry as G
from flowviz import style as S
from flowviz.charts._common import (
    ORDER_OPTIONS, apply_threshold, blank_axes, edges, fade, highlight_control, link_colors, node_limit_warning, node_order, opts_agg, poly_trace, text_color,
)
from flowviz.mapping import MappingError, aggregate, handle_missing
from flowviz.registry import CATEGORICAL, NUMERIC, ChartSpec, Control, FieldSpec, RenderResult, register

SRC = FieldSpec("source", "Source", CATEGORICAL, hints=("source", "from", "origin", "start"))
TGT = FieldSpec("target", "Target", CATEGORICAL, hints=("target", "to", "destination", "end"))
VAL = FieldSpec("value", "Value / weight", NUMERIC, required=False, help="Leave empty to count rows.", hints=("value", "weight", "amount", "count", "volume", "flow"))
CS = "Chart settings"


# ===================================================================== Sankey
def render_sankey(df, mapping, o, style) -> RenderResult:
    e = apply_threshold(edges(df, mapping), o["min_flow"])
    totals = pd.concat([e.groupby("source")["value"].sum(), e.groupby("target")["value"].sum()], axis=1).max(axis=1)
    nodes = node_order(list(dict.fromkeys(list(e["source"]) + list(e["target"]))), o["node_order"], totals.to_dict())
    idx = {n: i for i, n in enumerate(nodes)}
    cmap = S.color_map(nodes, style)
    hl = o.get("highlight") or []
    total = float(e["value"].sum())
    labels = [S.label_text(n, totals.get(n, 0), total, style) for n in nodes]
    if not o["show_values"] and style.get("label_mode") == "name":
        pass
    fig = go.Figure(go.Sankey(
        orientation="h" if o["orientation"] == "horizontal" else "v",
        arrangement=o["arrangement"],
        valueformat=S.d3_format(style),
        node=dict(
            label=labels, pad=o["node_padding"], thickness=o["node_width"], align=o["node_align"],
            color=[fade(cmap[n], n, hl, style["opacity"]) for n in nodes],
            line=dict(color=o["node_border_color"], width=o["node_border"]),
            customdata=nodes,
            hovertemplate="%{customdata}<br>Total: %{value}<extra></extra>" if style["tooltips"] else None,
            hoverinfo=None if style["tooltips"] else "none",
        ),
        link=dict(
            source=[idx[s] for s in e["source"]], target=[idx[t] for t in e["target"]], value=e["value"],
            color=link_colors(e, o["link_color"], cmap, style, o["link_opacity"], hl),
            label=[S.fmt_value(v, style) if o["show_values"] else "" for v in e["value"]],
            customdata=np.c_[e["source"], e["target"]],
            hovertemplate="%{customdata[0]} → %{customdata[1]}<br>%{value}<extra></extra>" if style["tooltips"] else None,
            hoverinfo=None if style["tooltips"] else "none",
        ),
        textfont=dict(size=style["label_size"], color=text_color(style)),
    ))
    warns = node_limit_warning(len(nodes), 150)
    return RenderResult(fig, warnings=warns, stats={"nodes": len(nodes), "links": len(e), "total": total})


register(ChartSpec(
    id="sankey", name="Sankey Diagram", category="flow", icon=":material/account_tree:",
    description="Shows how quantities flow between stages; link widths are proportional to the flow.",
    use_cases=("Energy or budget allocation", "Customer journeys and funnels", "Employee mobility between departments"),
    fields=(SRC, TGT, VAL),
    controls=(
        Control("node_width", "Node width", "int", 18, CS, min=2, max=60),
        Control("node_padding", "Node padding", "int", 14, CS, min=0, max=80),
        Control("node_align", "Node alignment", "select", "justify", CS, options=("justify", "left", "right", "center")),
        Control("arrangement", "Node arrangement", "select", "snap", CS, options=("snap", "perpendicular", "freeform", "fixed"), help="How nodes may be dragged/positioned. 'fixed' keeps data order."),
        Control("node_order", "Stage/node ordering", "select", "data order", CS, options=ORDER_OPTIONS),
        Control("orientation", "Orientation", "select", "horizontal", CS, options=("horizontal", "vertical")),
        Control("link_opacity", "Link opacity", "slider", 0.45, CS, min=0.05, max=1.0, step=0.05),
        Control("link_color", "Link color by", "select", "source", CS, options=("source", "target", "weight", "neutral")),
        Control("min_flow", "Minimum flow threshold", "float", 0.0, CS, min=0.0, help="Flows smaller than this are hidden."),
        Control("show_values", "Show flow values on hover labels", "toggle", True, CS),
        Control("node_border", "Node border width", "float", 0.5, CS, min=0.0, max=5.0, step=0.5),
        Control("node_border_color", "Node border color", "color", "#FFFFFF", CS),
        highlight_control("source+target"),
    ),
    render=render_sankey,
    features=frozenset({"labels", "tooltips", "highlight"}),
    doc="Each row is a flow from a source node to a target node. Multi-stage diagrams chain rows (A→B, B→C). Values are summed per source–target pair.",
))


# ===================================================================== Chord / circular layout core
def _matrix(e: pd.DataFrame, order: list[str]) -> np.ndarray:
    idx = {n: i for i, n in enumerate(order)}
    m = np.zeros((len(order), len(order)))
    for s, t, v in e[["source", "target", "value"]].itertuples(index=False):
        m[idx[s], idx[t]] += v
    return m


def _circle_layout(group_size: np.ndarray, gap_deg: float, start_deg: float, clockwise=True):
    n = len(group_size)
    gap = math.radians(gap_deg)
    avail = 2 * math.pi - gap * n
    if avail <= 0:
        raise MappingError("Gap between categories is too large for this many categories.")
    k = avail / max(group_size.sum(), 1e-12)
    sign = -1 if clockwise else 1
    a = math.radians(90 - start_deg)
    spans = []
    for i in range(n):
        w = group_size[i] * k
        spans.append((a, a + sign * w))
        a += sign * (w + gap)
    return spans, k, sign


def _circle_labels(fig, order, spans, radius, style, rotate=True, values=None, total=None):
    tc = text_color(style)
    for i, (a0, a1) in enumerate(spans):
        mid = (a0 + a1) / 2
        txt = S.label_text(order[i], values[i] if values is not None else None, total, style)
        if not txt:
            continue
        x, y = G.polar(radius, mid)
        deg = math.degrees(mid) % 360
        left = 90 < deg < 270
        fig.add_annotation(x=x, y=y, text=S.esc(txt), showarrow=False, font=dict(size=style["label_size"], color=tc),
                           xanchor=("right" if left else "left") if rotate else "center", textangle=(-(deg - 180) if left else -deg) if rotate else 0)


def render_chord(df, mapping, o, style) -> RenderResult:
    e = edges(df, mapping)
    if not o["self_links"]:
        e = e[e["source"] != e["target"]]
    if e.empty:
        raise MappingError("No relationships remain (self-connections are hidden).")
    nodes = list(dict.fromkeys(list(e["source"]) + list(e["target"])))
    tmp = _matrix(e, nodes)
    weights = dict(zip(nodes, tmp.sum(0) + tmp.sum(1)))
    order = node_order(nodes, o["order"], weights)
    m = _matrix(e, order)
    directed = o["directed"]
    if not directed:
        m = m + m.T - np.diag(np.diag(m))
        size = m.sum(1)
    else:
        size = m.sum(1) + m.sum(0)
    spans, k, sign = _circle_layout(size, o["gap"], o["start_angle"])
    cmap = S.color_map(order, style)
    hl = o.get("highlight") or []
    r_in, r_out = o["inner_radius"], o["inner_radius"] + o["arc_thickness"]
    n = len(order)
    # segment positions: out[i][j] and in[i][j] spans on arc i
    out_seg, in_seg = {}, {}
    for i in range(n):
        a = spans[i][0]
        for j in range(n):
            w = m[i, j] * k * sign
            out_seg[i, j] = (a, a + w)
            a += w
        if directed:
            for j in range(n):
                w = m[j, i] * k * sign
                in_seg[i, j] = (a, a + w)
                a += w
    fig = go.Figure()
    total = float(m.sum() if directed else np.triu(m).sum())
    ribbons = 0
    for i in range(n):
        for j in range(n):
            v = m[i, j]
            if v <= 0 or (not directed and j < i):
                continue
            s0, s1 = out_seg[i, j]
            t0, t1 = in_seg[j, i] if directed else out_seg[j, i]
            if i == j and not directed:
                mid = (s0 + s1) / 2
                s0, s1, t0, t1 = s0, mid, mid, s1
            xy = G.ribbon(r_in, s0, s1, t0, t1, o["ribbon_curvature"], 40)
            ckey = order[i] if o["ribbon_color"] == "source" else order[j]
            col = cmap[ckey] if o["ribbon_color"] != "neutral" else "#94A3B8"
            is_hl = not hl or {order[i], order[j]} & set(map(str, hl))
            arrow = "→" if directed else "↔"
            label = f"{order[i]} {arrow} {order[j]}: {S.fmt_value(v, style)}"
            if directed and m[j, i] > 0 and i != j:
                label += f"<br>{order[j]} → {order[i]}: {S.fmt_value(m[j, i], style)}"
            fig.add_trace(poly_trace(xy, S.rgba(col, o["ribbon_opacity"] * (1 if is_hl else 0.12)), label, line_color=S.rgba(col, 0.6 if is_hl else 0.1), line_width=0.5, style=style))
            ribbons += 1
    for i, nm in enumerate(order):
        xy = G.annular_sector(r_in + 0.005, r_out, spans[i][0], spans[i][1], 40)
        hover = f"{nm}<br>Total: {S.fmt_value(size[i], style)}"
        fig.add_trace(poly_trace(xy, fade(cmap[nm], nm, hl, style["opacity"]), nm, hover=hover, style=style, legendgroup=nm, showlegend=True))
    _circle_labels(fig, order, spans, r_out + 0.04, style, o["label_rotation"] == "radial", size, size.sum())
    lim = r_out + 0.45
    fig.update_xaxes(range=[-lim, lim])
    fig.update_yaxes(range=[-lim, lim])
    blank_axes(fig)
    return RenderResult(fig, warnings=node_limit_warning(n, 40, "categories"), stats={"nodes": n, "links": ribbons, "total": total})


register(ChartSpec(
    id="chord", name="Chord Diagram", category="flow", icon=":material/donut_large:",
    description="Arranges categories around a circle and connects them with ribbons sized by the strength of their relationship.",
    use_cases=("Trade between countries", "Migration between regions", "Cross-department collaboration"),
    fields=(SRC, TGT, VAL),
    controls=(
        Control("inner_radius", "Inner radius", "slider", 1.0, CS, min=0.5, max=1.5, step=0.05),
        Control("arc_thickness", "Arc thickness", "slider", 0.08, CS, min=0.01, max=0.4, step=0.01),
        Control("ribbon_opacity", "Ribbon opacity", "slider", 0.6, CS, min=0.05, max=1.0, step=0.05),
        Control("gap", "Gap between categories (°)", "slider", 2.0, CS, min=0.0, max=15.0, step=0.5),
        Control("start_angle", "Starting angle (°)", "slider", 0.0, CS, min=0.0, max=360.0, step=5.0),
        Control("order", "Category ordering", "select", "by value (desc)", CS, options=ORDER_OPTIONS),
        Control("directed", "Directed relationships", "toggle", True, CS, help="Directed: each end of a ribbon is sized by the flow in that direction. Undirected: A→B and B→A are combined."),
        Control("self_links", "Show self-connections", "toggle", False, CS),
        Control("ribbon_color", "Ribbon color by", "select", "source", CS, options=("source", "target", "neutral")),
        Control("ribbon_curvature", "Ribbon curvature", "slider", 0.0, CS, min=0.0, max=0.8, step=0.05, help="0 bends ribbons through the center; higher values keep them closer to the rim."),
        Control("label_rotation", "Label orientation", "select", "radial", CS, options=("radial", "horizontal")),
        highlight_control("source+target"),
    ),
    render=render_chord, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}), max_nodes=60,
    doc="Each row is a relationship between two categories with an optional weight. Works best with 4–30 categories.",
))


# ===================================================================== Alluvial
def _stage_frame(df, mapping, min_stages=2):
    stages = [c for c in (mapping.get("stages") or []) if c]
    if len(stages) < min_stages:
        raise MappingError(f"Select at least {min_stages} stage columns.")
    v = mapping.get("value")
    how, policy = opts_agg(mapping)
    d = handle_missing(df, stages + ([v] if v else []), policy)
    d = d.assign(**{f"__st{i}": d[c].astype(str) for i, c in enumerate(stages)})
    keys = [f"__st{i}" for i in range(len(stages))]
    p = aggregate(d, keys, v, how if v else "count", out="value")
    p = p[p["value"] > 0]
    if p.empty:
        raise MappingError("No positive values to display.")
    return stages, keys, p


def render_alluvial(df, mapping, o, style) -> RenderResult:
    stages, keys, p = _stage_frame(df, mapping)
    total = float(p["value"].sum())
    nst = len(keys)
    color_stage = min(int(o["color_stage"]) - 1, nst - 1)
    cats = {}
    for k in keys:
        w = p.groupby(k)["value"].sum().to_dict()
        cats[k] = node_order(list(p[k].unique()), o["flow_sort"], w)
    cmap = S.color_map(cats[keys[color_stage]], style)
    hl = set(map(str, o.get("highlight") or []))
    gap = o["spacing"] * total
    xs = np.linspace(0, 1, nst)
    sw = o["stratum_width"]
    fig = go.Figure()
    tc = text_color(style)
    # stratum positions
    ypos = {}
    for k in keys:
        y = 0.0
        for c in cats[k]:
            h = float(p.loc[p[k] == c, "value"].sum())
            ypos[k, c] = (y, y + h)
            y += h + gap
    ytop = max(v[1] for v in ypos.values())
    rank = {k: {c: i for i, c in enumerate(cats[k])} for k in keys}
    colk = keys[color_stage]
    for a in range(nst - 1):
        ka, kb = keys[a], keys[a + 1]
        seg = p.groupby([ka, kb, colk], sort=False)["value"].sum().reset_index() if colk not in (ka, kb) else p.groupby([ka, kb], sort=False)["value"].sum().reset_index()
        if colk not in seg:
            seg[colk] = seg[ka if colk == ka else kb]
        crank = rank[colk]
        out_order = seg.assign(r1=seg[ka].map(rank[ka]), r2=seg[kb].map(rank[kb]), r3=seg[colk].map(crank)).sort_values(["r1", "r2", "r3"])
        in_order = seg.assign(r1=seg[kb].map(rank[kb]), r2=seg[ka].map(rank[ka]), r3=seg[colk].map(crank)).sort_values(["r1", "r2", "r3"])
        off_out = {c: ypos[ka, c][0] for c in cats[ka]}
        off_in = {c: ypos[kb, c][0] for c in cats[kb]}
        y_out, y_in = {}, {}
        for idx, r in out_order.iterrows():
            y_out[idx] = (off_out[r[ka]], off_out[r[ka]] + r["value"])
            off_out[r[ka]] += r["value"]
        for idx, r in in_order.iterrows():
            y_in[idx] = (off_in[r[kb]], off_in[r[kb]] + r["value"])
            off_in[r[kb]] += r["value"]
        for idx, r in seg.iterrows():
            (o0, o1), (i0, i1) = y_out[idx], y_in[idx]
            band = G.flow_band(xs[a] + sw / 2, ytop - o0, ytop - o1, xs[a + 1] - sw / 2, ytop - i0, ytop - i1, o["curvature"], 30)
            col = cmap[str(r[colk])]
            dim = bool(hl) and not ({str(r[ka]), str(r[kb]), str(r[colk])} & hl)
            name = f"{stages[a]}: {r[ka]} → {stages[a + 1]}: {r[kb]}<br>{S.fmt_value(r['value'], style)} ({r['value'] / total:.1%})"
            fig.add_trace(poly_trace(band, S.rgba(col, o["flow_opacity"] * (0.12 if dim else 1)), name, style=style))
    for ai, k in enumerate(keys):
        for c in cats[k]:
            y0, y1 = ypos[k, c]
            x0, x1 = xs[ai] - sw / 2, xs[ai] + sw / 2
            box = np.array([[x0, ytop - y0], [x1, ytop - y0], [x1, ytop - y1], [x0, ytop - y1], [x0, ytop - y0]])
            col = cmap.get(str(c), o["stratum_color"]) if k == colk else o["stratum_color"]
            v = y1 - y0
            fig.add_trace(poly_trace(box, S.rgba(col, style["opacity"]), f"{stages[ai]}: {c}<br>{S.fmt_value(v, style)} ({v / total:.1%})", line_color="#FFFFFF", line_width=1, style=style))
            txt = S.label_text(c, v, total, style)
            if txt:
                anchor = "left" if ai < nst - 1 else "right"
                fig.add_annotation(x=x1 + 0.005 if ai < nst - 1 else x0 - 0.005, y=ytop - (y0 + y1) / 2, text=S.esc(txt), showarrow=False, xanchor=anchor, font=dict(size=style["label_size"], color=tc))
        if o["stage_labels"]:
            fig.add_annotation(x=xs[ai], y=ytop + gap * 0.4 + total * 0.02, text=f"<b>{S.esc(stages[ai])}</b>", showarrow=False, yanchor="bottom", font=dict(size=style["label_size"] + 1, color=tc))
    for c in cats[colk]:  # legend
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=10, color=cmap[str(c)], symbol="square"), name=str(c), showlegend=True))
    fig.update_xaxes(range=[-0.08, 1.08])
    fig.update_yaxes(range=[-gap, ytop + total * 0.08 + gap])
    blank_axes(fig, equal=False)
    return RenderResult(fig, warnings=node_limit_warning(len(p), 3000, "paths"), stats={"paths": len(p), "stages": nst, "total": total})


STAGES = FieldSpec("stages", "Stages (ordered)", CATEGORICAL, multi=True, min_count=2, hints=("stage", "step", "year", "level", "status", "from", "to"), help="Pick 2 or more categorical columns in the order they should appear.")
register(ChartSpec(
    id="alluvial", name="Alluvial Diagram", category="flow", icon=":material/waves:",
    description="Follows the same population across several categorical stages, showing how groups split and merge.",
    use_cases=("Employee performance transitions across review cycles", "Customer segment migration over time", "Survey answer consistency"),
    fields=(STAGES, VAL),
    controls=(
        Control("stratum_width", "Stratum width", "slider", 0.035, CS, min=0.005, max=0.15, step=0.005),
        Control("curvature", "Flow curvature", "slider", 0.5, CS, min=0.0, max=1.0, step=0.05),
        Control("flow_sort", "Category sorting", "select", "by value (desc)", CS, options=ORDER_OPTIONS),
        Control("color_stage", "Color flows by stage #", "int", 1, CS, min=1, max=12, help="1 = first selected stage."),
        Control("flow_opacity", "Flow opacity", "slider", 0.55, CS, min=0.05, max=1.0, step=0.05),
        Control("stage_labels", "Show stage labels", "toggle", True, CS),
        Control("spacing", "Category spacing", "slider", 0.02, CS, min=0.0, max=0.15, step=0.005),
        Control("stratum_color", "Neutral stratum color", "color", "#64748B", CS),
        highlight_control("stages"),
    ),
    render=render_alluvial, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}),
    doc="Each row is an individual or group with a category per stage column (wide format), optionally with a count/weight column.",
))


# ===================================================================== Parallel sets
def render_parsets(df, mapping, o, style) -> RenderResult:
    stages, keys, p = _stage_frame(df, mapping)
    color_dim = min(int(o["color_dim"]) - 1, len(keys) - 1)
    total = float(p["value"].sum())
    dims = []
    for k, label in zip(keys, stages):
        w = p.groupby(k)["value"].sum().to_dict()
        order = node_order(list(p[k].unique()), o["category_order"], w)
        dims.append(dict(values=p[k], label=label, categoryorder="array", categoryarray=order))
    cats = list(dict.fromkeys(dims[color_dim]["categoryarray"]))
    cmap = S.color_map(cats, style)
    hl = set(map(str, o.get("highlight") or []))
    code = {c: i for i, c in enumerate(cats)}
    n = max(len(cats), 1)
    scale = []
    for c, i in code.items():
        alpha = o["ribbon_opacity"] * (0.12 if hl and c not in hl else 1)
        scale += [[i / n, S.rgba(cmap[c], alpha)], [(i + 1) / n, S.rgba(cmap[c], alpha)]]
    hoverinfo = {"count": "count", "percent": "probability", "count + percent": "count+probability"}[o["display"]] if style["tooltips"] else "skip"
    pad = (1 - o["ribbon_scale"]) / 2
    fig = go.Figure(go.Parcats(
        dimensions=dims, counts=p["value"],
        line=dict(color=p[keys[color_dim]].map(code) + 0.5, colorscale=scale, cmin=0, cmax=n, shape="hspline" if o["curved"] else "linear"),
        arrangement=o["arrangement"], bundlecolors=o["bundle"], sortpaths=o["sortpaths"], hoveron=o["hoveron"], hoverinfo=hoverinfo,
        labelfont=dict(size=style["label_size"] + 1, color=text_color(style)), tickfont=dict(size=style["label_size"], color=text_color(style)),
        domain=dict(y=[pad, 1 - pad]),
    ))
    return RenderResult(fig, stats={"paths": len(p), "total": total})


register(ChartSpec(
    id="parallel_sets", name="Parallel Sets Diagram", category="flow", icon=":material/view_column:",
    description="Shows frequencies of combinations across several categorical dimensions using proportional ribbons.",
    use_cases=("Passenger/customer demographics", "Survey cross-tabulation", "Product configuration combinations"),
    fields=(FieldSpec("stages", "Categorical dimensions (ordered)", CATEGORICAL, multi=True, min_count=2, hints=("segment", "region", "channel", "class", "gender", "age", "plan", "tier", "status")), VAL),
    controls=(
        Control("category_order", "Category ordering", "select", "by value (desc)", CS, options=ORDER_OPTIONS),
        Control("color_dim", "Color by dimension #", "int", 1, CS, min=1, max=12),
        Control("ribbon_opacity", "Ribbon opacity", "slider", 0.7, CS, min=0.05, max=1.0, step=0.05),
        Control("ribbon_scale", "Ribbon width (vertical fill)", "slider", 1.0, CS, min=0.3, max=1.0, step=0.05, help="Scales the height used by bars and ribbons; widths stay proportional to frequency."),
        Control("curved", "Curved ribbons", "toggle", True, CS),
        Control("display", "Show in tooltips", "select", "count + percent", CS, options=("count", "percent", "count + percent")),
        Control("arrangement", "Drag behavior", "select", "perpendicular", CS, options=("perpendicular", "freeform", "fixed"), help="Drag dimensions and categories to reorder them interactively."),
        Control("bundle", "Bundle ribbons by color", "toggle", True, CS),
        Control("sortpaths", "Sort paths", "select", "forward", CS, options=("forward", "backward")),
        Control("hoveron", "Hover target", "select", "color", CS, options=("color", "category", "dimension")),
        highlight_control("stages"),
    ),
    render=render_parsets, features=frozenset({"tooltips", "highlight"}),
    doc="Each row is a record (or a group with a count column) with one category per dimension column.",
))


# ===================================================================== Circular Sankey
def _barycentric_order(nodes, m, iters=8):
    order = list(nodes)
    n = len(order)
    for _ in range(iters):
        pos = {nm: i for i, nm in enumerate(order)}
        idx = {nm: i for i, nm in enumerate(nodes)}
        bary = {}
        for nm in order:
            i = idx[nm]
            w = m[i, :] + m[:, i]
            if w.sum() == 0:
                bary[nm] = pos[nm]
                continue
            angles = np.array([2 * math.pi * pos[nodes[j]] / n for j in range(n)])
            bary[nm] = (math.atan2((w * np.sin(angles)).sum(), (w * np.cos(angles)).sum()) % (2 * math.pi)) / (2 * math.pi) * n
        order = sorted(order, key=lambda x: bary[x])
    return order


def render_circular_sankey(df, mapping, o, style) -> RenderResult:
    e = apply_threshold(edges(df, mapping), o["min_flow"])
    nodes = list(dict.fromkeys(list(e["source"]) + list(e["target"])))
    m0 = _matrix(e, nodes)
    mode = o["cycles"]
    if mode == "net flows only":
        net = m0 - m0.T
        m0 = np.where(net > 0, net, 0)
    elif mode == "hide backflows":
        m0 = np.where(np.tril(np.ones_like(m0), -1) * (m0.T > 0) * (m0 <= m0.T) > 0, 0, m0)
    if not o["self_loops"]:
        np.fill_diagonal(m0, 0)
    weights = dict(zip(nodes, m0.sum(0) + m0.sum(1)))
    order = _barycentric_order(nodes, m0) if o["node_order"] == "minimize crossings" else node_order(nodes, o["node_order"], weights)
    idx0 = {n: i for i, n in enumerate(nodes)}
    perm = [idx0[n] for n in order]
    m = m0[np.ix_(perm, perm)]
    size = np.maximum(m.sum(1), m.sum(0))  # throughput
    if size.sum() == 0:
        raise MappingError("No flows remain after cycle handling.")
    spans, k, sign = _circle_layout(np.where(size > 0, size, size.max() * 0.02), o["gap"], o["start_angle"])
    cmap = S.color_map(order, style)
    hl = set(map(str, o.get("highlight") or []))
    R = o["radius"]
    th = o["link_scale"]
    n = len(order)
    fig = go.Figure()
    out_off = {i: spans[i][0] for i in range(n)}
    in_off = {i: spans[i][0] for i in range(n)}
    total = float(m.sum())
    for i in range(n):
        for j in range(n):
            v = m[i, j]
            if v <= 0:
                continue
            w = v * k * sign * th
            s0, s1 = out_off[i], out_off[i] + w
            out_off[i] = s1 + (v * k * sign * (1 - th))
            t0, t1 = in_off[j], in_off[j] + w
            in_off[j] = t1 + (v * k * sign * (1 - th))
            col = cmap[order[i]] if o["link_color"] == "source" else (cmap[order[j]] if o["link_color"] == "target" else "#94A3B8")
            dim = bool(hl) and not ({order[i], order[j]} & hl)
            if i == j:  # self loop drawn outside the ring
                mid = (s0 + s1) / 2
                xy = np.vstack([G.arc_points(R, s0, s1, 10), G.bezier(np.array([G.polar(R, s1), G.polar(R * 1.35, mid + 0.25), G.polar(R * 1.35, mid - 0.25), G.polar(R, s0)]), 30)])
            else:
                xy = G.ribbon(R - o["node_thickness"], s0, s1, t1, t0, o["curvature"], 46)
            fig.add_trace(poly_trace(xy, S.rgba(col, o["link_opacity"] * (0.1 if dim else 1)), f"{order[i]} → {order[j]}: {S.fmt_value(v, style)} ({v / total:.1%})", style=style))
            if o["arrows"] and i != j:
                tm = (t0 + t1) / 2
                r0 = R - o["node_thickness"]
                tip = np.array(G.polar(r0, tm))
                base1, base2 = np.array(G.polar(r0 * 0.9, t0)), np.array(G.polar(r0 * 0.9, t1))
                tri = np.vstack([base1, tip, base2, base1])
                fig.add_trace(poly_trace(tri, S.rgba(col, min(1, o["link_opacity"] + 0.3) * (0.1 if dim else 1)), f"→ {order[j]}", style=style))
    for i, nm in enumerate(order):
        xy = G.annular_sector(R - o["node_thickness"], R, spans[i][0], spans[i][1], 40)
        hover = f"{nm}<br>Outflow: {S.fmt_value(m[i].sum(), style)}<br>Inflow: {S.fmt_value(m[:, i].sum(), style)}"
        fig.add_trace(poly_trace(xy, fade(cmap[nm], nm, hl, style["opacity"]), nm, hover=hover, style=style, legendgroup=nm, showlegend=True))
    _circle_labels(fig, order, spans, R + 0.05, style, True, size, size.sum())
    lim = R + 0.55
    fig.update_xaxes(range=[-lim, lim])
    fig.update_yaxes(range=[-lim, lim])
    blank_axes(fig)
    cyc = int(((m > 0) & (m.T > 0)).sum() // 2)
    w = node_limit_warning(n, 40)
    if cyc and mode == "show all":
        w.append(f"{cyc} reciprocal flow pair(s) (cycles) detected — use 'Cycle handling' to show net flows only.")
    return RenderResult(fig, warnings=w, stats={"nodes": n, "links": int((m > 0).sum()), "cycles": cyc, "total": total})


register(ChartSpec(
    id="circular_sankey", name="Circular Sankey Diagram", category="flow", icon=":material/cycle:",
    description="A directed flow diagram with nodes arranged around a circle — ideal for cyclical processes and backflows.",
    use_cases=("Website navigation loops", "Recycling and circular economy flows", "Inter-team handoffs and rework"),
    fields=(SRC, TGT, VAL),
    controls=(
        Control("radius", "Circle radius", "slider", 1.0, CS, min=0.6, max=1.6, step=0.05),
        Control("node_thickness", "Node thickness", "slider", 0.07, CS, min=0.02, max=0.3, step=0.01),
        Control("node_order", "Circular node ordering", "select", "minimize crossings", CS, options=ORDER_OPTIONS + ("minimize crossings",)),
        Control("start_angle", "Starting angle (°)", "slider", 0.0, CS, min=0.0, max=360.0, step=5.0),
        Control("gap", "Gap between nodes (°)", "slider", 3.0, CS, min=0.0, max=15.0, step=0.5),
        Control("arrows", "Directional flow indicators", "toggle", True, CS),
        Control("curvature", "Link curvature", "slider", 0.15, CS, min=0.0, max=0.8, step=0.05),
        Control("link_scale", "Link thickness (share of node arc)", "slider", 0.9, CS, min=0.1, max=1.0, step=0.05),
        Control("link_opacity", "Link opacity", "slider", 0.55, CS, min=0.05, max=1.0, step=0.05),
        Control("link_color", "Link color by", "select", "source", CS, options=("source", "target", "neutral")),
        Control("cycles", "Cycle / backflow handling", "select", "show all", CS, options=("show all", "net flows only", "hide backflows"), help="Net flows replaces A→B and B→A with their difference."),
        Control("self_loops", "Show self-loops", "toggle", True, CS),
        Control("min_flow", "Minimum flow threshold", "float", 0.0, CS, min=0.0),
        highlight_control("source+target"),
    ),
    render=render_circular_sankey, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}), max_nodes=60,
    doc="Each row is a directed flow source → target with an optional value. Cycles (A→B→A) are supported.",
))


# ===================================================================== Geographic flow map
ASSETS = Path(__file__).resolve().parent.parent / "assets"


@lru_cache(maxsize=1)
def world() -> dict:
    return json.loads((ASSETS / "world_110m.geojson").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def centroids() -> dict:
    """Name/ISO3 → (lon, lat) from the largest polygon of each bundled country."""
    out = {}
    for f in world()["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        ring = max((np.array(p[0]) for p in polys), key=lambda a: len(a))
        lon, lat = ring[:, 0].mean(), ring[:, 1].mean()
        for k in (f["properties"]["name"], f["properties"]["iso3"]):
            out[str(k).lower()] = (float(lon), float(lat))
    extra = {"usa": "united states of america", "united states": "united states of america", "us": "united states of america", "uk": "united kingdom", "russia": "russia", "south korea": "south korea", "uae": "united arab emirates"}
    for a, b in extra.items():
        if b in out:
            out.setdefault(a, out[b])
    return out


def project(lon, lat, proj: str, center_lon: float = 0.0):
    lon = (np.asarray(lon, dtype=float) - center_lon + 180) % 360 - 180
    lat = np.clip(np.asarray(lat, dtype=float), -85, 85)
    if proj == "Mercator":
        return lon, np.degrees(np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)))
    if proj == "Natural Earth":
        p = np.radians(lat)
        p2, p4 = p**2, p**4
        p6, p8, p10, p12 = p2 * p4, p4 * p4, p2 * p4 * p4, p4 * p4 * p4
        x = np.radians(lon) * (0.870700 - 0.131979 * p2 - 0.013791 * p4 + 0.003971 * p10 - 0.001529 * p12)
        y = p * (1.007226 + 0.015085 * p2 - 0.044475 * p6 + 0.028874 * p8 - 0.005916 * p10)
        return np.degrees(x), np.degrees(y)
    if proj == "Orthographic":
        lam, phi = np.radians(lon), np.radians(lat)
        vis = np.cos(phi) * np.cos(lam) >= 0
        x = np.degrees(np.cos(phi) * np.sin(lam)) * 1.0
        y = np.degrees(np.sin(phi))
        return np.where(vis, x, np.nan), np.where(vis, y, np.nan)
    return lon, lat  # Equirectangular


REGIONS = {"World": None, "Europe": (-25, 45, 34, 72), "North America": (-170, -50, 5, 75), "South America": (-90, -30, -57, 15), "Africa": (-20, 55, -37, 38), "Asia": (40, 150, -10, 60), "Oceania": (105, 180, -50, 5), "Middle East": (25, 65, 10, 45)}
MAP_STYLES = {"Light": ("#E5E7EB", "#FFFFFF", "#F8FAFC"), "Dark": ("#1E293B", "#334155", "#0B1120"), "Minimal": ("#F1F5F9", "#F1F5F9", "#FFFFFF"), "Atlas": ("#E8DCC2", "#B8A88A", "#D6EAF8"), "None": (None, None, None)}


def render_geo(df, mapping, o, style) -> RenderResult:
    s, t = mapping.get("origin"), mapping.get("destination")
    cols = {k: mapping.get(k) for k in ("origin_lat", "origin_lon", "dest_lat", "dest_lon")}
    have_coords = all(cols.values())
    how, policy = opts_agg(mapping)
    v = mapping.get("value")
    d = handle_missing(df, [c for c in [s, t, v, *cols.values()] if c], policy)
    d = d.assign(__s=d[s].astype(str), __t=d[t].astype(str))
    if have_coords:
        for c in cols.values():
            d[c] = pd.to_numeric(d[c], errors="coerce")
        coords = {}
        for nm, la, lo in list(zip(d["__s"], d[cols["origin_lat"]], d[cols["origin_lon"]])) + list(zip(d["__t"], d[cols["dest_lat"]], d[cols["dest_lon"]])):
            if pd.notna(la) and pd.notna(lo):
                coords.setdefault(nm, (float(lo), float(la)))
    else:
        cen = centroids()
        coords = {nm: cen[nm.lower()] for nm in set(d["__s"]) | set(d["__t"]) if nm.lower() in cen}
    missing = sorted((set(d["__s"]) | set(d["__t"])) - set(coords))
    e = aggregate(d, ["__s", "__t"], v, how if v else "count", out="value").rename(columns={"__s": "source", "__t": "target"})
    e = e[e["source"].isin(coords) & e["target"].isin(coords) & (e["value"] > 0)]
    e = apply_threshold(e, o["min_flow"]).sort_values("value")
    if e.empty:
        raise MappingError("No flows with known locations. Map latitude/longitude columns or use country names / ISO-3 codes.")
    proj, cl = o["projection"], float(o["center_lon"])
    fig = go.Figure()
    land, border, ocean = MAP_STYLES[o["map_style"]]
    if land:
        xs, ys = [], []
        for f in world()["features"]:
            g = f["geometry"]
            for poly in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
                ring = np.array(poly[0])
                x, y = project(ring[:, 0], ring[:, 1], proj, cl)
                # break rings that wrap across the antimeridian after recentering
                jumps = np.where(np.abs(np.diff(x)) > 180)[0]
                x, y = x.astype(float), y.astype(float)
                if len(jumps):
                    x = np.insert(x, jumps + 1, np.nan)
                    y = np.insert(y, jumps + 1, np.nan)
                xs += list(x) + [None]
                ys += list(y) + [None]
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", fill="toself", fillcolor=land, line=dict(color=border, width=0.5), hoverinfo="skip", showlegend=False, name="Land"))
    vmax = e["value"].max()
    cmap = S.color_map(e["source"].unique(), style)
    hl = set(map(str, o.get("highlight") or []))
    total = float(e["value"].sum())
    for r in e.itertuples(index=False):
        (lo0, la0), (lo1, la1) = coords[r.source], coords[r.target]
        # curve in lon/lat space then project, so arcs follow the projection
        mid = np.array([(lo0 + lo1) / 2, (la0 + la1) / 2])
        vec = np.array([lo1 - lo0, la1 - la0])
        perp = np.array([-vec[1], vec[0]]) * o["curvature"]
        pts = G.bezier(np.array([[lo0, la0], mid + perp, [lo1, la1]]), 40)
        x, y = project(pts[:, 0], pts[:, 1], proj, cl)
        col = cmap[r.source] if o["line_color"] == "origin" else (S.sample_scale(style, [r.value, 0, vmax])[0] if o["line_color"] == "value" else o["fixed_color"])
        dim = bool(hl) and not ({r.source, r.target} & hl)
        w = o["min_width"] + (o["max_width"] - o["min_width"]) * (r.value / vmax)
        tip = f"{r.source} → {r.target}<br>{S.fmt_value(r.value, style)} ({r.value / total:.1%})"
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines", line=dict(color=S.rgba(col, o["line_opacity"] * (0.12 if dim else 1)), width=w), name=tip, hoverinfo="name" if style["tooltips"] else "skip", showlegend=False))
        if o["arrows"] and np.isfinite(x[-1]) and np.isfinite(x[-3]):
            ang = math.degrees(math.atan2(x[-1] - x[-3], y[-1] - y[-3]))
            fig.add_trace(go.Scatter(x=[x[-1]], y=[y[-1]], mode="markers", marker=dict(symbol="triangle-up", angle=ang, size=6 + w * 1.5, color=S.rgba(col, 0.12 if dim else 0.95)), hoverinfo="skip", showlegend=False))
    thr = pd.concat([e.groupby("source")["value"].sum(), e.groupby("target")["value"].sum()], axis=1).fillna(0).sum(axis=1)
    locs = list(thr.index)
    lx, ly = project([coords[n][0] for n in locs], [coords[n][1] for n in locs], proj, cl)
    sizes = o["marker_size"] * (0.4 + 0.6 * np.sqrt(thr.values / thr.max()))
    labels = [S.label_text(n, thr[n], thr.sum(), style) for n in locs]
    fig.add_trace(go.Scatter(x=lx, y=ly, mode="markers+text" if style["show_labels"] else "markers", text=labels, textposition="top center",
                             textfont=dict(size=style["label_size"], color=text_color(style)),
                             marker=dict(size=sizes, color=o["marker_color"], line=dict(color="#FFFFFF", width=1)), customdata=locs,
                             hovertemplate="%{customdata}<br>Throughput: %{marker.size:.0f}<extra></extra>" if False else None,
                             hovertext=[f"{n}<br>Throughput: {S.fmt_value(thr[n], style)}" for n in locs], hoverinfo="text" if style["tooltips"] else "skip", name="Locations", showlegend=False))
    reg = REGIONS[o["region"]]
    if reg:
        rx, ry = project([reg[0], reg[1]], [reg[2], reg[3]], proj, cl)
        fig.update_xaxes(range=sorted(rx))
        fig.update_yaxes(range=sorted(ry))
    blank_axes(fig)
    if ocean and not style.get("plot_bg") and not style.get("transparent"):
        fig.update_layout(plot_bgcolor=ocean)
    warns = [f"{len(missing)} location(s) not found and skipped: {', '.join(missing[:8])}{'…' if len(missing) > 8 else ''}"] if missing else []
    return RenderResult(fig, warnings=warns, stats={"flows": len(e), "locations": len(locs), "total": total})


register(ChartSpec(
    id="geo_flow", name="Geographic Flow Map", category="flow", icon=":material/public:",
    description="Draws curved flow lines between locations on a bundled offline world map.",
    use_cases=("International trade flows", "Migration and travel routes", "Shipping and supply chain lanes"),
    fields=(
        FieldSpec("origin", "Origin", CATEGORICAL, hints=("origin", "from", "source", "exporter")),
        FieldSpec("destination", "Destination", CATEGORICAL, hints=("destination", "dest", "to", "target", "importer")),
        VAL,
        FieldSpec("origin_lat", "Origin latitude", NUMERIC, required=False, hints=("origin_lat", "from_lat", "src_lat", "lat1")),
        FieldSpec("origin_lon", "Origin longitude", NUMERIC, required=False, hints=("origin_lon", "from_lon", "src_lon", "lon1", "origin_lng")),
        FieldSpec("dest_lat", "Destination latitude", NUMERIC, required=False, hints=("dest_lat", "to_lat", "dst_lat", "lat2")),
        FieldSpec("dest_lon", "Destination longitude", NUMERIC, required=False, hints=("dest_lon", "to_lon", "dst_lon", "lon2", "dest_lng")),
    ),
    controls=(
        Control("projection", "Map projection", "select", "Natural Earth", CS, options=("Natural Earth", "Equirectangular", "Mercator", "Orthographic")),
        Control("center_lon", "Center longitude", "slider", 0.0, CS, min=-180.0, max=180.0, step=5.0),
        Control("region", "Geographic zoom", "select", "World", CS, options=tuple(REGIONS)),
        Control("map_style", "Map background style", "select", "Light", CS, options=tuple(MAP_STYLES)),
        Control("curvature", "Arc curvature", "slider", 0.25, CS, min=0.0, max=0.8, step=0.05),
        Control("min_width", "Min line thickness", "float", 0.8, CS, min=0.1, max=10.0, step=0.1),
        Control("max_width", "Max line thickness", "float", 7.0, CS, min=0.5, max=30.0, step=0.5),
        Control("line_opacity", "Line opacity", "slider", 0.75, CS, min=0.05, max=1.0, step=0.05),
        Control("line_color", "Line color by", "select", "origin", CS, options=("origin", "value", "fixed")),
        Control("fixed_color", "Fixed line color", "color", "#4F46E5", CS),
        Control("arrows", "Direction indicators", "toggle", True, CS),
        Control("marker_size", "Location marker size", "int", 14, CS, min=0, max=60),
        Control("marker_color", "Location marker color", "color", "#0F172A", CS),
        Control("min_flow", "Minimum flow threshold", "float", 0.0, CS, min=0.0),
        highlight_control("origin+destination"),
    ),
    render=render_geo, features=frozenset({"labels", "tooltips", "highlight", "zoom"}),
    doc="Rows are flows between named locations. Either map latitude/longitude columns, or use country names / ISO-3 codes, which are resolved against the bundled Natural Earth (110m) map. No external map service is used.",
))
