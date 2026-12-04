"""Temporal visualizations: Streamgraph and Bump Chart."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from flowviz import geometry as G
from flowviz import style as S
from flowviz.charts._common import ORDER_OPTIONS, highlight_control, opts_agg, text_color
from flowviz.mapping import MappingError, aggregate, handle_missing, to_period
from flowviz.registry import CATEGORICAL, DATE, NUMERIC, ChartSpec, Control, FieldSpec, RenderResult, register

CS = "Chart settings"
TIME = FieldSpec("time", "Date / period", DATE, hints=("date", "month", "year", "period", "week", "quarter", "time", "season", "day"))
CAT = FieldSpec("category", "Category / series", CATEGORICAL, hints=("category", "genre", "product", "brand", "team", "segment", "channel", "source", "country", "language"))
VAL = FieldSpec("value", "Value", NUMERIC, required=False, hints=("value", "sales", "revenue", "streams", "count", "share", "volume", "listeners", "points", "score"))


def _series(df, mapping, grouping):
    t, c, v = mapping.get("time"), mapping.get("category"), mapping.get("value")
    how, policy = opts_agg(mapping)
    d = handle_missing(df, [x for x in (t, c, v) if x], policy).copy()
    d["__t"] = to_period(d[t], grouping)
    d["__c"] = d[c].astype(str)
    a = aggregate(d, ["__t", "__c"], v, how if v else "count", out="value")
    wide = a.pivot_table(index="__t", columns="__c", values="value", aggfunc="sum", fill_value=0, observed=True, sort=True)
    if wide.empty:
        raise MappingError("No data points after aggregation.")
    is_date = pd.api.types.is_datetime64_any_dtype(wide.index)
    if not is_date and not pd.api.types.is_numeric_dtype(wide.index):
        # keep first-appearance order for ordered text periods (e.g. "Q1 2024")
        order = list(dict.fromkeys(d["__t"].astype(str)))
        wide = wide.reindex([x for x in order if x in wide.index])
    return wide, is_date


# ===================================================================== Streamgraph
def render_stream(df, mapping, o, style) -> RenderResult:
    wide, is_date = _series(df, mapping, o["time_agg"])
    order = o["layer_order"]
    tot = wide.sum()
    if order == "inside-out":
        ranked = list(tot.sort_values(ascending=False).index)
        top, bottom = [], []
        for i, c in enumerate(ranked):
            (top if i % 2 == 0 else bottom).append(c)
        cols = bottom[::-1] + top
    elif order == "by onset":
        cols = list(wide.idxmax().sort_values().index)
    elif order in ORDER_OPTIONS:
        from flowviz.mapping import sort_categories

        cols = sort_categories(list(wide.columns), order, tot.to_dict())
    else:
        cols = list(wide.columns)
    if o["top_n"]:
        keep = list(tot.sort_values(ascending=False).index[: int(o["top_n"])])
        other = wide[[c for c in wide.columns if c not in keep]].sum(axis=1)
        cols = [c for c in cols if c in keep]
        wide = wide[cols].copy()
        if other.sum() > 0:
            wide["Other"] = other
            cols.append("Other")
    vals = np.vstack([G.smooth(wide[c].values.astype(float), int(o["smoothing"])) for c in cols])
    vals = np.clip(vals, 0, None)
    offset = o["offset"]
    if offset == "expand":
        s = vals.sum(0)
        vals = vals / np.where(s == 0, 1, s)
    base = G.stream_baseline(vals, offset)
    x = list(wide.index)
    cmap = S.color_map(cols, style)
    hl = set(map(str, o.get("highlight") or []))
    fig = go.Figure()
    lower = base.copy()
    shape = "spline" if o["interpolation"] == "smooth (spline)" else ("hv" if o["interpolation"] == "step" else "linear")
    for i, c in enumerate(cols):
        upper = lower + vals[i]
        a = o["area_opacity"] * (0.15 if hl and c not in hl else 1)
        fig.add_trace(go.Scatter(x=x, y=lower, mode="lines", line=dict(width=0, shape=shape, smoothing=o["spline_smoothing"]), hoverinfo="skip", showlegend=False, legendgroup=c))
        raw = wide[c].values
        fig.add_trace(go.Scatter(
            x=x, y=upper, mode="lines", fill="tonexty", fillcolor=S.rgba(cmap[c], a), line=dict(width=o["line_width"], color=S.rgba(cmap[c], min(1, a + 0.2)), shape=shape, smoothing=o["spline_smoothing"]),
            name=c, legendgroup=c, customdata=raw,
            hovertemplate=(f"<b>{S.esc(c)}</b><br>%{{x}}<br>%{{customdata:,.{int(style.get('decimals') or 0)}f}}<extra></extra>") if style["tooltips"] else None,
            hoverinfo=None if style["tooltips"] else "skip",
        ))
        if style["show_labels"] and o["stream_labels"]:
            inner = vals[i][1:-1] if len(vals[i]) > 4 else vals[i]
            j = int(np.argmax(inner)) + (1 if len(vals[i]) > 4 else 0)
            if vals[i][j] > 0:
                txt = S.label_text(c, wide[c].sum(), float(wide.values.sum()), style)
                if txt and vals[i][j] >= (vals.sum(0).max() * o["label_min_share"]):
                    fig.add_annotation(x=x[j], y=lower[j] + vals[i][j] / 2, text=S.esc(txt), showarrow=False, font=dict(size=style["label_size"], color=text_color(style) if o["label_color_auto"] else "#FFFFFF"))
        lower = upper
    style["_x_date"] = is_date
    style["_y_numeric"] = offset in ("zero", "expand")
    fig.update_yaxes(zeroline=False, showticklabels=offset in ("zero", "expand"), tickformat=".0%" if offset == "expand" else None)
    style["_hovermode"] = "x unified" if o["unified_hover"] else "closest"
    return RenderResult(fig, warnings=[] if len(cols) <= 25 else [f"{len(cols)} layers — consider 'Top N layers'."], stats={"layers": len(cols), "periods": len(x)})


register(ChartSpec(
    id="streamgraph", name="Streamgraph", category="temporal", icon=":material/water:",
    description="Stacked, flowing areas around a central baseline show how the composition of a total changes over time.",
    use_cases=("Music or media genre popularity", "Historical sales composition", "Topic volume in support tickets"),
    fields=(TIME, CAT, VAL),
    controls=(
        Control("offset", "Baseline / offset", "select", "wiggle", CS, options=("wiggle", "silhouette", "zero", "expand"), help="Wiggle minimizes layer slope changes (classic streamgraph); silhouette centers; zero stacks from 0; expand shows shares."),
        Control("interpolation", "Interpolation", "select", "smooth (spline)", CS, options=("smooth (spline)", "linear", "step")),
        Control("spline_smoothing", "Curve smoothing", "slider", 1.0, CS, min=0.0, max=1.3, step=0.1),
        Control("smoothing", "Moving-average window (periods)", "int", 1, CS, min=1, max=24),
        Control("layer_order", "Layer ordering", "select", "inside-out", CS, options=("inside-out", "by onset") + ORDER_OPTIONS),
        Control("top_n", "Top N layers (0 = all; rest → Other)", "int", 0, CS, min=0, max=100),
        Control("area_opacity", "Area opacity", "slider", 0.85, CS, min=0.1, max=1.0, step=0.05),
        Control("line_width", "Layer outline width", "float", 0.5, CS, min=0.0, max=4.0, step=0.25),
        Control("time_agg", "Time aggregation", "select", "none", CS, options=("none", "day", "week", "month", "quarter", "year")),
        Control("stream_labels", "Stream labels", "toggle", True, CS),
        Control("label_min_share", "Label layers thicker than (share of max)", "slider", 0.06, CS, min=0.0, max=0.5, step=0.01),
        Control("label_color_auto", "Labels use text color (off = white)", "toggle", False, CS),
        Control("unified_hover", "Unified hover across layers", "toggle", False, CS),
        highlight_control("category"),
    ),
    render=render_stream, features=frozenset({"legend", "labels", "tooltips", "highlight", "axes", "zoom"}),
    doc="Long format: one row per (period, category) with a value. Dates, years or ordered labels (e.g. 'Q1 2024') are accepted.",
))


# ===================================================================== Bump chart
def render_bump(df, mapping, o, style) -> RenderResult:
    rank_col = mapping.get("rank")
    if rank_col:
        t, c = mapping.get("time"), mapping.get("category")
        _, policy = opts_agg(mapping)
        d = handle_missing(df, [t, c, rank_col], policy).copy()
        d["__t"] = to_period(d[t], o["time_agg"])
        ranks = d.assign(__c=d[c].astype(str)).pivot_table(index="__t", columns="__c", values=rank_col, aggfunc="min")
        values = ranks
        is_date = pd.api.types.is_datetime64_any_dtype(ranks.index)
    else:
        values, is_date = _series(df, mapping, o["time_agg"])
        values = values.replace(0, np.nan) if o["drop_zero"] else values
        ranks = values.rank(axis=1, method=o["tie_method"], ascending=o["direction"] == "lower value = rank 1")
    final = ranks.iloc[-1].sort_values()
    best = ranks.min().sort_values()
    n = int(o["top_n"])
    keep = list((final if o["top_basis"] == "final period" else best).dropna().index[:n]) if n else list(ranks.columns)
    hl = set(map(str, o.get("highlight") or []))
    cmap = S.color_map(keep, style)
    x = list(ranks.index)
    fig = go.Figure()
    tc = text_color(style)
    shape = "spline" if o["curvature"] > 0 else "linear"
    for cat in keep:
        y = ranks[cat]
        active = not hl or cat in hl
        col = cmap[cat] if active else "#CBD5E1"
        raw = values[cat] if cat in values else y
        fig.add_trace(go.Scatter(
            x=x, y=y, mode="lines+markers", name=cat, line=dict(color=col, width=o["line_width"] * (1.6 if hl and active else 1), shape=shape, smoothing=o["curvature"]),
            marker=dict(size=o["point_size"], color=col, line=dict(color="#fff", width=1.5)), opacity=1 if active else 0.5, connectgaps=False,
            customdata=np.c_[raw.values], hovertemplate=(f"<b>{S.esc(cat)}</b><br>%{{x}}<br>Rank %{{y}}<br>Value %{{customdata[0]:,.{int(style.get('decimals') or 0)}f}}<extra></extra>") if style["tooltips"] else None,
            hoverinfo=None if style["tooltips"] else "skip",
        ))
        if style["show_labels"]:
            valid = y.dropna()
            if valid.empty:
                continue
            if o["end_labels"] in ("end", "both"):
                fig.add_annotation(x=valid.index[-1], y=valid.iloc[-1], text=S.esc(S.label_text(cat, None, None, style) or ""), xanchor="left", xshift=10, showarrow=False, font=dict(size=style["label_size"], color=col if active else S.rgba(tc, 0.4)))
            if o["end_labels"] in ("start", "both"):
                fig.add_annotation(x=valid.index[0], y=valid.iloc[0], text=S.esc(S.label_text(cat, None, None, style) or ""), xanchor="right", xshift=-10, showarrow=False, font=dict(size=style["label_size"], color=col if active else S.rgba(tc, 0.4)))
    maxr = int(np.nanmax(ranks[keep].values)) if keep else 1
    fig.update_yaxes(tickmode="linear", dtick=max(1, maxr // 15), title_text=style.get("y_title") or "Rank", zeroline=False)
    style["_x_date"] = is_date
    style["_y_numeric"] = False
    if not o["reverse_axis"]:
        fig.update_yaxes(autorange="reversed")
    if not style.get("y_title"):
        style["y_title"] = "Rank"
    if o["rank_inside"] and style["show_labels"]:
        for tr in fig.data:
            tr.mode = "lines+markers+text"
            tr.text = [f"{int(v)}" if pd.notna(v) else "" for v in tr.y]
            tr.textposition = "middle center"
            tr.textfont = dict(size=max(o["point_size"] * 0.55, 7), color="#fff")
    return RenderResult(fig, warnings=[] if len(keep) <= 20 else ["More than 20 series — consider limiting 'Number of displayed categories'."], stats={"series": len(keep), "periods": len(x), "categories": list(ranks.columns)})


register(ChartSpec(
    id="bump_chart", name="Bump Chart", category="temporal", icon=":material/leaderboard:",
    description="Tracks how the rank of each category changes over successive periods.",
    use_cases=("Market share rankings", "League standings by matchday", "Product popularity rankings"),
    fields=(TIME, CAT, VAL, FieldSpec("rank", "Precomputed rank (optional)", NUMERIC, required=False, hints=("rank", "position", "place")),),
    controls=(
        Control("direction", "Ranking direction", "select", "higher value = rank 1", CS, options=("higher value = rank 1", "lower value = rank 1")),
        Control("tie_method", "Rank calculation / tie handling", "select", "min", CS, options=("min", "dense", "first", "average", "max"), help="min: ties share the best rank; dense: no gaps after ties; first: order of appearance breaks ties."),
        Control("top_n", "Number of displayed categories (0 = all)", "int", 10, CS, min=0, max=100),
        Control("top_basis", "Select top categories by", "select", "final period", CS, options=("final period", "best rank achieved")),
        Control("curvature", "Line curvature", "slider", 0.8, CS, min=0.0, max=1.3, step=0.1),
        Control("line_width", "Line thickness", "float", 3.0, CS, min=0.5, max=12.0, step=0.5),
        Control("point_size", "Point size", "int", 12, CS, min=0, max=36),
        Control("end_labels", "Start / end labels", "select", "both", CS, options=("both", "end", "start", "none")),
        Control("rank_inside", "Show rank number inside points", "toggle", False, CS),
        Control("reverse_axis", "Reverse ranking axis (rank 1 at bottom)", "toggle", False, CS),
        Control("drop_zero", "Treat zero as missing (no rank)", "toggle", True, CS),
        Control("time_agg", "Time aggregation", "select", "none", CS, options=("none", "week", "month", "quarter", "year")),
        Control("highlight", "Highlight selected categories", "multiselect", [], "Interactivity", options=("@stat:categories",)),
    ),
    render=render_bump, features=frozenset({"legend", "labels", "tooltips", "highlight", "axes", "zoom"}),
    doc="Long format: period, category and value (ranks are computed per period) — or map a precomputed rank column.",
))
