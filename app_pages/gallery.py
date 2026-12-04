import streamlit as st

from flowviz import registry, samples, ui
from flowviz.registry import CATEGORIES

ui.page_header("Chart gallery", "Pick a visualization to start from a realistic sample dataset — swap in your own data any time.")

with st.container(horizontal=True, vertical_alignment="bottom"):
    q = st.text_input("Search charts", placeholder="Search by name, use case or description", key="gal_q", width=420)
    cat = st.segmented_control("Category", ["All"] + list(CATEGORIES.values()), default="All", key="gal_cat")


@st.dialog("Chart preview", width="large")
def preview(chart_id: str) -> None:
    import json

    from flowviz import mapping as M, style as S
    from flowviz.engine import ChartConfig

    spec = registry.get(chart_id)
    smp = samples.for_chart(chart_id)[0]
    df = samples.load(smp.id)
    cfg = ChartConfig(chart_id, M.suggest_mapping(spec, df) | (smp.mapping or {}), spec.defaults() | (smp.options or {}), S.default_style() | {"title": smp.title, "height": 520})
    res = ui.cached_render(json.dumps(cfg.to_dict(), default=str), df)
    if res.echarts:
        st.echarts_chart(res.echarts, height=520, alt=f"{spec.name} preview using {smp.title}")
    else:
        st.plotly_chart(res.figure, theme=None, config={"displaylogo": False})
    st.markdown(spec.description)
    st.caption("Use cases: " + " · ".join(spec.use_cases))
    if st.button("Create with this chart", type="primary", icon=":material/add:"):
        ui.open_in_studio(chart_id, smp.id)


charts = registry.all_charts()
ql = (q or "").strip().lower()
shown = [c for c in charts if (cat in (None, "All") or CATEGORIES[c.category] == cat)
         and (not ql or ql in f"{c.name} {c.description} {' '.join(c.use_cases)}".lower())]
if not shown:
    st.info("No charts match your search.", icon=":material/search_off:")
for i in range(0, len(shown), 4):
    cols = st.columns(4)
    for col, spec in zip(cols, shown[i:i + 4]):
        with col, st.container(border=True, height="stretch"):
            ui.thumb(spec.id)
            st.markdown(f"**{spec.name}**")
            st.badge(CATEGORIES[spec.category], color="violet")
            st.caption(spec.description)
            with st.container(horizontal=True):
                if st.button("Preview", key=f"pv_{spec.id}", icon=":material/visibility:"):
                    preview(spec.id)
                if st.button("Create", key=f"cr_{spec.id}", type="primary", icon=":material/add:"):
                    ui.open_in_studio(spec.id)
