import io
import json
import re
import zipfile

import pandas as pd
import pytest

from conftest import sample_config
from flowviz import export as X, snowsource
from flowviz.engine import render


@pytest.fixture(scope="module")
def fig_df():
    cfg, df = sample_config("energy_flow", title="Energy", footnote="Note")
    return render(cfg, df).figure, df


def test_html_is_standalone(fig_df):
    html = X.html_bytes(fig_df[0], "Energy <b>").decode()
    # plotly.js is inlined; no external <script src> or stylesheet is loaded
    assert "Plotly.newPlot" in html and not re.search(r"<script[^>]+src=", html) and "<link" not in html
    assert "<title>Energy &lt;b&gt;</title>" in html


def test_prepare_options(fig_df):
    fig = fig_df[0]
    f = X.prepare(fig, width=640, height=360, include_title=False, include_legend=False, include_notes=False, transparent=True)
    assert f.layout.width == 640 and f.layout.height == 360 and not f.layout.title.text
    assert f.layout.paper_bgcolor == "rgba(0,0,0,0)" and f.layout.showlegend is False
    assert not [a for a in f.layout.annotations if a.name == "__footnote"]
    assert fig.layout.title.text  # original untouched


def test_data_exports(fig_df):
    df = fig_df[1]
    assert pd.read_csv(io.BytesIO(X.csv_bytes(df))).shape == df.shape
    assert pd.read_excel(io.BytesIO(X.excel_bytes(df))).shape == df.shape


def test_zip_package_respects_data_authorization(fig_df):
    fig, df = fig_df
    proj = {"name": "E", "config": {"chart_type": "sankey"}, "data": {"columns": [], "rows": []}}
    without = zipfile.ZipFile(io.BytesIO(X.zip_package(proj, fig, df, include_data=False, image_fmt=None)))
    assert "data.csv" not in without.namelist() and json.loads(without.read("project.json"))["data"] is None
    with_data = zipfile.ZipFile(io.BytesIO(X.zip_package(proj, fig, df, include_data=True, image_fmt=None)))
    assert {"project.json", "chart.html", "data.csv", "metadata.json", "README.txt"} <= set(with_data.namelist())
    assert X.read_package("p.zip", X.zip_package(proj, fig, df, False, None))["name"] == "E"


def test_safe_filename():
    assert X.safe_filename("../../evil<>name?.png") == "....evilname.png"
    assert X.safe_filename("") == "flowviz-chart"


@pytest.mark.parametrize("fmt", X.IMAGE_FORMATS)
def test_static_images_when_available(fig_df, fmt):
    ok, why = X.static_export_available()
    if not ok:
        pytest.skip(why)
    b = X.image_bytes(X.prepare(fig_df[0], width=500, height=300), fmt)
    magic = {"png": b"\x89PNG", "jpeg": b"\xff\xd8", "svg": b"<svg", "pdf": b"%PDF"}[fmt]
    assert magic in b[:200]


def test_export_preserves_custom_appearance(fig_df):
    cfg, df = sample_config("energy_flow", theme="Sunset", title="Custom", background="#FFEEDD")
    fig = render(cfg, df).figure
    html = X.html_bytes(X.prepare(fig, width=800, height=500)).decode()
    assert "#FFEEDD" in html and "Custom" in html


def test_build_query_quotes_identifiers_and_binds_values():
    cols = ["region", 'we"ird']
    sql, params = snowsource.build_query("DB", "SCH", 'T"; DROP TABLE x; --', ["region"], [{"column": "region", "op": "=", "value": "x' OR 1=1 --"}, {"column": 'we"ird', "op": "contains", "value": "a"}], 99999999, cols)
    assert '"T""; DROP TABLE x; --"' in sql and "x' OR 1=1" not in sql
    assert params == ["x' OR 1=1 --", "%a%"] and sql.endswith(f"LIMIT {snowsource.MAX_LIMIT}")
    assert '"we""ird"::STRING ILIKE %s' in sql


def test_build_query_rejects_unknown_columns_and_ops():
    with pytest.raises(PermissionError):
        snowsource.build_query("D", "S", "T", ["secret"], [], 10, ["a"])
    with pytest.raises(ValueError):
        snowsource.build_query("D", "S", "T", ["a"], [{"column": "a", "op": "; DROP", "value": 1}], 10, ["a"])
