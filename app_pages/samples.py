import streamlit as st

from flowviz import export as X, registry, samples, ui

ui.page_header("Sample data library", f"{len(samples.SAMPLES)} synthetic datasets across industries — preview, download or open directly in the studio.")

industries = sorted({s.industry for s in samples.SAMPLES})
with st.container(horizontal=True, vertical_alignment="bottom"):
    chart = st.selectbox("Visualization", ["All"] + [c.id for c in registry.all_charts()], format_func=lambda i: "All charts" if i == "All" else registry.get(i).name, key="sl_chart", width=300)
    ind = st.multiselect("Industry", industries, key="sl_ind", width=420)

items = [s for s in samples.SAMPLES if (chart == "All" or s.chart == chart) and (not ind or s.industry in ind)]
st.caption(f"{len(items)} dataset(s)")
for s in items:
    df = samples.load(s.id)
    with st.container(border=True):
        c1, c2 = st.columns([0.22, 0.78], vertical_alignment="center")
        with c1:
            ui.thumb(s.chart)
        with c2:
            st.markdown(f"**{s.title}**")
            st.caption(f"{registry.get(s.chart).name} · {s.industry} · {len(df):,} rows × {df.shape[1]} columns")
            st.write(s.description)
            with st.container(horizontal=True):
                if st.button("Open in studio", key=f"so_{s.id}", type="primary", icon=":material/draw:"):
                    ui.open_in_studio(s.chart, s.id)
                st.download_button("CSV", X.csv_bytes(df), f"{s.id}.csv", "text/csv", key=f"sc_{s.id}", icon=":material/download:", on_click="ignore")
                st.download_button("Excel", X.excel_bytes(df), f"{s.id}.xlsx", key=f"sx_{s.id}", icon=":material/table:", on_click="ignore")
            with st.expander("Preview"):
                st.dataframe(df.head(50), hide_index=True, alt=f"Preview of {s.title}")

st.subheader("Data input templates", anchor=False)
st.caption("Blank-ready templates showing the columns each chart expects (first rows of its primary sample).")
cols = st.columns(4)
for i, spec in enumerate(registry.all_charts()):
    with cols[i % 4]:
        st.download_button(f"{spec.name} template", X.csv_bytes(samples.template(spec.id)), f"template_{spec.id}.csv", "text/csv", key=f"tp_{spec.id}", icon=":material/description:", on_click="ignore", width="stretch")
