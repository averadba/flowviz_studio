"""Project & theme persistence with strict per-user isolation.

Backends share one interface:
* SnowflakeStore – FLOWVIZ_DB.APP.PROJECTS / THEMES (VARIANT columns). Every statement is
  parameterized and scoped by ``OWNER = <verified identity>``; the owner value never comes
  from user input.
* LocalStore – JSON files under ~/.flowviz (local development without Snowflake).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import uuid
from pathlib import Path

from flowviz import CONFIG_SCHEMA_VERSION, registry
from flowviz.sf import Identity, app_table, run

MAX_DATA_BYTES = 8 * 1024 * 1024
MAX_IMPORT_BYTES = 20 * 1024 * 1024
NAME_MAX = 120


class StoreError(Exception):
    pass


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def clean_name(name: str) -> str:
    n = " ".join(str(name or "").split())[:NAME_MAX]
    if not n:
        raise StoreError("Name cannot be empty.")
    return n


def validate_project_payload(p: dict) -> dict:
    """Validate an imported/serialized project; return a normalized copy."""
    if not isinstance(p, dict):
        raise StoreError("Project file must be a JSON object.")
    cfg = p.get("config")
    if not isinstance(cfg, dict) or not isinstance(cfg.get("chart_type"), str):
        raise StoreError("Missing chart configuration.")
    try:
        registry.get(cfg["chart_type"])
    except KeyError:
        raise StoreError(f"Unknown chart type '{cfg['chart_type']}'.")
    for key, typ in (("mapping", dict), ("options", dict), ("style", dict), ("transforms", list)):
        if not isinstance(cfg.get(key, typ()), typ):
            raise StoreError(f"config.{key} has the wrong type.")
    data = p.get("data")
    if data is not None:
        if not (isinstance(data, dict) and isinstance(data.get("columns"), list) and isinstance(data.get("rows"), list)):
            raise StoreError("Embedded data must have 'columns' and 'rows'.")
    ref = p.get("data_ref") or {"kind": "inline" if data else "none"}
    if ref.get("kind") not in ("inline", "sample", "snowflake", "none"):
        raise StoreError("Unknown data reference kind.")
    return {
        "name": clean_name(p.get("name") or "Imported project"),
        "description": str(p.get("description") or "")[:2000],
        "chart_type": cfg["chart_type"],
        "config": cfg,
        "data": data,
        "data_ref": ref,
        "thumbnail": p.get("thumbnail") if isinstance(p.get("thumbnail"), str) and len(p.get("thumbnail")) < 400_000 else None,
        "schema_version": int(p.get("schema_version") or CONFIG_SCHEMA_VERSION),
    }


class Store:
    kind = "base"

    def __init__(self, ident: Identity):
        if not ident or not ident.user or ident.source == "unverified":
            raise StoreError("Your identity could not be verified, so projects cannot be stored.")
        self.owner = ident.user

    # -- projects
    def list(self, search: str = "") -> list[dict]: ...
    def get(self, project_id: str) -> dict: ...
    def _insert(self, rec: dict) -> None: ...
    def _update(self, project_id: str, fields: dict) -> None: ...
    def delete(self, project_id: str) -> None: ...
    # -- themes
    def list_themes(self) -> list[dict]: ...
    def save_theme(self, name: str, style: dict) -> None: ...
    def delete_theme(self, name: str) -> None: ...

    def save(self, name, description, config: dict, data: dict | None, data_ref: dict, thumbnail: str | None = None, project_id: str | None = None) -> str:
        if data is not None and len(json.dumps(data, default=str)) > MAX_DATA_BYTES:
            raise StoreError(f"The dataset is larger than {MAX_DATA_BYTES // (1024 * 1024)} MB. Save the configuration only, or reference a Snowflake table instead.")
        rec = {"name": clean_name(name), "description": str(description or "")[:2000], "chart_type": config["chart_type"], "config": config, "data": data,
               "data_ref": data_ref, "thumbnail": thumbnail, "schema_version": CONFIG_SCHEMA_VERSION, "updated_at": now()}
        if project_id:
            self.get(project_id)  # raises if not owned by this user
            self._update(project_id, rec)
            return project_id
        pid = str(uuid.uuid4())
        self._insert(rec | {"project_id": pid, "owner": self.owner, "created_at": rec["updated_at"]})
        return pid

    def rename(self, project_id: str, name: str) -> None:
        self.get(project_id)
        self._update(project_id, {"name": clean_name(name), "updated_at": now()})

    def duplicate(self, project_id: str, name: str | None = None) -> str:
        p = self.get(project_id)
        return self.save(name or f"{p['name']} (copy)", p["description"], p["config"], p.get("data"), p.get("data_ref") or {"kind": "none"}, p.get("thumbnail"))

    def import_project(self, payload: dict) -> str:
        p = validate_project_payload(payload)
        return self.save(p["name"], p["description"], p["config"], p["data"], p["data_ref"], p["thumbnail"])


# ===================================================================== Snowflake
class SnowflakeStore(Store):
    kind = "snowflake"

    def __init__(self, ident: Identity):
        super().__init__(ident)
        self.t_projects = app_table("PROJECTS")
        self.t_themes = app_table("THEMES")
        run(f"SELECT 1 FROM {self.t_projects} LIMIT 0")  # fail fast if setup.sql was not run

    def list(self, search: str = "") -> list[dict]:
        sql = (f"SELECT PROJECT_ID, NAME, DESCRIPTION, CHART_TYPE, THUMBNAIL, CREATED_AT, UPDATED_AT, DATA IS NOT NULL AS HAS_DATA, DATA_REF "
               f"FROM {self.t_projects} WHERE OWNER = %s")
        params = [self.owner]
        if search:
            sql += " AND (NAME ILIKE %s OR DESCRIPTION ILIKE %s OR CHART_TYPE ILIKE %s)"
            like = f"%{search.replace('%', '').replace('_', '')}%"
            params += [like, like, like]
        df = run(sql + " ORDER BY UPDATED_AT DESC LIMIT 500", params)
        out = []
        for r in df.itertuples(index=False):
            out.append({"project_id": r.PROJECT_ID, "name": r.NAME, "description": r.DESCRIPTION, "chart_type": r.CHART_TYPE, "thumbnail": r.THUMBNAIL,
                        "created_at": str(r.CREATED_AT), "updated_at": str(r.UPDATED_AT), "has_data": bool(r.HAS_DATA), "data_ref": _json(r.DATA_REF)})
        return out

    def get(self, project_id: str) -> dict:
        _check_uuid(project_id)
        df = run(f"SELECT PROJECT_ID, NAME, DESCRIPTION, CHART_TYPE, CONFIG, DATA, DATA_REF, THUMBNAIL, CREATED_AT, UPDATED_AT, SCHEMA_VERSION FROM {self.t_projects} WHERE PROJECT_ID = %s AND OWNER = %s",
                 [project_id, self.owner])
        if df is None or df.empty:
            raise StoreError("Project not found.")
        r = df.iloc[0]
        return {"project_id": r.PROJECT_ID, "name": r.NAME, "description": r.DESCRIPTION, "chart_type": r.CHART_TYPE, "config": _json(r.CONFIG), "data": _json(r.DATA),
                "data_ref": _json(r.DATA_REF), "thumbnail": r.THUMBNAIL, "created_at": str(r.CREATED_AT), "updated_at": str(r.UPDATED_AT), "schema_version": int(r.SCHEMA_VERSION)}

    def _insert(self, rec: dict) -> None:
        run(f"INSERT INTO {self.t_projects} (PROJECT_ID, OWNER, NAME, DESCRIPTION, CHART_TYPE, CONFIG, DATA, DATA_REF, THUMBNAIL, SCHEMA_VERSION, CREATED_AT, UPDATED_AT) "
            f"SELECT %s, %s, %s, %s, %s, PARSE_JSON(%s), PARSE_JSON(%s), PARSE_JSON(%s), %s, %s, %s::TIMESTAMP_TZ, %s::TIMESTAMP_TZ",
            [rec["project_id"], rec["owner"], rec["name"], rec["description"], rec["chart_type"], json.dumps(rec["config"], default=str),
             json.dumps(rec["data"], default=str) if rec["data"] is not None else None, json.dumps(rec["data_ref"]), rec["thumbnail"], rec["schema_version"], rec["created_at"], rec["updated_at"]], fetch=False)

    def _update(self, project_id: str, fields: dict) -> None:
        cols, params = [], []
        for k, v in fields.items():
            col = k.upper()
            if col not in {"NAME", "DESCRIPTION", "CHART_TYPE", "CONFIG", "DATA", "DATA_REF", "THUMBNAIL", "SCHEMA_VERSION", "UPDATED_AT"}:
                continue
            if col in ("CONFIG", "DATA", "DATA_REF"):
                cols.append(f"{col} = PARSE_JSON(%s)")
                params.append(json.dumps(v, default=str) if v is not None else None)
            elif col == "UPDATED_AT":
                cols.append(f"{col} = %s::TIMESTAMP_TZ")
                params.append(v)
            else:
                cols.append(f"{col} = %s")
                params.append(v)
        run(f"UPDATE {self.t_projects} SET {', '.join(cols)} WHERE PROJECT_ID = %s AND OWNER = %s", params + [project_id, self.owner], fetch=False)

    def delete(self, project_id: str) -> None:
        self.get(project_id)
        run(f"DELETE FROM {self.t_projects} WHERE PROJECT_ID = %s AND OWNER = %s", [project_id, self.owner], fetch=False)

    def list_themes(self) -> list[dict]:
        df = run(f"SELECT NAME, STYLE, UPDATED_AT FROM {self.t_themes} WHERE OWNER = %s ORDER BY NAME", [self.owner])
        return [{"name": r.NAME, "style": _json(r.STYLE), "updated_at": str(r.UPDATED_AT)} for r in df.itertuples(index=False)]

    def save_theme(self, name: str, style: dict) -> None:
        name = clean_name(name)
        run(f"MERGE INTO {self.t_themes} t USING (SELECT %s AS OWNER, %s AS NAME, PARSE_JSON(%s) AS STYLE) s ON t.OWNER = s.OWNER AND t.NAME = s.NAME "
            f"WHEN MATCHED THEN UPDATE SET STYLE = s.STYLE, UPDATED_AT = CURRENT_TIMESTAMP() WHEN NOT MATCHED THEN INSERT (OWNER, NAME, STYLE, UPDATED_AT) VALUES (s.OWNER, s.NAME, s.STYLE, CURRENT_TIMESTAMP())",
            [self.owner, name, json.dumps(style)], fetch=False)

    def delete_theme(self, name: str) -> None:
        run(f"DELETE FROM {self.t_themes} WHERE OWNER = %s AND NAME = %s", [self.owner, name], fetch=False)


def _json(v):
    if v is None or (isinstance(v, float) and v != v):
        return None
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return None


def _check_uuid(pid: str) -> None:
    try:
        uuid.UUID(str(pid))
    except ValueError:
        raise StoreError("Invalid project id.")


# ===================================================================== Local (development)
class LocalStore(Store):
    kind = "local"

    def __init__(self, ident: Identity, root: str | os.PathLike | None = None):
        super().__init__(ident)
        base = Path(root or os.getenv("FLOWVIZ_LOCAL_STORE") or Path.home() / ".flowviz")
        self.dir = base / hashlib.sha256(self.owner.encode()).hexdigest()[:24]
        (self.dir / "projects").mkdir(parents=True, exist_ok=True)
        self.theme_file = self.dir / "themes.json"

    def _path(self, pid: str) -> Path:
        _check_uuid(pid)
        return self.dir / "projects" / f"{pid}.json"

    def list(self, search: str = "") -> list[dict]:
        out = []
        for f in (self.dir / "projects").glob("*.json"):
            p = json.loads(f.read_text(encoding="utf-8"))
            if p.get("owner") != self.owner:
                continue
            if search and search.lower() not in f"{p['name']} {p['description']} {p['chart_type']}".lower():
                continue
            out.append({k: p.get(k) for k in ("project_id", "name", "description", "chart_type", "thumbnail", "created_at", "updated_at", "data_ref")} | {"has_data": p.get("data") is not None})
        return sorted(out, key=lambda p: p["updated_at"], reverse=True)

    def get(self, project_id: str) -> dict:
        f = self._path(project_id)
        if not f.exists():
            raise StoreError("Project not found.")
        p = json.loads(f.read_text(encoding="utf-8"))
        if p.get("owner") != self.owner:
            raise StoreError("Project not found.")
        return p

    def _insert(self, rec: dict) -> None:
        self._path(rec["project_id"]).write_text(json.dumps(rec, default=str), encoding="utf-8")

    def _update(self, project_id: str, fields: dict) -> None:
        p = self.get(project_id) | fields
        self._path(project_id).write_text(json.dumps(p, default=str), encoding="utf-8")

    def delete(self, project_id: str) -> None:
        self.get(project_id)
        self._path(project_id).unlink()

    def _themes(self) -> dict:
        return json.loads(self.theme_file.read_text(encoding="utf-8")) if self.theme_file.exists() else {}

    def list_themes(self) -> list[dict]:
        return [{"name": k, "style": v["style"], "updated_at": v["updated_at"]} for k, v in sorted(self._themes().items())]

    def save_theme(self, name: str, style: dict) -> None:
        t = self._themes()
        t[clean_name(name)] = {"style": style, "updated_at": now()}
        self.theme_file.write_text(json.dumps(t), encoding="utf-8")

    def delete_theme(self, name: str) -> None:
        t = self._themes()
        t.pop(name, None)
        self.theme_file.write_text(json.dumps(t), encoding="utf-8")


def thumbnail_from_png(png: bytes | None) -> str | None:
    return "data:image/png;base64," + base64.b64encode(png).decode() if png else None
