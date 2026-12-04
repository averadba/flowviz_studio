"""Helpers shared by chart renderers."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from flowviz import style as S
from flowviz.mapping import MappingError, aggregate, handle_missing, sort_categories
from flowviz.registry import Control

ORDER_OPTIONS = ("data order", "alphabetical", "reverse alphabetical", "by value (desc)", "by value (asc)")


def highlight_control(field_expr: str, section: str = "Interactivity") -> Control:
    return Control("highlight", "Highlight", "multiselect", [], section, options=(f"@field:{field_expr}",), help="Emphasize these items and fade the rest. You can also click elements on supported charts.")


def opts_agg(mapping: dict) -> tuple[str, str]:
    return mapping.get("__agg", "sum"), mapping.get("__missing", "drop rows")


def edges(df: pd.DataFrame, mapping: dict, src="source", tgt="target", val="value") -> pd.DataFrame:
    s, t, v = mapping.get(src), mapping.get(tgt), mapping.get(val)
    how, policy = opts_agg(mapping)
    d = handle_missing(df, [c for c in (s, t, v) if c], policy)
    d = d.assign(**{"__s": d[s].astype(str), "__t": d[t].astype(str)})
    e = aggregate(d, ["__s", "__t"], v, how if v else "count", out="value")
    e = e.rename(columns={"__s": "source", "__t": "target"})
    e["value"] = pd.to_numeric(e["value"], errors="coerce").fillna(0)
    e = e[e["value"] > 0]
    if e.empty:
        raise MappingError("No positive flows remain after aggregation and filtering.")
    return e.reset_index(drop=True)


def apply_threshold(e: pd.DataFrame, minimum: float) -> pd.DataFrame:
    out = e[e["value"] >= float(minimum or 0)]
    if out.empty:
        raise MappingError(f"All flows are below the minimum threshold ({minimum}). Lower it in chart settings.")
    return out


def node_order(nodes, how: str, weights: dict) -> list:
    return sort_categories(nodes, how, weights)


def fade(color: str, item, highlight, base_alpha: float) -> str:
    if highlight and str(item) not in {str(h) for h in highlight}:
        return S.rgba(color, base_alpha * 0.15)
    return S.rgba(color, base_alpha)


def node_limit_warning(n: int, limit: int, what: str = "nodes") -> list[str]:
    return [f"{n:,} {what} exceed the recommended {limit:,}. Rendering may be slow and cluttered — consider Top N or Other grouping in Data → Transform."] if n > limit else []


def blank_axes(fig: go.Figure, equal: bool = True) -> go.Figure:
    fig.update_xaxes(visible=False, showgrid=False, zeroline=False)
    fig.update_yaxes(visible=False, showgrid=False, zeroline=False)
    if equal:
        fig.update_yaxes(scaleanchor="x", scaleratio=1)
    return fig


def poly_trace(xy: np.ndarray, color: str, name: str, *, line_color=None, line_width=0.0, hover: str | None = None, style: dict, legendgroup=None, showlegend=False, customdata=None) -> go.Scatter:
    """Filled polygon. Without `hover`, the fill itself shows `name` on hover; with `hover`,
    the outline points carry the tooltip so the legend can keep the short `name`."""
    tips = style.get("tooltips", True)
    if hover is None:
        kw = dict(hoveron="fills", hoverinfo="name" if tips else "skip")
    else:
        kw = dict(hoveron="points+fills", hovertext=hover, hoverinfo="text" if tips else "skip")
        if customdata is None:  # lets a click on the outline identify the element (click-to-highlight)
            customdata = [name] * len(xy)
    return go.Scatter(x=xy[:, 0], y=xy[:, 1], mode="lines", fill="toself", fillcolor=color, line=dict(color=line_color or color, width=line_width), name=name, legendgroup=legendgroup, showlegend=showlegend, customdata=customdata, **kw)


def text_color(style: dict) -> str:
    return style.get("label_color") if S.valid_hex(style.get("label_color") or "") else S.theme_colors(style)[1]


def link_colors(e: pd.DataFrame, mode: str, cmap: dict, style: dict, alpha: float, highlight=()) -> list[str]:
    if mode == "weight":
        cols = S.sample_scale(style, e["value"])
    elif mode == "neutral":
        cols = ["#94A3B8"] * len(e)
    else:
        key = "source" if mode == "source" else "target"
        cols = [cmap[str(x)] for x in e[key]]
    out = []
    for c, s, t in zip(cols, e["source"], e["target"]):
        hl = bool(highlight) and not ({str(s), str(t)} & {str(h) for h in highlight})
        out.append(S.rgba(c, alpha * (0.12 if hl else 1)))
    return out
