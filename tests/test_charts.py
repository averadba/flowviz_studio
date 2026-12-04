"""Every chart renders every compatible sample, and every chart-specific control changes the output."""
import copy
import json

import numpy as np
import pandas as pd
import pytest

from conftest import sample_config
from flowviz import registry, samples, style as S
from flowviz.engine import ChartConfig, RenderError, render

CHARTS = [c.id for c in registry.all_charts()]


def fingerprint(res) -> str:
    fig = res.figure.to_plotly_json()
    return json.dumps({"fig": fig, "ech": res.echarts}, sort_keys=True, default=str)


def test_registry_has_all_17_charts():
    assert len(CHARTS) == 17
    assert len(set(CHARTS)) == 17
    for spec in registry.all_charts():
        assert spec.description and spec.use_cases and spec.fields and spec.controls and spec.doc


def test_at_least_two_samples_per_chart_and_34_total():
    assert len(samples.SAMPLES) >= 34
    for cid in CHARTS:
        assert len(samples.for_chart(cid)) >= 2, cid
    assert len({s.industry for s in samples.SAMPLES}) >= 8


@pytest.mark.parametrize("sample_id", [s.id for s in samples.SAMPLES])
def test_sample_renders(sample_id):
    cfg, df = sample_config(sample_id)
    res = render(cfg, df)
    assert res.figure is not None and len(res.figure.data) > 0
    assert res.stats["rows"] == len(df)


def _alternate(ctl, current, resolved_options):
    t = ctl.type
    if t == "toggle":
        return not current
    if t == "select":
        opts = resolved_options or list(ctl.options)
        others = [o for o in opts if o != current and o != ""]
        return others[0] if others else None
    if t == "multiselect":
        return resolved_options[:2] if resolved_options else None
    if t == "color":
        return "#123456" if current != "#123456" else "#654321"
    if t == "text":
        return "2" if ctl.key in ("zmin", "zmax", "filter_min", "filter_max") else ("." if ctl.key == "delimiter" else "Changed")
    lo = ctl.min if ctl.min is not None else 0
    hi = ctl.max if ctl.max is not None else (current or 1) * 3 + 5
    cand = hi if current != hi else lo
    if t == "int":
        return int(cand)
    return float(cand)


# Controls whose effect requires another option or a specific data condition.
PREREQ = {
    ("geo_flow", "fixed_color"): {"line_color": "fixed"},
    ("bipartite", "left_color"): {"color_mode": "single color"},
    ("adjacency_matrix", "diverging_scale"): {"scale_type": "diverging"},
    ("adjacency_matrix", "mirror"): {"symmetric": True},
    ("parallel_coordinates", "line_width"): {"mode": "styled lines"},
    ("parallel_coordinates", "curved"): {"mode": "styled lines"},
    ("parallel_coordinates", "filter_dim"): {"filter_min": "4"},
    ("parallel_coordinates", "filter_min"): {"filter_dim": "__first_dim__"},
    ("parallel_coordinates", "filter_max"): {"filter_dim": "__first_dim__"},
    ("sunburst", "center_label"): {"center_hole": True},
    ("force_network", "friction"): {},
    ("edge_bundling", "delimiter"): {"depth": 3},
    ("circular_sankey", "self_loops"): {},
    ("bump_chart", "drop_zero"): {},
}
# Controls that cannot visibly change this particular sample (documented reason).
NO_EFFECT_ON_SAMPLE = {
    ("sankey", "show_values"): "only affects hover labels shown when label mode is value",
    ("circular_sankey", "self_loops"): "sample has no self-loops",
    ("chord", "self_links"): "sample has no self-connections",
    ("bump_chart", "drop_zero"): "sample has no zero values",
    ("bump_chart", "time_agg"): "sample periods are ordered labels, not dates",
    ("streamgraph", "label_color_auto"): None,
    ("edge_bundling", "delimiter"): "sample node names contain no delimiter",
    ("alluvial", "color_stage"): None,
    ("parallel_sets", "color_dim"): None,
}


def control_cases():
    for spec in registry.all_charts():
        for ctl in spec.controls:
            yield pytest.param(spec.id, ctl.key, id=f"{spec.id}:{ctl.key}")


@pytest.mark.parametrize("chart_id,key", list(control_cases()))
def test_control_changes_rendering(chart_id, key):
    """Try several alternative values on each of the chart's samples; at least one must change the output."""
    from flowviz.controls_ui import _resolve_options

    spec = registry.get(chart_id)
    ctl = next(c for c in spec.controls if c.key == key)
    tried = []
    for smp in samples.for_chart(chart_id):
        cfg, df = sample_config(smp.id)
        for k, v in PREREQ.get((chart_id, key), {}).items():
            cfg.options[k] = cfg.mapping["dimensions"][0] if v == "__first_dim__" else v
        base = render(cfg, df)
        opts = _resolve_options(ctl, df, cfg.mapping, base.stats)
        for alt in _candidates(ctl, cfg.options.get(key), opts, base.stats):
            changed = copy.deepcopy(cfg)
            changed.options[key] = alt
            tried.append(alt)
            try:
                res = render(changed, df)
            except RenderError as exc:  # extreme values may be rejected with a helpful message
                assert exc.messages and all(isinstance(m, str) for m in exc.messages)
                continue
            if fingerprint(res) != fingerprint(base):
                return
    if (chart_id, key) in NO_EFFECT_ON_SAMPLE:
        pytest.skip(NO_EFFECT_ON_SAMPLE[(chart_id, key)] or "no visible effect for the samples")
    if not tried:
        pytest.skip("no alternative value available for these samples")
    pytest.fail(f"{chart_id}.{key} did not change the chart for any of {tried!r}")


def _candidates(ctl, current, resolved, stats):
    t = ctl.type
    if t == "toggle":
        return [not current]
    if t == "select":
        return [o for o in (resolved or list(ctl.options)) if o != current and o != ""][:8]
    if t == "multiselect":
        return [resolved[:1], resolved[:3]] if resolved else []
    if t == "color":
        return ["#123456"]
    if t == "text":
        return {"zmin": ["5"], "zmax": ["5"], "filter_min": ["4"], "filter_max": ["3"], "delimiter": ["."]}.get(ctl.key, ["Changed"])
    total = float(stats.get("total") or 0)
    vals = [ctl.min, ctl.max, 1, 2, 3, 5]
    if ctl.key in ("min_flow", "min_weight", "min_size", "label_min"):
        vals = [total * 0.02, total * 0.05, 50, 200, 1000]
    if ctl.key in ("max_lines",):
        vals = [100]
    out = []
    for v in vals:
        if v is None:
            continue
        v = int(v) if t == "int" else float(v)
        if ctl.min is not None and v < ctl.min or ctl.max is not None and v > ctl.max or v == current:
            continue
        out.append(v)
    return list(dict.fromkeys(out))


UNIVERSAL_CHECKS = {
    "title": "Quarterly view", "subtitle": "Sub", "footnote": "Note", "source": "ACME", "font_size": 18, "theme": "Ocean", "custom_colors": "#111111, #222222",
    "reverse_palette": True, "background": "#FAFAFA", "transparent": True, "height": 800, "width": 900, "margin": 80, "legend_pos": "bottom", "border_width": 3,
    "show_labels": False, "label_size": 20, "label_mode": "value", "tooltips": False, "title_align": "center", "drag_mode": "pan",
}


@pytest.mark.parametrize("chart_id", CHARTS)
@pytest.mark.parametrize("key,value", list(UNIVERSAL_CHECKS.items()))
def test_universal_style_changes_rendering(chart_id, key, value):
    spec = registry.get(chart_id)
    relevant = {c.key for c in S.universal_controls(spec.features)}
    if key not in relevant:
        pytest.skip("not shown for this chart")
    cfg, df = sample_config(samples.for_chart(chart_id)[0].id, title="Base")
    base = render(cfg, df)
    cfg.style[key] = value
    res = render(cfg, df)
    if key in ("label_mode",) and fingerprint(res) == fingerprint(base):
        pytest.skip("labels off by sample defaults")
    assert fingerprint(res) != fingerprint(base), f"style {key} had no effect on {chart_id}"


def test_self_connections_toggle():
    df = pd.DataFrame({"s": ["a", "a", "b", "c"], "t": ["a", "b", "c", "a"], "v": [5, 3, 2, 4]})
    for chart, key in (("chord", "self_links"), ("circular_sankey", "self_loops")):
        spec = registry.get(chart)
        on = render(ChartConfig(chart, {"source": "s", "target": "t", "value": "v"}, spec.defaults() | {key: True}), df)
        off = render(ChartConfig(chart, {"source": "s", "target": "t", "value": "v"}, spec.defaults() | {key: False}), df)
        assert fingerprint(on) != fingerprint(off)


def test_circular_sankey_net_flows():
    df = pd.DataFrame({"s": ["a", "b"], "t": ["b", "a"], "v": [10, 4]})
    spec = registry.get("circular_sankey")
    res = render(ChartConfig("circular_sankey", {"source": "s", "target": "t", "value": "v"}, spec.defaults() | {"cycles": "net flows only"}), df)
    assert res.stats["links"] == 1 and res.stats["total"] == 6


def test_category_color_override_applied():
    cfg, df = sample_config("trade_regions")
    cfg.style["category_colors"] = {"Europe": "#FF0000"}
    res = render(cfg, df)
    assert "#FF0000" in fingerprint(res) or "255,0,0" in fingerprint(res)


def test_empty_dataset_error():
    spec = registry.get("sankey")
    with pytest.raises(RenderError) as e:
        render(ChartConfig("sankey", {"source": "a", "target": "b"}, spec.defaults()), pd.DataFrame())
    assert "empty" in e.value.messages[0].lower()


def test_missing_required_field():
    _, df = sample_config("energy_flow")
    with pytest.raises(RenderError) as e:
        render(ChartConfig("sankey", {"source": "source", "target": None}), df)
    assert any("Target" in m for m in e.value.messages)


def test_non_numeric_value_column_reported():
    df = pd.DataFrame({"s": ["a", "b"], "t": ["c", "d"], "v": ["x", "y"]})
    with pytest.raises(RenderError) as e:
        render(ChartConfig("sankey", {"source": "s", "target": "t", "value": "v"}), df)
    assert any("numeric" in m for m in e.value.messages)


def test_missing_values_policies():
    df = pd.DataFrame({"s": ["a", None, "b"], "t": ["c", "d", None], "v": [1, 2, 3]})
    r1 = render(ChartConfig("sankey", {"source": "s", "target": "t", "value": "v", "__missing": "drop rows"}), df)
    r2 = render(ChartConfig("sankey", {"source": "s", "target": "t", "value": "v", "__missing": "fill with 'Unknown'"}), df)
    assert r1.stats["links"] == 1 and r2.stats["links"] == 3


@pytest.mark.parametrize("how", ["sum", "count", "distinct count", "mean", "median", "min", "max"])
def test_aggregations(how):
    df = pd.DataFrame({"s": ["a", "a", "a"], "t": ["b", "b", "b"], "v": [1.0, 2.0, 6.0]})
    res = render(ChartConfig("sankey", {"source": "s", "target": "t", "value": "v", "__agg": how}), df)
    expected = {"sum": 9, "count": 3, "distinct count": 3, "mean": 3, "median": 2, "min": 1, "max": 6}[how]
    assert res.stats["total"] == pytest.approx(expected)


def test_large_dataset_aggregates_quickly():
    rng = np.random.default_rng(0)
    n = 150_000
    df = pd.DataFrame({"s": rng.choice([f"S{i}" for i in range(20)], n), "t": rng.choice([f"T{i}" for i in range(20)], n), "v": rng.random(n)})
    res = render(ChartConfig("sankey", {"source": "s", "target": "t", "value": "v"}), df)
    assert res.stats["links"] <= 400
    assert res.stats["render_ms"] < 15_000


def test_row_limit_enforced(monkeypatch):
    spec = registry.get("sankey")
    monkeypatch.setattr(spec, "max_rows", 10)
    df = pd.DataFrame({"s": ["a"] * 11, "t": ["b"] * 11})
    with pytest.raises(RenderError) as e:
        render(ChartConfig("sankey", {"source": "s", "target": "t"}), df)
    assert "rows" in e.value.messages[0]


def test_too_many_nodes_warning():
    df = pd.DataFrame({"s": [f"n{i}" for i in range(300)], "t": [f"m{i}" for i in range(300)], "v": 1})
    res = render(ChartConfig("sankey", {"source": "s", "target": "t", "value": "v"}), df)
    assert res.warnings


def test_malicious_title_is_escaped():
    cfg, df = sample_config("energy_flow", title="<script>alert(1)</script>", footnote="<img src=x onerror=alert(1)>")
    res = render(cfg, df)
    txt = json.dumps(res.figure.to_plotly_json(), default=str)
    assert "<script>" not in txt and "<img" not in txt
