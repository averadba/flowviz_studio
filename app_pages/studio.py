import copy
import hashlib

import streamlit as st

from flowviz import registry, state, style as S, ui
from flowviz.controls_ui import render_control
from flowviz.engine import RenderError
from flowviz.mapping import AGGREGATIONS, MISSING_POLICIES
from flowviz.registry import CATEGORIES, NUMERIC
from flowviz.data_io import column_kind
from flowviz.studio_data import data_panel
from flowviz.studio_dialogs import dump, export_dialog, fullscreen_dialog, new_dialog, save_dialog
from flowviz.transforms import apply_pipeline
from flowviz.stores import get_store

ss = st.session_state
c0 = ss["fv_cfg"]
spec = registry.get(c0["chart_type"])
force_seed = bool(ss.get("fv_seed_all"))
state.seed_widgets(spec)
meta = state.meta()
if "fv_name_input" not in ss or force_seed:
    ss["fv_name_input"] = meta["name"]
if ss.get("fv_toast"):
    st.toast(ss.pop("fv_toast"), icon=":material/check_circle:")

df0 = state.data()
try:
    df = apply_pipeline(df0, c0.get("transforms", []))
    transform_error = None
except Exception as exc:  # surfaced in the canvas
    df, transform_error = df0, str(exc)
stats = ss.get("fv_last_stats", {})
ctx = dict(df=df, mapping=c0["mapping"], stats=stats, force_seed=force_seed)


def on_chart_change():
    state.change_chart(ss["fv_chart_select"])


def on_reset():
    c = copy.deepcopy(ss["fv_cfg"])
    c["options"] = registry.get(c["chart_type"]).defaults()
    c["style"] = S.default_style()
    state.load_config(c)


def on_automap():
    from flowviz.mapping import suggest_mapping

    c = copy.deepcopy(ss["fv_cfg"])
    c["mapping"] = suggest_mapping(spec, df) | {k: v for k, v in c["mapping"].items() if k.startswith("__")}
    state.load_config(c)


def on_chart_select():
    """Click-to-highlight: chart clicks set the Highlight control."""
    if not any(ctl.key == "highlight" for ctl in spec.controls):
        return
    ev = ss.get("fv_chart")
    picked = []
    try:
        sel = ev.selection if ev is not None else None
        if sel is None:
            return
        for p in sel.get("points", []) if isinstance(sel, dict) else getattr(sel, "points", []):
            cd = p.get("customdata")
            if isinstance(cd, str):
                picked.append(cd)
            elif isinstance(cd, (list, tuple)) and cd and isinstance(cd[0], str):
                picked.append(cd[0])
            elif p.get("curve_number") is not None:  # series charts: use the trace (series) name
                names = ss.get("fv_last_traces", [])
                cn = int(p["curve_number"])
                if cn < len(names) and names[cn]:
                    picked.append(names[cn])
        for grp in (sel.get("selected", []) if isinstance(sel, dict) else getattr(sel, "selected", [])) or []:
            if grp.get("data_type") == "node":
                names = ss.get("fv_last_nodes", [])
                picked += [names[i] for i in grp.get("data_indices", []) if i < len(names)]
    except Exception:
        return
    ss[state.okey("highlight")] = list(dict.fromkeys(picked))


# ================================================================== toolbar
with st.container(border=True, key="fv_toolbar"):
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.text_input("Project name", key="fv_name_input", width=260, max_chars=120)
        ids = [c.id for c in registry.all_charts()]
        ss["fv_chart_select"] = c0["chart_type"]
        st.selectbox("Chart type", ids, key="fv_chart_select", format_func=lambda i: registry.get(i).name, on_change=on_chart_change, width=260)
        if st.button("New", icon=":material/add:", help="New project"):
            new_dialog()
        st.button("Undo", icon=":material/undo:", on_click=state.undo, disabled=not state.can_undo(), help="Undo last change")
        st.button("Redo", icon=":material/redo:", on_click=state.redo, disabled=not state.can_redo(), help="Redo")
        save_clicked = st.button("Save", icon=":material/save:", type="primary")
        save_as_clicked = st.button("Save as", icon=":material/save_as:")
        export_clicked = st.button("Export", icon=":material/ios_share:")
        st.button("Reset", icon=":material/restart_alt:", on_click=on_reset, help="Reset chart and style settings to defaults (keeps data and field mapping)")
        full_clicked = st.button("Full screen", icon=":material/fullscreen:")
        st.toggle("Settings panel", True, key="fv_panel")
meta["name"] = ss["fv_name_input"].strip() or "Untitled visualization"
st.caption(f"{spec.icon} **{spec.name}** · {CATEGORIES[spec.category]} · engine: {spec.engine}" + (" · unsaved changes" if meta.get("dirty") else "") + (f" · saved project" if meta.get("project_id") else ""))

if ss["fv_panel"]:
    left, right = st.columns([0.33, 0.67], gap="medium")
else:
    left, right = None, st.container()

# ================================================================== configuration panel
new_cfg = copy.deepcopy(c0)
if left is not None:
    with left:
        with st.expander("Data", icon=":material/database:", expanded=df0.empty):
            data_panel(spec)
        with st.expander("Field mapping", icon=":material/tune:", expanded=True):
            cols = list(df.columns)
            kinds = {c: column_kind(df[c]) for c in cols}
            badge = {"numeric": "#", "categorical": "Aa", "date": "📅"}
            mapping = {}
            for f in spec.fields:
                key = state.mkey(f.key)
                allowed = [c for c in cols if f.kind != NUMERIC or kinds[c] == "numeric"]
                label = f.label + ("" if f.required else " (optional)")
                if f.multi:
                    ss[key] = [c for c in (ss.get(key) or []) if c in cols]
                    mapping[f.key] = st.multiselect(label, allowed, key=key, help=(f.help or "") + " Order follows the order of selection.", format_func=lambda c: f"{badge[kinds[c]]}  {c}")
                    sel = mapping[f.key]
                    if len(sel) > 1:
                        with st.popover("Reorder", icon=":material/swap_vert:"):
                            item = st.selectbox("Item", sel, key=f"{key}__ro")
                            with st.container(horizontal=True):
                                i = sel.index(item)
                                if st.button("Move up", key=f"{key}__up", disabled=i == 0, icon=":material/arrow_upward:"):
                                    sel[i - 1], sel[i] = sel[i], sel[i - 1]
                                    c = copy.deepcopy(ss["fv_cfg"])
                                    c["mapping"][f.key] = sel
                                    state.load_config(c)
                                    st.rerun()
                                if st.button("Move down", key=f"{key}__dn", disabled=i == len(sel) - 1, icon=":material/arrow_downward:"):
                                    sel[i + 1], sel[i] = sel[i], sel[i + 1]
                                    c = copy.deepcopy(ss["fv_cfg"])
                                    c["mapping"][f.key] = sel
                                    state.load_config(c)
                                    st.rerun()
                else:
                    opts = [None] + allowed
                    if ss.get(key) not in opts:
                        ss[key] = None
                    mapping[f.key] = st.selectbox(label, opts, key=key, help=f.help or None, format_func=lambda c: "— not mapped —" if c is None else f"{badge[kinds[c]]}  {c}")
            if spec.aggregation:
                ss.setdefault(state.mkey("__agg"), "sum")
                mapping["__agg"] = st.selectbox("Aggregation for duplicate rows", AGGREGATIONS, key=state.mkey("__agg"), help="How values are combined when several rows share the same categories.")
            ss.setdefault(state.mkey("__missing"), "drop rows")
            mapping["__missing"] = st.selectbox("Missing values", MISSING_POLICIES, key=state.mkey("__missing"))
            st.button("Auto-map fields", icon=":material/auto_fix_high:", on_click=on_automap, help="Suggest columns for each field based on names and data types.")
            new_cfg["mapping"] = mapping
            ctx["mapping"] = mapping

        groups = [("Chart settings", ":material/settings:", [c for c in spec.controls if c.section == "Chart settings"], state.okey, "options")]
        universal = S.universal_controls(spec.features)
        for sec, icon in (("Layout", ":material/aspect_ratio:"), ("Axes", ":material/straighten:"), ("Colors", ":material/palette:"), ("Typography", ":material/text_fields:"),
                          ("Labels", ":material/label:"), ("Interactivity", ":material/touch_app:")):
            groups.append((sec, icon, [c for c in universal if c.section == sec], state.skey, "style"))
        options, style = {}, {}
        for title, icon, ctrls, keyfn, target in groups:
            extra = [c for c in spec.controls if c.section == title and target == "style"]
            if not ctrls and not extra:
                continue
            with st.expander(title, icon=icon, expanded=title == "Chart settings"):
                for ctl in ctrls:
                    (options if target == "options" else style)[ctl.key] = render_control(ctl, keyfn(ctl.key), **ctx)
                for ctl in extra:  # chart-specific controls that live in a universal section (e.g. highlight)
                    options[ctl.key] = render_control(ctl, state.okey(ctl.key), **ctx)
                if title == "Colors":
                    # per-category colors
                    cat_field = next((f for f in spec.fields if f.kind != NUMERIC), None)
                    cats = []
                    if cat_field:
                        m = mapping.get(cat_field.key)
                        for col in (m if isinstance(m, list) else [m])[:1]:
                            if col and col in df:
                                cats = [str(x) for x in df[col].dropna().astype(str).unique()[:24]]
                    overrides = dict(c0["style"].get("category_colors") or {})
                    if cats:
                        with st.popover("Category colors", icon=":material/format_color_fill:"):
                            pal_map = S.color_map(cats, style | {"category_colors": {}})
                            for cat in cats:
                                k = "fv_cc_" + hashlib.md5(cat.encode()).hexdigest()[:10]
                                if force_seed or k not in ss:
                                    ss[k] = overrides.get(cat, pal_map[cat])
                                v = st.color_picker(cat, key=k)
                                if v.upper() != pal_map[cat].upper():
                                    overrides[cat] = v
                                else:
                                    overrides.pop(cat, None)
                            if st.button("Clear category colors", key="fv_cc_clear"):
                                c = copy.deepcopy(ss["fv_cfg"])
                                c["style"]["category_colors"] = {}
                                state.load_config(c)
                                st.rerun()
                    style["category_colors"] = {k: v for k, v in overrides.items() if k in cats or not cats}
                    base = st.color_picker("Generate palette from color", "#4F46E5", key="fv_gen_base")
                    if st.button("Generate palette", icon=":material/auto_awesome:", key="fv_gen_go"):
                        c = copy.deepcopy(ss["fv_cfg"])
                        c["style"]["custom_colors"] = ", ".join(S.generate_palette(base, 10))
                        state.load_config(c)
                        st.rerun()
                    store, _ = get_store()
                    if store is not None:
                        try:
                            mine = store.list_themes()
                        except Exception:
                            mine = []
                        if mine:
                            tname = st.selectbox("Apply saved theme", [t["name"] for t in mine], index=None, key="fv_theme_pick")
                            with st.container(horizontal=True):
                                if tname and st.button("Apply", key="fv_theme_apply"):
                                    c = copy.deepcopy(ss["fv_cfg"])
                                    c["style"] |= next(t["style"] for t in mine if t["name"] == tname)
                                    state.load_config(c)
                                    st.rerun()
                                if tname and st.button("Delete theme", key="fv_theme_del"):
                                    store.delete_theme(tname)
                                    st.rerun()
                        with st.popover("Save colors & fonts as theme", icon=":material/bookmark_add:"):
                            nm = st.text_input("Theme name", key="fv_theme_name", max_chars=60)
                            if st.button("Save theme", key="fv_theme_save", type="primary") and nm.strip():
                                keys = {"theme", "custom_colors", "reverse_palette", "color_scale", "opacity", "background", "plot_bg", "transparent", "font_family", "font_size", "title_size", "font_color", "category_colors", "label_color", "grid_color"}
                                store.save_theme(nm, {k: v for k, v in (c0["style"] | style).items() if k in keys})
                                st.toast(f"Theme “{nm}” saved.")
        with st.expander("Advanced settings", icon=":material/build:"):
            st.caption(f"Row limit for this chart: {spec.max_rows:,}. Recommended maximum nodes/categories: {spec.max_nodes:,}.")
            st.caption(f"Rendering engine: {spec.engine}. Changes apply automatically.")
            st.markdown(f"**About this chart.** {spec.doc}")
        new_cfg["options"] = c0["options"] | options
        new_cfg["style"] = c0["style"] | style
else:
    new_cfg = copy.deepcopy(c0)

if dump(new_cfg) != dump(c0):
    ss["fv_cfg"] = new_cfg
    state.push_history(new_cfg)
    state.mark_dirty()

# ================================================================== canvas
cfg_now = ss["fv_cfg"]
style_now = S.default_style() | cfg_now["style"]
with right:
    canvas = st.container(border=True, key="fv_canvas")
    result = None
    with canvas:
        if transform_error:
            st.error(transform_error, icon=":material/error:")
        if df0.empty:
            st.info("No data yet. Open **Data** in the settings panel to load a sample, upload a file, paste from Excel or connect to Snowflake.", icon=":material/dataset:", title="Empty dataset")
        else:
            try:
                with st.spinner("Rendering chart…"):
                    result = ui.cached_render(dump(cfg_now), df0)
            except RenderError as exc:
                st.warning("\n".join(f"- {m}" for m in exc.messages), icon=":material/rule:", title="This chart needs a few fixes")
            except Exception as exc:
                st.error(f"Unexpected rendering error: {type(exc).__name__}: {exc}", icon=":material/error:")
        if result is not None:
            ss["fv_last_stats"] = result.stats
            for w in result.warnings:
                st.warning(w, icon=":material/info:")
            cfg_plot = ui.plotly_config(style_now, (meta["name"] or "chart").replace(" ", "_"), ss.get("fv_browser_fmt", "png"))
            width = int(style_now.get("width") or 0)
            alt = f"{spec.name}: {meta['name']}"
            if result.echarts:
                ss["fv_last_nodes"] = [n["name"] for n in result.echarts["series"][0]["data"]]
                st.echarts_chart(result.echarts, height=int(style_now.get("height") or 620), width=width or "stretch", key="fv_chart", on_select=on_chart_select, alt=alt)
            else:
                ss["fv_last_traces"] = [getattr(t, "name", None) if getattr(t, "showlegend", None) is not False else None for t in result.figure.data]
                st.plotly_chart(result.figure, theme=None, config=cfg_plot, key="fv_chart", on_select=on_chart_select, selection_mode="points", width=width or "stretch", alt=alt)
            st.caption(" · ".join(f"{k.replace('_', ' ')}: {v:,}" if isinstance(v, (int, float)) else "" for k, v in result.stats.items() if isinstance(v, (int, float))))
            if [c for c in spec.controls if c.key == "highlight"]:
                st.caption("Tip: click a node or element to highlight it; clear it under Interactivity → Highlight.")
    with st.expander("Data preview", icon=":material/table_rows:"):
        tab = st.segmented_control("Show", ["Transformed", "Original"], default="Transformed", key="fv_prev_tab", required=True)
        show = df if tab == "Transformed" else df0
        st.dataframe(show.head(500), hide_index=True, alt="Dataset preview", height=280)
        st.caption(f"{len(show):,} rows × {show.shape[1]} columns" + (" (first 500 shown)" if len(show) > 500 else ""))

if result is not None:
    if save_clicked:
        save_dialog(result.figure)
    elif save_as_clicked:
        save_dialog(result.figure, save_as=True)
    elif export_clicked:
        export_dialog(result.figure, df, bool(result.echarts))
    elif full_clicked:
        fullscreen_dialog(result.figure, result.echarts, ui.plotly_config(style_now, "chart"))
elif save_clicked or save_as_clicked:
    save_dialog(None)
elif export_clicked or full_clicked:
    st.toast("Fix the chart errors before exporting.", icon=":material/warning:")
