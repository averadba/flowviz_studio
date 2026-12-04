"""Visualization Studio — Data panel: upload, manual entry, samples, Snowflake source, transforms."""
from __future__ import annotations

import copy
import io

import pandas as pd
import streamlit as st

from flowviz import data_io, registry, samples, sf, snowsource, state, transforms as T
from flowviz.data_io import DataError

KIND_LABEL = {"numeric": "Number", "categorical": "Text", "date": "Date"}


def validation_summary(df: pd.DataFrame) -> None:
    p = data_io.profile(df)
    with st.container(horizontal=True):
        st.metric("Rows", f"{p.rows:,}")
        st.metric("Columns", p.cols)
        st.metric("Missing", f"{p.missing_total:,}")
        st.metric("Duplicates", f"{p.duplicates:,}")
    if p.issues:
        st.caption("Data check: " + " ".join(p.issues))
    with st.expander("Column types", icon=":material/schema:"):
        st.dataframe(pd.DataFrame({"column": list(p.dtypes), "type": [KIND_LABEL[k] for k in p.dtypes.values()], "missing": [p.missing.get(c, 0) for c in p.dtypes]}), hide_index=True, alt="Column types and missing counts")


def data_panel(spec: registry.ChartSpec) -> None:
    method = st.segmented_control("Data source", ["Sample", "Upload", "Manual", "Snowflake", "Transform"], default="Sample", key="fv_data_method", required=True)
    if method == "Sample":
        _sample_tab(spec)
    elif method == "Upload":
        _upload_tab()
    elif method == "Manual":
        _manual_tab(spec)
    elif method == "Snowflake":
        _snowflake_tab()
    else:
        transform_panel()
    df = state.data()
    if not df.empty and method != "Transform":
        validation_summary(df)


# ------------------------------------------------------------------ samples
def _sample_tab(spec):
    own = samples.for_chart(spec.id)
    others = [s for s in samples.SAMPLES if s.chart != spec.id]
    opts = [s.id for s in own + others]
    label = {s.id: (f"★ {s.title} · {s.industry}" if s.chart == spec.id else f"{s.title} · {registry.get(s.chart).name}") for s in samples.SAMPLES}
    sid = st.selectbox("Sample dataset", opts, format_func=label.get, key="fv_sample_pick", help="★ = designed for this chart type.")
    smp = samples.SAMPLES_BY_ID[sid]
    st.caption(smp.description)
    with st.container(horizontal=True):
        if st.button("Load sample", type="primary", icon=":material/download_for_offline:", key="fv_load_sample"):
            if smp.chart == spec.id:
                state.new_project(spec.id, sample_id=sid, push=True, keep_style=True)
            else:
                state.set_data(samples.load(sid), {"kind": "sample", "id": sid})
            st.rerun()
        orig = st.session_state.get("fv_original_sample")
        if orig and st.button("Restore original sample", icon=":material/restart_alt:", key="fv_restore_sample"):
            st.session_state["fv_data"] = samples.load(orig)
            state.meta()["data_ref"] = {"kind": "sample", "id": orig}
            st.rerun()
        st.download_button("CSV", samples.load(sid).to_csv(index=False), f"{sid}.csv", "text/csv", icon=":material/download:", key="fv_dl_sample", on_click="ignore")


# ------------------------------------------------------------------ upload
def _upload_tab():
    up = st.file_uploader("Upload CSV, TSV, Excel, JSON or Parquet", type=list(data_io.SUPPORTED), key="fv_upload", max_upload_size=data_io.MAX_UPLOAD_MB)
    if up is None:
        st.caption(f"Up to {data_io.MAX_UPLOAD_MB} MB and {data_io.MAX_ROWS:,} rows. Files are processed in this app session only.")
        return
    raw = up.getvalue()
    ext = up.name.rsplit(".", 1)[-1].lower()
    sheet = delim = None
    with st.container(horizontal=True, vertical_alignment="bottom"):
        if ext == "xlsx":
            try:
                sheet = st.selectbox("Worksheet", data_io.excel_sheets(raw), key="fv_up_sheet")
            except Exception:
                st.error("This file is not a readable .xlsx workbook.")
                return
        if ext in ("csv", "tsv", "txt"):
            d = st.selectbox("Delimiter", ["Auto-detect", "Comma ,", "Semicolon ;", "Tab", "Pipe |"], key="fv_up_delim")
            delim = {"Comma ,": ",", "Semicolon ;": ";", "Tab": "\t", "Pipe |": "|"}.get(d)
        hdr = st.selectbox("Header row", ["Auto-detect", "First row is header", "No header"], key="fv_up_hdr")
    header = {"First row is header": True, "No header": False}.get(hdr)
    try:
        df = data_io.load_file(up.name, raw, sheet=sheet, delimiter=delim, header=header)
    except DataError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    st.dataframe(df.head(8), hide_index=True, alt="Uploaded file preview")
    if st.button("Use this data", type="primary", icon=":material/check:", key="fv_use_upload"):
        state.set_data(df, {"kind": "inline", "source": up.name})
        st.rerun()


# ------------------------------------------------------------------ manual entry
def _manual_tab(spec):
    ss = st.session_state
    if "fv_manual" not in ss:
        ss["fv_manual"] = state.data().copy() if not state.data().empty else samples.template(spec.id)
    with st.container(horizontal=True):
        if st.button("Chart template", icon=":material/table_view:", key="fv_man_tpl", help="Start from a small template with the columns this chart expects."):
            ss["fv_manual"] = samples.template(spec.id)
            ss["fv_man_ver"] = ss.get("fv_man_ver", 0) + 1
        if st.button("Blank grid", icon=":material/grid_on:", key="fv_man_blank"):
            ss["fv_manual"] = pd.DataFrame({"column_1": [""] * 5, "column_2": [""] * 5, "value": [None] * 5})
            ss["fv_man_ver"] = ss.get("fv_man_ver", 0) + 1
        if st.button("Current data", icon=":material/sync:", key="fv_man_cur"):
            ss["fv_manual"] = state.data().copy()
            ss["fv_man_ver"] = ss.get("fv_man_ver", 0) + 1
        if st.button("Clear", icon=":material/delete_sweep:", key="fv_man_clear"):
            ss["fv_manual"] = ss["fv_manual"].iloc[0:0]
            ss["fv_man_ver"] = ss.get("fv_man_ver", 0) + 1
    with st.popover("Paste from Excel", icon=":material/content_paste:"):
        txt = st.text_area("Paste cells (tab-separated, first row = headers)", key="fv_paste", height=160)
        if st.button("Load pasted data", key="fv_paste_go") and txt.strip():
            try:
                ss["fv_manual"] = data_io.load_file("pasted.tsv", txt.encode("utf-8"), delimiter="\t" if "\t" in txt else None)
                ss["fv_man_ver"] = ss.get("fv_man_ver", 0) + 1
            except DataError as exc:
                st.error(str(exc))
    with st.popover("Columns", icon=":material/view_column:"):
        cur = ss["fv_manual"]
        c1, c2 = st.columns(2)
        new = c1.text_input("New column name", key="fv_newcol")
        kind = c2.selectbox("Type", ["text", "numeric", "date"], key="fv_newcol_kind")
        if st.button("Add column", key="fv_addcol") and new.strip() and new.strip() not in cur.columns:
            cur = cur.copy()
            cur[new.strip()] = pd.Series([None] * len(cur), dtype="float64" if kind == "numeric" else ("datetime64[ns]" if kind == "date" else "object"))
            ss["fv_manual"], ss["fv_man_ver"] = cur, ss.get("fv_man_ver", 0) + 1
        if len(cur.columns):
            col = st.selectbox("Column", list(cur.columns), key="fv_col_pick")
            rn = st.text_input("Rename to", key="fv_col_rename")
            ty = st.selectbox("Change type to", ["(keep)", "text", "numeric", "date", "boolean"], key="fv_col_type")
            with st.container(horizontal=True):
                if st.button("Apply", key="fv_col_apply"):
                    out = cur.copy()
                    if ty != "(keep)":
                        out = data_io.set_dtype(out, col, ty)
                    if rn.strip() and rn.strip() not in out.columns:
                        out = out.rename(columns={col: rn.strip()})
                    ss["fv_manual"], ss["fv_man_ver"] = out, ss.get("fv_man_ver", 0) + 1
                if st.button("Delete column", key="fv_col_del"):
                    ss["fv_manual"], ss["fv_man_ver"] = cur.drop(columns=[col]), ss.get("fv_man_ver", 0) + 1
    edited = st.data_editor(ss["fv_manual"], num_rows="dynamic", key=f"fv_editor_{ss.get('fv_man_ver', 0)}", height=300, alt="Editable data grid")
    with st.container(horizontal=True):
        if st.button("Apply to chart", type="primary", icon=":material/check:", key="fv_man_apply"):
            df = data_io.sanitize_frame(pd.DataFrame(edited))
            remap = list(df.columns) != list(state.data().columns)
            ss["fv_manual"] = df
            state.set_data(df, {"kind": "inline", "source": "manual"}, remap=remap)
            st.rerun()
        st.caption("Add rows with the + at the bottom; select rows and press Delete to remove them.")


# ------------------------------------------------------------------ Snowflake
def _snowflake_tab():
    if not sf.available("caller"):
        st.info("No Snowflake connection is available in this session. Upload a file, enter data manually, or use a sample.", icon=":material/cloud_off:")
        return
    st.caption("Browsing uses your own Snowflake permissions" + (" (restricted caller's rights)." if sf.in_snowflake() else " (your local connection)."))
    try:
        dbs = _cached("dbs", snowsource.databases)
        db = st.selectbox("Database", dbs, index=None, key="fv_sf_db", placeholder="Choose a database")
        if not db:
            return
        sch = st.selectbox("Schema", _cached(("sch", db), snowsource.schemas, db), index=None, key="fv_sf_sch")
        if not sch:
            return
        tbl = st.selectbox("Table or view", _cached(("tbl", db, sch), snowsource.tables, db, sch), index=None, key="fv_sf_tbl")
        if not tbl:
            return
        cols = _cached(("col", db, sch, tbl), snowsource.columns, db, sch, tbl)
    except Exception as exc:
        st.error(f"Snowflake browsing failed: {exc}", icon=":material/error:")
        return
    pick = st.multiselect("Columns (blank = all)", cols, key="fv_sf_cols")
    st.markdown("**Filters**")
    filters = []
    for i in range(3):
        c1, c2, c3 = st.columns([0.4, 0.25, 0.35])
        fc = c1.selectbox("Column", [""] + cols, key=f"fv_sf_fc{i}", label_visibility="collapsed")
        fo = c2.selectbox("Operator", list(snowsource.FILTER_OPS), key=f"fv_sf_fo{i}", label_visibility="collapsed")
        fv = c3.text_input("Value", key=f"fv_sf_fv{i}", label_visibility="collapsed", placeholder="value")
        if fc:
            filters.append({"column": fc, "op": fo, "value": fv})
    limit = st.number_input("Row limit", 1, snowsource.MAX_LIMIT, 10_000, step=1000, key="fv_sf_lim")
    ref = {"kind": "snowflake", "database": db, "schema": sch, "table": tbl, "columns": pick, "filters": filters, "limit": int(limit)}
    with st.container(horizontal=True):
        if st.button("Preview", icon=":material/visibility:", key="fv_sf_prev"):
            try:
                st.dataframe(snowsource.fetch(ref | {"limit": 20}), hide_index=True, alt="Snowflake table preview")
            except Exception as exc:
                st.error(str(exc))
        if st.button("Load into chart", type="primary", icon=":material/download:", key="fv_sf_load"):
            try:
                df = data_io.sanitize_frame(snowsource.fetch(ref))
                state.set_data(df, ref)
                st.rerun()
            except Exception as exc:
                st.error(str(exc))


def _cached(key, fn, *args):
    cache = st.session_state.setdefault("fv_sf_cache", {})  # per-session: results depend on the viewer's role
    if key not in cache:
        cache[key] = fn(*args)
    return cache[key]


# ------------------------------------------------------------------ transforms
def transform_panel():
    ss = st.session_state
    df0 = state.data()
    c = ss["fv_cfg"]
    steps = c.get("transforms", [])
    try:
        cur = T.apply_pipeline(df0, steps)
    except DataError as exc:
        st.error(str(exc))
        cur = df0
    cols = list(cur.columns)
    op = st.selectbox("Add a transformation", list(T.OPS), format_func=T.OPS.get, key="fv_tr_op")
    p: dict = {"op": op}
    if not cols:
        st.caption("Load data first.")
        return
    if op == "filter":
        p["column"] = st.selectbox("Column", cols, key="fv_tr_c")
        p["operator"] = st.selectbox("Operator", T.FILTER_OPS, key="fv_tr_o")
        if p["operator"] not in ("is missing", "is not missing"):
            p["value"] = st.text_input("Value (comma-separated for 'in list')", key="fv_tr_v")
    elif op == "sort":
        p["column"] = st.selectbox("Column", cols, key="fv_tr_c")
        p["ascending"] = st.toggle("Ascending", True, key="fv_tr_asc")
    elif op == "rename":
        p["column"] = st.selectbox("Column", cols, key="fv_tr_c")
        p["new"] = st.text_input("New name", key="fv_tr_new")
    elif op == "drop":
        p["columns"] = st.multiselect("Columns to delete", cols, key="fv_tr_cs")
    elif op == "dtype":
        p["column"] = st.selectbox("Column", cols, key="fv_tr_c")
        p["kind"] = st.selectbox("New type", ["numeric", "text", "date", "boolean"], key="fv_tr_k")
    elif op == "dedupe":
        p["columns"] = st.multiselect("Compare columns (blank = all)", cols, key="fv_tr_cs")
    elif op == "missing":
        p["columns"] = st.multiselect("Columns (blank = all)", cols, key="fv_tr_cs") or None
        p["method"] = st.selectbox("Method", ["drop rows", "fill value", "fill mean", "fill median", "forward fill"], key="fv_tr_m")
        if p["method"] == "fill value":
            p["value"] = st.text_input("Fill value", key="fv_tr_v")
    elif op == "aggregate":
        p["by"] = st.multiselect("Group by", cols, key="fv_tr_by")
        p["value"] = st.selectbox("Value column (blank = count rows)", [""] + cols, key="fv_tr_val") or None
        p["how"] = st.selectbox("Aggregation", ["sum", "count", "distinct count", "mean", "median", "min", "max"], key="fv_tr_how")
        p["name"] = st.text_input("Result column name (optional)", key="fv_tr_name")
    elif op == "group":
        p["column"] = st.selectbox("Column", cols, key="fv_tr_c")
        vals = sorted(cur[p["column"]].dropna().astype(str).unique())[:200]
        members = st.multiselect("Categories to combine", vals, key="fv_tr_vals")
        newname = st.text_input("New category name", key="fv_tr_new")
        p["mapping"] = {m: newname for m in members}
    elif op == "other":
        p["column"] = st.selectbox("Category column", cols, key="fv_tr_c")
        p["value"] = st.selectbox("Rank by value column (blank = frequency)", [""] + cols, key="fv_tr_val") or None
        p["keep"] = st.number_input("Keep top N categories", 1, 500, 8, key="fv_tr_n")
        p["label"] = st.text_input("Label for the rest", "Other", key="fv_tr_lab")
    elif op == "topn":
        p["column"] = st.selectbox("Category column", cols, key="fv_tr_c")
        p["value"] = st.selectbox("Value column", cols, key="fv_tr_val")
        p["n"] = st.number_input("N", 1, 1000, 10, key="fv_tr_n")
    elif op == "threshold":
        p["column"] = st.selectbox("Numeric column", cols, key="fv_tr_c")
        p["min"] = st.number_input("Minimum value", value=0.0, key="fv_tr_min")
    elif op == "normalize":
        p["column"] = st.selectbox("Numeric column", cols, key="fv_tr_c")
        p["method"] = st.selectbox("Method", ["min-max", "z-score"], key="fv_tr_m")
    elif op == "percent":
        p["column"] = st.selectbox("Numeric column", cols, key="fv_tr_c")
        p["by"] = st.selectbox("Within group (optional)", [""] + cols, key="fv_tr_by1") or None
        p["name"] = st.text_input("Result column name", key="fv_tr_name")
    elif op == "pivot":
        p["index"] = st.selectbox("Row identifier", cols, key="fv_tr_i")
        p["columns"] = st.selectbox("New columns from", cols, key="fv_tr_cc")
        p["values"] = st.selectbox("Values", cols, key="fv_tr_vv")
        p["how"] = st.selectbox("Aggregation", ["sum", "mean", "count", "min", "max"], key="fv_tr_how")
    elif op == "unpivot":
        p["id_vars"] = st.multiselect("Identifier columns (kept)", cols, key="fv_tr_id")
        p["value_vars"] = st.multiselect("Columns to unpivot (blank = all others)", cols, key="fv_tr_vv2")
        p["var_name"] = st.text_input("Name column", "variable", key="fv_tr_vn")
        p["value_name"] = st.text_input("Value column", "value", key="fv_tr_vl")
    elif op == "calc":
        p["name"] = st.text_input("New column name", key="fv_tr_name")
        p["expr"] = st.text_input("Expression", placeholder="[revenue] / [units]", key="fv_tr_expr",
                                  help="Reference columns as [Column]. Operators: + - * / % ** < > == and or not. Functions: abs, round, sqrt, log, log10, exp, min, max, upper, lower, length, concat, if(cond, a, b), year, month, number, text.")
    if st.button("Add step", type="primary", icon=":material/add:", key="fv_tr_add"):
        try:
            T.apply_step(cur, p)  # validate against the current result first
            newc = copy.deepcopy(c)
            newc["transforms"] = steps + [p]
            state.load_config(newc)
            state.mark_dirty()
            st.rerun()
        except (DataError, KeyError, ValueError, TypeError) as exc:
            st.error(f"Cannot add this step: {exc}")
    if steps:
        st.markdown("**Applied steps** (applied to a copy; the original data is preserved)")
        for i, s in enumerate(steps):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.caption(f"{i + 1}. {T.describe(s)}")
                if st.button("Remove", icon=":material/close:", key=f"fv_tr_rm{i}", help="Remove step", type="tertiary"):
                    newc = copy.deepcopy(c)
                    newc["transforms"] = steps[:i] + steps[i + 1:]
                    state.load_config(newc)
                    st.rerun()
        if st.button("Undo all transformations", icon=":material/undo:", key="fv_tr_clear"):
            newc = copy.deepcopy(c)
            newc["transforms"] = []
            state.load_config(newc)
            st.rerun()
    st.caption(f"Original: {len(df0):,} rows × {df0.shape[1]} cols → transformed: {len(cur):,} rows × {cur.shape[1]} cols")


def to_buffer(df: pd.DataFrame) -> bytes:
    b = io.StringIO()
    df.to_csv(b, index=False)
    return b.getvalue().encode()
