"""Field mapping: auto-suggestion, validation, aggregation and per-chart data preparation."""
from __future__ import annotations

import re

import pandas as pd

from flowviz.data_io import column_kind
from flowviz.registry import ANY, CATEGORICAL, DATE, NUMERIC, ChartSpec

AGGREGATIONS = ("sum", "count", "distinct count", "mean", "median", "min", "max")
MISSING_POLICIES = ("drop rows", "fill with 'Unknown'", "fill with 0")


class MappingError(ValueError):
    pass


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _compatible(kind: str, field_kind: str) -> bool:
    if field_kind == ANY:
        return True
    if field_kind == NUMERIC:
        return kind == "numeric"
    if field_kind == DATE:
        return kind in ("date", "numeric", "categorical")  # categorical parsed later; numeric = years
    if field_kind == CATEGORICAL:
        return True  # any column can act as a category
    return True


def _score(col: str, hints: list[str]) -> int:
    c = _norm(col)
    best = 0
    for h in hints:
        if not h:
            continue
        if c == h:
            best = max(best, 100)
        elif c.startswith(h) or c.endswith(h):
            best = max(best, 60 - (len(c) - len(h)))
        elif len(h) >= 3 and h in c:
            best = max(best, 30 - (len(c) - len(h)))
    return best


VALUE_WORDS = ("value", "weight", "amount", "count", "total", "usd", "eur", "bn", "musd", "kusd", "twh", "kt", "teu", "volume", "qty", "quantity", "share", "score", "sum", "flow", "units")


def suggest_mapping(spec: ChartSpec, df: pd.DataFrame) -> dict:
    """Pick columns for each field: best-scoring name hints first, then dtype fallbacks, avoiding reuse."""
    kinds = {c: column_kind(df[c]) for c in df.columns}
    used: set[str] = set()
    mapping: dict = {f.key: ([] if f.multi else None) for f in spec.fields}
    hint_sets = {f.key: [_norm(h) for h in (f.hints or (f.key,))] for f in spec.fields}
    # pass 1: named matches, strongest first across all single fields
    cands = []
    for f in spec.fields:
        if f.multi:
            continue
        for c in df.columns:
            if _compatible(kinds[c], f.kind):
                s = _score(c, hint_sets[f.key])
                if s > 0:
                    cands.append((s, f.required, f.key, c))
    for s, _, key, c in sorted(cands, key=lambda x: (-x[0], not x[1])):
        if mapping[key] is None and c not in used:
            mapping[key] = c
            used.add(c)
    # pass 2: multi fields (named first, then dtype-compatible)
    for f in spec.fields:
        if not f.multi:
            continue
        want = "numeric" if f.kind == NUMERIC else "categorical"
        idlike = lambda c: bool(re.search(r"(^|_)id$", c.lower())) or (kinds[c] == "categorical" and df[c].nunique() > max(50, len(df) * 0.5))  # noqa: E731
        named = [c for c in df.columns if c not in used and _compatible(kinds[c], f.kind) and _score(c, hint_sets[f.key]) > 0 and not idlike(c)]
        pool = [c for c in df.columns if c not in used and kinds[c] == want and c not in named and not idlike(c)]
        if f.kind == NUMERIC:
            pick = (named + pool)[:8]
        else:
            pick = named if len(named) >= f.min_count else (named + pool)[: max(f.min_count, min(len(named) + len(pool), 6))]
        if not f.required and len(named) < f.min_count:
            pick = []
        mapping[f.key] = pick
        used.update(pick)
    # pass 3: required singles without a named match → first compatible column
    for f in spec.fields:
        if f.multi or mapping[f.key] is not None:
            continue
        pool = [c for c in df.columns if c not in used and _compatible(kinds[c], f.kind)]
        if f.kind == CATEGORICAL:
            pool.sort(key=lambda c: kinds[c] != "categorical")
        if f.kind == DATE:
            pool.sort(key=lambda c: kinds[c] != "date")
        if f.required and pool:
            mapping[f.key] = pool[0]
            used.add(pool[0])
        elif f.key == "value" and f.kind == NUMERIC:
            claimed = {c for g in spec.fields if g.key != "value" for c in df.columns if _score(c, hint_sets[g.key]) >= 30}
            nums = [c for c in pool if kinds[c] == "numeric" and c not in claimed and not re.search(r"(lat|lon|lng|_id|^id)$", c.lower())]
            pref = [c for c in nums if any(w in _norm(c) for w in VALUE_WORDS)]
            if pref or nums:
                mapping[f.key] = (pref or nums)[0]
                used.add(mapping[f.key])
    return mapping


def validate(spec: ChartSpec, df: pd.DataFrame, mapping: dict) -> list[str]:
    """Return a list of human-readable problems. Empty list = ready to render."""
    errors = []
    if df is None or df.empty:
        return ["The dataset is empty. Load sample data, upload a file or enter data manually."]
    for f in spec.fields:
        val = mapping.get(f.key)
        cols = val if f.multi else ([val] if val else [])
        cols = [c for c in (cols or []) if c]
        if f.required and len(cols) < (f.min_count if f.multi else 1):
            need = f"at least {f.min_count} columns" if f.multi else "a column"
            errors.append(f"**{f.label}** needs {need}.")
            continue
        for c in cols:
            if c not in df.columns:
                errors.append(f"Column **{c}** mapped to {f.label} no longer exists.")
                continue
            k = column_kind(df[c])
            if f.kind == NUMERIC and k != "numeric":
                bad = pd.to_numeric(df[c], errors="coerce").isna().sum() - df[c].isna().sum()
                errors.append(f"**{f.label}** must be numeric, but **{c}** has {bad:,} non-numeric value(s). Change its type in Data → Transform or map another column.")
            if f.kind == DATE and k == "categorical" and df[c].nunique() > 500:
                errors.append(f"**{f.label}**: **{c}** has {df[c].nunique():,} distinct text periods. Use a date column or group periods first.")
    return errors


def handle_missing(df: pd.DataFrame, cols: list[str], policy: str) -> pd.DataFrame:
    cols = [c for c in cols if c in df.columns]
    if policy == "fill with 'Unknown'":
        out = df.copy()
        for c in cols:
            out[c] = out[c].fillna(0) if pd.api.types.is_numeric_dtype(out[c]) else out[c].astype(object).where(out[c].notna(), "Unknown")
        return out
    if policy == "fill with 0":
        out = df.copy()
        for c in cols:
            if pd.api.types.is_numeric_dtype(out[c]):
                out[c] = out[c].fillna(0)
        return out.dropna(subset=cols)
    return df.dropna(subset=cols)


def aggregate(df: pd.DataFrame, by: list[str], value: str | None, how: str = "sum", out: str = "value") -> pd.DataFrame:
    """Group by `by` and aggregate `value` (or count rows when value is None)."""
    by = [b for b in dict.fromkeys(by) if b]
    if not by:
        raise MappingError("Nothing to group by.")
    g = df.groupby(by, dropna=False, sort=False, observed=True)
    if value is None or how == "count":
        res = g.size().rename(out)
    elif how == "distinct count":
        res = g[value].nunique().rename(out)
    else:
        res = g[value].agg({"sum": "sum", "mean": "mean", "median": "median", "min": "min", "max": "max"}[how]).rename(out)
    res = res.reset_index()
    if value is not None and value in by:  # avoid clobbering a group column
        pass
    return res


def to_period(s: pd.Series, grouping: str = "none") -> pd.Series:
    """Parse dates (or year-like numbers) and optionally group them to a coarser period."""
    if pd.api.types.is_numeric_dtype(s):
        if grouping == "none":
            return s
        s = pd.to_datetime(s.astype("Int64").astype(str), format="%Y", errors="coerce")
    elif not pd.api.types.is_datetime64_any_dtype(s):
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(s, errors="coerce", format="mixed")
        if parsed.notna().mean() < 0.9:
            return s.astype(str)  # ordered categorical periods (e.g., "Q1", "Week 3")
        s = parsed
    freq = {"day": "D", "week": "W", "month": "M", "quarter": "Q", "year": "Y"}.get(grouping)
    return s.dt.to_period(freq).dt.start_time if freq else s


def sort_categories(values, how: str, weights: dict | None = None) -> list:
    vals = list(dict.fromkeys(values))
    if how == "alphabetical":
        return sorted(vals, key=lambda v: str(v))
    if how == "reverse alphabetical":
        return sorted(vals, key=lambda v: str(v), reverse=True)
    if how in ("by value (desc)", "by value (asc)") and weights:
        return sorted(vals, key=lambda v: weights.get(v, 0), reverse=how.endswith("(desc)"))
    return vals  # data order
