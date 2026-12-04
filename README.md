# FlowViz Studio

No-code, interactive visualization of **flows, networks, hierarchies and transitions**, built with
Streamlit in Snowflake (container runtime), Plotly, Apache ECharts and NetworkX.

* 17 chart types: Sankey, Chord, Alluvial, Parallel Sets, Circular Sankey, Geographic Flow Map,
  Force-Directed Network, Hierarchical Edge Bundling, Arc, Bipartite, Adjacency Matrix, Sunburst,
  Circle Packing, Parallel Coordinates, UpSet, Streamgraph, Bump Chart.
* 36 synthetic sample datasets across 15+ industries, plus downloadable data templates.
* Four data inputs: file upload (CSV/TSV/XLSX/JSON/Parquet), spreadsheet-style manual entry and paste,
  sample library, and your own Snowflake tables (queried with **your** permissions).
* Dynamic field mapping with auto-suggestions, aggregation and missing-value handling; a
  non-destructive transformation pipeline with a safe calculated-field language.
* Universal styling (11 themes, custom palettes, per-category colors, typography, layout, axes,
  labels, interactivity) plus chart-specific controls for every chart.
* Projects stored in Snowflake (VARIANT), isolated per user; reusable themes; import/export.
* Exports: PNG, JPEG, SVG, PDF (when the runtime's image engine works), standalone interactive HTML,
  CSV, Excel, JSON configuration and ZIP project packages.

## Quick start (local development)

```powershell
python -m venv .venv            # Python 3.11
.venv\Scripts\pip install -e . pytest
# offline mode (no Snowflake; projects saved to ~/.flowviz):
$env:FLOWVIZ_OFFLINE="1"; .venv\Scripts\streamlit run streamlit_app.py
# with your Snowflake connection (after running sql/setup.sql):
$env:SNOWFLAKE_DEFAULT_CONNECTION_NAME="<connection>"; .venv\Scripts\streamlit run streamlit_app.py
```

Run the tests: `.venv\Scripts\python -m pytest` (≈760 tests, ~3 minutes).

## Documentation

| Document | Contents |
| --- | --- |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Snowflake setup, deployment, access, costs |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | End-user guide |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Modules, chart registry, security model, extending |
| [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) | Feature compatibility matrix, known limitations, resource estimates |

## Project layout

```
streamlit_app.py          entry point + navigation
app_pages/                Home, Gallery, Studio, Projects, Sample data, Help
flowviz/
  registry.py             chart registry (fields, controls, renderers, capabilities)
  charts/                 17 rendering engines (flow, network, hierarchy, temporal)
  engine.py               render pipeline (transforms → validation → renderer → styling)
  style.py                themes, universal controls, figure styling
  geometry.py             ribbons, bundling splines, circle packing, stream baselines
  data_io.py mapping.py transforms.py   ingestion, field mapping, transformations
  samples.py              36 sample datasets
  export.py               export engines
  persistence.py stores.py sf.py snowsource.py   Snowflake storage, identity, data source
  state.py controls_ui.py studio_*.py ui.py       UI state and components
  assets/                 bundled world map (Natural Earth 110m) + gallery thumbnails
sql/                      setup.sql, post_deploy.sql
scripts/                  build_thumbnails.py
tests/                    pytest + Streamlit AppTest suites
```
