"""Hierarchical and multidimensional diagrams: Sunburst, Circle Packing, Parallel Coordinates, UpSet."""
from __future__ import annotations

import math
from itertools import combinations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from flowviz import geometry as G
from flowviz import style as S
from flowviz.charts._common import ORDER_OPTIONS, blank_axes, highlight_control, opts_agg, text_color
from flowviz.mapping import MappingError, aggregate, handle_missing, sort_categories
from flowviz.registry import CATEGORICAL, NUMERIC, ChartSpec, Control, FieldSpec, RenderResult, register

CS = "Chart settings"
LEVELS = FieldSpec("levels", "Hierarchy levels (top → bottom)", CATEGORICAL, multi=True, min_count=1, hints=("division", "region", "category", "department", "level", "country", "team", "sub", "product", "segment"))
VAL = FieldSpec("value", "Size / value", NUMERIC, required=False, hints=("value", "sales", "revenue", "headcount", "size", "count", "amount", "budget"))


def _tree(df, mapping, max_levels=None):
    levels = [c for c in (mapping.get("levels") or []) if c]
    if not levels:
        raise MappingError("Select at least one hierarchy level.")
    if max_levels:
        levels = levels[:max_levels]
    v = mapping.get("value")
    how, policy = opts_agg(mapping)
    d = handle_missing(df, levels + ([v] if v else []), policy)
    d = d.assign(**{f"__l{i}": d[c].astype(str) for i, c in enumerate(levels)})
    keys = [f"__l{i}" for i in range(len(levels))]
    leaf = aggregate(d, keys, v, how if v else "count", out="value")
    leaf = leaf[leaf["value"] > 0]
    if leaf.empty:
        raise MappingError("No positive values in the hierarchy.")
    return levels, keys, leaf


def _nodes(leaf, keys, root_label):
    ids, labels, parents, values, depth = [], [], [], [], []
    for k in range(len(keys)):
        g = leaf.groupby(keys[: k + 1], sort=False)["value"].sum().reset_index()
        for row in g.itertuples(index=False):
            path = row[: k + 1]
            ids.append(" / ".join(path))
            labels.append(path[-1])
            parents.append(" / ".join(path[:-1]) if k else (root_label or ""))
            values.append(float(row[-1]))
            depth.append(k + 1)
    if root_label:
        ids.insert(0, root_label)
        labels.insert(0, root_label)
        parents.insert(0, "")
        values.insert(0, float(leaf["value"].sum()))
        depth.insert(0, 0)
    return pd.DataFrame({"id": ids, "label": labels, "parent": parents, "value": values, "depth": depth})


# ===================================================================== Sunburst
def render_sunburst(df, mapping, o, style) -> RenderResult:
    levels, keys, leaf = _tree(df, mapping, int(o["levels_used"]) or None)
    root = o["center_label"] if o["center_hole"] else ""
    nd = _nodes(leaf, keys, root)
    if o["branch_order"] != "data order":
        nd = nd.sort_values(["depth", "value" if "value" in o["branch_order"] else "label"], ascending=[True, o["branch_order"] in ("alphabetical", "by value (asc)")], kind="stable")
    top = nd["id"].map(lambda i: i.split(" / ")[0] if i != root else root)
    hl = set(map(str, o.get("highlight") or []))
    if o["color_by"] == "value":
        colors = S.sample_scale(style, nd["value"])
    else:
        key = top if o["color_by"] == "top level" else nd["label"]
        cmap = S.color_map([k for k in key if k != root], style)
        colors = [S.theme_colors(style)[0] if k == root else cmap[k] for k in key]
    if hl:
        colors = [S.rgba(c, 1 if (set(i.split(" / ")) & hl) else 0.18) if c.startswith("#") else c for c, i in zip(colors, nd["id"])]
    mode = style.get("label_mode", "name")
    textinfo = {"name": "label", "value": "label+value", "percent": "label+percent parent", "name + value": "label+value", "name + percent": "label+percent root"}[mode] if style["show_labels"] else "none"
    fig = go.Figure(go.Sunburst(
        ids=nd["id"], labels=[S.truncate(l, style) for l in nd["label"]], parents=nd["parent"], values=nd["value"], branchvalues="total",
        maxdepth=int(o["max_depth"]) + (1 if root else 0) if o["max_depth"] else -1,
        marker=dict(colors=colors, line=dict(color=o["border_color"], width=o["border_width"])), opacity=style["opacity"],
        textinfo=textinfo, insidetextorientation=o["text_orientation"], textfont=dict(size=style["label_size"]),
        sort=o["branch_order"] == "by value (desc)", rotation=int(o["rotation"]),
        hovertemplate="<b>%{label}</b><br>%{value:,}<br>%{percentParent:.1%} of parent<br>%{percentRoot:.1%} of total<extra></extra>" if style["tooltips"] else None,
        hoverinfo=None if style["tooltips"] else "skip",
        leaf=dict(opacity=1),
    ))
    return RenderResult(fig, stats={"segments": len(nd), "levels": len(keys), "total": float(leaf["value"].sum())})


register(ChartSpec(
    id="sunburst", name="Sunburst Chart", category="hierarchy", icon=":material/brightness_7:",
    description="Concentric rings show a hierarchy from the center outward; click a segment to drill down.",
    use_cases=("Budget breakdown by division and team", "Product category hierarchies", "Organizational headcount"),
    fields=(LEVELS, VAL),
    controls=(
        Control("levels_used", "Number of hierarchy levels (0 = all)", "int", 0, CS, min=0, max=10),
        Control("max_depth", "Maximum display depth (0 = all)", "int", 0, CS, min=0, max=10, help="Deeper levels appear on drill-down."),
        Control("center_hole", "Inner hole with center label", "toggle", True, CS, help="Adds a central ring (the inner radius) showing the total."),
        Control("center_label", "Center label", "text", "Total", CS),
        Control("border_width", "Segment border width", "float", 1.0, CS, min=0.0, max=6.0, step=0.5),
        Control("border_color", "Segment border color", "color", "#FFFFFF", CS),
        Control("color_by", "Coloring", "select", "top level", CS, options=("top level", "each segment", "value")),
        Control("branch_order", "Branch ordering", "select", "by value (desc)", CS, options=ORDER_OPTIONS),
        Control("rotation", "Rotation (°)", "int", 0, CS, min=0, max=360, step=5),
        Control("text_orientation", "Label orientation", "select", "auto", CS, options=("auto", "radial", "tangential", "horizontal")),
        highlight_control("levels"),
    ),
    render=render_sunburst, features=frozenset({"labels", "tooltips", "highlight"}),
    doc="Each row is a leaf with one column per hierarchy level (wide format) and an optional size value. Click segments to drill down; click the center to go back.",
))


# ===================================================================== Circle packing
def _pack(leaf, keys, padding):
    """Recursively pack: returns list of dicts (path, x, y, r, value, depth)."""

    def build(df, depth):
        if depth == len(keys):
            return None
        groups = []
        for name, g in df.groupby(keys[depth], sort=False):
            children = build(g, depth + 1)
            groups.append({"name": name, "value": float(g["value"].sum()), "children": children})
        return groups

    def layout(nodes):
        """Bottom-up: compute radius of each node given its children; positions relative."""
        for n in nodes:
            if n["children"]:
                layout(n["children"])
                n["children"].sort(key=lambda c: -c["r"])
                radii = [c["r"] + padding for c in n["children"]]
                pos = G.pack_siblings(radii)
                for c, (x, y) in zip(n["children"], pos):
                    c["x"], c["y"] = x, y
                n["r"] = G.enclose_radius(pos, radii) + padding
            else:
                n["r"] = math.sqrt(n["value"])

    root = {"name": "root", "value": float(leaf["value"].sum()), "children": build(leaf, 0)}
    layout([root])
    root["x"] = root["y"] = 0.0
    out = []

    def flatten(n, ox, oy, path, depth):
        x, y = ox + n.get("x", 0), oy + n.get("y", 0)
        out.append({"path": path, "name": n["name"], "x": x, "y": y, "r": n["r"] - (padding if n["children"] else 0), "value": n["value"], "depth": depth, "leaf": not n["children"]})
        for c in n["children"] or []:
            flatten(c, x, y, path + (str(c["name"]),), depth + 1)

    flatten(root, 0, 0, (), 0)
    return out


def render_packing(df, mapping, o, style) -> RenderResult:
    levels, keys, leaf = _tree(df, mapping, int(o["depth"]) or None)
    if len(leaf) > 3000:
        raise MappingError(f"{len(leaf):,} leaves is too many for circle packing (limit 3,000). Reduce depth or group categories.")
    circles = _pack(leaf, keys, o["padding"] * math.sqrt(leaf["value"].mean()))
    R = circles[0]["r"]
    for c in circles:
        c["x"], c["y"], c["r"] = c["x"] / R, c["y"] / R, c["r"] / R
    tops = list(dict.fromkeys(c["path"][0] for c in circles if c["path"]))
    cmap = S.color_map(tops, style)
    hl = set(map(str, o.get("highlight") or []))
    maxd = max(c["depth"] for c in circles)
    fig = go.Figure()
    total = float(leaf["value"].sum())
    t = np.linspace(0, 2 * np.pi, 64)
    tc = text_color(style)
    focus = next((c for c in circles if c["path"] and " / ".join(c["path"]) == o["focus"]), None)
    for c in sorted(circles, key=lambda c: c["depth"]):
        if c["depth"] == 0 and not o["show_root"]:
            continue
        if o["color_by"] == "value":
            base = S.sample_scale(style, [c["value"], 0, max(x["value"] for x in circles if x["depth"] == c["depth"])])[0]
        else:
            base = cmap[c["path"][0]] if c["path"] else "#E2E8F0"
        alpha = 0.18 + 0.72 * (c["depth"] / maxd) if c["depth"] else 0.08
        if hl and not (set(c["path"]) & hl):
            alpha *= 0.2
        xy = np.c_[c["x"] + c["r"] * np.cos(t), c["y"] + c["r"] * np.sin(t)]
        tip = f"<b>{' / '.join(map(S.esc, c['path'])) or 'Total'}</b><br>{S.fmt_value(c['value'], style)} ({c['value'] / total:.1%})"
        fig.add_trace(go.Scatter(x=xy[:, 0], y=xy[:, 1], mode="lines", fill="toself", fillcolor=S.rgba(base, alpha * style["opacity"]),
                                 line=dict(color=o["border_color"], width=o["border_width"]), hoveron="fills", name=tip, hoverinfo="name" if style["tooltips"] else "skip", showlegend=False))
    lab_r = o["label_min_radius"]
    for c in circles:
        if not c["path"] or c["r"] < lab_r or not style["show_labels"]:
            continue
        if not c["leaf"] and o["label_level"] == "leaves":
            continue
        if c["leaf"] and o["label_level"] == "groups":
            continue
        txt = S.label_text(c["name"], c["value"], total, style)
        if txt:
            y = c["y"] + (c["r"] * 0.85 if not c["leaf"] else 0)
            fig.add_annotation(x=c["x"], y=y, text=S.esc(txt) if c["leaf"] else f"<b>{S.esc(txt)}</b>", showarrow=False, font=dict(size=style["label_size"] + (1 if not c["leaf"] else 0), color=tc))
    for top in tops:
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=10, color=cmap[top]), name=top))
    if focus:
        pad = focus["r"] * 1.08
        fig.update_xaxes(range=[focus["x"] - pad, focus["x"] + pad])
        fig.update_yaxes(range=[focus["y"] - pad, focus["y"] + pad])
    else:
        fig.update_xaxes(range=[-1.05, 1.05])
        fig.update_yaxes(range=[-1.05, 1.05])
    blank_axes(fig)
    return RenderResult(fig, stats={"circles": len(circles), "levels": len(keys), "total": total, "focus_options": [" / ".join(c["path"]) for c in circles if c["path"] and not c["leaf"]]})


register(ChartSpec(
    id="circle_packing", name="Circle Packing Diagram", category="hierarchy", icon=":material/bubble_chart:",
    description="Nested circles represent a hierarchy; circle area is proportional to value.",
    use_cases=("Portfolio or holdings composition", "Organization structure by headcount", "Topic and keyword clusters"),
    fields=(LEVELS, VAL),
    controls=(
        Control("depth", "Hierarchical depth (0 = all)", "int", 0, CS, min=0, max=8),
        Control("padding", "Circle padding", "slider", 0.15, CS, min=0.0, max=1.0, step=0.05),
        Control("border_width", "Circle border width", "float", 1.0, CS, min=0.0, max=6.0, step=0.5),
        Control("border_color", "Circle border color", "color", "#FFFFFF", CS),
        Control("color_by", "Coloring", "select", "top level", CS, options=("top level", "value")),
        Control("show_root", "Show outer root circle", "toggle", True, CS),
        Control("label_min_radius", "Show labels for circles larger than", "slider", 0.06, CS, min=0.0, max=0.5, step=0.01, help="Radius relative to the whole chart."),
        Control("label_level", "Label", "select", "groups", CS, options=("leaves", "groups", "all")),
        Control("focus", "Zoom to group", "select", "", CS, options=("@stat:focus_options",), help="Interactive zoom: focus the view on one branch. Mouse wheel / box zoom also work."),
        highlight_control("levels"),
    ),
    render=render_packing, features=frozenset({"legend", "labels", "tooltips", "highlight", "zoom"}),
    doc="Same input as a sunburst: one column per hierarchy level plus an optional value.",
))


# ===================================================================== Parallel coordinates
def render_parcoords(df, mapping, o, style) -> RenderResult:
    dims = [c for c in (mapping.get("dimensions") or []) if c]
    if len(dims) < 2:
        raise MappingError("Select at least two numeric dimensions.")
    color = mapping.get("color")
    lab = mapping.get("label")
    _, policy = opts_agg(mapping)
    d = handle_missing(df, dims + ([color] if color else []), policy).copy()
    for c in dims:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=dims)
    if len(d) > o["max_lines"]:
        d = d.sample(int(o["max_lines"]), random_state=1)
    if d.empty:
        raise MappingError("No complete numeric rows to plot.")
    order = list(dims)
    if o["axis_order"] == "alphabetical":
        order = sorted(order)
    elif o["axis_order"] == "by correlation":
        corr = d[dims].corr().abs().fillna(0)
        order = [dims[0]]
        while len(order) < len(dims):
            order.append(max((c for c in dims if c not in order), key=lambda c: corr.loc[order[-1], c]))
    inv = set(o.get("invert") or [])
    hl = set(map(str, o.get("highlight") or []))
    cat_color = color and not pd.api.types.is_numeric_dtype(d[color])
    if cat_color:
        cats = list(dict.fromkeys(d[color].astype(str)))
        cmap = S.color_map(cats, style)
        codes = d[color].astype(str).map({c: i for i, c in enumerate(cats)}).values
    filt = o.get("filter_dim")
    rng = (S._num(o.get("filter_min")), S._num(o.get("filter_max")))
    if o["mode"] == "interactive brushing":
        if cat_color:
            n = max(len(cats), 1)
            scale = []
            for i, c in enumerate(cats):
                a = o["line_opacity"] * (0.1 if hl and c not in hl else 1)
                scale += [[i / n, S.rgba(cmap[c], a)], [(i + 1) / n, S.rgba(cmap[c], a)]]
            line = dict(color=codes + 0.5, colorscale=scale, cmin=0, cmax=n, showscale=False)
        elif color:
            line = dict(color=d[color], colorscale=style.get("color_scale") or "Viridis", reversescale=bool(style.get("reverse_palette")), showscale=bool(style["legend_show"]), colorbar=dict(title=dict(text=S.esc(color))))
        else:
            line = dict(color=S.rgba(S.palette(style)[0], o["line_opacity"]))
        pdims = []
        for c in order:
            lo, hi = float(d[c].min()), float(d[c].max())
            if o["normalize"] == "shared scale":
                lo, hi = float(d[dims].min().min()), float(d[dims].max().max())
            dd = dict(label=S.truncate(c, style), values=d[c], range=[hi, lo] if c in inv else [lo, hi])
            if filt == c and (rng[0] is not None or rng[1] is not None):
                dd["constraintrange"] = [rng[0] if rng[0] is not None else lo, rng[1] if rng[1] is not None else hi]
            if not style["show_labels"]:
                dd["tickvals"] = []
            pdims.append(dd)
        fig = go.Figure(go.Parcoords(dimensions=pdims, line=line, labelangle=int(style.get("tick_angle") or 0), labelfont=dict(size=style["label_size"] + 1, color=text_color(style)),
                                     tickfont=dict(size=style["label_size"]), unselected=dict(line=dict(opacity=o["unselected_opacity"]))))
        if cat_color:
            for c in cats:
                fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=10, color=cmap[c]), name=c))
            fig.update_xaxes(visible=False)
            fig.update_yaxes(visible=False)
        return RenderResult(fig, stats={"rows": len(d), "dimensions": len(order)})
    # ----- styled mode: SVG lines with full thickness/opacity control
    if filt in order and (rng[0] is not None or rng[1] is not None):
        lo, hi = rng[0] if rng[0] is not None else -np.inf, rng[1] if rng[1] is not None else np.inf
        d = d[(d[filt] >= lo) & (d[filt] <= hi)]
    norm = pd.DataFrame(index=d.index)
    glo, ghi = float(d[order].min().min()), float(d[order].max().max())
    for c in order:
        lo, hi = (glo, ghi) if o["normalize"] == "shared scale" else (float(d[c].min()), float(d[c].max()))
        v = (d[c] - lo) / ((hi - lo) or 1)
        norm[c] = 1 - v if c in inv else v
    fig = go.Figure()
    xs = list(range(len(order)))
    if cat_color:
        for c in cats:
            sub = norm[d[color].astype(str) == c]
            X, Y = [], []
            for row in sub.values:
                X += xs + [None]
                Y += list(row) + [None]
            a = o["line_opacity"] * (0.1 if hl and c not in hl else 1)
            fig.add_trace(go.Scatter(x=X, y=Y, mode="lines", line=dict(color=S.rgba(cmap[c], a), width=o["line_width"], shape="spline" if o["curved"] else "linear"), name=c, hoverinfo="skip"))
    else:
        cols = S.sample_scale(style, d[color]) if color else [S.palette(style)[0]] * len(d)
        for (idx, row), col in zip(norm.iterrows(), cols):
            name = str(df.loc[idx, lab]) if lab else f"Row {idx}"
            fig.add_trace(go.Scatter(x=xs, y=row.values, mode="lines", line=dict(color=S.rgba(col, o["line_opacity"]), width=o["line_width"], shape="spline" if o["curved"] else "linear"),
                                     name=name, showlegend=False, hovertext="<br>".join([S.esc(name)] + [f"{c}: {S.fmt_value(d.loc[idx, c], style)}" for c in order]), hoverinfo="text" if style["tooltips"] else "skip"))
    for i, c in enumerate(order):
        lo, hi = (glo, ghi) if o["normalize"] == "shared scale" else (float(d[c].min()), float(d[c].max()))
        a, b = (hi, lo) if c in inv else (lo, hi)
        fig.add_shape(type="line", x0=i, x1=i, y0=0, y1=1, line=dict(color=text_color(style), width=1.2))
        fig.add_annotation(x=i, y=1.07, text=f"<b>{S.esc(S.truncate(c, style))}</b>", showarrow=False, font=dict(size=style["label_size"] + 1))
        if style["show_labels"]:
            fig.add_annotation(x=i, y=1.0, text=S.fmt_value(b, style), showarrow=False, xanchor="right", font=dict(size=style["label_size"] - 1))
            fig.add_annotation(x=i, y=0.0, text=S.fmt_value(a, style), showarrow=False, xanchor="right", font=dict(size=style["label_size"] - 1))
    fig.update_xaxes(visible=False, range=[-0.3, len(order) - 0.7])
    fig.update_yaxes(visible=False, range=[-0.08, 1.14])
    return RenderResult(fig, warnings=["Styled mode draws one trace per row; use interactive brushing for > 2,000 rows."] if len(d) > 2000 and not cat_color else [], stats={"rows": len(d), "dimensions": len(order)})


register(ChartSpec(
    id="parallel_coordinates", name="Parallel Coordinates Plot", category="hierarchy", icon=":material/stacked_line_chart:",
    description="Each record is a polyline across parallel axes, revealing correlations, clusters and outliers across many numeric variables.",
    use_cases=("Comparing products across specifications", "Employee performance metrics", "Patient clinical measurements"),
    fields=(
        FieldSpec("dimensions", "Numeric dimensions", NUMERIC, multi=True, min_count=2, hints=("score", "rating", "price", "rate", "salary", "age", "index", "pct", "hours", "kpi", "level")),
        FieldSpec("color", "Color by (category or number)", required=False, hints=("segment", "class", "group", "type", "department", "species", "cluster")),
        FieldSpec("label", "Record label (tooltip)", CATEGORICAL, required=False, hints=("name", "id", "label", "product", "employee")),
    ),
    controls=(
        Control("mode", "Rendering mode", "select", "interactive brushing", CS, options=("interactive brushing", "styled lines"), help="Brushing: drag on any axis to filter; drag axis titles to reorder. Styled: full control of line width and opacity."),
        Control("axis_order", "Axis ordering", "select", "as mapped", CS, options=("as mapped", "alphabetical", "by correlation")),
        Control("invert", "Inverted axes", "multiselect", [], CS, options=("@field:dimensions",)),
        Control("normalize", "Dimension scaling", "select", "independent", CS, options=("independent", "shared scale"), help="Independent normalizes each axis to its own min–max."),
        Control("line_width", "Line thickness (styled mode)", "float", 1.2, CS, min=0.2, max=8.0, step=0.1),
        Control("line_opacity", "Line opacity", "slider", 0.5, CS, min=0.02, max=1.0, step=0.02),
        Control("curved", "Curved lines (styled mode)", "toggle", False, CS),
        Control("unselected_opacity", "Opacity of brushed-out lines", "slider", 0.05, CS, min=0.0, max=0.5, step=0.01),
        Control("filter_dim", "Filter dimension", "select", "", CS, options=("@field:dimensions",)),
        Control("filter_min", "Filter min", "text", "", CS),
        Control("filter_max", "Filter max", "text", "", CS),
        Control("max_lines", "Maximum rows drawn (sampled)", "int", 5000, CS, min=100, max=50000, step=100),
        highlight_control("color"),
    ),
    render=render_parcoords, features=frozenset({"legend", "labels", "tooltips", "highlight"}),
    doc="Each row is a record with several numeric columns. Optionally map a category or number to color the lines.",
))


# ===================================================================== UpSet
def _membership(df, mapping):
    sets = [c for c in (mapping.get("sets") or []) if c]
    if sets:
        if len(sets) < 2:
            raise MappingError("Select at least two set membership columns.")
        mem = pd.DataFrame(index=df.index)
        for c in sets:
            s = df[c]
            if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
                mem[c] = s.fillna(0).astype(float) > 0
            else:
                mem[c] = s.astype(str).str.strip().str.lower().isin({"1", "true", "yes", "y", "x", "t"})
        return mem, sets
    el, st = mapping.get("element"), mapping.get("set_name")
    if el and st:
        long = df[[el, st]].dropna().astype(str)
        mem = pd.crosstab(long[el], long[st]).gt(0)
        return mem.reset_index(drop=True), list(mem.columns)
    raise MappingError("Map set membership columns (wide format) or an element + set name pair (long format).")


def render_upset(df, mapping, o, style) -> RenderResult:
    mem, sets = _membership(df, mapping)
    sel = [s for s in (o.get("set_select") or []) if s in sets] or sets
    mem = mem[sel]
    sizes = mem.sum().sort_values(ascending=False)
    if o["set_order"] == "by size":
        sel = list(sizes.index)
    elif o["set_order"] == "alphabetical":
        sel = sorted(sel)
    key = mem[sel].apply(lambda r: tuple(bool(x) for x in r), axis=1)
    counts = key.value_counts()
    counts = counts[[any(k) for k in counts.index]] if not o["include_empty"] else counts
    inter = pd.DataFrame({"combo": list(counts.index), "size": counts.values})
    inter["degree"] = inter["combo"].map(sum)
    min_deg = 0 if o["include_empty"] else o["min_degree"]
    inter = inter[(inter["size"] >= o["min_size"]) & (inter["degree"] >= min_deg) & (inter["degree"] <= (o["max_degree"] or 99))]
    if inter.empty:
        raise MappingError("No intersections match the current filters.")
    srt = o["sort"]
    if srt == "by degree":
        inter = inter.sort_values(["degree", "size"], ascending=[True, False])
    elif srt == "by degree (desc)":
        inter = inter.sort_values(["degree", "size"], ascending=[False, False])
    elif srt == "by set order":
        inter = inter.sort_values("combo", ascending=False)
    else:
        inter = inter.sort_values("size", ascending=srt == "by size (asc)")
    inter = inter.head(int(o["max_intersections"])).reset_index(drop=True)
    n_el = len(mem)
    pct = o["values"] == "percentage"
    yv = inter["size"] / n_el * 100 if pct else inter["size"]
    pal = S.palette(style)
    bar_col, dot_on, dot_off = o["bar_color"] if S.valid_hex(o["bar_color"]) else pal[0], o["dot_color"], "#E2E8F0"
    show_sets = o["show_set_sizes"]
    fig = make_subplots(rows=2, cols=2 if show_sets else 1, shared_xaxes=True, shared_yaxes=True if show_sets else False,
                        row_heights=[0.62, 0.38], column_widths=[0.22, 0.78] if show_sets else None, horizontal_spacing=0.01, vertical_spacing=0.02)
    c = 2 if show_sets else 1
    xs = list(range(len(inter)))
    labels = [S.fmt_value(v, style) + ("%" if pct else "") for v in yv]
    hl = set(map(str, o.get("highlight") or []))
    bar_colors = [S.rgba(bar_col, 1 if not hl or {s for s, f in zip(sel, cb) if f} & hl else 0.25) for cb in inter["combo"]]
    fig.add_trace(go.Bar(x=xs, y=yv, marker_color=bar_colors, text=labels if style["show_labels"] else None, textposition="outside", textfont=dict(size=style["label_size"]),
                         hovertext=[" ∩ ".join(s for s, f in zip(sel, cb) if f) + f"<br>{sz:,} elements ({sz / n_el:.1%})" for cb, sz in zip(inter["combo"], inter["size"])],
                         hoverinfo="text" if style["tooltips"] else "skip", showlegend=False, name="Intersection size"), row=1, col=c)
    ys = list(range(len(sel)))[::-1]
    for i, cb in enumerate(inter["combo"]):
        on = [ys[j] for j, f in enumerate(cb) if f]
        fig.add_trace(go.Scatter(x=[i] * len(sel), y=ys, mode="markers", marker=dict(size=o["point_size"], color=[dot_on if f else dot_off for f in cb]), hoverinfo="skip", showlegend=False), row=2, col=c)
        if len(on) > 1:
            fig.add_trace(go.Scatter(x=[i, i], y=[min(on), max(on)], mode="lines", line=dict(color=dot_on, width=max(o["point_size"] / 4, 1.5)), hoverinfo="skip", showlegend=False), row=2, col=c)
    if show_sets:
        sv = [sizes[s] / n_el * 100 if pct else sizes[s] for s in sel]
        fig.add_trace(go.Bar(x=sv, y=ys, orientation="h", marker_color=o["set_bar_color"], hovertext=[f"{s}: {sizes[s]:,}" for s in sel], hoverinfo="text" if style["tooltips"] else "skip", showlegend=False, name="Set size"), row=2, col=1)
        fig.update_xaxes(autorange="reversed", row=2, col=1, title_text="Set size" + (" (%)" if pct else ""))
        fig.update_xaxes(visible=False, row=1, col=1)
        fig.update_yaxes(visible=False, row=1, col=1)
    fig.update_yaxes(tickvals=ys, ticktext=[S.truncate(s, style) for s in sel], row=2, col=1, showgrid=False, tickfont=dict(size=style["label_size"]))
    fig.update_yaxes(title_text="Intersection size" + (" (%)" if pct else ""), row=1, col=c)
    fig.update_xaxes(visible=False, row=2, col=c)
    fig.update_xaxes(visible=False, row=1, col=c)
    if show_sets:
        fig.update_yaxes(showticklabels=False, row=2, col=2)
    fig.update_layout(bargap=0.25)
    return RenderResult(fig, stats={"sets": len(sel), "intersections": len(inter), "elements": n_el, "set_options": sets})


register(ChartSpec(
    id="upset", name="UpSet Plot", category="hierarchy", icon=":material/join_inner:",
    description="Quantifies overlaps among many sets — a scalable alternative to Venn diagrams.",
    use_cases=("Customers owning multiple products", "Patients with comorbidities", "Users across platform features"),
    fields=(
        FieldSpec("sets", "Set membership columns (0/1, yes/no)", multi=True, min_count=2, required=False, hints=("has_", "is_", "uses", "owns", "flag", "enrolled", "_yn", "member")),
        FieldSpec("element", "Element ID (long format)", CATEGORICAL, required=False, hints=("customer_id", "patient_id", "user_id", "element", "id")),
        FieldSpec("set_name", "Set name (long format)", CATEGORICAL, required=False, hints=("set", "product", "condition", "feature", "tag")),
    ),
    controls=(
        Control("set_select", "Sets to include (blank = all)", "multiselect", [], CS, options=("@stat:set_options",)),
        Control("set_order", "Set ordering", "select", "by size", CS, options=("by size", "as mapped", "alphabetical")),
        Control("min_size", "Minimum intersection size", "int", 1, CS, min=0),
        Control("max_intersections", "Max intersections shown", "int", 25, CS, min=1, max=200),
        Control("sort", "Intersection sorting", "select", "by size (desc)", CS, options=("by size (desc)", "by size (asc)", "by degree", "by degree (desc)", "by set order")),
        Control("min_degree", "Minimum degree (sets per intersection)", "int", 1, CS, min=0, max=20),
        Control("max_degree", "Maximum degree (0 = no limit)", "int", 0, CS, min=0, max=20),
        Control("point_size", "Matrix point size", "int", 13, CS, min=4, max=30),
        Control("show_set_sizes", "Show set size bars", "toggle", True, CS),
        Control("values", "Values", "select", "absolute", CS, options=("absolute", "percentage")),
        Control("include_empty", "Include elements in no set", "toggle", False, CS),
        Control("bar_color", "Intersection bar color", "color", "", CS, help="Empty = first palette color."),
        Control("set_bar_color", "Set size bar color", "color", "#94A3B8", CS),
        Control("dot_color", "Active dot color", "color", "#1E293B", CS),
        Control("highlight", "Highlight sets", "multiselect", [], "Interactivity", options=("@stat:set_options",)),
    ),
    render=render_upset, features=frozenset({"labels", "tooltips", "highlight"}),
    doc="Wide format: one row per element and one 0/1 (or yes/no) column per set. Long format: element ID + set name columns.",
))
