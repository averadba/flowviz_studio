# FlowViz Studio — Technical architecture

## Runtime choice

* **Streamlit in Snowflake, container runtime** (`SYSTEM$ST_CONTAINER_RUNTIME_PY3_11`): Python 3.11,
  any Streamlit ≥ 1.50, PyPI packages via Snowflake's artifact repository, and **restricted caller's
  rights** (needed to verify viewer identity and to browse viewer data with viewer permissions).
  The warehouse runtime supports neither caller's rights nor current Streamlit versions.
* Developed and tested with Streamlit 1.68.0, Plotly 5.24.1, Kaleido 0.2.1 (ships its own headless
  Chromium; Kaleido 1.x would require a system Chrome), NetworkX 3, pandas 3, SciPy.

## Rendering engines

| Engine | Charts | Why |
| --- | --- | --- |
| Plotly native traces | Sankey, Parallel Sets (`parcats`), Sunburst, Parallel Coordinates (`parcoords`, brushing), Adjacency Matrix (`heatmap`), Bump, Streamgraph | mature interaction, static export via Kaleido, standalone HTML |
| Plotly + custom geometry (`flowviz/geometry.py`) | Chord, Circular Sankey, Alluvial, Hierarchical Edge Bundling (Holten B-splines), Arc, Bipartite, Circle Packing (tangent packing), UpSet (subplots), Geographic Flow Map (own projections + bundled Natural Earth polygons) | no native trace; drawing them as polygons/lines keeps one consistent export path |
| Apache ECharts (`st.echarts_chart`) | Force-Directed Network (canvas) | live physics simulation, draggable nodes, roam |
| NetworkX | layouts (spring/Kamada-Kawai/shell), community detection, spectral ordering | |

The force graph's Plotly twin (same data, colors and an equivalent NetworkX layout) is used for
exports. D3.js was evaluated; ECharts/Plotly already ship with Streamlit/PyPI and need no CDN, so no
separate D3 bundle was added. No JavaScript or CSS is loaded from public CDNs: plotly.js and ECharts
are served by Streamlit itself, HTML exports inline plotly.js, and the map is a bundled GeoJSON.

## Module map

```
registry.py     ChartSpec(id, name, category, fields: FieldSpec[], controls: Control[], render, features,
                max_rows, max_nodes, engine, doc) + register()/get()/all_charts()
engine.py       ChartConfig (chart_type, mapping, options, style, transforms) → render():
                transforms → validate(mapping) → row limit → spec.render() → style.apply_style()
style.py        themes/palettes, UNIVERSAL_CONTROLS (filtered by spec.features), apply_style()
charts/*.py     renderers; each returns RenderResult(figure, echarts?, warnings, stats)
mapping.py      suggest_mapping (name scoring + dtype fallbacks), validate, aggregate, missing values
transforms.py   JSON step pipeline + AST-whitelisted expression evaluator
data_io.py      file parsing, header/delimiter detection, type inference, profiling
samples.py      36 deterministic synthetic datasets
export.py       Kaleido probe, image/HTML/CSV/XLSX/JSON/ZIP
sf.py           connections (owner vs caller), identity, parameterized execution
persistence.py  Store interface; SnowflakeStore (VARIANT tables) / LocalStore (dev)
snowsource.py   viewer-permission browsing and safe query building
state.py        session state, widget seeding, undo/redo history
controls_ui.py  Control → widget rendering (generic)
studio_*.py ui.py   Studio panels/dialogs, shared UI
```

Configuration is a single JSON document (`ChartConfig.to_dict()`), versioned by
`CONFIG_SCHEMA_VERSION`, used for undo/redo, caching keys, saving and exports.

## Adding a chart

1. Write `render(df, mapping, options, style) -> RenderResult` in a module under `flowviz/charts/`.
2. `register(ChartSpec(...))` with fields (kinds, hints for auto-mapping), controls (section
   `"Chart settings"`, or `"Interactivity"` for highlight), `features` (`legend`, `labels`, `axes`,
   `tooltips`, `highlight`, `zoom`) and limits.
3. Add two samples in `samples.py`, run `scripts/build_thumbnails.py`.
The UI, validation, gallery, help, templates, exports and the parametrized tests pick it up
automatically — `tests/test_charts.py` checks every control changes the rendering.

## Security model

* **Identity**: `CURRENT_USER()` from `st.connection("snowflake-callers-rights")`. Inside Snowflake
  the owner connection is never used as an identity fallback; unverified → storage disabled.
* **Isolation**: every project/theme statement binds `OWNER = <verified user>`; ids are UUIDs; there is
  no API that accepts an owner value from the client. Viewers have no table privileges.
* **SQL**: all values are bound parameters (`%s`); identifiers are double-quoted with escaping and
  must appear in the viewer's `SHOW`/`DESCRIBE` results; operators are whitelisted; LIMIT is clamped.
* **Viewer data**: browsing and queries run under restricted caller's rights; saved Snowflake sources
  are stored as references and re-queried with the *opener's* permissions.
* **Uploads**: size/row/column limits, extension and magic-byte checks, processed in memory only.
* **No code execution**: calculated fields are parsed with Python's `ast` and evaluated against an
  allow-list of operators and functions; titles/labels are HTML-escaped before reaching Plotly.
* **No egress**: no external APIs, AI calls, CDNs or map tile services.

## Performance

* `st.cache_data` caches renders keyed by the full configuration + dataset (48 entries).
* Charts aggregate before drawing; per-chart row limits (200k) and node/category warnings.
* Parallel coordinates samples to a configurable maximum number of lines.
* The Kaleido probe runs once per process with a timeout.
