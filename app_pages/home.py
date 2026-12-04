import streamlit as st

from flowviz import registry, samples, ui
from flowviz.registry import CATEGORIES
from flowviz.stores import get_store

st.html("""
<div class='fv-hero'>
  <div class='fv-eyebrow'>FlowViz Studio</div>
  <h1>Visualize flows, networks and hierarchies — no code required.</h1>
  <p>Seventeen interactive chart types for relationships, transitions and multidimensional data.
  Bring a file, paste from Excel, start from a sample or connect to your Snowflake tables.</p>
</div>
""")
st.space("small")

with st.container(horizontal=True, vertical_alignment="center"):
    if st.button("Create new visualization", type="primary", icon=":material/add:"):
        st.switch_page("app_pages/gallery.py")
    if st.button("Continue in studio", icon=":material/draw:"):
        st.switch_page("app_pages/studio.py")
    if st.button("Browse sample data", icon=":material/dataset:"):
        st.switch_page("app_pages/samples.py")
    if st.button("Read the guide", icon=":material/menu_book:", type="tertiary"):
        st.switch_page("app_pages/help.py")

st.subheader("Quick start", anchor=False)
quick = [("sankey", "energy_flow", "Map an energy or budget flow"), ("force_network", "research_collaboration", "Explore a collaboration network"),
         ("sunburst", "budget_hierarchy", "Break down a budget hierarchy"), ("bump_chart", "market_share", "Track market-share rankings")]
cols = st.columns(4)
for col, (cid, sid, blurb) in zip(cols, quick):
    with col, st.container(border=True, height="stretch"):
        ui.thumb(cid)
        st.markdown(f"**{registry.get(cid).name}**")
        st.caption(blurb)
        if st.button("Start", key=f"qs_{cid}", icon=":material/arrow_forward:", width="stretch"):
            ui.open_in_studio(cid, sid)

st.subheader("Featured visualizations", anchor=False)
featured = ["chord", "alluvial", "geo_flow", "edge_bundling", "circle_packing", "upset"]
cols = st.columns(6)
for col, cid in zip(cols, featured):
    spec = registry.get(cid)
    with col, st.container(border=True, height="stretch"):
        ui.thumb(cid)
        st.markdown(f"**{spec.name}**")
        st.caption(CATEGORIES[spec.category])
        if st.button("Create", key=f"ft_{cid}", width="stretch"):
            ui.open_in_studio(cid)

st.subheader("Recent charts", anchor=False)
store, msg = get_store()
if store is None:
    st.info(msg, icon=":material/lock:")
else:
    try:
        recent = store.list()[:4]
    except Exception as exc:
        recent = []
        st.warning(f"Could not load projects: {exc}")
    if not recent:
        st.caption("No saved charts yet — your saved projects will appear here.")
    else:
        cols = st.columns(4)
        for col, p in zip(cols, recent):
            with col, st.container(border=True, height="stretch"):
                ui.thumb(p["chart_type"], p.get("thumbnail"))
                st.markdown(f"**{p['name']}**")
                st.caption(f"{registry.get(p['chart_type']).name} · updated {str(p['updated_at'])[:16]}")
                if st.button("Open", key=f"rc_{p['project_id']}", width="stretch"):
                    st.session_state["fv_open_project"] = p["project_id"]
                    st.switch_page("app_pages/projects.py")

st.caption(f"{len(registry.all_charts())} chart types · {len(samples.SAMPLES)} sample datasets · all data stays in your Snowflake account.")
