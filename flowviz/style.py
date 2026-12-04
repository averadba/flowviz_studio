"""Color themes, universal style controls and helpers that apply them to Plotly figures."""
from __future__ import annotations

import colorsys
import html
import re
from typing import Iterable

import plotly.graph_objects as go

from flowviz.registry import Control

HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

THEMES: dict[str, dict] = {
    "Corporate Blue": {"colors": ["#1F4E79", "#2E75B6", "#5B9BD5", "#9DC3E6", "#203864", "#8FAADC", "#4472C4", "#B4C7E7", "#2F5597", "#DEEBF7"], "scale": "Blues", "bg": "#FFFFFF", "text": "#1F2937"},
    "Modern Corporate": {"colors": ["#4F46E5", "#0EA5E9", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#14B8A6", "#F97316", "#64748B", "#EC4899"], "scale": "Viridis", "bg": "#FFFFFF", "text": "#0F172A"},
    "Pastel": {"colors": ["#A5B4FC", "#99F6E4", "#FDE68A", "#FBCFE8", "#BAE6FD", "#C4B5FD", "#BBF7D0", "#FED7AA", "#FECACA", "#E9D5FF"], "scale": "Purp", "bg": "#FFFFFF", "text": "#374151"},
    "Vibrant": {"colors": ["#FF006E", "#FB5607", "#FFBE0B", "#3A86FF", "#8338EC", "#06D6A0", "#EF476F", "#118AB2", "#FFD166", "#073B4C"], "scale": "Plasma", "bg": "#FFFFFF", "text": "#111827"},
    "Earth Tones": {"colors": ["#8C5E3C", "#A47551", "#C9A66B", "#6B8E23", "#556B2F", "#B5651D", "#D2B48C", "#7F6A4D", "#9C7A3C", "#4E5D3A"], "scale": "Brwnyl", "bg": "#FBF8F3", "text": "#3E2F23"},
    "Monochrome": {"colors": ["#111827", "#374151", "#4B5563", "#6B7280", "#9CA3AF", "#D1D5DB", "#1F2937", "#E5E7EB", "#52525B", "#A1A1AA"], "scale": "Greys", "bg": "#FFFFFF", "text": "#111827"},
    "Ocean": {"colors": ["#03045E", "#023E8A", "#0077B6", "#0096C7", "#00B4D8", "#48CAE4", "#90E0EF", "#ADE8F4", "#005F73", "#0A9396"], "scale": "ice", "bg": "#F7FBFF", "text": "#03045E"},
    "Sunset": {"colors": ["#F94144", "#F3722C", "#F8961E", "#F9844A", "#F9C74F", "#90BE6D", "#43AA8B", "#4D908E", "#577590", "#277DA1"], "scale": "Sunset", "bg": "#FFFAF5", "text": "#3D1F1F"},
    "Dark Mode": {"colors": ["#818CF8", "#22D3EE", "#34D399", "#FBBF24", "#F87171", "#C084FC", "#2DD4BF", "#FB923C", "#94A3B8", "#F472B6"], "scale": "Inferno", "bg": "#0F172A", "text": "#E2E8F0"},
    "Minimalist": {"colors": ["#334155", "#94A3B8", "#6366F1", "#CBD5E1", "#475569", "#A5B4FC", "#64748B", "#E2E8F0", "#1E293B", "#818CF8"], "scale": "Greys", "bg": "#FFFFFF", "text": "#334155"},
    # Okabe-Ito palette, safe for the common forms of color vision deficiency.
    "Colorblind Friendly": {"colors": ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#000000", "#999999", "#882255"], "scale": "Cividis", "bg": "#FFFFFF", "text": "#111111"},
}

SEQUENTIAL_SCALES = ["Blues", "Viridis", "Cividis", "Plasma", "Inferno", "Magma", "Greens", "Purp", "Sunset", "Teal", "ice", "Greys", "Brwnyl"]
DIVERGING_SCALES = ["RdBu", "PuOr", "BrBG", "PiYG", "Spectral", "Tealrose"]
FONT_FAMILIES = ["Inter, Segoe UI, Helvetica, Arial, sans-serif", "Helvetica, Arial, sans-serif", "Georgia, Times New Roman, serif", "Roboto, Arial, sans-serif", "Courier New, monospace", "Trebuchet MS, sans-serif", "Verdana, sans-serif"]
NUMBER_FORMATS = ["Auto", "Number", "Currency ($)", "Percent", "Compact (1.2k)"]

T, C, L, A, LB, I = "Typography", "Colors", "Layout", "Axes", "Labels", "Interactivity"

UNIVERSAL_CONTROLS: tuple[Control, ...] = (
    Control("title", "Chart title", "text", "", T),
    Control("subtitle", "Subtitle", "text", "", T),
    Control("footnote", "Footnote", "text", "", T),
    Control("source", "Data source annotation", "text", "", T),
    Control("font_family", "Font family", "select", FONT_FAMILIES[0], T, options=tuple(FONT_FAMILIES)),
    Control("font_size", "Base font size", "int", 12, T, min=8, max=28),
    Control("title_size", "Title size", "int", 20, T, min=10, max=48),
    Control("font_color", "Font color", "color", "", T, help="Leave empty to use the theme's text color."),
    Control("title_align", "Title alignment", "select", "left", T, options=("left", "center", "right")),
    Control("title_bold", "Bold title", "toggle", True, T),
    Control("title_italic", "Italic title", "toggle", False, T),
    Control("theme", "Color theme", "select", "Modern Corporate", C, options=tuple(THEMES)),
    Control("custom_colors", "Custom palette (HEX, comma-separated)", "text", "", C, help="Overrides the theme palette, e.g. #4F46E5, #0EA5E9."),
    Control("reverse_palette", "Reverse colors", "toggle", False, C),
    Control("color_scale", "Sequential scale", "select", "Viridis", C, options=tuple(SEQUENTIAL_SCALES + DIVERGING_SCALES), help="Used when coloring by a numeric value."),
    Control("opacity", "Element opacity", "slider", 0.9, C, min=0.1, max=1.0, step=0.05),
    Control("background", "Background color", "color", "", C, help="Leave empty to use the theme background."),
    Control("plot_bg", "Plot area background", "color", "", C),
    Control("transparent", "Transparent background", "toggle", False, C),
    Control("width", "Width (px, 0 = responsive)", "int", 0, L, min=0, max=4000, step=10),
    Control("height", "Height (px)", "int", 620, L, min=250, max=3000, step=10),
    Control("margin", "Margin (px)", "int", 40, L, min=0, max=200),
    Control("legend_show", "Show legend", "toggle", True, L),
    Control("legend_pos", "Legend position", "select", "right", L, options=("right", "bottom", "top", "left")),
    Control("border_width", "Border thickness", "int", 0, L, min=0, max=10),
    Control("border_color", "Border color", "color", "#CBD5E1", L),
    Control("x_title", "X-axis title", "text", "", A),
    Control("y_title", "Y-axis title", "text", "", A),
    Control("axis_visible", "Show axes", "toggle", True, A),
    Control("show_grid", "Show gridlines", "toggle", True, A),
    Control("grid_color", "Gridline color", "color", "#E5E7EB", A),
    Control("grid_width", "Gridline width", "int", 1, A, min=0, max=5),
    Control("log_y", "Logarithmic Y scale", "toggle", False, A, help="Only applied when all values are positive."),
    Control("reverse_y", "Reverse Y axis", "toggle", False, A),
    Control("y_min", "Y range min (blank = auto)", "text", "", A),
    Control("y_max", "Y range max (blank = auto)", "text", "", A),
    Control("tick_angle", "X tick label rotation", "int", 0, A, min=-90, max=90, step=15),
    Control("date_format", "Date format", "select", "%b %Y", A, options=("%b %Y", "%Y-%m-%d", "%Y", "%d %b", "%m/%d/%Y", "%Y Q%q")),
    Control("number_format", "Number format", "select", "Auto", LB, options=tuple(NUMBER_FORMATS)),
    Control("decimals", "Decimal places", "int", 0, LB, min=0, max=6),
    Control("show_labels", "Show labels", "toggle", True, LB),
    Control("label_size", "Label font size", "int", 11, LB, min=6, max=28),
    Control("label_color", "Label color", "color", "", LB),
    Control("label_mode", "Label content", "select", "name", LB, options=("name", "value", "percent", "name + value", "name + percent")),
    Control("label_min", "Hide labels below value", "float", 0.0, LB, min=0.0, help="Labels for elements smaller than this value are hidden."),
    Control("label_truncate", "Truncate labels after N chars (0 = off)", "int", 0, LB, min=0, max=80),
    Control("tooltips", "Enable tooltips", "toggle", True, I),
    Control("tooltip_fields", "Extra tooltip fields", "multiselect", [], I, help="Additional columns shown in tooltips where the chart has row-level marks."),
    Control("hover_highlight", "Hover highlighting", "toggle", True, I),
    Control("drag_mode", "Drag mode", "select", "zoom", I, options=("zoom", "pan", "select", "lasso", "off")),
    Control("animation_ms", "Transition duration (ms)", "int", 400, I, min=0, max=3000, step=50),
)

AXIS_KEYS = {"x_title", "y_title", "axis_visible", "show_grid", "grid_color", "grid_width", "log_y", "reverse_y", "y_min", "y_max", "tick_angle", "date_format"}


def universal_controls(features: Iterable[str]) -> list[Control]:
    feats = set(features)
    out = []
    for c in UNIVERSAL_CONTROLS:
        if c.key in AXIS_KEYS and "axes" not in feats:
            continue
        if c.key.startswith("legend") and "legend" not in feats:
            continue
        if c.section == LB and c.key not in {"number_format", "decimals"} and "labels" not in feats:
            continue
        if c.key == "tooltip_fields" and "tooltip_fields" not in feats:
            continue
        if c.key == "drag_mode" and "zoom" not in feats:
            continue
        out.append(c)
    return out


def default_style() -> dict:
    return {c.key: c.default for c in UNIVERSAL_CONTROLS} | {"category_colors": {}}


# ---------------------------------------------------------------- colors
def valid_hex(value: str) -> bool:
    return bool(HEX_RE.match((value or "").strip()))


def palette(style: dict) -> list[str]:
    custom = [c.strip() for c in str(style.get("custom_colors") or "").split(",") if valid_hex(c.strip())]
    colors = custom or list(THEMES.get(style.get("theme"), THEMES["Modern Corporate"])["colors"])
    if style.get("reverse_palette"):
        colors = colors[::-1]
    return colors


def generate_palette(base_hex: str, n: int) -> list[str]:
    """Generate n evenly spaced hues anchored at base_hex (automatic palette generation)."""
    r, g, b = hex_to_rgb(base_hex)
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    out = []
    for i in range(n):
        rr, gg, bb = colorsys.hls_to_rgb((h + i / max(n, 1)) % 1, l, s)
        out.append("#%02X%02X%02X" % (int(rr * 255), int(gg * 255), int(bb * 255)))
    return out


def color_map(categories: Iterable, style: dict) -> dict:
    pal = palette(style)
    overrides = style.get("category_colors") or {}
    out = {}
    for i, cat in enumerate(dict.fromkeys(str(c) for c in categories)):
        o = overrides.get(cat)
        out[cat] = o if valid_hex(o or "") else pal[i % len(pal)]
    return out


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    v = value.lstrip("#")
    if len(v) == 3:
        v = "".join(ch * 2 for ch in v)
    try:
        return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)
    except (ValueError, IndexError):
        return 128, 128, 128


def rgba(value: str, alpha: float) -> str:
    if value.startswith("rgba") or value.startswith("rgb"):
        return value
    r, g, b = hex_to_rgb(value)
    return f"rgba({r},{g},{b},{max(0.0, min(1.0, alpha)):.3f})"


def theme_colors(style: dict) -> tuple[str, str]:
    th = THEMES.get(style.get("theme"), THEMES["Modern Corporate"])
    bg = style.get("background") if valid_hex(style.get("background") or "") else th["bg"]
    text = style.get("font_color") if valid_hex(style.get("font_color") or "") else th["text"]
    return bg, text


def sample_scale(style: dict, values) -> list[str]:
    """Map numeric values to colors from the selected continuous scale."""
    import numpy as np
    from plotly.colors import sample_colorscale

    vals = np.asarray(list(values), dtype=float)
    if len(vals) == 0:
        return []
    lo, hi = np.nanmin(vals), np.nanmax(vals)
    t = np.zeros_like(vals) if hi == lo else (vals - lo) / (hi - lo)
    if style.get("reverse_palette"):
        t = 1 - t
    t = np.nan_to_num(t, nan=0.0)
    cols = sample_colorscale(style.get("color_scale") or "Viridis", list(t))
    return [_rgb_str_to_hex(c) for c in cols]


def _rgb_str_to_hex(c: str) -> str:
    if c.startswith("#"):
        return c
    nums = re.findall(r"[\d.]+", c)[:3]
    return "#%02X%02X%02X" % tuple(int(float(n)) for n in nums)


# ---------------------------------------------------------------- formatting
def fmt_value(v, style: dict) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    d = int(style.get("decimals") or 0)
    mode = style.get("number_format", "Auto")
    if mode == "Currency ($)":
        return f"${x:,.{d}f}"
    if mode == "Percent":
        return f"{x * 100:,.{d}f}%" if abs(x) <= 1 else f"{x:,.{d}f}%"
    if mode == "Compact (1.2k)":
        for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
            if abs(x) >= div:
                return f"{x / div:.{max(d, 1)}f}{suf}"
        return f"{x:.{d}f}"
    if mode == "Number" or d:
        return f"{x:,.{d}f}"
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.2f}"


def d3_format(style: dict) -> str:
    d = int(style.get("decimals") or 0)
    return {"Currency ($)": f"$,.{d}f", "Percent": f".{d}%", "Compact (1.2k)": f".{max(d, 1) + 1}s"}.get(style.get("number_format"), f",.{d}f")


def truncate(text, style: dict) -> str:
    s = str(text)
    n = int(style.get("label_truncate") or 0)
    return s if n <= 0 or len(s) <= n else s[: max(n - 1, 1)] + "…"


def label_text(name, value, total, style: dict) -> str:
    """Build a label respecting label_mode / threshold / truncation. Empty string = hidden."""
    if not style.get("show_labels", True):
        return ""
    try:
        if value is not None and float(value) < float(style.get("label_min") or 0):
            return ""
    except (TypeError, ValueError):
        pass
    name = truncate(name, style)
    mode = style.get("label_mode", "name")
    pct = f"{(float(value) / total * 100):.1f}%" if total and value is not None else ""
    return {
        "name": name,
        "value": fmt_value(value, style) if value is not None else name,
        "percent": pct or name,
        "name + value": f"{name}: {fmt_value(value, style)}" if value is not None else name,
        "name + percent": f"{name} ({pct})" if pct else name,
    }.get(mode, name)


def esc(text) -> str:
    """Escape user-provided text placed into Plotly HTML-ish strings (titles, hovers)."""
    return html.escape(str(text), quote=False)


def hover(style: dict, template: str) -> dict:
    if not style.get("tooltips", True):
        return {"hoverinfo": "skip"}
    return {"hovertemplate": template}


# ---------------------------------------------------------------- figure styling
def apply_style(fig: go.Figure, style: dict, features: Iterable[str] = ()) -> go.Figure:
    feats = set(features)
    bg, text = theme_colors(style)
    plot_bg = style.get("plot_bg") if valid_hex(style.get("plot_bg") or "") else bg
    if style.get("transparent"):
        bg = plot_bg = "rgba(0,0,0,0)"
    fs = int(style.get("font_size") or 12)

    title = esc(style.get("title") or "")
    if title:
        if style.get("title_bold", True):
            title = f"<b>{title}</b>"
        if style.get("title_italic"):
            title = f"<i>{title}</i>"
    if style.get("subtitle"):
        title += f"<br><span style='font-size:{max(fs, int(style.get('title_size') or 20) * 0.6):.0f}px;opacity:0.75'>{esc(style['subtitle'])}</span>"
    align = style.get("title_align", "left")
    xpos = {"left": 0.0, "center": 0.5, "right": 1.0}[align]

    m = int(style.get("margin") or 40)
    top = m + (40 if style.get("title") else 0) + (22 if style.get("subtitle") else 0)
    notes = [esc(x) for x in (style.get("footnote"), ("Source: " + style["source"]) if style.get("source") else "") if x]
    bottom = m + 18 * len(notes)

    legend = dict(font=dict(size=fs), bgcolor="rgba(0,0,0,0)")
    pos = style.get("legend_pos", "right")
    legend |= {
        "right": dict(orientation="v", x=1.02, xanchor="left", y=1, yanchor="top"),
        "left": dict(orientation="v", x=-0.02, xanchor="right", y=1, yanchor="top"),
        "bottom": dict(orientation="h", x=0.5, xanchor="center", y=-0.08, yanchor="top"),
        "top": dict(orientation="h", x=0.5, xanchor="center", y=1.02, yanchor="bottom"),
    }[pos]

    width = int(style.get("width") or 0)
    fig.update_layout(
        title=dict(text=title, x=xpos, xanchor=align, xref="paper", font=dict(size=int(style.get("title_size") or 20), color=text)) if title else dict(text=""),
        font=dict(family=style.get("font_family") or FONT_FAMILIES[0], size=fs, color=text),
        paper_bgcolor=bg,
        plot_bgcolor=plot_bg,
        margin=dict(l=m, r=m, t=top, b=bottom),
        height=int(style.get("height") or 620),
        width=width if width > 0 else None,
        autosize=width <= 0,
        showlegend=bool(style.get("legend_show", True)) and "legend" in feats,
        legend=legend,
        hovermode=(style.get("_hovermode") or "closest") if style.get("tooltips", True) else False,
        dragmode=False if style.get("drag_mode") == "off" else style.get("drag_mode", "zoom"),
        transition=dict(duration=int(style.get("animation_ms") or 0)),
        hoverlabel=dict(font=dict(family=style.get("font_family") or FONT_FAMILIES[0])),
    )
    for i, n in enumerate(notes):
        fig.add_annotation(name="__footnote", text=n, xref="paper", yref="paper", x=0, y=0, yshift=-(m * 0.5) - 16 * i - 4, yanchor="top", xanchor="left", showarrow=False, font=dict(size=max(fs - 2, 8), color=text))
    bw = int(style.get("border_width") or 0)
    if bw:
        fig.add_shape(type="rect", xref="paper", yref="paper", x0=0, y0=0, x1=1, y1=1, line=dict(width=bw, color=style.get("border_color") or "#CBD5E1"), layer="above")

    if "axes" in feats:
        _style_axes(fig, style, text)
    return fig


def _num(v):
    try:
        return float(v) if str(v).strip() != "" else None
    except ValueError:
        return None


def _style_axes(fig: go.Figure, style: dict, text: str) -> None:
    vis = bool(style.get("axis_visible", True))
    grid = dict(showgrid=bool(style.get("show_grid", True)), gridcolor=style.get("grid_color") or "#E5E7EB", gridwidth=int(style.get("grid_width") or 1))
    fig.update_xaxes(visible=vis, title_text=esc(style.get("x_title") or ""), tickangle=int(style.get("tick_angle") or 0), color=text, **grid)
    fig.update_yaxes(visible=vis, title_text=esc(style.get("y_title") or ""), color=text, **grid)
    if style.get("_y_numeric", True):
        if style.get("number_format") != "Auto":
            fig.update_yaxes(tickformat=d3_format(style))
        lo, hi = _num(style.get("y_min")), _num(style.get("y_max"))
        log = bool(style.get("log_y")) and style.get("_y_positive", False)
        if log:
            fig.update_yaxes(type="log")
        if lo is not None or hi is not None:
            import math

            rng = [lo, hi]
            if log:
                rng = [math.log10(x) if x and x > 0 else None for x in rng]
            fig.update_yaxes(range=rng)
    if style.get("reverse_y"):
        fig.update_yaxes(autorange="reversed" if fig.layout.yaxis.range is None else None)
        if fig.layout.yaxis.range is not None:
            r = list(fig.layout.yaxis.range)
            fig.update_yaxes(range=r[::-1])
    if style.get("_x_date"):
        fmt = style.get("date_format") or "%b %Y"
        fig.update_xaxes(tickformat=fmt.replace("Q%q", "Q%q"))
