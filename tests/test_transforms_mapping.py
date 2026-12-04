import pandas as pd
import pytest

from flowviz import registry, samples, transforms as T
from flowviz.data_io import DataError
from flowviz.mapping import suggest_mapping, validate

DF = pd.DataFrame({"cat": ["a", "b", "c", "d", "a"], "grp": ["x", "x", "y", "y", "y"], "v": [10.0, 20.0, None, 40.0, 5.0], "w": [1, 2, 3, 4, 5]})


@pytest.mark.parametrize("step,check", [
    ({"op": "filter", "column": "v", "operator": ">", "value": "15"}, lambda d: len(d) == 2),
    ({"op": "filter", "column": "cat", "operator": "in list", "value": "a, b"}, lambda d: len(d) == 3),
    ({"op": "filter", "column": "v", "operator": "is missing"}, lambda d: len(d) == 1),
    ({"op": "filter", "column": "cat", "operator": "contains", "value": "A"}, lambda d: len(d) == 2),
    ({"op": "sort", "column": "w", "ascending": False}, lambda d: d["w"].iloc[0] == 5),
    ({"op": "rename", "column": "v", "new": "value"}, lambda d: "value" in d and "v" not in d),
    ({"op": "drop", "columns": ["w"]}, lambda d: "w" not in d),
    ({"op": "dtype", "column": "w", "kind": "text"}, lambda d: not pd.api.types.is_numeric_dtype(d["w"])),
    ({"op": "dedupe", "columns": ["cat"]}, lambda d: len(d) == 4),
    ({"op": "missing", "columns": ["v"], "method": "fill value", "value": "0"}, lambda d: d["v"].isna().sum() == 0),
    ({"op": "missing", "columns": ["v"], "method": "fill mean"}, lambda d: d["v"].iloc[2] == pytest.approx(18.75)),
    ({"op": "missing", "columns": None, "method": "drop rows"}, lambda d: len(d) == 4),
    ({"op": "aggregate", "by": ["grp"], "value": "w", "how": "sum"}, lambda d: dict(zip(d["grp"], d["w"])) == {"x": 3, "y": 12}),
    ({"op": "aggregate", "by": ["grp"], "value": None, "how": "count", "name": "n"}, lambda d: d["n"].sum() == 5),
    ({"op": "group", "column": "cat", "mapping": {"a": "AB", "b": "AB"}}, lambda d: (d["cat"] == "AB").sum() == 3),
    ({"op": "other", "column": "cat", "value": "w", "keep": 2, "label": "Rest"}, lambda d: set(d["cat"]) == {"a", "d", "Rest"}),
    ({"op": "topn", "column": "cat", "value": "w", "n": 1}, lambda d: set(d["cat"]) == {"a"}),
    ({"op": "threshold", "column": "w", "min": 3}, lambda d: len(d) == 3),
    ({"op": "normalize", "column": "w", "method": "min-max"}, lambda d: d["w"].min() == 0 and d["w"].max() == 1),
    ({"op": "normalize", "column": "w", "method": "z-score"}, lambda d: abs(d["w"].mean()) < 1e-9),
    ({"op": "percent", "column": "w", "by": "grp", "name": "pct"}, lambda d: d.groupby("grp")["pct"].sum().round(6).eq(100).all()),
    ({"op": "pivot", "index": "grp", "columns": "cat", "values": "w", "how": "sum"}, lambda d: list(d.columns) == ["grp", "a", "b", "c", "d"]),
    ({"op": "unpivot", "id_vars": ["cat"], "value_vars": ["v", "w"], "var_name": "metric", "value_name": "x"}, lambda d: len(d) == 10 and "metric" in d),
    ({"op": "calc", "name": "ratio", "expr": "[w] * 2 + 1"}, lambda d: d["ratio"].tolist() == [3, 5, 7, 9, 11]),
    ({"op": "calc", "name": "lab", "expr": "if([w] >= 3, 'hi', 'lo')"}, lambda d: d["lab"].tolist() == ["lo", "lo", "hi", "hi", "hi"]),
    ({"op": "calc", "name": "u", "expr": "concat(upper([cat]), '-', [grp])"}, lambda d: d["u"].iloc[0] == "A-x"),
])
def test_transform_step(step, check):
    out = T.apply_pipeline(DF, [step])
    assert check(out)


def test_pipeline_is_non_destructive():
    original = DF.copy()
    T.apply_pipeline(DF, [{"op": "drop", "columns": ["v"]}, {"op": "sort", "column": "w"}])
    assert DF.equals(original)


def test_pipeline_error_names_step():
    with pytest.raises(DataError) as e:
        T.apply_pipeline(DF, [{"op": "sort", "column": "w"}, {"op": "rename", "column": "nope", "new": "x"}])
    assert "nope" in str(e.value)


@pytest.mark.parametrize("expr", [
    "__import__('os').system('echo hi')",
    "[w].__class__",
    "(lambda x: x)(1)",
    "open('x')",
    "[w][0]",
    "exec('1')",
    "globals()",
    "x" * 400,
    "[missing_col] + 1",
    "w + 1",
])
def test_unsafe_or_invalid_expressions_rejected(expr):
    with pytest.raises(DataError):
        T.evaluate(expr, DF)


def test_suggest_mapping_uses_names_not_fixed_columns():
    spec = registry.get("sankey")
    df = pd.DataFrame({"Origin Dept": ["a"], "Destination Dept": ["b"], "Headcount": [3]})
    m = suggest_mapping(spec, df)
    assert m["source"] == "Origin Dept" and m["target"] == "Destination Dept" and m["value"] == "Headcount"


@pytest.mark.parametrize("chart_id", [c.id for c in registry.all_charts()])
def test_auto_mapping_valid_for_primary_sample(chart_id):
    spec = registry.get(chart_id)
    smp = samples.for_chart(chart_id)[0]
    df = samples.load(smp.id)
    assert validate(spec, df, suggest_mapping(spec, df) | (smp.mapping or {})) == []
