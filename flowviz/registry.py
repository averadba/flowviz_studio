"""Chart registry: metadata, field specs, control specs and renderers for every chart.

Adding a chart = create a ChartSpec and call ``register(spec)`` from a module in
``flowviz.charts``. The UI, validation, tests and exports are driven from this registry.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

CATEGORIES = {
    "flow": "Flow & transition",
    "network": "Network & relationship",
    "hierarchy": "Hierarchical & multidimensional",
    "temporal": "Temporal",
}

# Field kinds: which dtypes a mapped column may have.
ANY, NUMERIC, CATEGORICAL, DATE = "any", "numeric", "categorical", "date"


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    kind: str = ANY
    required: bool = True
    multi: bool = False  # maps to a list of columns
    min_count: int = 1  # for multi fields
    help: str = ""
    hints: tuple[str, ...] = ()  # name fragments used for auto-mapping


@dataclass(frozen=True)
class Control:
    """A chart-specific (or universal) option rendered generically by the UI."""

    key: str
    label: str
    type: str  # slider | int | float | select | toggle | color | text | multiselect
    default: Any
    section: str = "Advanced Settings"
    options: tuple = ()
    min: float | None = None
    max: float | None = None
    step: float | None = None
    help: str = ""


@dataclass
class RenderResult:
    figure: Any  # plotly Figure (always present; used for exports)
    echarts: dict | None = None  # optional interactive ECharts option (preferred on canvas)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


@dataclass
class ChartSpec:
    id: str
    name: str
    category: str
    icon: str
    description: str
    use_cases: tuple[str, ...]
    fields: tuple[FieldSpec, ...]
    controls: tuple[Control, ...]
    render: Callable[..., RenderResult]
    features: frozenset = frozenset({"legend", "labels", "tooltips"})
    max_rows: int = 200_000  # charts aggregate before drawing; per-row charts sample (see max_lines)
    max_nodes: int = 400
    engine: str = "Plotly"
    doc: str = ""
    aggregation: bool = True  # whether "value" aggregation applies

    def defaults(self) -> dict:
        return {c.key: c.default for c in self.controls}

    def field(self, key: str) -> FieldSpec:
        return next(f for f in self.fields if f.key == key)


_REGISTRY: dict[str, ChartSpec] = {}


def register(spec: ChartSpec) -> ChartSpec:
    if spec.id in _REGISTRY:
        raise ValueError(f"Duplicate chart id {spec.id}")
    if spec.category not in CATEGORIES:
        raise ValueError(f"Unknown category {spec.category}")
    _REGISTRY[spec.id] = spec
    return spec


def get(chart_id: str) -> ChartSpec:
    _ensure_loaded()
    return _REGISTRY[chart_id]


def all_charts() -> list[ChartSpec]:
    _ensure_loaded()
    return list(_REGISTRY.values())


def _ensure_loaded() -> None:
    if not _REGISTRY:
        from flowviz import charts  # noqa: F401  (registers on import)
