"""Network and relationship diagrams: force-directed, edge bundling, arc, bipartite, adjacency matrix."""
from __future__ import annotations

import math

import networkx as nx
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from flowviz import geometry as G
from flowviz import style as S
from flowviz.charts._common import ORDER_OPTIONS, apply_threshold, blank_axes, edges, fade, highlight_control, node_limit_warning, node_order, text_color
from flowviz.mapping import MappingError
from flowviz.registry import CATEGORICAL, NUMERIC, ChartSpec, Control, FieldSpec, RenderResult, register

SRC = FieldSpec("source", "Source node", CATEGORICAL, hints=("source", "from", "sender", "person", "author", "node1", "skill", "employee", "character"))
TGT = FieldSpec("target", "Target node", CATEGORICAL, hints=("target", "to", "recipient", "coauthor", "friend", "node2", "related", "appears_with", "partner"))
VAL = FieldSpec("value", "Edge weight", NUMERIC, required=False, hints=("weight", "value", "strength", "count", "papers", "messages"))
GRP = FieldSpec("group", "Node group (of source)", CATEGORICAL, required=False, hints=("group", "department", "community", "team", "category", "source_group"))
CS = "Chart settings"


def _graph(e: pd.DataFrame, directed: bool) -> nx.Graph:
    g = nx.DiGraph() if directed else nx.Graph()
    for s, t, v in e[["source", "target", "value"]].itertuples(index=False):
        if g.has_edge(s, t):
            g[s][t]["weight"] += v
        else:
            g.add_edge(s, t, weight=float(v))
    return g


def _groups(df, mapping, nodes) -> dict:
    gcol, s = mapping.get("group"), mapping.get("source")
    out = {}
    if gcol and gcol in df:
        for a, b in zip(df[s].astype(str), df[gcol].astype(str)):
            out.setdefault(a, b)
        tg = mapping.get("target_group")
        if tg and tg in df:
            for a, b in zip(df[mapping["target"]].astype(str), df[tg].astype(str)):
                out.setdefault(a, b)
    return {n: out.get(n, "Other") for n in nodes} if out else {}


def _communities(g: nx.Graph) -> dict:
    ug = g.to_undirected() if g.is_directed() else g
    comms = nx.algorithms.community.greedy_modularity_communities(ug, weight="weight")
    return {n: f"Community {i + 1}" for i, c in enumerate(comms) for n in c}


# ===================================================================== Force-directed
def render_force(df, mapping, o, style) -> RenderResult:
    e = apply_threshold(edges(df, mapping), o["min_weight"])
    g = _graph(e, o["directed"])
    nodes = list(g.nodes)
    if o["color_by"] == "community":
        grp = _communities(g)
    elif o["color_by"] == "group":
        grp = _groups(df, mapping, nodes) or {n: "All" for n in nodes}
    else:
        grp = {n: "All" for n in nodes}
    cats = list(dict.fromkeys(grp[n] for n in nodes))
    cmap = S.color_map(cats, style)
    deg = dict(g.degree(weight=None))
    strength = dict(g.degree(weight="weight"))
    metric = {"degree": deg, "weighted degree": strength, "fixed": {n: 1 for n in nodes}}[o["size_by"]]
    mmax = max(metric.values()) or 1
    size = {n: o["node_size"] * (0.35 + 0.65 * math.sqrt(metric[n] / mmax)) if o["size_by"] != "fixed" else o["node_size"] for n in nodes}
    wmax = e["value"].max()
    hl = set(map(str, o.get("highlight") or []))
    nbrs = {n for h in hl if h in g for n in nx.all_neighbors(g, h)} | hl if hl else set()
    tc = text_color(style)
    total = float(e["value"].sum())
    # ---- interactive ECharts option (live physics, draggable nodes)
    layout = {"force (live physics)": "force", "circular": "circular"}.get(o["layout"], "none")
    pos = None
    if layout == "none":
        pos = _nx_layout(g, o)
    ech_nodes = []
    for n in nodes:
        dim = bool(hl) and n not in nbrs
        item = {"id": n, "name": n, "symbolSize": round(size[n], 2), "category": cats.index(grp[n]), "value": round(strength[n], 3),
                "itemStyle": {"color": cmap[grp[n]], "opacity": 0.15 if dim else style["opacity"], "borderColor": "#ffffff", "borderWidth": 1},
                "label": {"show": bool(style["show_labels"]) and size[n] >= o["label_min_size"], "formatter": S.truncate(n, style)}}
        if pos:
            item["x"], item["y"] = float(pos[n][0] * 500), float(-pos[n][1] * 500)
        ech_nodes.append(item)
    ech_links = [{"source": s, "target": t, "value": round(float(d["weight"]), 3),
                  "lineStyle": {"width": round(o["edge_min"] + (o["edge_max"] - o["edge_min"]) * d["weight"] / wmax, 2), "opacity": (0.08 if hl and not ({s, t} & hl) else o["edge_opacity"]), "curveness": o["edge_curve"]}}
                 for s, t, d in g.edges(data=True)]
    bg, _ = S.theme_colors(style)
    option = {
        "backgroundColor": "transparent" if style.get("transparent") else bg,
        "title": {"text": style.get("title") or "", "subtext": style.get("subtitle") or "", "left": style.get("title_align", "left"), "textStyle": {"color": tc, "fontSize": style["title_size"]}},
        "tooltip": {"show": bool(style["tooltips"])},
        "legend": [{"show": bool(style["legend_show"]) and len(cats) > 1, "data": cats, "orient": "vertical" if style["legend_pos"] in ("right", "left") else "horizontal",
                    style["legend_pos"] if style["legend_pos"] in ("left", "right", "top", "bottom") else "right": 10, "textStyle": {"color": tc}}],
        "animationDuration": int(style.get("animation_ms") or 0), "animationDurationUpdate": int(style.get("animation_ms") or 0),
        "series": [{
            "type": "graph", "layout": layout, "roam": style.get("drag_mode") != "off", "draggable": bool(o["draggable"]), "zoom": 0.8,
            "data": ech_nodes, "links": ech_links, "categories": [{"name": c, "itemStyle": {"color": cmap[c]}} for c in cats],
            "edgeSymbol": ["none", "arrow"] if o["directed"] else ["none", "none"], "edgeSymbolSize": 7,
            "force": {"repulsion": o["repulsion"], "gravity": o["gravity"], "edgeLength": o["link_distance"], "friction": o["friction"], "layoutAnimation": bool(o["animate"])},
            "label": {"position": "right", "color": tc, "fontSize": style["label_size"]},
            "lineStyle": {"color": "source" if o["edge_color"] == "source" else "#94A3B8"},
            "emphasis": {"focus": "adjacency" if style.get("hover_highlight", True) else "none", "lineStyle": {"width": 4}},
            "selectedMode": "single",
            "circular": {"rotateLabel": True},
        }],
    }
    # ---- static Plotly twin (for exports and print): networkx layout honoring the same physics
    pos = pos or _nx_layout(g, o)
    fig = go.Figure()
    ex, ey = [], []
    for s, t in g.edges():
        ex += [pos[s][0], pos[t][0], None]
        ey += [pos[s][1], pos[t][1], None]
    fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color=S.rgba("#94A3B8", o["edge_opacity"]), width=(o["edge_min"] + o["edge_max"]) / 2), hoverinfo="skip", showlegend=False))
    for c in cats:
        ns = [n for n in nodes if grp[n] == c]
        fig.add_trace(go.Scatter(
            x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers+text" if style["show_labels"] else "markers", name=c,
            text=[S.truncate(n, style) if size[n] >= o["label_min_size"] else "" for n in ns], textposition="middle right", textfont=dict(size=style["label_size"], color=tc),
            marker=dict(size=[size[n] for n in ns], color=[fade(cmap[c], n, list(nbrs) if hl else [], style["opacity"]) for n in ns], line=dict(color="#fff", width=1)),
            customdata=ns, hovertext=[f"{n}<br>Degree: {deg[n]}<br>Weighted degree: {S.fmt_value(strength[n], style)}" for n in ns], hoverinfo="text" if style["tooltips"] else "skip"))
    blank_axes(fig)
    return RenderResult(fig, echarts=option, warnings=node_limit_warning(len(nodes), 400), stats={"nodes": len(nodes), "edges": g.number_of_edges(), "communities": len(cats), "total": total})


def _nx_layout(g, o):
    n = max(g.number_of_nodes(), 1)
    k = (o["link_distance"] / 100.0) / math.sqrt(n) * (1 + o["repulsion"] / 400.0)
    kind = o["layout"]
    if kind == "circular":
        return nx.circular_layout(g)
    if kind == "kamada-kawai (static)" and n <= 400:
        return nx.kamada_kawai_layout(g.to_undirected() if g.is_directed() else g)
    if kind == "shell (static)":
        return nx.shell_layout(g)
    p = nx.spring_layout(g, k=k, iterations=int(50 + o["gravity"] * 100), seed=7, weight="weight")
    # gravity pulls positions toward the center
    return {a: np.asarray(b) / (1 + o["gravity"]) for a, b in p.items()}


register(ChartSpec(
    id="force_network", name="Force-Directed Network Graph", category="network", icon=":material/hub:",
    description="Positions connected nodes with a physics simulation so clusters and bridges emerge naturally.",
    use_cases=("Social and collaboration networks", "Supply chain dependencies", "Fraud ring discovery"),
    fields=(SRC, TGT, VAL, GRP),
    controls=(
        Control("layout", "Layout", "select", "force (live physics)", CS, options=("force (live physics)", "spring (static)", "kamada-kawai (static)", "circular", "shell (static)")),
        Control("node_size", "Node size", "int", 22, CS, min=4, max=80),
        Control("size_by", "Size nodes by", "select", "weighted degree", CS, options=("weighted degree", "degree", "fixed")),
        Control("color_by", "Color nodes by", "select", "community", CS, options=("community", "group", "none"), help="Community detection uses greedy modularity optimization."),
        Control("edge_min", "Min edge width", "float", 0.6, CS, min=0.1, max=10.0, step=0.1),
        Control("edge_max", "Max edge width", "float", 5.0, CS, min=0.2, max=20.0, step=0.2),
        Control("edge_opacity", "Edge opacity", "slider", 0.45, CS, min=0.05, max=1.0, step=0.05),
        Control("edge_curve", "Edge curvature", "slider", 0.0, CS, min=0.0, max=0.5, step=0.05),
        Control("edge_color", "Edge color", "select", "source", CS, options=("source", "neutral")),
        Control("repulsion", "Repulsion strength", "int", 220, CS, min=10, max=2000, step=10),
        Control("gravity", "Gravity", "slider", 0.1, CS, min=0.0, max=1.0, step=0.01),
        Control("link_distance", "Link distance", "int", 80, CS, min=5, max=400, step=5),
        Control("friction", "Friction (attraction damping)", "slider", 0.6, CS, min=0.05, max=1.0, step=0.05, help="Lower values let the simulation settle faster."),
        Control("animate", "Animate simulation", "toggle", True, CS),
        Control("draggable", "Draggable nodes", "toggle", True, CS),
        Control("directed", "Directed edges (arrows)", "toggle", False, CS),
        Control("min_weight", "Minimum connection weight", "float", 0.0, CS, min=0.0),
        Control("label_min_size", "Hide labels for nodes smaller than (px)", "int", 0, CS, min=0, max=80),
        highlight_control("source+target"),
    ),
    render=render_force, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}), engine="ECharts + Plotly (export)", max_nodes=800,
    doc="Each row is an edge between two nodes with an optional weight. Optionally map a group column for coloring. The canvas uses Apache ECharts for live physics and dragging; static exports use an equivalent NetworkX layout.",
))


# ===================================================================== Hierarchical edge bundling
def _leaf_hierarchy(nodes, groups, delim, depth):
    """Return mapping leaf -> path tuple (root excluded)."""
    paths = {}
    for n in nodes:
        if delim and delim in n:
            parts = n.split(delim)
            path = tuple(parts[:-1][:depth - 1]) + (n,) if depth > 1 else (n,)
        elif groups:
            path = (groups.get(n, "Other"), n) if depth > 1 else (n,)
        else:
            path = (n,)
        paths[n] = path
    return paths


def render_heb(df, mapping, o, style) -> RenderResult:
    e = apply_threshold(edges(df, mapping), o["min_weight"])
    nodes = list(dict.fromkeys(list(e["source"]) + list(e["target"])))
    groups = _groups(df, mapping, nodes)
    paths = _leaf_hierarchy(nodes, groups, o["delimiter"], int(o["depth"]))
    leaves = sorted(nodes, key=lambda n: (paths[n][:-1], n if o["order"] == "alphabetical" else nodes.index(n)))
    top = {n: paths[n][0] if len(paths[n]) > 1 else "All" for n in leaves}
    cats = list(dict.fromkeys(top[n] for n in leaves))
    cmap = S.color_map(cats, style)
    # angles with gaps between top-level groups
    gap = math.radians(o["group_gap"])
    nb = len(cats) if len(cats) > 1 else 0
    step = (2 * math.pi - gap * nb) / max(len(leaves), 1)
    ang, a, prev = {}, math.radians(o["start_angle"]), None
    for n in leaves:
        if prev is not None and top[n] != prev:
            a += gap
        ang[n] = a
        a += step
        prev = top[n]
    R = o["radius"]
    maxd = max(len(p) for p in paths.values())
    # internal node positions = mean angle of descendants at radius by depth
    internal = {}
    for n in leaves:
        p = paths[n]
        for d in range(1, len(p)):
            internal.setdefault(p[:d], []).append(ang[n])

    def ipos(key):
        angs = internal[key]
        mean = math.atan2(np.mean(np.sin(angs)), np.mean(np.cos(angs)))
        rr = R * (len(key) / maxd) * o["inner_spread"]
        return np.array(G.polar(rr, mean))

    fig = go.Figure()
    hl = set(map(str, o.get("highlight") or []))
    wmax = e["value"].max()
    total = float(e["value"].sum())
    traces = {}
    for s, t, v in e[["source", "target", "value"]].itertuples(index=False):
        if s == t:
            continue
        ps, pt = paths[s], paths[t]
        k = 0
        while k < min(len(ps), len(pt)) - 1 and ps[k] == pt[k]:
            k += 1
        ctrl = [np.array(G.polar(R, ang[s]))]
        ctrl += [ipos(ps[:d]) for d in range(len(ps) - 1, k, -1)]
        ctrl += [np.zeros(2)] if k == 0 else [ipos(ps[:k])]
        ctrl += [ipos(pt[:d]) for d in range(k + 1, len(pt))]
        ctrl.append(np.array(G.polar(R, ang[t])))
        curve = G.bspline(np.vstack(ctrl), 60, o["bundling"])
        key = top[s] if o["edge_color"] == "source group" else top[t]
        active = not hl or s in hl or t in hl
        col = cmap[key] if o["edge_color"] != "neutral" else "#64748B"
        width = o["edge_width"] * (0.5 + 1.5 * v / wmax) if o["width_by_weight"] else o["edge_width"]
        bucket = (col, active, round(width, 1))
        tr = traces.setdefault(bucket, ([], []))
        tr[0].extend(list(curve[:, 0]) + [None])
        tr[1].extend(list(curve[:, 1]) + [None])
    for (col, active, width), (xs, ys) in traces.items():
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=S.rgba(col, o["edge_opacity"] * (1 if active else 0.08)), width=width), hoverinfo="skip", showlegend=False))
    tc = text_color(style)
    deg = pd.concat([e.groupby("source")["value"].sum(), e.groupby("target")["value"].sum()], axis=1).fillna(0).sum(axis=1)
    for c in cats:
        ns = [n for n in leaves if top[n] == c]
        xy = np.array([G.polar(R, ang[n]) for n in ns])
        fig.add_trace(go.Scatter(x=xy[:, 0], y=xy[:, 1], mode="markers", name=c, marker=dict(size=o["node_size"], color=[fade(cmap[c], n, list(hl), 1) for n in ns]),
                                 customdata=ns, hovertext=[f"{n}<br>Group: {c}<br>Connections: {S.fmt_value(deg.get(n, 0), style)}" for n in ns], hoverinfo="text" if style["tooltips"] else "skip"))
    if style["show_labels"]:
        for n in leaves:
            txt = S.label_text(n.split(o["delimiter"])[-1] if o["delimiter"] else n, deg.get(n, 0), deg.sum(), style)
            if not txt:
                continue
            x, y = G.polar(R + 0.04, ang[n])
            deg_a = math.degrees(ang[n]) % 360
            left = 90 < deg_a < 270
            rot = o["label_rotation"] == "radial"
            fig.add_annotation(x=x, y=y, text=S.esc(txt), showarrow=False, font=dict(size=style["label_size"], color=tc if not hl or n in hl else S.rgba(tc, 0.3)),
                               xanchor=("right" if left else "left"), textangle=(-(deg_a - 180) if left else -deg_a) if rot else 0)
    lim = R + 0.5
    fig.update_xaxes(range=[-lim, lim])
    fig.update_yaxes(range=[-lim, lim])
    blank_axes(fig)
    return RenderResult(fig, warnings=node_limit_warning(len(leaves), 300), stats={"nodes": len(leaves), "edges": len(e), "groups": len(cats), "total": total})


register(ChartSpec(
    id="edge_bundling", name="Hierarchical Edge Bundling", category="network", icon=":material/blur_circular:",
    description="Places nodes on a circle by hierarchy and bends their connections along the tree, revealing high-level patterns.",
    use_cases=("Software module dependencies", "Inter-department communication", "Skill and competency relationships"),
    fields=(SRC, TGT, VAL, GRP, FieldSpec("target_group", "Node group (of target)", CATEGORICAL, required=False, hints=("target_group", "to_group", "target_department"))),
    controls=(
        Control("bundling", "Bundling strength (β)", "slider", 0.85, CS, min=0.0, max=1.0, step=0.05, help="0 draws straight lines; 1 follows the hierarchy exactly."),
        Control("inner_spread", "Edge curvature (internal node radius)", "slider", 0.75, CS, min=0.1, max=1.0, step=0.05),
        Control("radius", "Circle radius", "slider", 1.0, CS, min=0.5, max=1.5, step=0.05),
        Control("depth", "Hierarchy depth", "int", 2, CS, min=1, max=6, help="1 = no grouping; 2 = group level; >2 uses delimiter-separated node paths."),
        Control("delimiter", "Node path delimiter", "text", "", CS, help="E.g. '.' for names like 'Engineering.Platform.API'. Leave blank to use the group columns."),
        Control("group_gap", "Spacing between groups (°)", "slider", 6.0, CS, min=0.0, max=30.0, step=1.0),
        Control("start_angle", "Starting angle (°)", "slider", 90.0, CS, min=0.0, max=360.0, step=5.0),
        Control("order", "Node ordering within groups", "select", "alphabetical", CS, options=("alphabetical", "data order")),
        Control("edge_width", "Edge width", "float", 1.2, CS, min=0.2, max=8.0, step=0.1),
        Control("width_by_weight", "Scale width by weight", "toggle", True, CS),
        Control("edge_opacity", "Edge opacity", "slider", 0.5, CS, min=0.05, max=1.0, step=0.05),
        Control("edge_color", "Edge color by", "select", "source group", CS, options=("source group", "target group", "neutral")),
        Control("node_size", "Node size", "int", 7, CS, min=2, max=30),
        Control("label_rotation", "Label rotation", "select", "radial", CS, options=("radial", "horizontal")),
        Control("min_weight", "Minimum edge weight", "float", 0.0, CS, min=0.0),
        highlight_control("source+target"),
    ),
    render=render_heb, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}), max_nodes=500,
    doc="Rows are edges between leaf nodes. The hierarchy comes from group columns or from delimiter-separated node names.",
))


# ===================================================================== Arc diagram
def render_arc(df, mapping, o, style) -> RenderResult:
    e = apply_threshold(edges(df, mapping), o["min_weight"])
    nodes = list(dict.fromkeys(list(e["source"]) + list(e["target"])))
    groups = _groups(df, mapping, nodes)
    deg = pd.concat([e.groupby("source")["value"].sum(), e.groupby("target")["value"].sum()], axis=1).fillna(0).sum(axis=1).to_dict()
    if o["order"] == "group":
        order = sorted(nodes, key=lambda n: (groups.get(n, ""), n))
    elif o["order"] == "minimize arc length":
        g = _graph(e, False)
        order = list(nx.spectral_ordering(g, weight="weight", seed=1)) if g.number_of_nodes() > 2 and nx.is_connected(g) else node_order(nodes, "by value (desc)", deg)
    else:
        order = node_order(nodes, o["order"], deg)
    xpos = {n: i * o["spacing"] for i, n in enumerate(order)}
    cats = list(dict.fromkeys(groups.get(n, "All") for n in order)) if groups else ["All"]
    cmap = S.color_map(cats if groups else order, style)
    ncol = {n: cmap[groups.get(n, "All")] if groups else cmap[n] for n in order}
    hl = set(map(str, o.get("highlight") or []))
    wmax, total = e["value"].max(), float(e["value"].sum())
    vertical = o["orientation"] == "vertical"
    fig = go.Figure()
    for s, t, v in e[["source", "target", "value"]].itertuples(index=False):
        x0, x1 = xpos[s], xpos[t]
        if x0 == x1:
            continue
        mid, rad = (x0 + x1) / 2, abs(x1 - x0) / 2
        up = {"above": 1, "below": -1}.get(o["direction"], 1 if x1 > x0 else -1)
        th = np.linspace(0, math.pi, 40)
        xs = mid + rad * np.cos(th) * (1 if x0 > x1 else -1)
        ys = up * rad * np.sin(th) * o["arc_height"]
        col = ncol[s] if o["link_color"] == "source" else (ncol[t] if o["link_color"] == "target" else "#94A3B8")
        active = not hl or s in hl or t in hl
        w = o["arc_min"] + (o["arc_max"] - o["arc_min"]) * v / wmax
        x, y = (ys, xs) if vertical else (xs, ys)
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines", line=dict(color=S.rgba(col, o["arc_opacity"] * (1 if active else 0.08)), width=w), name=f"{s} → {t}: {S.fmt_value(v, style)}", hoverinfo="name" if style["tooltips"] else "skip", showlegend=False))
    dmax = max(deg.values()) or 1
    sizes = [o["node_size"] * (0.4 + 0.6 * math.sqrt(deg.get(n, 0) / dmax)) if o["size_by_degree"] else o["node_size"] for n in order]
    xs, ys = [xpos[n] for n in order], [0] * len(order)
    labels = [S.label_text(n, deg.get(n, 0), total * 2, style) for n in order]
    fig.add_trace(go.Scatter(x=ys if vertical else xs, y=xs if vertical else ys, mode="markers+text" if style["show_labels"] else "markers", text=labels,
                             textposition="middle left" if vertical else "bottom center", textfont=dict(size=style["label_size"], color=text_color(style)),
                             marker=dict(size=sizes, color=[fade(ncol[n], n, list(hl), 1) for n in order], line=dict(color="#fff", width=1)), customdata=order,
                             hovertext=[f"{n}<br>Weighted degree: {S.fmt_value(deg.get(n, 0), style)}" for n in order], hoverinfo="text" if style["tooltips"] else "skip", showlegend=False))
    if groups:
        for c in cats:
            fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=10, color=cmap[c]), name=c))
    if not vertical and style.get("tick_angle"):
        for a in fig.layout.annotations:
            a.textangle = style["tick_angle"]
    blank_axes(fig, equal=False)
    return RenderResult(fig, warnings=node_limit_warning(len(order), 150), stats={"nodes": len(order), "edges": len(e), "total": total})


register(ChartSpec(
    id="arc_diagram", name="Arc Diagram", category="network", icon=":material/rainy_light:",
    description="Lines nodes up on one axis and draws connections as arcs, making link patterns and clusters easy to scan.",
    use_cases=("Character co-occurrence in stories", "Citation links between papers", "Process step dependencies"),
    fields=(SRC, TGT, VAL, GRP),
    controls=(
        Control("order", "Node ordering", "select", "group", CS, options=ORDER_OPTIONS + ("group", "minimize arc length")),
        Control("arc_height", "Arc height", "slider", 1.0, CS, min=0.1, max=2.5, step=0.05),
        Control("arc_min", "Min arc thickness", "float", 0.6, CS, min=0.1, max=10.0, step=0.1),
        Control("arc_max", "Max arc thickness", "float", 6.0, CS, min=0.2, max=25.0, step=0.2),
        Control("arc_opacity", "Arc opacity", "slider", 0.55, CS, min=0.05, max=1.0, step=0.05),
        Control("spacing", "Node spacing", "slider", 1.0, CS, min=0.2, max=5.0, step=0.1),
        Control("node_size", "Node size", "int", 14, CS, min=2, max=50),
        Control("size_by_degree", "Size nodes by degree", "toggle", True, CS),
        Control("direction", "Arc direction", "select", "by direction", CS, options=("above", "below", "by direction"), help="'by direction' draws forward links above and backward links below."),
        Control("link_color", "Link coloring", "select", "source", CS, options=("source", "target", "neutral")),
        Control("orientation", "Layout", "select", "horizontal", CS, options=("horizontal", "vertical")),
        Control("min_weight", "Minimum edge weight", "float", 0.0, CS, min=0.0),
        highlight_control("source+target"),
    ),
    render=render_arc, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}), max_nodes=300,
    doc="Rows are edges between nodes; optional group column colors nodes and enables group ordering.",
))


# ===================================================================== Bipartite
def _barycenter(left, right, e, iters=6):
    for _ in range(iters):
        rp = {n: i for i, n in enumerate(right)}
        lb = e.assign(p=e["target"].map(rp) * e["value"]).groupby("source").apply(lambda d: d["p"].sum() / d["value"].sum(), include_groups=False)
        left = sorted(left, key=lambda n: lb.get(n, 0))
        lp = {n: i for i, n in enumerate(left)}
        rb = e.assign(p=e["source"].map(lp) * e["value"]).groupby("target").apply(lambda d: d["p"].sum() / d["value"].sum(), include_groups=False)
        right = sorted(right, key=lambda n: rb.get(n, 0))
    return left, right


def render_bipartite(df, mapping, o, style) -> RenderResult:
    e = apply_threshold(edges(df, mapping), o["min_weight"])
    lw, rw = e.groupby("source")["value"].sum().to_dict(), e.groupby("target")["value"].sum().to_dict()
    left, right = list(lw), list(rw)
    if o["sort"] == "minimize crossings":
        left, right = _barycenter(node_order(left, "by value (desc)", lw), node_order(right, "by value (desc)", rw), e)
    else:
        left, right = node_order(left, o["sort"], lw), node_order(right, o["sort"], rw)
    sp = o["spacing"]
    ly = {n: -i * sp for i, n in enumerate(left)}
    ry = {n: -i * sp for i, n in enumerate(right)}
    off = (ly[left[-1]] - ry[right[-1]]) / 2 if left and right else 0
    ry = {k: v + off for k, v in ry.items()}
    hl = set(map(str, o.get("highlight") or []))
    wmax, total = e["value"].max(), float(e["value"].sum())
    cmap_l = S.color_map(left, style) if o["color_mode"] == "per node" else {n: o["left_color"] for n in left}
    fig = go.Figure()
    for s, t, v in e.sort_values("value")[["source", "target", "value"]].itertuples(index=False):
        pts = G.bezier(np.array([[0, ly[s]], [0.5, ly[s]], [0.5, ry[t]], [1, ry[t]]]), 30)
        active = not hl or s in hl or t in hl
        w = o["edge_min"] + (o["edge_max"] - o["edge_min"]) * v / wmax
        fig.add_trace(go.Scatter(x=pts[:, 0], y=pts[:, 1], mode="lines", line=dict(color=S.rgba(cmap_l[s], o["link_opacity"] * (1 if active else 0.08)), width=w),
                                 name=f"{s} — {t}: {S.fmt_value(v, style)}", hoverinfo="name" if style["tooltips"] else "skip", showlegend=False))
    tc = text_color(style)
    for side, ns, ys, x, pos, col, wts in (("left", left, ly, 0, "middle left", None, lw), ("right", right, ry, 1, "middle right", o["right_color"], rw)):
        mx = max(wts.values())
        fig.add_trace(go.Scatter(
            x=[x] * len(ns), y=[ys[n] for n in ns], mode="markers+text" if style["show_labels"] else "markers",
            text=[S.label_text(n, wts[n], total, style) for n in ns], textposition=pos, textfont=dict(size=style["label_size"], color=tc),
            marker=dict(symbol="square" if side == "right" else "circle", size=[o["node_size"] * (0.5 + 0.5 * math.sqrt(wts[n] / mx)) for n in ns],
                        color=[fade(cmap_l[n] if side == "left" else col, n, list(hl), 1) for n in ns], line=dict(color="#fff", width=1)),
            name=o["left_label"] if side == "left" else o["right_label"], customdata=ns,
            hovertext=[f"{n}<br>Total: {S.fmt_value(wts[n], style)}" for n in ns], hoverinfo="text" if style["tooltips"] else "skip"))
    for x, t in ((0, o["left_label"]), (1, o["right_label"])):
        if t:
            fig.add_annotation(x=x, y=sp * 1.2, text=f"<b>{S.esc(t)}</b>", showarrow=False, font=dict(color=tc, size=style["label_size"] + 2))
    fig.update_xaxes(range=[-0.45, 1.45])
    blank_axes(fig, equal=False)
    return RenderResult(fig, warnings=node_limit_warning(len(left) + len(right), 200), stats={"left": len(left), "right": len(right), "edges": len(e), "total": total})


register(ChartSpec(
    id="bipartite", name="Bipartite Network Graph", category="network", icon=":material/compare_arrows:",
    description="Two columns of different entity types connected by weighted links — who uses what, who sells to whom.",
    use_cases=("Customers and products", "Employees and skills", "Suppliers and plants"),
    fields=(FieldSpec("source", "Left group nodes", CATEGORICAL, hints=("employee", "customer", "supplier", "source", "left", "student")),
            FieldSpec("target", "Right group nodes", CATEGORICAL, hints=("skill", "product", "plant", "course", "target", "right")), VAL),
    controls=(
        Control("sort", "Sorting", "select", "minimize crossings", CS, options=ORDER_OPTIONS + ("minimize crossings",)),
        Control("spacing", "Node spacing", "slider", 1.0, CS, min=0.3, max=4.0, step=0.1),
        Control("node_size", "Node size", "int", 16, CS, min=3, max=50),
        Control("color_mode", "Left node colors", "select", "per node", CS, options=("per node", "single color")),
        Control("left_color", "Left group color", "color", "#4F46E5", CS),
        Control("right_color", "Right group color", "color", "#0EA5E9", CS),
        Control("left_label", "Left group label", "text", "Left", CS),
        Control("right_label", "Right group label", "text", "Right", CS),
        Control("edge_min", "Min edge thickness", "float", 0.8, CS, min=0.1, max=10.0, step=0.1),
        Control("edge_max", "Max edge thickness", "float", 8.0, CS, min=0.2, max=30.0, step=0.2),
        Control("link_opacity", "Link opacity", "slider", 0.45, CS, min=0.05, max=1.0, step=0.05),
        Control("min_weight", "Minimum weight filter", "float", 0.0, CS, min=0.0),
        highlight_control("source+target"),
    ),
    render=render_bipartite, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}), max_nodes=300,
    doc="Rows link a left-side entity to a right-side entity with an optional weight.",
))


# ===================================================================== Adjacency matrix
def render_matrix(df, mapping, o, style) -> RenderResult:
    e = edges(df, mapping)
    nodes = list(dict.fromkeys(list(e["source"]) + list(e["target"])))
    if o["symmetric"]:
        rows = cols = nodes
    else:
        rows, cols = list(dict.fromkeys(e["source"])), list(dict.fromkeys(e["target"]))
    m = pd.DataFrame(0.0, index=rows, columns=cols)
    for s, t, v in e[["source", "target", "value"]].itertuples(index=False):
        m.loc[s, t] += v
        if o["symmetric"] and o["mirror"] and s != t:
            m.loc[t, s] += v
    order = o["order"]
    if order == "cluster":
        rows, cols = _cluster_order(m)
    elif order != "data order":
        wr, wc = m.sum(axis=1).to_dict(), m.sum(axis=0).to_dict()
        rows, cols = node_order(list(m.index), order, wr), node_order(list(m.columns), order, wc)
        if o["symmetric"]:
            cols = rows
    m = m.loc[rows, cols]
    if o["normalize"] == "row":
        m = m.div(m.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
    elif o["normalize"] == "column":
        m = m.div(m.sum(axis=0).replace(0, np.nan), axis=1).fillna(0)
    z = m.values.astype(float)
    if not o["diagonal"] and o["symmetric"]:
        np.fill_diagonal(z, np.nan)
    if o["hide_zero"]:
        z = np.where(z == 0, np.nan, z)
    lo = S._num(o["zmin"])
    hi = S._num(o["zmax"])
    scale = o["diverging_scale"] if o["scale_type"] == "diverging" else style.get("color_scale") or "Viridis"
    custom = [c.strip() for c in str(style.get("custom_colors") or "").split(",") if S.valid_hex(c.strip())]
    if len(custom) >= 2:  # a custom palette defines the gradient stops
        scale = [[i / (len(custom) - 1), c] for i, c in enumerate(custom)]
    pct = o["normalize"] != "none"
    text = [[("" if np.isnan(v) else (f"{v:.0%}" if pct else S.fmt_value(v, style))) for v in row] for row in z] if o["annotate"] else None
    fig = go.Figure(go.Heatmap(
        z=z, x=[S.truncate(c, style) for c in cols], y=[S.truncate(r, style) for r in rows], colorscale=scale, reversescale=bool(style.get("reverse_palette")),
        zmin=lo, zmax=hi, zmid=0 if o["scale_type"] == "diverging" and lo is None else None, xgap=o["cell_gap"], ygap=o["cell_gap"],
        text=text, texttemplate="%{text}" if o["annotate"] else None, textfont=dict(size=style["label_size"]),
        hovertemplate="%{y} → %{x}<br>%{z}<extra></extra>" if style["tooltips"] else None, hoverinfo=None if style["tooltips"] else "skip",
        colorbar=dict(title=dict(text="Share" if pct else "Value")), showscale=bool(style.get("legend_show", True)),
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=style["label_size"]), showticklabels=bool(style["show_labels"]))
    fig.update_xaxes(side="top", showgrid=False, tickangle=style.get("tick_angle") or -45, tickfont=dict(size=style["label_size"]), showticklabels=bool(style["show_labels"]))
    if o["cell_size"]:
        fig.update_layout(height=max(250, len(rows) * o["cell_size"] + 220))
        style["height"] = max(250, len(rows) * o["cell_size"] + 220)
    fig.update_yaxes(scaleanchor="x" if o["square"] else None)
    return RenderResult(fig, warnings=node_limit_warning(len(rows), 120, "rows"), stats={"rows": len(rows), "cols": len(cols), "nonzero": int((m.values > 0).sum())})


def _cluster_order(m: pd.DataFrame):
    try:
        import warnings

        from scipy.cluster.hierarchy import leaves_list, linkage

        def order(a):
            if len(a) < 3:
                return list(range(len(a)))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return list(leaves_list(linkage(a, method="average", metric="euclidean")))

        ri = order(m.values)
        ci = order(m.values.T)
        rows, cols = [m.index[i] for i in ri], [m.columns[i] for i in ci]
    except ImportError:  # spectral fallback (numpy only)
        a = m.values
        u, _, vt = np.linalg.svd(a - a.mean(), full_matrices=False)
        rows, cols = list(m.index[np.argsort(u[:, 0])]), list(m.columns[np.argsort(vt[0])])
    if list(m.index) == list(m.columns):
        cols = rows
    return rows, cols


register(ChartSpec(
    id="adjacency_matrix", name="Adjacency Matrix", category="network", icon=":material/grid_on:",
    description="A grid where each cell encodes the connection strength between a row and a column node — clear even for dense networks.",
    use_cases=("Dense communication networks", "Product co-purchase affinity", "Transition matrices"),
    fields=(SRC, TGT, VAL),
    controls=(
        Control("scale_type", "Color scale type", "select", "sequential", CS, options=("sequential", "diverging"), help="Sequential uses the theme's sequential scale (Colors section)."),
        Control("diverging_scale", "Diverging scale", "select", "RdBu", CS, options=tuple(S.DIVERGING_SCALES)),
        Control("cell_size", "Cell size (px, 0 = fit)", "int", 0, CS, min=0, max=80),
        Control("cell_gap", "Cell gap (px)", "int", 1, CS, min=0, max=8),
        Control("square", "Square cells", "toggle", True, CS),
        Control("order", "Row/column ordering", "select", "cluster", CS, options=ORDER_OPTIONS + ("cluster",), help="Cluster uses hierarchical clustering to group similar rows."),
        Control("annotate", "Value annotations", "toggle", False, CS),
        Control("diagonal", "Show diagonal", "toggle", True, CS),
        Control("hide_zero", "Leave empty cells blank", "toggle", False, CS),
        Control("zmin", "Color scale min (blank = auto)", "text", "", CS),
        Control("zmax", "Color scale max (blank = auto)", "text", "", CS),
        Control("symmetric", "Symmetric matrix (same rows and columns)", "toggle", True, CS),
        Control("mirror", "Mirror edges (undirected)", "toggle", False, CS),
        Control("normalize", "Normalization", "select", "none", CS, options=("none", "row", "column")),
    ),
    render=render_matrix, features=frozenset({"legend", "tooltips", "zoom", "labels"}), max_nodes=250,
    doc="Rows are edges (row node, column node, value). Turn off 'Symmetric' for different row/column entity types.",
))
