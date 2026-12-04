"""Non-destructive data transformation pipeline with a safe calculated-field language.

A pipeline is a JSON-serializable list of ``{"op": ..., **params}`` steps applied to the
original dataset, so every transformation can be undone and saved with a project.
"""
from __future__ import annotations

import ast
import operator
import re

import numpy as np
import pandas as pd

from flowviz.data_io import DataError, set_dtype

FILTER_OPS = ("==", "!=", ">", ">=", "<", "<=", "contains", "not contains", "is missing", "is not missing", "in list")
MAX_EXPR_LEN = 300

OPS = {
    "filter": "Filter rows",
    "sort": "Sort",
    "rename": "Rename column",
    "dtype": "Change data type",
    "dedupe": "Remove duplicates",
    "missing": "Handle missing values",
    "aggregate": "Aggregate",
    "group": "Group categories",
    "other": "Combine infrequent into Other",
    "topn": "Top N",
    "threshold": "Minimum value threshold",
    "normalize": "Normalize",
    "percent": "Convert to percentages",
    "pivot": "Pivot (long → wide)",
    "unpivot": "Unpivot (wide → long)",
    "calc": "Calculated field",
    "drop": "Delete columns",
}


def describe(step: dict) -> str:
    p = {k: v for k, v in step.items() if k != "op"}
    return f"{OPS.get(step['op'], step['op'])}: " + ", ".join(f"{k}={v}" for k, v in p.items())


def apply_pipeline(df: pd.DataFrame, steps: list[dict]) -> pd.DataFrame:
    out = df
    for i, step in enumerate(steps or []):
        try:
            out = apply_step(out, step)
        except DataError:
            raise
        except Exception as exc:
            raise DataError(f"Step {i + 1} ({OPS.get(step.get('op'), step.get('op'))}) failed: {exc}") from exc
    return out


def _need(df, *cols):
    for c in cols:
        if c not in df.columns:
            raise DataError(f"Column '{c}' does not exist.")


def apply_step(df: pd.DataFrame, s: dict) -> pd.DataFrame:
    op = s.get("op")
    if op == "filter":
        _need(df, s["column"])
        col, how, val = df[s["column"]], s["operator"], s.get("value")
        if how not in FILTER_OPS:
            raise DataError("Unsupported filter operator.")
        if how == "is missing":
            m = col.isna()
        elif how == "is not missing":
            m = col.notna()
        elif how in ("contains", "not contains"):
            m = col.astype(str).str.contains(str(val), case=False, regex=False, na=False)
            m = ~m if how == "not contains" else m
        elif how == "in list":
            items = [x.strip() for x in str(val).split(",")]
            m = col.astype(str).isin(items)
        else:
            v = _coerce_like(col, val)
            m = {"==": operator.eq, "!=": operator.ne, ">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}[how](col, v)
        return df[m.fillna(False)].reset_index(drop=True)
    if op == "sort":
        _need(df, s["column"])
        return df.sort_values(s["column"], ascending=bool(s.get("ascending", True)), kind="stable").reset_index(drop=True)
    if op == "rename":
        _need(df, s["column"])
        new = str(s["new"]).strip()[:120]
        if not new or (new in df.columns and new != s["column"]):
            raise DataError("New column name is empty or already used.")
        return df.rename(columns={s["column"]: new})
    if op == "drop":
        return df.drop(columns=[c for c in s["columns"] if c in df.columns])
    if op == "dtype":
        _need(df, s["column"])
        return set_dtype(df, s["column"], s["kind"])
    if op == "dedupe":
        subset = [c for c in s.get("columns") or [] if c in df.columns] or None
        return df.drop_duplicates(subset=subset).reset_index(drop=True)
    if op == "missing":
        cols = [c for c in (s.get("columns") or list(df.columns)) if c in df.columns]
        method = s["method"]
        out = df.copy()
        if method == "drop rows":
            return out.dropna(subset=cols).reset_index(drop=True)
        for c in cols:
            if method == "fill value":
                out[c] = out[c].fillna(_coerce_like(out[c], s.get("value", "")))
            elif method == "fill mean" and pd.api.types.is_numeric_dtype(out[c]):
                out[c] = out[c].fillna(out[c].mean())
            elif method == "fill median" and pd.api.types.is_numeric_dtype(out[c]):
                out[c] = out[c].fillna(out[c].median())
            elif method == "forward fill":
                out[c] = out[c].ffill()
        return out
    if op == "aggregate":
        from flowviz.mapping import aggregate

        _need(df, *s["by"])
        value = s.get("value") or None
        if value:
            _need(df, value)
        return aggregate(df, s["by"], value, s.get("how", "sum"), out=s.get("name") or (value or "count"))
    if op == "group":
        _need(df, s["column"])
        out = df.copy()
        mapping = {str(k): v for k, v in (s.get("mapping") or {}).items()}
        out[s["column"]] = out[s["column"]].map(lambda v: mapping.get(str(v), v))
        return out
    if op == "other":
        _need(df, s["column"])
        col = df[s["column"]]
        if s.get("value"):
            _need(df, s["value"])
            weights = df.groupby(s["column"])[s["value"]].sum().sort_values(ascending=False)
        else:
            weights = col.value_counts()
        keep = set(weights.index[: int(s.get("keep", 8))])
        if s.get("min_share"):
            share = weights / weights.sum()
            keep &= set(share[share >= float(s["min_share"])].index)
        out = df.copy()
        out[s["column"]] = col.where(col.isin(keep), s.get("label") or "Other")
        return out
    if op == "topn":
        _need(df, s["column"], s["value"])
        top = df.groupby(s["column"])[s["value"]].sum().nlargest(int(s.get("n", 10))).index
        return df[df[s["column"]].isin(top)].reset_index(drop=True)
    if op == "threshold":
        _need(df, s["column"])
        return df[pd.to_numeric(df[s["column"]], errors="coerce") >= float(s["min"])].reset_index(drop=True)
    if op == "normalize":
        _need(df, s["column"])
        out = df.copy()
        x = pd.to_numeric(out[s["column"]], errors="coerce")
        if s.get("method", "min-max") == "z-score":
            out[s["column"]] = (x - x.mean()) / (x.std(ddof=0) or 1)
        else:
            rng = (x.max() - x.min()) or 1
            out[s["column"]] = (x - x.min()) / rng
        return out
    if op == "percent":
        _need(df, s["column"])
        out = df.copy()
        x = pd.to_numeric(out[s["column"]], errors="coerce")
        if s.get("by"):
            _need(df, s["by"])
            tot = x.groupby(out[s["by"]]).transform("sum")
        else:
            tot = x.sum()
        out[s.get("name") or f"{s['column']}_pct"] = x / tot * 100
        return out
    if op == "pivot":
        _need(df, s["index"], s["columns"], s["values"])
        out = df.pivot_table(index=s["index"], columns=s["columns"], values=s["values"], aggfunc=s.get("how", "sum"), fill_value=0).reset_index()
        out.columns = [str(c) for c in out.columns]
        return out
    if op == "unpivot":
        _need(df, *s["id_vars"])
        vv = [c for c in (s.get("value_vars") or []) if c in df.columns] or None
        return df.melt(id_vars=s["id_vars"], value_vars=vv, var_name=s.get("var_name") or "variable", value_name=s.get("value_name") or "value")
    if op == "calc":
        name = str(s["name"]).strip()[:120]
        if not name:
            raise DataError("Calculated field needs a name.")
        out = df.copy()
        out[name] = evaluate(s["expr"], df)
        return out
    raise DataError(f"Unknown transformation '{op}'.")


def _coerce_like(col: pd.Series, val):
    if pd.api.types.is_numeric_dtype(col):
        try:
            return float(val)
        except (TypeError, ValueError):
            raise DataError(f"'{val}' is not a number.")
    if pd.api.types.is_datetime64_any_dtype(col):
        return pd.to_datetime(val)
    return val


# ---------------------------------------------------------------- safe expressions
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_CMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Lt: operator.lt, ast.LtE: operator.le}


def _s(x):
    return x if isinstance(x, pd.Series) else x


_FUNCS = {
    "abs": lambda x: np.abs(x),
    "round": lambda x, d=0: np.round(x, int(d)),
    "sqrt": lambda x: np.sqrt(x),
    "log": lambda x: np.log(x),
    "log10": lambda x: np.log10(x),
    "exp": lambda x: np.exp(x),
    "min": lambda *a: np.minimum.reduce(a) if len(a) > 1 else a[0],
    "max": lambda *a: np.maximum.reduce(a) if len(a) > 1 else a[0],
    "upper": lambda x: x.astype(str).str.upper(),
    "lower": lambda x: x.astype(str).str.lower(),
    "length": lambda x: x.astype(str).str.len(),
    "concat": lambda *a: _concat(a),
    "if": lambda c, a, b: pd.Series(np.where(c, a, b)),
    "year": lambda x: pd.to_datetime(x).dt.year,
    "month": lambda x: pd.to_datetime(x).dt.month,
    "number": lambda x: pd.to_numeric(x, errors="coerce"),
    "text": lambda x: x.astype(str),
}


def _concat(args):
    out = None
    for a in args:
        part = a.astype(str) if isinstance(a, pd.Series) else str(a)
        out = part if out is None else out + part
    return out


def evaluate(expr: str, df: pd.DataFrame):
    """Evaluate a whitelisted expression. Columns are referenced as [Column Name].

    Supported: numbers, 'strings', + - * / // % **, comparisons, and/or/not and the
    functions in _FUNCS. No attribute access, subscripts, lambdas or arbitrary calls.
    """
    if not isinstance(expr, str) or not expr.strip():
        raise DataError("Expression is empty.")
    if len(expr) > MAX_EXPR_LEN:
        raise DataError(f"Expression longer than {MAX_EXPR_LEN} characters.")
    cols: dict[str, str] = {}

    def repl(m):
        name = m.group(1)
        if name not in df.columns:
            raise DataError(f"Unknown column [{name}].")
        key = f"__c{len(cols)}"
        cols[key] = name
        return key

    src = re.sub(r"\[([^\[\]]+)\]", repl, expr)
    src = re.sub(r"\bif\s*\(", "if_(", src)
    try:
        tree = ast.parse(src, mode="eval")
    except SyntaxError as exc:
        raise DataError(f"Invalid expression: {exc.msg}") from exc

    def ev(node, depth=0):
        if depth > 40:
            raise DataError("Expression too deeply nested.")
        if isinstance(node, ast.Expression):
            return ev(node.body, depth + 1)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str, bool)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in cols:
                return df[cols[node.id]]
            raise DataError(f"Unknown name '{node.id}'. Wrap column names in [brackets].")
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            return _BIN[type(node.op)](ev(node.left, depth + 1), ev(node.right, depth + 1))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            v = ev(node.operand, depth + 1)
            return -v if isinstance(node.op, ast.USub) else (~v if isinstance(v, pd.Series) else not v) if isinstance(node.op, ast.Not) else v
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _CMP:
            return _CMP[type(node.ops[0])](ev(node.left, depth + 1), ev(node.comparators[0], depth + 1))
        if isinstance(node, ast.BoolOp):
            vals = [ev(v, depth + 1) for v in node.values]
            out = vals[0]
            for v in vals[1:]:
                out = (out & v) if isinstance(node.op, ast.And) else (out | v)
            return out
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            fname = "if" if node.func.id == "if_" else node.func.id
            if fname not in _FUNCS:
                raise DataError(f"Function '{fname}' is not allowed. Allowed: {', '.join(sorted(_FUNCS))}.")
            return _FUNCS[fname](*[ev(a, depth + 1) for a in node.args])
        raise DataError(f"Unsupported syntax: {type(node).__name__}.")

    result = ev(tree)
    if not isinstance(result, pd.Series):
        result = pd.Series([result] * len(df), index=df.index)
    return result.values
