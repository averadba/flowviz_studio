"""Browse and query the viewer's own Snowflake tables with their own (caller's) permissions."""
from __future__ import annotations

import pandas as pd

from flowviz import sf

FILTER_OPS = {"=": "=", "!=": "<>", ">": ">", ">=": ">=", "<": "<", "<=": "<=", "contains": "ILIKE", "is null": "IS NULL", "is not null": "IS NOT NULL"}
MAX_LIMIT = 200_000


def _names(df: pd.DataFrame | None, col: str = "name") -> list[str]:
    if df is None or df.empty:
        return []
    c = next((x for x in df.columns if x.lower() == col), None)
    return sorted(df[c].astype(str).tolist()) if c else []


def databases() -> list[str]:
    return _names(sf.run("SHOW TERSE DATABASES", kind="caller"))


def schemas(db: str) -> list[str]:
    _member(db, databases())
    return [s for s in _names(sf.run(f"SHOW TERSE SCHEMAS IN DATABASE {sf.quote_ident(db)}", kind="caller")) if s != "INFORMATION_SCHEMA"]


def tables(db: str, schema: str) -> list[str]:
    _member(schema, schemas(db))
    loc = f"{sf.quote_ident(db)}.{sf.quote_ident(schema)}"
    t = _names(sf.run(f"SHOW TERSE TABLES IN SCHEMA {loc}", kind="caller"))
    v = _names(sf.run(f"SHOW TERSE VIEWS IN SCHEMA {loc}", kind="caller"))
    return sorted(set(t) | set(v))


def columns(db: str, schema: str, table: str) -> list[str]:
    df = sf.run(f"DESCRIBE TABLE {fqn(db, schema, table)}", kind="caller")
    return _names(df)  if df is not None else []


def fqn(db: str, schema: str, table: str) -> str:
    return ".".join(sf.quote_ident(x) for x in (db, schema, table))


def _member(value: str, allowed: list[str]) -> None:
    if value not in allowed:
        raise PermissionError(f"'{value}' is not available to your role.")


def build_query(db: str, schema: str, table: str, cols: list[str], filters: list[dict], limit: int, available_cols: list[str]) -> tuple[str, list]:
    """Build a SELECT with quoted identifiers and bound filter values (no string interpolation of values)."""
    for c in cols:
        _member(c, available_cols)
    select = ", ".join(sf.quote_ident(c) for c in cols) if cols else "*"
    where, params = [], []
    for f in filters or []:
        _member(f["column"], available_cols)
        op = FILTER_OPS.get(f["op"])
        if op is None:
            raise ValueError("Unsupported filter operator.")
        col = sf.quote_ident(f["column"])
        if op in ("IS NULL", "IS NOT NULL"):
            where.append(f"{col} {op}")
        elif op == "ILIKE":
            where.append(f"{col}::STRING ILIKE %s")
            params.append(f"%{f.get('value', '')}%")
        else:
            where.append(f"{col} {op} %s")
            params.append(f.get("value"))
    lim = max(1, min(int(limit), MAX_LIMIT))
    sql = f"SELECT {select} FROM {fqn(db, schema, table)}" + (f" WHERE {' AND '.join(where)}" if where else "") + f" LIMIT {lim}"
    return sql, params


def fetch(ref: dict) -> pd.DataFrame:
    """Re-run a saved Snowflake data reference using the current viewer's permissions."""
    cols_avail = columns(ref["database"], ref["schema"], ref["table"])
    sql, params = build_query(ref["database"], ref["schema"], ref["table"], ref.get("columns") or [], ref.get("filters") or [], ref.get("limit") or 10_000, cols_avail)
    df = sf.run(sql, params, kind="caller")
    return df
