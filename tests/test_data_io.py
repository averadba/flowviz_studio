import io
import json

import numpy as np
import pandas as pd
import pytest

from flowviz import data_io
from flowviz.data_io import DataError


def test_csv_with_semicolon_and_header_detection():
    df = data_io.load_file("x.csv", b"from;to;amount\nA;B;1,200\nB;C;30\n")
    assert list(df.columns) == ["from", "to", "amount"]
    assert df["amount"].tolist() == [1200, 30]


def test_csv_without_header():
    df = data_io.load_file("x.csv", b"1,2,3\n4,5,6\n", header=False)
    assert df.shape == (2, 3) and list(df.columns) == ["column_1", "column_2", "column_3"]


def test_tsv_and_explicit_delimiter():
    df = data_io.load_file("x.tsv", b"a\tb\n1\t2\n")
    assert df.shape == (1, 2)
    df2 = data_io.load_file("x.txt", b"a|b\n1|2\n", delimiter="|")
    assert list(df2.columns) == ["a", "b"]


def test_excel_sheets_and_load():
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame({"a": [1, 2]}).to_excel(xw, sheet_name="First", index=False)
        pd.DataFrame({"x": ["p"], "y": [3.5]}).to_excel(xw, sheet_name="Second", index=False)
    raw = buf.getvalue()
    assert data_io.excel_sheets(raw) == ["First", "Second"]
    df = data_io.load_file("b.xlsx", raw, sheet="Second")
    assert list(df.columns) == ["x", "y"] and df["y"].iloc[0] == 3.5


def test_json_records_and_wrapped():
    a = data_io.load_file("a.json", json.dumps([{"s": "a", "v": 1}]).encode())
    b = data_io.load_file("b.json", json.dumps({"data": [{"s": "a", "v": 1}]}).encode())
    assert a.equals(b)


def test_parquet_roundtrip():
    src = pd.DataFrame({"a": ["x", "y"], "b": [1.5, 2.5]})
    buf = io.BytesIO()
    src.to_parquet(buf)
    assert data_io.load_file("p.parquet", buf.getvalue()).equals(src)


def test_unsupported_and_invalid_files():
    with pytest.raises(DataError):
        data_io.load_file("evil.exe", b"MZ")
    with pytest.raises(DataError):
        data_io.load_file("fake.xlsx", b"not a zip file")
    with pytest.raises(DataError):
        data_io.load_file("bad.json", b"{not json")


def test_size_limit(monkeypatch):
    monkeypatch.setattr(data_io, "MAX_UPLOAD_MB", 0)
    with pytest.raises(DataError):
        data_io.load_file("x.csv", b"a,b\n1,2\n")


def test_row_limit(monkeypatch):
    monkeypatch.setattr(data_io, "MAX_ROWS", 5)
    with pytest.raises(DataError):
        data_io.sanitize_frame(pd.DataFrame({"a": range(10)}))


def test_type_inference_and_profile():
    df = data_io.sanitize_frame(pd.DataFrame({"d": ["2024-01-01", "2024-02-01", None], "n": ["1", "2", "x"], "t": ["a", "a", "a"]}))
    assert data_io.column_kind(df["d"]) == "date"
    assert data_io.column_kind(df["n"]) == "categorical"  # 'x' prevents numeric inference
    dup = pd.DataFrame({"a": [1, 1, 2], "b": [None, None, 3]})
    p = data_io.profile(dup)
    assert p.duplicates == 1 and p.missing == {"b": 2} and p.issues


def test_duplicate_and_blank_column_names_are_fixed():
    df = data_io.sanitize_frame(pd.DataFrame([[1, 2, 3]], columns=["a", "a", " "]))
    assert list(df.columns) == ["a", "a_1", "column_3"]


def test_records_roundtrip_preserves_types():
    df = pd.DataFrame({"d": pd.to_datetime(["2024-01-01", "2024-05-01"]), "v": [1.5, np.nan], "s": ["x", None]})
    back = data_io.from_records(json.loads(json.dumps(data_io.to_records(df))))
    assert data_io.column_kind(back["d"]) == "date" and back["v"].isna().iloc[1] and pd.isna(back["s"].iloc[1])


def test_set_dtype():
    df = pd.DataFrame({"x": ["1", "two", "3"], "b": ["yes", "no", None]})
    assert data_io.set_dtype(df, "x", "numeric")["x"].isna().sum() == 1
    assert data_io.set_dtype(df, "b", "boolean")["b"].tolist()[:2] == [True, False]
