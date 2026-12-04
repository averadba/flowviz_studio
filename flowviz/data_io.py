"""File ingestion, type inference and dataset profiling."""
from __future__ import annotations

import io
import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

MAX_UPLOAD_MB = 50
MAX_ROWS = 200_000
MAX_COLS = 200
SUPPORTED = ("csv", "tsv", "txt", "xlsx", "json", "parquet")


class DataError(ValueError):
    """User-facing data problem."""


@dataclass
class Profile:
    rows: int
    cols: int
    dtypes: dict
    missing: dict
    duplicates: int
    issues: list[str] = field(default_factory=list)

    @property
    def missing_total(self) -> int:
        return int(sum(self.missing.values()))


def excel_sheets(data: bytes) -> list[str]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    return list(wb.sheetnames)


def detect_header(sample: pd.DataFrame) -> bool:
    """Heuristic: first row looks like a header if it is all strings and a later row has numbers."""
    if sample.empty or len(sample) < 2:
        return True
    first = sample.iloc[0]
    if not all(isinstance(v, str) for v in first if pd.notna(v)):
        return False
    rest = sample.iloc[1:].apply(pd.to_numeric, errors="coerce")
    return bool(rest.notna().any().any()) or first.nunique() == len(first)


def sniff_delimiter(text: str) -> str:
    head = "\n".join(text.splitlines()[:20])
    counts = {d: head.count(d) for d in (",", "\t", ";", "|")}
    return max(counts, key=counts.get) if any(counts.values()) else ","


def load_file(name: str, data: bytes, *, sheet: str | None = None, delimiter: str | None = None, header: bool | None = None) -> pd.DataFrame:
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise DataError(f"File is larger than {MAX_UPLOAD_MB} MB.")
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in SUPPORTED:
        raise DataError(f"Unsupported file type '.{ext}'. Use CSV, TSV, Excel (.xlsx), JSON or Parquet.")
    try:
        if ext in ("csv", "tsv", "txt"):
            text = _decode(data)
            sep = delimiter or ("\t" if ext == "tsv" else sniff_delimiter(text))
            if header is None:
                probe = pd.read_csv(io.StringIO(text), sep=sep, header=None, nrows=10, dtype=str, engine="python")
                header = detect_header(probe)
            df = pd.read_csv(io.StringIO(text), sep=sep, header=0 if header else None, engine="python", nrows=MAX_ROWS + 1)
        elif ext == "xlsx":
            if data[:2] != b"PK":
                raise DataError("This file is not a valid .xlsx workbook.")
            raw = pd.read_excel(io.BytesIO(data), sheet_name=sheet or 0, header=None, engine="openpyxl", nrows=MAX_ROWS + 2)
            if header is None:
                header = detect_header(raw.head(10).astype(object).where(raw.head(10).notna(), None))
            if header:
                df = raw.iloc[1:].reset_index(drop=True)
                df.columns = [str(c) if pd.notna(c) else f"column_{i + 1}" for i, c in enumerate(raw.iloc[0])]
                df = df.infer_objects()
            else:
                df = raw
        elif ext == "json":
            obj = json.loads(_decode(data))
            if isinstance(obj, dict):
                obj = obj.get("data", obj.get("records", obj))
            df = pd.json_normalize(obj) if isinstance(obj, list) else pd.DataFrame(obj)
        else:  # parquet
            df = pd.read_parquet(io.BytesIO(data))
    except DataError:
        raise
    except Exception as exc:  # parsing errors from pandas/openpyxl
        raise DataError(f"Could not read the file: {type(exc).__name__}: {str(exc)[:200]}") from exc
    return sanitize_frame(df)


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise DataError("Unable to decode the file text encoding.")


def sanitize_frame(df: pd.DataFrame) -> pd.DataFrame:
    if len(df) > MAX_ROWS:
        raise DataError(f"Dataset has more than {MAX_ROWS:,} rows. Filter or aggregate it first.")
    if df.shape[1] > MAX_COLS:
        raise DataError(f"Dataset has more than {MAX_COLS} columns.")
    df = df.copy()
    cols, seen = [], {}
    for i, c in enumerate(df.columns):
        generic = isinstance(c, (int, np.integer)) or not str(c).strip() or str(c).startswith("Unnamed:")
        name = f"column_{i + 1}" if generic else str(c).strip()
        name = name[:120]
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        cols.append(name)
    df.columns = cols
    df = df.dropna(how="all")
    return infer_types(df).reset_index(drop=True)


def infer_types(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in out.columns:
        s = out[c]
        if s.dtype == object or pd.api.types.is_string_dtype(s):
            nonnull = s.dropna()
            if nonnull.empty:
                continue
            as_num = pd.to_numeric(nonnull.astype(str).str.replace(",", "", regex=False).str.strip(), errors="coerce")
            if as_num.notna().mean() >= 0.95:
                out[c] = pd.to_numeric(s.astype(str).str.replace(",", "", regex=False).str.strip(), errors="coerce").where(s.notna())
                continue
            if nonnull.astype(str).str.match(r"^\d{4}-\d{2}(-\d{2})?([ T].*)?$").mean() >= 0.95:
                out[c] = pd.to_datetime(s, errors="coerce")
    return out


def column_kind(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "categorical"
    if pd.api.types.is_numeric_dtype(s):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    return "categorical"


def profile(df: pd.DataFrame) -> Profile:
    missing = {c: int(n) for c, n in df.isna().sum().items() if n}
    try:
        dups = int(df.duplicated().sum())
    except TypeError:  # unhashable cells (e.g. nested JSON)
        dups = 0
    issues = []
    if df.empty:
        issues.append("The dataset has no rows.")
    if missing:
        issues.append(f"{sum(missing.values()):,} missing values in {len(missing)} column(s).")
    if dups:
        issues.append(f"{dups:,} duplicate row(s).")
    return Profile(len(df), df.shape[1], {c: column_kind(df[c]) for c in df.columns}, missing, dups, issues)


def set_dtype(df: pd.DataFrame, col: str, kind: str) -> pd.DataFrame:
    out = df.copy()
    if kind == "numeric":
        out[col] = pd.to_numeric(out[col], errors="coerce")
    elif kind == "date":
        out[col] = pd.to_datetime(out[col], errors="coerce")
    elif kind == "text":
        out[col] = out[col].astype("string")
    elif kind == "boolean":
        out[col] = out[col].map(lambda v: str(v).strip().lower() in {"1", "true", "yes", "y", "t"} if pd.notna(v) else np.nan)
    return out


def to_records(df: pd.DataFrame) -> dict:
    """JSON-safe serialization keeping dtypes, used for project storage."""
    kinds = {c: column_kind(df[c]) for c in df.columns}
    safe = df.copy()
    for c, k in kinds.items():
        if k == "date":
            safe[c] = safe[c].dt.strftime("%Y-%m-%dT%H:%M:%S")
    safe = safe.astype(object).where(safe.notna(), None)
    return {"columns": list(df.columns), "kinds": kinds, "rows": safe.values.tolist()}


def from_records(obj: dict) -> pd.DataFrame:
    df = pd.DataFrame(obj.get("rows", []), columns=obj.get("columns", []))
    for c, k in (obj.get("kinds") or {}).items():
        if c in df:
            df = set_dtype(df, c, k) if k in ("numeric", "date") else df
    return df
