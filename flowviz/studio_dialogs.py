"""Visualization Studio dialogs: new project, save / save as, export, full-screen preview."""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import streamlit as st

from flowviz import data_io, export as X, registry, samples, state
from flowviz.persistence import StoreError, thumbnail_from_png
from flowviz.registry import CATEGORIES
from flowviz.stores import get_store


def project_payload(include_data: bool) -> dict:
    m = state.meta()
    ref = m.get("data_ref") or {"kind": "none"}
    data = data_io.to_records(state.data()) if include_data and not state.data().empty else None
    if data is None and ref.get("kind") == "inline":
        ref = {"kind": "none", "note": "Saved without data"}
    return {"name": m["name"], "description": m.get("description", ""), "config": st.session_state["fv_cfg"], "data": data, "data_ref": ref}


@st.dialog("New visualization", width="large")
def new_dialog():
    charts = registry.all_charts()
    cid = st.selectbox("Chart type", [c.id for c in charts], format_func=lambda i: f"{registry.get(i).name} — {CATEGORIES[registry.get(i).category]}", key="fv_new_chart")
    start = st.segmented_control("Start with", ["Sample data", "Keep current data", "Empty dataset"], default="Sample data", key="fv_new_start", required=True)
    sid = None
    if start == "Sample data":
        sid = st.selectbox("Sample", [s.id for s in samples.for_chart(cid)], format_func=lambda i: samples.SAMPLES_BY_ID[i].title, key="fv_new_sample")
    if state.meta().get("dirty"):
        st.warning("The current project has unsaved changes.", icon=":material/warning:")
    if st.button("Create", type="primary", icon=":material/add:"):
        if start == "Sample data":
            state.new_project(cid, sample_id=sid)
        elif start == "Keep current data":
            state.new_project(cid, df=state.data(), data_ref=state.meta().get("data_ref"))
        else:
            state.new_project(cid, df=pd.DataFrame())
        st.rerun()


def _thumb(fig) -> str | None:
    ok, _ = X.static_export_available()
    if not ok or fig is None:
        return None
    try:
        f = X.prepare(fig, width=480, height=300, include_title=False, include_legend=False, include_notes=False)
        f.update_layout(margin=dict(l=6, r=6, t=6, b=6))
        return thumbnail_from_png(X.image_bytes(f, "png"))
    except Exception:
        return None


@st.dialog("Save project")
def save_dialog(fig, save_as: bool = False):
    store, msg = get_store()
    if store is None:
        st.error(msg, icon=":material/lock:")
        return
    m = state.meta()
    name = st.text_input("Project name", value=m["name"] + (" (copy)" if save_as and m.get("project_id") else ""), max_chars=120)
    desc = st.text_area("Description", value=m.get("description", ""), max_chars=2000)
    ref = m.get("data_ref") or {}
    default_cfg_only = ref.get("kind") in ("sample", "snowflake")
    cfg_only = st.toggle("Save configuration only (don't store the data)", value=default_cfg_only,
                         help="Sample and Snowflake sources are re-loaded on open (Snowflake with the viewer's own permissions). Uploaded or edited data is lost if you don't store it.")
    if cfg_only and ref.get("kind") == "inline":
        st.warning("This dataset was uploaded or edited — it will not be recoverable from a configuration-only save.", icon=":material/warning:")
    st.caption(msg)
    if st.button("Save", type="primary", icon=":material/save:"):
        try:
            p = project_payload(include_data=not cfg_only)
            pid = store.save(name, desc, p["config"], p["data"], p["data_ref"], _thumb(fig), project_id=None if save_as else m.get("project_id"))
            m.update({"project_id": pid, "name": name.strip(), "description": desc, "dirty": False})
            st.session_state["fv_name_input"] = m["name"]
            st.session_state.pop("fv_toast", None)
            st.session_state["fv_toast"] = f"Saved “{m['name']}”."
            st.rerun()
        except StoreError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Save failed: {type(exc).__name__}: {exc}")


@st.dialog("Export", width="large")
def export_dialog(fig, df: pd.DataFrame, has_echarts: bool):
    m = state.meta()
    ok, why = X.static_export_available()
    c1, c2 = st.columns(2)
    with c1:
        preset = st.selectbox("Size preset", list(X.PRESETS), key="fv_ex_preset")
        dims = X.PRESETS[preset]
        w = st.number_input("Width (px)", 200, 6000, dims[0] if dims else int(fig.layout.width or 1200), key=f"fv_ex_w_{preset}")
        h = st.number_input("Height (px)", 150, 6000, dims[1] if dims else int(fig.layout.height or 700), key=f"fv_ex_h_{preset}")
        scale = st.number_input("Scale factor / resolution multiplier", 1.0, 6.0, float(dims[2]) if dims else 2.0, 0.5, key=f"fv_ex_s_{preset}", help="PNG/JPEG pixel density. 2 ≈ 192 dpi at the given size.")
        fname = st.text_input("File name", X.safe_filename(m["name"]), key="fv_ex_name")
    with c2:
        transparent = st.toggle("Transparent background", False, key="fv_ex_tr", help="PNG, SVG and HTML only.")
        bg = st.color_picker("Background color", "#FFFFFF", key="fv_ex_bg", disabled=transparent)
        use_bg = st.toggle("Override background", False, key="fv_ex_bgon", disabled=transparent)
        inc_t = st.toggle("Include title", True, key="fv_ex_t")
        inc_l = st.toggle("Include legend", True, key="fv_ex_l")
        inc_n = st.toggle("Include footnotes / source", True, key="fv_ex_n")
    f = X.prepare(fig, width=int(w), height=int(h), background=bg if use_bg else None, transparent=transparent, include_title=inc_t, include_legend=inc_l, include_notes=inc_n)
    fname = X.safe_filename(fname)
    if has_echarts:
        st.info("This chart is interactive ECharts on the canvas; exports use the equivalent Plotly layout (same data, colors and labels; node positions are computed by NetworkX).", icon=":material/info:")
    st.markdown("**Chart image**")
    if ok:
        fmt = st.segmented_control("Format", ["PNG", "JPEG", "SVG", "PDF"], default="PNG", key="fv_ex_fmt", required=True)
        if transparent and fmt in ("JPEG", "PDF"):
            st.caption(f"{fmt} has no transparency; a white background will be used.")
        if st.button(f"Render {fmt}", icon=":material/image:", key="fv_ex_go"):
            with st.spinner("Rendering…"):
                try:
                    g = f
                    if transparent and fmt in ("JPEG", "PDF"):
                        g = X.prepare(fig, width=int(w), height=int(h), background="#FFFFFF", include_title=inc_t, include_legend=inc_l, include_notes=inc_n)
                    st.session_state["fv_ex_blob"] = (X.image_bytes(g, fmt.lower(), scale), f"{fname}.{fmt.lower().replace('jpeg', 'jpg')}", {"PNG": "image/png", "JPEG": "image/jpeg", "SVG": "image/svg+xml", "PDF": "application/pdf"}[fmt])
                except Exception as exc:
                    st.error(f"Export failed: {exc}")
        blob = st.session_state.get("fv_ex_blob")
        if blob:
            st.download_button(f"Download {blob[1]}", blob[0], blob[1], blob[2], type="primary", icon=":material/download:", on_click="ignore")
    else:
        st.warning(f"Server-side PNG/JPEG/SVG/PDF export is not available in this runtime ({why}). Use the camera icon in the chart toolbar to download PNG, or switch its format below; PDF is unavailable.", icon=":material/warning:")
        st.session_state["fv_browser_fmt"] = st.segmented_control("Chart toolbar download format", ["png", "svg", "jpeg"], default=st.session_state.get("fv_browser_fmt", "png"), key="fv_ex_bfmt", required=True)
    st.markdown("**Interactive & data**")
    with st.container(horizontal=True):
        st.download_button("Interactive HTML", X.html_bytes(f, m["name"]), f"{fname}.html", "text/html", icon=":material/html:", on_click="ignore", help="Standalone file with plotly.js embedded — works offline.")
        st.download_button("Data CSV", X.csv_bytes(df), f"{fname}.csv", "text/csv", icon=":material/csv:", on_click="ignore")
        st.download_button("Data Excel", X.excel_bytes(df), f"{fname}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/table:", on_click="ignore")
        st.download_button("Config JSON", X.config_json(project_payload(include_data=False)), f"{fname}.flowviz.json", "application/json", icon=":material/data_object:", on_click="ignore")
    st.markdown("**Project package (ZIP)**")
    inc_data = st.checkbox("Include the dataset (I am authorized to share this data)", False, key="fv_ex_zipdata")
    if st.button("Build ZIP package", icon=":material/folder_zip:", key="fv_ex_zip"):
        with st.spinner("Packaging…"):
            st.session_state["fv_ex_zipblob"] = X.zip_package(project_payload(include_data=inc_data) | {"exported_at": dt.datetime.now(dt.timezone.utc).isoformat()}, f, df if inc_data else None, inc_data, "png" if ok else None)
    if st.session_state.get("fv_ex_zipblob"):
        st.download_button("Download ZIP", st.session_state["fv_ex_zipblob"], f"{fname}.zip", "application/zip", type="primary", icon=":material/download:", on_click="ignore")


@st.dialog("Full-screen preview", width="large")
def fullscreen_dialog(fig, option: dict | None, config: dict):
    if option:
        st.echarts_chart(option, height=780, alt="Full-screen network graph")
    else:
        g = fig.to_dict()
        g["layout"]["height"] = 780
        st.plotly_chart(g, theme=None, config=config)


def dump(c) -> str:
    return json.dumps(c, sort_keys=True, default=str)
