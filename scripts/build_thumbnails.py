"""Generate Chart Gallery thumbnails from the built-in sample datasets.

Run locally (requires kaleido):  python scripts/build_thumbnails.py
Output: flowviz/assets/thumbs/<chart_id>.png — shipped with the app, so the gallery does not
depend on server-side image rendering being available in the hosted runtime.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import plotly.io as pio  # noqa: E402

from flowviz import mapping as M, registry, samples, style as S  # noqa: E402
from flowviz.engine import ChartConfig, render  # noqa: E402

OUT = ROOT / "flowviz" / "assets" / "thumbs"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for spec in registry.all_charts():
        smp = samples.for_chart(spec.id)[0]
        df = samples.load(smp.id)
        mp = M.suggest_mapping(spec, df) | (smp.mapping or {})
        style = S.default_style() | {"show_labels": False, "legend_show": False, "margin": 6, "height": 300, "width": 480, "tooltips": False, "axis_visible": False, "show_grid": False}
        opts = spec.defaults() | (smp.options or {})
        if spec.id == "sankey":
            style["show_labels"] = False
        res = render(ChartConfig(spec.id, mp, opts, style), df)
        res.figure.update_layout(showlegend=False)
        pio.write_image(res.figure, OUT / f"{spec.id}.png", width=480, height=300, scale=1)
        print("wrote", spec.id)


if __name__ == "__main__":
    main()
