import json
import re

import pytest

from flowviz import persistence as P
from flowviz.sf import Identity

ALICE = Identity("ALICE", "ANALYST", "caller's rights", True)
BOB = Identity("BOB", "ANALYST", "caller's rights", True)
CFG = {"chart_type": "sankey", "mapping": {"source": "s", "target": "t"}, "options": {}, "style": {}, "transforms": []}
DATA = {"columns": ["s", "t"], "kinds": {"s": "categorical", "t": "categorical"}, "rows": [["a", "b"]]}


def test_local_store_crud(local_store_dir):
    s = P.LocalStore(ALICE)
    pid = s.save("My chart", "desc", CFG, DATA, {"kind": "inline"})
    assert s.get(pid)["name"] == "My chart"
    s.rename(pid, "Renamed")
    dup = s.duplicate(pid)
    names = sorted(p["name"] for p in s.list())
    assert names == ["Renamed", "Renamed (copy)"]
    assert s.list("copy")[0]["project_id"] == dup
    s.save("Renamed v2", "", CFG, None, {"kind": "none"}, project_id=pid)
    assert s.get(pid)["data"] is None
    s.delete(pid)
    with pytest.raises(P.StoreError):
        s.get(pid)


def test_user_isolation(local_store_dir):
    a, b = P.LocalStore(ALICE), P.LocalStore(BOB)
    pid = a.save("Secret", "", CFG, DATA, {"kind": "inline"})
    assert b.list() == []
    for op in (lambda: b.get(pid), lambda: b.rename(pid, "x"), lambda: b.delete(pid), lambda: b.duplicate(pid), lambda: b.save("x", "", CFG, None, {"kind": "none"}, project_id=pid)):
        with pytest.raises(P.StoreError):
            op()
    assert a.get(pid)["name"] == "Secret"


def test_unverified_identity_cannot_store(local_store_dir):
    with pytest.raises(P.StoreError):
        P.LocalStore(Identity("unverified", "", "unverified", True))


def test_invalid_ids_rejected(local_store_dir):
    s = P.LocalStore(ALICE)
    for bad in ("../../etc/passwd", "1; DROP TABLE x", ""):
        with pytest.raises(P.StoreError):
            s.get(bad)


def test_import_validation(local_store_dir):
    s = P.LocalStore(ALICE)
    pid = s.import_project({"name": "Imported", "config": CFG, "data": DATA})
    assert s.get(pid)["config"]["chart_type"] == "sankey"
    with pytest.raises(P.StoreError):
        s.import_project({"name": "x", "config": {"chart_type": "not_a_chart"}})
    with pytest.raises(P.StoreError):
        s.import_project({"name": "x", "config": CFG | {"mapping": "oops"}})
    with pytest.raises(P.StoreError):
        s.import_project({"name": "x", "config": CFG, "data": {"rows": "bad"}})
    with pytest.raises(P.StoreError):
        s.import_project({"name": "x", "config": CFG, "data_ref": {"kind": "url", "href": "http://evil"}})


def test_data_size_limit(local_store_dir, monkeypatch):
    monkeypatch.setattr(P, "MAX_DATA_BYTES", 10)
    with pytest.raises(P.StoreError):
        P.LocalStore(ALICE).save("big", "", CFG, DATA, {"kind": "inline"})


def test_themes(local_store_dir):
    s = P.LocalStore(ALICE)
    s.save_theme("Brand", {"theme": "Ocean"})
    assert P.LocalStore(BOB).list_themes() == []
    assert s.list_themes()[0]["style"] == {"theme": "Ocean"}
    s.delete_theme("Brand")
    assert s.list_themes() == []


class FakeRun:
    """Captures SQL sent to Snowflake to verify parameterization and owner scoping."""

    def __init__(self):
        self.calls = []

    def __call__(self, sql, params=None, kind="owner", fetch=True):
        import pandas as pd

        self.calls.append((sql, list(params or [])))
        if sql.startswith("SELECT PROJECT_ID, NAME, DESCRIPTION, CHART_TYPE, CONFIG"):
            pid, owner = params
            if owner != "ALICE":
                return pd.DataFrame()
            return pd.DataFrame([{"PROJECT_ID": pid, "NAME": "n", "DESCRIPTION": "", "CHART_TYPE": "sankey", "CONFIG": json.dumps(CFG), "DATA": None, "DATA_REF": "{}", "THUMBNAIL": None,
                                  "CREATED_AT": "t", "UPDATED_AT": "t", "SCHEMA_VERSION": 1}])
        return pd.DataFrame(columns=["PROJECT_ID", "NAME", "DESCRIPTION", "CHART_TYPE", "THUMBNAIL", "CREATED_AT", "UPDATED_AT", "HAS_DATA", "DATA_REF"])


@pytest.fixture
def fake_sf(monkeypatch):
    fr = FakeRun()
    monkeypatch.setattr(P, "run", fr)
    return fr


def test_snowflake_store_is_parameterized_and_owner_scoped(fake_sf):
    evil = "x'); DROP TABLE PROJECTS; --"
    s = P.SnowflakeStore(ALICE)
    pid = s.save(evil, evil, CFG, DATA, {"kind": "inline"})
    s.list(search=evil)
    s.rename(pid, evil)
    s.delete(pid)
    s.save_theme(evil, {"a": 1})
    for sql, params in fake_sf.calls:
        assert evil not in sql, "user input must never be interpolated into SQL"
        if re.match(r"^(UPDATE|DELETE)\b", sql) or (sql.startswith("SELECT") and "PROJECTS" in sql and "LIMIT 0" not in sql):
            assert "OWNER = %s" in sql and "ALICE" in params
    inserts = [p for s_, p in fake_sf.calls if s_.startswith("INSERT")]
    assert inserts and inserts[0][1] == "ALICE"


def test_snowflake_store_blocks_other_owner(fake_sf):
    bob = P.SnowflakeStore(BOB)
    with pytest.raises(P.StoreError):
        bob.get("00000000-0000-0000-0000-000000000001")
    with pytest.raises(P.StoreError):
        bob.delete("00000000-0000-0000-0000-000000000001")
    assert not any(s.startswith("DELETE") for s, _ in fake_sf.calls)
