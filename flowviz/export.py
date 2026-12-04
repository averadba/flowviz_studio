"""Centralized export utilities.

* PNG / JPEG / SVG / PDF – rendered server-side with Kaleido when the runtime supports it
  (capability is probed at runtime). When it is unavailable the UI says so and offers the
  browser-side camera button in the chart toolbar (PNG/SVG/JPEG via Plotly.toImage).
* HTML – standalone, fully interactive; plotly.js is embedded from the Python package (no CDN).
* CSV / Excel / JSON config / ZIP package – always available.
"""
from __future__ import annotations

import concurrent.futures as cf
import copy
import io
import json
import re
import zipfile
from functools import lru_cache

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from flowviz import CONFIG_SCHEMA_VERSION, __version__

PRESETS = {
    "PowerPoint 16:9": (1920, 1080, 1),
    "Standard report": (1200, 750, 2),
    "Letter-size document (portrait)": (816, 1056, 2),
    "Square social post": (1080, 1080, 1),
    "High-resolution publication": (2400, 1600, 3),
    "Custom": None,
}
IMAGE_FORMATS = ("png", "jpeg", "svg", "pdf")
SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")


def safe_filename(name: str, default: str = "flowviz-chart") -> str:
    n = SAFE_NAME.sub("", str(name or "")).strip().replace(" ", "_")[:80]
    return n or default


@lru_cache(maxsize=1)
def static_export_available() -> tuple[bool, str]:
    """Probe Kaleido once with a timeout (it launches a headless Chromium)."""
    try:
        import kaleido  # noqa: F401
    except ImportError:
        return False, "Kaleido is not installed in this runtime."

    def probe():
        return pio.to_image(go.Figure(go.Scatter(x=[0, 1], y=[0, 1])), format="png", width=60, height=40)

    with cf.ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(probe)
        try:
            ok = len(fut.result(timeout=45)) > 100
            return ok, "" if ok else "Kaleido returned an empty image."
        except cf.TimeoutError:
            return False, "Static image engine timed out in this runtime."
        except Exception as exc:  # missing system libraries, sandbox, etc.
            return False, f"Static image engine unavailable: {type(exc).__name__}"


def prepare(fig: go.Figure, *, width: int, height: int, background: str | None = None, transparent: bool = False,
            include_title: bool = True, include_legend: bool = True, include_notes: bool = True) -> go.Figure:
    f = go.Figure(copy.deepcopy(fig.to_dict()))
    f.update_layout(width=width, height=height, autosize=False)
    if transparent:
        f.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    elif background:
        f.update_layout(paper_bgcolor=background)
    if not include_title:
        f.update_layout(title_text="")
        f.update_layout(margin_t=min(f.layout.margin.t or 40, 40))
    if not include_legend:
        f.update_layout(showlegend=False)
        for tr in f.data:
            if hasattr(tr, "showscale"):
                try:
                    tr.showscale = False
                except ValueError:
                    pass
    if not include_notes:
        f.layout.annotations = [a for a in f.layout.annotations if a.name != "__footnote"]
    return f


def image_bytes(fig: go.Figure, fmt: str, scale: float = 1.0) -> bytes:
    if fmt not in IMAGE_FORMATS:
        raise ValueError("Unsupported format")
    ok, why = static_export_available()
    if not ok:
        raise RuntimeError(why)
    w, h = fig.layout.width or 1200, fig.layout.height or 700
    return pio.to_image(fig, format=fmt, width=w, height=h, scale=scale if fmt in ("png", "jpeg") else 1)


def html_bytes(fig: go.Figure, title: str = "FlowViz chart") -> bytes:
    html = pio.to_html(fig, include_plotlyjs=True, full_html=True, config={"displaylogo": False, "responsive": True})
    html = html.replace("<head>", f"<head><title>{_escape(title)}</title><meta name='generator' content='FlowViz Studio {__version__}'>", 1)
    return html.encode("utf-8")


def _escape(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def excel_bytes(df: pd.DataFrame, sheet: str = "data") -> bytes:
    buf = io.BytesIO()
    out = df.copy()
    for c in out.columns:  # Excel cannot store tz-aware datetimes
        if isinstance(out[c].dtype, pd.DatetimeTZDtype):
            out[c] = out[c].dt.tz_localize(None)
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        out.to_excel(xw, index=False, sheet_name=sheet[:31])
    return buf.getvalue()


def config_json(project: dict) -> bytes:
    payload = {"app": "FlowViz Studio", "app_version": __version__, "schema_version": CONFIG_SCHEMA_VERSION} | project
    return json.dumps(payload, indent=2, default=str).encode("utf-8")


def zip_package(project: dict, fig: go.Figure, data: pd.DataFrame | None, include_data: bool, image_fmt: str | None = "png") -> bytes:
    buf = io.BytesIO()
    proj = dict(project)
    if not include_data:
        proj["data"] = None
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project.json", config_json(proj))
        z.writestr("chart.html", html_bytes(fig, project.get("name", "FlowViz chart")))
        notes = []
        if include_data and data is not None:
            z.writestr("data.csv", csv_bytes(data))
        if image_fmt:
            try:
                z.writestr(f"chart.{image_fmt}", image_bytes(fig, image_fmt))
            except Exception as exc:
                notes.append(f"Static image not included: {exc}")
        meta = {"name": project.get("name"), "chart_type": project.get("config", {}).get("chart_type"), "includes_data": bool(include_data and data is not None),
                "files": z.namelist(), "notes": notes, "recreate": "Open FlowViz Studio → My Projects → Import, and choose project.json (or this ZIP)."}
        z.writestr("metadata.json", json.dumps(meta, indent=2))
        z.writestr("README.txt", "FlowViz Studio project package\n\nproject.json  - chart configuration (and data, if included)\nchart.html    - standalone interactive chart\n"
                   "data.csv      - source data (only when data export was authorized)\nchart.*       - static image (when supported by the runtime)\n")
    return buf.getvalue()


def read_package(name: str, data: bytes) -> dict:
    """Accept either a project.json or a ZIP package; return the project payload."""
    from flowviz.persistence import MAX_IMPORT_BYTES, StoreError

    if len(data) > MAX_IMPORT_BYTES:
        raise StoreError("Import file is too large.")
    if name.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("project.json") if "project.json" in z.namelist() else None
            if info is None:
                raise StoreError("ZIP does not contain project.json.")
            if info.file_size > MAX_IMPORT_BYTES:
                raise StoreError("project.json is too large.")
            data = z.read(info)
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StoreError(f"Not a valid project file: {exc}")
