import json

import streamlit as st

from flowviz import data_io, export as X, registry, samples, snowsource, state, ui
from flowviz.engine import ChartConfig
from flowviz.persistence import StoreError
from flowviz.stores import get_store, public_host

ui.page_header("My projects", "Saved visualizations for this browser session." if public_host() else "Saved visualizations are private to your user.")
store, msg = get_store()
if store is None:
    st.error(msg, icon=":material/lock:")
    st.stop()
st.caption(msg)


def open_project(pid: str) -> None:
    p = store.get(pid)
    cfg = ChartConfig.from_dict(p["config"]).to_dict()
    ref = p.get("data_ref") or {"kind": "none"}
    df, note = None, None
    if p.get("data"):
        df = data_io.from_records(p["data"])
    elif ref.get("kind") == "sample":
        df = samples.load(ref["id"])
    elif ref.get("kind") == "snowflake":
        try:
            df = data_io.sanitize_frame(snowsource.fetch(ref))
        except Exception as exc:
            note = f"The Snowflake source could not be loaded with your permissions: {exc}"
    if df is None:
        import pandas as pd

        df = pd.DataFrame()
        note = note or "This project was saved without data. Load data in the Studio's Data panel."
    state.new_project(cfg["chart_type"], df=df, data_ref=ref, name=p["name"])
    state.meta().update({"project_id": pid, "description": p.get("description", ""), "dirty": False})
    state.load_config(cfg, reset_history=True)
    if note:
        st.session_state["fv_toast"] = note
    st.switch_page("app_pages/studio.py")


if st.session_state.get("fv_open_project"):
    open_project(st.session_state.pop("fv_open_project"))


@st.dialog("Delete project")
def confirm_delete(pid: str, name: str) -> None:
    st.write(f"Delete **{name}**? This cannot be undone.")
    with st.container(horizontal=True):
        if st.button("Delete", type="primary", icon=":material/delete:"):
            store.delete(pid)
            st.rerun()
        if st.button("Cancel"):
            st.rerun()


@st.dialog("Rename project")
def rename(pid: str, name: str) -> None:
    new = st.text_input("New name", value=name, max_chars=120)
    if st.button("Rename", type="primary"):
        try:
            store.rename(pid, new)
            if state.meta().get("project_id") == pid:
                state.meta()["name"] = new.strip()
                st.session_state.pop("fv_name_input", None)
            st.rerun()
        except StoreError as exc:
            st.error(str(exc))


with st.container(horizontal=True, vertical_alignment="bottom"):
    q = st.text_input("Search projects", key="pr_q", width=360, placeholder="Name, description or chart type")
    with st.popover("Import project", icon=":material/upload_file:"):
        up = st.file_uploader("Project JSON or ZIP package", type=["json", "zip"], key="pr_import")
        if up is not None and st.button("Import", type="primary", key="pr_import_go"):
            try:
                pid = store.import_project(X.read_package(up.name, up.getvalue()))
                st.success("Imported.")
                st.session_state["fv_open_project"] = pid
                st.rerun()
            except StoreError as exc:
                st.error(str(exc))
    with st.popover("Saved themes", icon=":material/palette:"):
        themes = store.list_themes()
        if not themes:
            st.caption("No saved themes yet. Save one from Studio → Colors.")
        for t in themes:
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(f"**{t['name']}**")
                if st.button("Delete", key=f"th_del_{t['name']}", type="tertiary", icon=":material/delete:"):
                    store.delete_theme(t["name"])
                    st.rerun()

try:
    projects = store.list(q.strip())
except Exception as exc:
    st.error(f"Could not load projects: {exc}")
    st.stop()

if not projects:
    st.info("No projects yet. Create a chart in the Studio and press **Save**.", icon=":material/folder_off:")
    if st.button("Open the studio", type="primary"):
        st.switch_page("app_pages/studio.py")
    st.stop()

for i in range(0, len(projects), 3):
    cols = st.columns(3)
    for col, p in zip(cols, projects[i:i + 3]):
        pid = p["project_id"]
        with col, st.container(border=True, height="stretch"):
            ui.thumb(p["chart_type"], p.get("thumbnail"))
            st.markdown(f"**{p['name']}**")
            ref = (p.get("data_ref") or {}).get("kind", "none")
            st.caption(f"{registry.get(p['chart_type']).name} · data: {'stored' if p.get('has_data') else ref}")
            st.caption(f"Created {str(p['created_at'])[:16]} · modified {str(p['updated_at'])[:16]}")
            if p.get("description"):
                st.caption(p["description"][:160])
            with st.container(horizontal=True):
                if st.button("Edit", key=f"op_{pid}", type="primary", icon=":material/edit:"):
                    open_project(pid)
                if st.button("Duplicate", key=f"du_{pid}", icon=":material/content_copy:"):
                    store.duplicate(pid)
                    st.rerun()
                act = st.menu_button("More", ["Rename", "Export config", "Delete"], key=f"mb_{pid}", icon=":material/more_horiz:")
                if act == "Rename":
                    rename(pid, p["name"])
                elif act == "Delete":
                    confirm_delete(pid, p["name"])
                elif act == "Export config":
                    full = store.get(pid)
                    st.download_button("Download JSON", X.config_json({k: full[k] for k in ("name", "description", "config", "data", "data_ref")}),
                                       f"{X.safe_filename(p['name'])}.flowviz.json", "application/json", key=f"dl_{pid}", on_click="ignore")
