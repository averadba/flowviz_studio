# FlowViz Studio — User guide

## 1. Start a visualization
* **Home → Create new visualization** or **Chart gallery → Create**: opens the studio with a sample.
* **Preview** in the gallery shows the chart with sample data before you commit.
* **Sample data** lists all 36 datasets by chart and industry; **Open in studio** loads one directly.

## 2. The studio
* **Toolbar**: project name, chart type, New, Undo/Redo, Save, Save as, Export, Reset (restores chart
  and style defaults, keeps data and mapping), Full screen, and the Settings panel toggle.
* **Settings panel** (collapsible sections): Data, Field mapping, Chart settings, Layout, Axes (when
  relevant), Colors, Typography, Labels, Interactivity, Advanced settings.
* **Canvas**: updates automatically. Hover for tooltips, scroll/drag to zoom and pan, use the toolbar
  in the chart's corner to reset the view or download an image. Click elements to highlight them on
  charts that support it.
* **Data preview** under the chart: toggle between transformed and original data.

## 3. Data
| Method | How |
| --- | --- |
| Sample | choose a dataset (★ = designed for this chart) → Load sample; Restore original sample undoes edits |
| Upload | CSV, TSV, Excel (pick a worksheet), JSON, Parquet; choose delimiter/header or keep auto-detect |
| Manual | edit the grid (add rows with +, delete selected rows), Paste from Excel, add/rename/delete/retype columns, start from the chart template or a blank grid, then **Apply to chart** |
| Snowflake | pick database → schema → table/view, columns, up to 3 filters and a row limit; Preview, then Load. Uses your own permissions |
| Transform | add steps (filter, sort, rename, type, duplicates, missing values, aggregate, group, Other, Top N, threshold, normalize, percent, pivot, unpivot, calculated field). Remove any step or undo all; the original data is kept |

The data check shows rows, columns, missing values, duplicates and column types.

## 4. Field mapping
Each chart lists its fields (required/optional). Columns are suggested automatically — press
**Auto-map fields** to re-suggest. Multi-column fields (stages, levels, dimensions, sets) follow your
selection order; use **Reorder** to move items. Choose how duplicate rows are aggregated (sum, count,
distinct count, mean, median, min, max) and how missing values are handled.

## 5. Customize
* **Chart settings**: options specific to the chart (see Help → Charts for every option).
* **Colors**: 11 themes, custom HEX palette, generate a palette from a color, reverse, sequential/
  diverging scale, opacity, backgrounds, per-category colors, and **Save colors & fonts as theme**.
* **Typography**: title, subtitle, footnote, source, font family/size/color, alignment, bold/italic.
* **Layout**: size (0 width = responsive), margins, legend visibility/position, border.
* **Labels**: show/hide, size, color, content (name, value, percent, combinations), minimum value,
  truncation, number format and decimals.
* **Interactivity**: tooltips, hover highlighting, drag mode, transition duration, Highlight.

## 6. Save, reopen, share
**Save** stores the project privately for your Snowflake user. Choose *configuration only* to avoid
storing data (samples and Snowflake tables reload automatically). **My projects** lets you search,
edit, rename, duplicate, export the configuration, import JSON/ZIP projects and delete (with
confirmation).

## 7. Export
Pick a preset (PowerPoint 16:9, report, letter, square social, high-resolution) or custom size,
scale, background/transparency, and whether to include title, legend and footnotes. Formats: PNG,
JPEG, SVG, PDF (when available), interactive HTML, CSV, Excel, JSON configuration and a ZIP package
(data included only if you tick the authorization box).
