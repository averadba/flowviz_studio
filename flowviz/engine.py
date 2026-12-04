"""Render pipeline: dataset → transforms → validation → chart renderer → universal styling."""
from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field

import pandas as pd

from flowviz import registry, style as S
from flowviz.data_io import DataError
from flowviz.mapping import MappingError, validate
from flowviz.registry import RenderResult
from flowviz.transforms import apply_pipeline


@dataclass
class ChartConfig:
    """Everything needed to recreate a chart (minus the dataset rows)."""

    chart_type: str
    mapping: dict = field(default_factory=dict)
    options: dict = field(default_factory=dict)
    style: dict = field(default_factory=S.default_style)
    transforms: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return copy.deepcopy({"chart_type": self.chart_type, "mapping": self.mapping, "options": self.options, "style": self.style, "transforms": self.transforms})

    @classmethod
    def from_dict(cls, d: dict) -> "ChartConfig":
        spec = registry.get(d["chart_type"])
        return cls(d["chart_type"], dict(d.get("mapping") or {}), spec.defaults() | dict(d.get("options") or {}), S.default_style() | dict(d.get("style") or {}), list(d.get("transforms") or []))


class RenderError(Exception):
    def __init__(self, messages):
        self.messages = messages if isinstance(messages, list) else [str(messages)]
        super().__init__("; ".join(self.messages))


def render(cfg: ChartConfig, df: pd.DataFrame, *, transformed: bool = False) -> RenderResult:
    spec = registry.get(cfg.chart_type)
    t0 = time.perf_counter()
    try:
        data = df if transformed else apply_pipeline(df, cfg.transforms)
    except DataError as exc:
        raise RenderError([str(exc)])
    problems = validate(spec, data, cfg.mapping)
    if problems:
        raise RenderError(problems)
    if len(data) > spec.max_rows:
        raise RenderError([f"{spec.name} supports up to {spec.max_rows:,} rows; this dataset has {len(data):,}. Aggregate or filter it in Data → Transform."])
    opts = spec.defaults() | dict(cfg.options)
    st = S.default_style() | dict(cfg.style)
    st = copy.deepcopy(st)
    st["_y_positive"] = True
    try:
        result = spec.render(data, cfg.mapping, opts, st)
    except (MappingError, DataError) as exc:
        raise RenderError([str(exc)])
    if "axes" in spec.features:
        import numpy as np

        ys = [np.asarray(tr.y, dtype=float) for tr in result.figure.data if getattr(tr, "y", None) is not None and len(tr.y) and _numeric(tr.y)]
        vals = np.concatenate(ys) if ys else np.array([])
        vals = vals[np.isfinite(vals)]
        st["_y_positive"] = bool(vals.size) and float(vals.min()) > 0
    S.apply_style(result.figure, st, spec.features)
    result.stats["render_ms"] = round((time.perf_counter() - t0) * 1000)
    result.stats["rows"] = len(data)
    return result


def _numeric(values) -> bool:
    try:
        import numpy as np

        np.asarray(values, dtype=float)
        return True
    except (TypeError, ValueError):
        return False
