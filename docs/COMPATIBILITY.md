# FlowViz Studio — Compatibility matrix, limitations and resources

## Feature compatibility matrix

Legend: ✅ supported · ◐ supported with a caveat (see notes) · — not applicable

| Chart | Engine | Tooltips | Click-highlight | Zoom/pan | Legend | Labels | Axes | PNG/JPEG/SVG/PDF¹ | HTML | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sankey | Plotly | ✅ | ◐ (Highlight control) | — (drag nodes) | — | ✅ | — | ✅ | ✅ | node drag per arrangement |
| Chord | Plotly + geometry | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | |
| Alluvial | Plotly + geometry | ✅ | ◐ | ✅ | ✅ | ✅ | — | ✅ | ✅ | |
| Parallel Sets | Plotly parcats | ✅ | ◐ | — | — | ✅ | — | ✅ | ✅ | drag dimensions/categories |
| Circular Sankey | Plotly + geometry | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | |
| Geographic Flow Map | Plotly + bundled map | ✅ | ✅ | ✅ | — | ✅ | — | ✅ | ✅ | 4 projections, offline basemap |
| Force-Directed Network | ECharts (canvas) + Plotly (export) | ✅ | ✅ | ✅ | ✅ | ✅ | — | ◐² | ◐² | live physics, drag nodes |
| Hierarchical Edge Bundling | Plotly + geometry | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | |
| Arc Diagram | Plotly + geometry | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | |
| Bipartite | Plotly + geometry | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ✅ | |
| Adjacency Matrix | Plotly heatmap | ✅ | — | ✅ | ✅ (color bar) | ✅ | — | ✅ | ✅ | hierarchical clustering order |
| Sunburst | Plotly | ✅ | ◐ | drill-down | — | ✅ | — | ✅ | ✅ | |
| Circle Packing | Plotly + geometry | ✅ | ◐ | ✅ + "Zoom to group" | ✅ | ✅ | — | ✅ | ✅ | |
| Parallel Coordinates | Plotly parcoords / lines | ◐³ | ◐ | brushing | ✅ | ✅ | — | ✅ | ✅ | |
| UpSet | Plotly subplots | ✅ | ◐ | — | — | ✅ | — | ✅ | ✅ | |
| Streamgraph | Plotly | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | |
| Bump Chart | Plotly | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | |

¹ Server-side static export uses Kaleido 0.2.1 (bundled headless Chromium). The app probes it at
runtime; if the container cannot launch it, the Export dialog says so and PNG/SVG/JPEG remain
available from the chart toolbar's camera button (browser-side). PDF then has no fallback.
² Exports of the force graph use the Plotly twin with a NetworkX layout, so node positions differ
from the live canvas (data, colors, sizes and labels are identical).
³ Plotly `parcoords` has no per-line tooltips; use "styled lines" mode for row tooltips.
◐ Click-highlight: elements without row-level points (Sankey links, parcats ribbons, sunburst
segments, UpSet bars) use the **Highlight** control in Interactivity instead of clicking.

Universal controls are shown only when they apply (axes only for Streamgraph/Bump; legend only for
charts with a legend). Category colors apply to the first categorical field of the chart.

## Known limitations

* **Hosted runtime verification**: the app is developed and tested locally (Streamlit 1.68,
  Python 3.11, 760 automated tests). Behavior that only exists inside Snowflake — caller's-rights
  identity, artifact-repository installs and Kaleido inside the container — must be verified after
  deployment (DEPLOYMENT.md §5).
* **Fonts**: no web fonts are downloaded (no CDN). Chart fonts use system font stacks; exports use
  the fonts available in the rendering environment.
* **Geographic map**: Natural Earth 110m (country level). City/port positions require latitude/
  longitude columns; names are resolved for countries and ISO-3 codes only.
* **Sunburst inner radius**: Plotly sunburst has no radius parameter; the "inner hole" is a center
  ring showing the total.
* **Parallel sets ribbon width** is proportional to frequency; the control scales the overall height.
* **Parallel coordinates** line width applies in "styled lines" mode; brushing applies in
  "interactive brushing" mode.
* **Tooltip field selection**: charts aggregate data before drawing, so tooltips show aggregated
  values rather than arbitrary row columns; the per-row tooltip selector is not offered.
* **Drag-and-drop field ordering** is provided as selection order plus Move up/down controls.
* **Snowflake data source** returns at most 200,000 rows per query and needs the caller grants in
  `setup.sql`; viewers only see objects their own default role can access (restricted caller's
  rights use the viewer's default role).
* **Projects with uploaded data** are limited to 8 MB of embedded data; save configuration-only or use
  a Snowflake table for larger datasets.
* **Undo/redo** covers configuration changes (mapping, settings, transformations), not dataset edits.

## Estimated Snowflake resources

| Resource | Size | When it runs | Estimate |
| --- | --- | --- | --- |
| App container | 1 node, `CPU_X64_S` (SYSTEM_COMPUTE_POOL_CPU) | while the app has active sessions; pool suspends after 600 s idle | compute-pool rate for CPU_X64_S per active hour (check the current credit table) |
| Warehouse FLOWVIZ_WH | X-Small | project save/list and Snowflake-source queries; auto-suspend 60 s | 1 credit/hour while running; typically minutes per day |
| Storage | — | — | ~2–50 KB per configuration-only project; up to 8 MB with embedded data |
| AI / external services | none | — | 0 |

Memory: renders hold one dataset (≤ 200k rows) per session plus 48 cached renders; the default
container size is sufficient for typical use.
