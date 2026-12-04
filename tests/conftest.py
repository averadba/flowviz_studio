import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FLOWVIZ_OFFLINE", "1")

import pytest  # noqa: E402

from flowviz import mapping as M, registry, samples, style as S  # noqa: E402
from flowviz.engine import ChartConfig  # noqa: E402


def sample_config(sample_id: str, **style) -> tuple[ChartConfig, "pd.DataFrame"]:  # noqa: F821
    smp = samples.SAMPLES_BY_ID[sample_id]
    spec = registry.get(smp.chart)
    df = samples.load(sample_id)
    cfg = ChartConfig(smp.chart, M.suggest_mapping(spec, df) | (smp.mapping or {}), spec.defaults() | (smp.options or {}), S.default_style() | style)
    return cfg, df


@pytest.fixture
def local_store_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOWVIZ_LOCAL_STORE", str(tmp_path))
    return tmp_path
