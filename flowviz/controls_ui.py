"""Render registry Controls as Streamlit widgets (generic for universal and chart-specific options)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from flowviz import style as S
from flowviz.registry import Control

FALLBACK_COLOR = "#4F46E5"


def _resolve_options(ctrl: Control, df: pd.DataFrame, mapping: dict, stats: dict) -> list:
    if not ctrl.options or not (isinstance(ctrl.options[0], str) and ctrl.options[0].startswith("@")):
        return list(ctrl.options)
    tok = ctrl.options[0]
    if tok.startswith("@stat:"):
        return [str(x) for x in (stats.get(tok[6:]) or [])]
    if tok.startswith("@field:"):
        out: list = []
        for key in tok[7:].split("+"):
            m = mapping.get(key)
            cols = m if isinstance(m, list) else [m]
            for c in cols:
                if c and c in df.columns:
                    if ctrl.key in ("invert", "filter_dim"):
                        out.append(c)  # these controls choose columns, not values
                    else:
                        out += [str(v) for v in df[c].dropna().astype(str).unique()[:300]]
        return list(dict.fromkeys(out))[:500]
    return []


def seed_color(key: str, value: str, force: bool = False) -> None:
    ss = st.session_state
    if force or f"{key}__on" not in ss:
        ss[f"{key}__on"] = bool(value)
        ss[f"{key}__pick"] = value if S.valid_hex(value or "") else FALLBACK_COLOR


def render_control(ctrl: Control, key: str, *, df: pd.DataFrame, mapping: dict, stats: dict, force_seed: bool = False):
    ss = st.session_state
    h = ctrl.help or None
    t = ctrl.type
    if t == "toggle":
        return st.toggle(ctrl.label, key=key, help=h)
    if t == "slider":
        v = ss.get(key, ctrl.default)
        ss[key] = float(min(max(float(v), ctrl.min), ctrl.max))
        return st.slider(ctrl.label, min_value=float(ctrl.min), max_value=float(ctrl.max), step=float(ctrl.step or 0.01), key=key, help=h)
    if t == "int":
        ss[key] = int(ss.get(key, ctrl.default) or 0)
        return st.number_input(ctrl.label, min_value=int(ctrl.min) if ctrl.min is not None else None, max_value=int(ctrl.max) if ctrl.max is not None else None, step=int(ctrl.step or 1), key=key, help=h)
    if t == "float":
        ss[key] = float(ss.get(key, ctrl.default) or 0.0)
        return st.number_input(ctrl.label, min_value=float(ctrl.min) if ctrl.min is not None else None, max_value=float(ctrl.max) if ctrl.max is not None else None, step=float(ctrl.step or 0.1), key=key, help=h, format="%.2f")
    if t == "text":
        return st.text_input(ctrl.label, key=key, help=h, max_chars=300)
    if t == "select":
        opts = _resolve_options(ctrl, df, mapping, stats)
        if ctrl.options and str(ctrl.options[0]).startswith("@"):
            opts = [""] + opts
        if ss.get(key) not in opts:
            ss[key] = opts[0] if opts else None
        return st.selectbox(ctrl.label, opts, key=key, help=h, format_func=lambda v: v if v != "" else "— none —")
    if t == "multiselect":
        opts = _resolve_options(ctrl, df, mapping, stats)
        cur = [v for v in (ss.get(key) or []) if v in opts]
        ss[key] = cur
        return st.multiselect(ctrl.label, opts, key=key, help=h)
    if t == "color":
        seed_color(key, ss.get(key, ctrl.default) or "", force_seed)
        if ctrl.default == "":
            on = st.toggle(f"Custom {ctrl.label.lower()}", key=f"{key}__on", help=h or "Off = use the theme default.")
            if on:
                return st.color_picker(ctrl.label, key=f"{key}__pick", label_visibility="collapsed")
            return ""
        return st.color_picker(ctrl.label, key=f"{key}__pick", help=h)
    raise ValueError(f"Unknown control type {t}")


def render_group(controls: list[Control], keyfn, **ctx) -> dict:
    return {c.key: render_control(c, keyfn(c.key), **ctx) for c in controls}
