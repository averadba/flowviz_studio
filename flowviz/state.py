"""Session state for the Visualization Studio: active project, widget sync, undo/redo.

Widget values live under predictable keys (``fv_o_*`` chart options, ``fv_s_*`` style,
``fv_m_*`` mapping). The canonical configuration is kept in ``fv_cfg`` (non-widget state) so it
survives page switches; widgets are re-seeded from it whenever their keys are missing, and
fully overwritten when a configuration is *loaded* (project open, sample, undo/redo, reset).
"""
from __future__ import annotations

import copy
import json

import pandas as pd
import streamlit as st

from flowviz import registry, samples, style as S
from flowviz.engine import ChartConfig
from flowviz.mapping import suggest_mapping

HISTORY_LIMIT = 60
DEFAULT_CHART = "sankey"


def okey(k: str) -> str:
    return f"fv_o_{k}"


def skey(k: str) -> str:
    return f"fv_s_{k}"


def mkey(k: str) -> str:
    return f"fv_m_{k}"


def init() -> None:
    ss = st.session_state
    if "fv_cfg" not in ss:
        new_project(DEFAULT_CHART, sample_id=samples.for_chart(DEFAULT_CHART)[0].id, push=True)


def cfg() -> ChartConfig:
    return ChartConfig.from_dict(st.session_state["fv_cfg"])


def data() -> pd.DataFrame:
    return st.session_state.get("fv_data", pd.DataFrame())


def meta() -> dict:
    return st.session_state.setdefault("fv_meta", {"project_id": None, "name": "Untitled visualization", "description": "", "data_ref": {"kind": "none"}, "dirty": False})


def _dark_app() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False


def new_project(chart_id: str, *, sample_id: str | None = None, df: pd.DataFrame | None = None, data_ref: dict | None = None, name: str | None = None, push: bool = True, keep_style: bool = False) -> None:
    spec = registry.get(chart_id)
    ss = st.session_state
    if sample_id:
        smp = samples.SAMPLES_BY_ID[sample_id]
        df = samples.load(sample_id)
        data_ref = {"kind": "sample", "id": sample_id}
        name = name or smp.title
        mapping = suggest_mapping(spec, df) | (smp.mapping or {}) if smp.chart == chart_id else suggest_mapping(spec, df)
        options = spec.defaults() | ((smp.options or {}) if smp.chart == chart_id else {})
    else:
        df = df if df is not None else pd.DataFrame()
        mapping = suggest_mapping(spec, df) if not df.empty else {f.key: ([] if f.multi else None) for f in spec.fields}
        options = spec.defaults()
    style = dict(ss["fv_cfg"]["style"]) if keep_style and "fv_cfg" in ss else S.default_style() | ({"theme": "Dark Mode"} if _dark_app() else {})
    mapping |= {"__agg": "sum", "__missing": "drop rows"}
    ss["fv_data"] = df.reset_index(drop=True)
    ss["fv_original_sample"] = sample_id
    ss["fv_meta"] = {"project_id": None, "name": name or "Untitled visualization", "description": "", "data_ref": data_ref or {"kind": "inline" if not df.empty else "none"}, "dirty": False}
    load_config(ChartConfig(chart_id, mapping, options, style, []).to_dict(), push=push, reset_history=True)


def load_config(c: dict, *, push: bool = True, reset_history: bool = False) -> None:
    """Make `c` the active configuration and overwrite all widget values on the next render."""
    ss = st.session_state
    full = ChartConfig.from_dict(c).to_dict()
    ss["fv_cfg"] = full
    ss["fv_seed_all"] = True
    if reset_history:
        ss["fv_hist"], ss["fv_hist_i"] = [], -1
    if push:
        push_history(full)


def push_history(c: dict) -> None:
    ss = st.session_state
    h, i = ss.setdefault("fv_hist", []), ss.setdefault("fv_hist_i", -1)
    if 0 <= i < len(h) and _same(h[i], c):
        return
    del h[i + 1:]
    h.append(copy.deepcopy(c))
    if len(h) > HISTORY_LIMIT:
        del h[0]
    ss["fv_hist_i"] = len(h) - 1


def _same(a: dict, b: dict) -> bool:
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def can_undo() -> bool:
    return st.session_state.get("fv_hist_i", 0) > 0


def can_redo() -> bool:
    ss = st.session_state
    return ss.get("fv_hist_i", 0) < len(ss.get("fv_hist", [])) - 1


def undo() -> None:
    ss = st.session_state
    if can_undo():
        ss["fv_hist_i"] -= 1
        load_config(ss["fv_hist"][ss["fv_hist_i"]], push=False)


def redo() -> None:
    ss = st.session_state
    if can_redo():
        ss["fv_hist_i"] += 1
        load_config(ss["fv_hist"][ss["fv_hist_i"]], push=False)


def seed_widgets(spec: registry.ChartSpec) -> None:
    """Write config values into widget keys (all keys when a config was loaded, else only missing)."""
    ss = st.session_state
    c = ss["fv_cfg"]
    force = ss.pop("fv_seed_all", False)
    pairs = [(okey(k), v) for k, v in c["options"].items()] + [(skey(k), v) for k, v in c["style"].items() if k != "category_colors"]
    pairs += [(mkey(k), v) for k, v in c["mapping"].items()]
    for k, v in pairs:
        if force or k not in ss:
            ss[k] = copy.deepcopy(v)


def mark_dirty() -> None:
    meta()["dirty"] = True


def set_data(df: pd.DataFrame, data_ref: dict, *, remap: bool = True) -> None:
    """Replace the active dataset (keeps chart type & styling; re-suggests field mapping)."""
    ss = st.session_state
    ss["fv_data"] = df.reset_index(drop=True)
    meta()["data_ref"] = data_ref
    c = copy.deepcopy(ss["fv_cfg"])
    if remap:
        spec = registry.get(c["chart_type"])
        c["mapping"] = suggest_mapping(spec, df) | {"__agg": c["mapping"].get("__agg", "sum"), "__missing": c["mapping"].get("__missing", "drop rows")}
        c["transforms"] = []
    mark_dirty()
    load_config(c)


def change_chart(chart_id: str) -> None:
    ss = st.session_state
    c = copy.deepcopy(ss["fv_cfg"])
    spec = registry.get(chart_id)
    df = data()
    c["chart_type"] = chart_id
    c["options"] = spec.defaults()
    c["mapping"] = (suggest_mapping(spec, df) if not df.empty else {}) | {"__agg": c["mapping"].get("__agg", "sum"), "__missing": c["mapping"].get("__missing", "drop rows")}
    for k in [k for k in ss if k.startswith("fv_o_") or k.startswith("fv_m_")]:
        del ss[k]
    mark_dirty()
    load_config(c)
