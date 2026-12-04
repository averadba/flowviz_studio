"""Shared UI building blocks: branding CSS, page headers, chart cards and caches."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from flowviz import registry
from flowviz.engine import ChartConfig, render
from flowviz.registry import CATEGORIES

ASSETS = Path(__file__).resolve().parent / "assets"
THUMBS = ASSETS / "thumbs"

CSS = """
<style>
:root { --fv-accent:#4F46E5; --fv-accent-2:#0EA5E9; --fv-radius:14px; }
.block-container { padding-top: 5.5rem; max-width: 1480px; }
h1, h2, h3 { letter-spacing: -0.02em; }
.fv-hero { border-radius: 20px; padding: 2.2rem 2.4rem; color: #fff;
  background: radial-gradient(1200px 400px at 10% -20%, rgba(255,255,255,.18), transparent),
              linear-gradient(120deg, #312E81 0%, #4F46E5 45%, #0EA5E9 100%);
  box-shadow: 0 18px 40px -18px rgba(79,70,229,.55); }
.fv-hero h1 { color:#fff; font-size: 2.3rem; margin: 0 0 .4rem 0; }
.fv-hero p { color: rgba(255,255,255,.88); font-size: 1.05rem; margin: 0; max-width: 760px; }
.fv-eyebrow { text-transform: uppercase; letter-spacing: .12em; font-size: .72rem; font-weight: 600; opacity: .8; }
.fv-muted { color: var(--st-gray-color, #64748B); font-size: .88rem; }
.fv-pill { display:inline-block; padding: 2px 10px; border-radius: 999px; font-size: .72rem; font-weight: 600;
  background: rgba(79,70,229,.10); color: #4F46E5; margin-right: 4px; }
.fv-thumb { width: 100%; border-radius: 10px; border: 1px solid rgba(148,163,184,.25); background:#fff; aspect-ratio: 16/10; object-fit: cover; }
.fv-brand { font-weight: 700; font-size: 1.05rem; letter-spacing: -0.01em; }
.fv-brand span { background: linear-gradient(90deg,#4F46E5,#0EA5E9); -webkit-background-clip:text; background-clip:text; color: transparent; }
div[data-testid="stExpander"] details { border-radius: 12px; }
.st-key-fv_canvas { border-radius: var(--fv-radius); }
.st-key-fv_toolbar { position: sticky; top: 0; z-index: 5; }
</style>
"""


def inject_css() -> None:
    st.html(CSS)


def page_header(title: str, subtitle: str = "", icon: str | None = None) -> None:
    st.title(f"{icon} {title}" if icon else title, anchor=False)
    if subtitle:
        st.caption(subtitle)


@st.cache_data(show_spinner=False)
def thumb_uri(chart_id: str) -> str | None:
    p = THUMBS / f"{chart_id}.png"
    if not p.exists():
        return None
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


def thumb(chart_id: str, data_uri: str | None = None) -> None:
    uri = data_uri or thumb_uri(chart_id)
    if uri:
        st.html(f"<img class='fv-thumb' src='{uri}' alt='{registry.get(chart_id).name} preview'/>")
    else:
        st.html(f"<div class='fv-thumb' style='display:flex;align-items:center;justify-content:center;color:#94A3B8'>{registry.get(chart_id).name}</div>")


def category_label(cat: str) -> str:
    return CATEGORIES.get(cat, cat)


def open_in_studio(chart_id: str, sample_id: str | None = None) -> None:
    """Start a new project for chart_id (optionally with a sample) and navigate to the Studio."""
    from flowviz import samples, state

    sample_id = sample_id or samples.for_chart(chart_id)[0].id
    state.new_project(chart_id, sample_id=sample_id)
    st.switch_page("app_pages/studio.py")


@st.cache_data(show_spinner=False, max_entries=48)
def cached_render(cfg_json: str, df: pd.DataFrame):
    """Render with caching keyed by the full configuration and dataset content."""
    return render(ChartConfig.from_dict(json.loads(cfg_json)), df)


def plotly_config(style: dict, filename: str, fmt: str = "png", scale: int = 2) -> dict:
    return {
        "displaylogo": False,
        "scrollZoom": style.get("drag_mode") not in ("off",),
        "modeBarButtonsToRemove": ["sendDataToCloud"],
        "toImageButtonOptions": {"format": fmt, "filename": filename, "scale": scale},
        "responsive": True,
    }
