import streamlit as st

from flowviz import registry, samples, style as S, ui
from flowviz.registry import CATEGORIES

ui.page_header("Help & documentation", "How to prepare data, map fields and get the most from each chart.")

topic = st.segmented_control("Topic", ["Getting started", "Charts", "Data preparation", "Customization", "Saving & exporting", "Security"], default="Getting started", key="hp_topic", required=True)

if topic == "Getting started":
    st.markdown("""
1. **Pick a chart** in the *Chart gallery* (or press **New** in the studio).
2. **Load data** — the studio opens with a sample. Use *Data* to upload CSV/TSV/Excel/JSON/Parquet, paste from Excel, type into the grid, or load a Snowflake table you have access to.
3. **Map fields** — FlowViz suggests columns automatically. Adjust them in *Field mapping*; you never need to rename your columns.
4. **Customize** — chart-specific options live in *Chart settings*; titles, colors, fonts, labels and interactivity are in the sections below it.
5. **Save** to *My projects* and **Export** images, interactive HTML, data or a ZIP package.

Undo/redo keeps the last 60 configuration changes. Toggle **Settings panel** off to give the chart the full width, or use **Full screen**.
""")
elif topic == "Charts":
    spec = st.selectbox("Chart", [c.id for c in registry.all_charts()], format_func=lambda i: registry.get(i).name, key="hp_chart")
    sp = registry.get(spec)
    c1, c2 = st.columns([0.35, 0.65])
    with c1:
        ui.thumb(sp.id)
    with c2:
        st.subheader(sp.name, anchor=False)
        st.caption(f"{CATEGORIES[sp.category]} · engine: {sp.engine}")
        st.write(sp.description)
        st.markdown("**Use cases:** " + "; ".join(sp.use_cases))
        st.markdown(f"**Data shape:** {sp.doc}")
    st.markdown("**Fields**")
    st.table([{"Field": f.label, "Required": "Yes" if f.required else "Optional", "Type": f.kind, "Multiple columns": "Yes" if f.multi else "", "Notes": f.help} for f in sp.fields])
    st.markdown("**Chart-specific settings**")
    st.table([{"Setting": c.label, "Default": str(c.default), "What it does": c.help or ""} for c in sp.controls])
    st.markdown("**Sample datasets:** " + ", ".join(s.title for s in samples.for_chart(sp.id)))
elif topic == "Data preparation":
    st.markdown("""
**Formats.** CSV, TSV, Excel (.xlsx, choose the worksheet), JSON (array of records or `{"data": [...]}`) and Parquet. Header rows and delimiters are detected automatically and can be overridden.

**Shapes by chart family**

| Family | Shape | Example columns |
| --- | --- | --- |
| Flows (Sankey, Chord, Circular Sankey) | one row per flow | source, target, value |
| Stages (Alluvial, Parallel Sets) | one row per record or group, one column per stage | stage_1, stage_2, …, count |
| Networks | one row per edge (optional group) | node_a, node_b, weight, group |
| Hierarchies (Sunburst, Circle Packing) | one row per leaf, one column per level | level_1, level_2, level_3, value |
| Parallel Coordinates | one row per record | several numeric columns + category |
| UpSet | one row per element, one 0/1 column per set (or element + set name) | has_a, has_b, … |
| Temporal (Streamgraph, Bump) | long format | period, category, value |
| Geographic flows | origin/destination names or coordinates | origin, destination, lat/lon ×4, value |

**Transformations** (Data → Transform) are applied to a copy and saved as steps, so they can be removed at any time: filter, sort, rename, change type, remove duplicates, handle missing values, aggregate, group categories, combine infrequent values into *Other*, Top N, minimum threshold, normalize, percentages, pivot/unpivot and calculated fields.

**Calculated fields** use a safe expression language — reference columns in brackets, e.g. `[revenue] / [units]` or `if([score] >= 4, 'High', 'Other')`. Only arithmetic, comparisons and these functions are allowed: abs, round, sqrt, log, log10, exp, min, max, upper, lower, length, concat, if, year, month, number, text. No code is executed.

**Limits.** Uploads up to 50 MB and 200,000 rows. Each chart warns when node or category counts would make it unreadable.
""")
elif topic == "Customization":
    st.markdown("**Color themes:** " + ", ".join(S.THEMES) + ". Add a custom palette with HEX codes, generate one from a base color, set per-category colors, or save your colors and fonts as a reusable theme.")
    for sec in ("Typography", "Colors", "Layout", "Axes", "Labels", "Interactivity"):
        with st.expander(sec):
            st.table([{"Setting": c.label, "Default": str(c.default), "Notes": c.help} for c in S.UNIVERSAL_CONTROLS if c.section == sec])
    st.caption("Only settings relevant to the selected chart are shown in the studio (for example, axis settings appear only for charts with axes).")
elif topic == "Saving & exporting":
    st.markdown("""
**Saving.** Projects store the chart type, field mapping, transformations, all settings and (optionally) the data. Choose *configuration only* to avoid storing data: samples are reloaded automatically, and Snowflake tables are re-queried **with the permissions of whoever opens the project**.

**Exports.**
- *PNG, JPEG, SVG, PDF* — rendered on the server when the runtime's image engine is available (the Export dialog tells you if it isn't; the chart toolbar camera button then downloads PNG/SVG/JPEG from the browser).
- *Interactive HTML* — a single offline file with the chart engine embedded.
- *CSV / Excel* — the transformed data behind the chart.
- *JSON* — the chart configuration, re-importable in *My projects*.
- *ZIP package* — configuration, HTML, image (when available), metadata and the data only if you explicitly authorize it.

Presets: PowerPoint 16:9, standard report, letter-size, square social post, high-resolution publication, or custom dimensions.
""")
else:
    st.markdown("""
- Your identity is taken from Snowflake (`CURRENT_USER()` in a restricted caller's-rights session) — never from a value you can edit. If it cannot be verified, saving is disabled.
- Projects and themes are filtered by owner on every read, update and delete; there is no way to open another user's project by ID.
- Snowflake tables are browsed and queried with **your** permissions; identifiers are quoted and filter values are bound parameters.
- Uploaded files are processed in memory in your session and never sent to external services. The app makes no external API or AI calls, and maps are bundled offline.
- Calculated fields use a whitelisted expression parser; Python/JavaScript is never executed from user input.
""")
