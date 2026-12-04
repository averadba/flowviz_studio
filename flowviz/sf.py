"""Snowflake connectivity and viewer identity.

Two connections are used when the app runs in Streamlit in Snowflake (container runtime):

* ``owner``  – ``st.connection("snowflake")``: owner's rights. Used only for FlowViz's own
  project/theme tables, always filtered by the verified viewer identity.
* ``caller`` – ``st.connection("snowflake-callers-rights")``: restricted caller's rights. Used
  to resolve *who* the viewer is and to browse/query the viewer's own tables, so existing
  Snowflake permissions are respected.

Locally (``streamlit run``) the caller connection does not exist; both fall back to the
developer's own connection, whose CURRENT_USER() is the developer.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import pandas as pd
import streamlit as st

APP_DB = os.getenv("FLOWVIZ_DB", "FLOWVIZ_DB")
APP_SCHEMA = os.getenv("FLOWVIZ_SCHEMA", "APP")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,254}$")


def quote_ident(name: str) -> str:
    """Quote any identifier safely (double quotes, embedded quotes doubled)."""
    if not isinstance(name, str) or not name or len(name) > 255 or "\x00" in name:
        raise ValueError("Invalid identifier")
    return '"' + name.replace('"', '""') + '"'


def app_table(name: str) -> str:
    for part in (APP_DB, APP_SCHEMA, name):
        if not IDENT_RE.match(part):
            raise ValueError(f"Invalid configured identifier {part!r}")
    return f"{APP_DB}.{APP_SCHEMA}.{name}"


def _connection_name() -> str:
    return os.getenv("SNOWFLAKE_DEFAULT_CONNECTION_NAME") or "default"


def _owner_conn():
    if os.getenv("FLOWVIZ_OFFLINE") == "1":
        return None
    try:
        return st.connection("snowflake", connection_name=_connection_name()) if os.getenv("SNOWFLAKE_DEFAULT_CONNECTION_NAME") else st.connection("snowflake")
    except Exception:
        return None


def _caller_conn():
    """Restricted caller's-rights connection; only exists inside Streamlit in Snowflake."""
    if os.getenv("FLOWVIZ_OFFLINE") == "1":
        return None
    if "flowviz_caller_conn" in st.session_state:
        return st.session_state["flowviz_caller_conn"]
    conn = None
    try:
        conn = st.connection("snowflake-callers-rights")
        conn.query("SELECT 1", ttl=0)
    except Exception:
        conn = None
    st.session_state["flowviz_caller_conn"] = conn
    return conn


def connection(kind: str = "owner"):
    if kind == "caller":
        # Never browse viewer data with owner's rights inside Snowflake.
        return _caller_conn() or (None if hosted() else _owner_conn())
    return _owner_conn()


def available(kind: str = "owner") -> bool:
    return connection(kind) is not None


def run(sql: str, params: tuple | list | None = None, kind: str = "owner", fetch: bool = True) -> pd.DataFrame | None:
    """Execute parameterized SQL (pyformat %s placeholders, bound by the connector)."""
    conn = connection(kind)
    if conn is None:
        raise RuntimeError("No Snowflake connection is available.")
    raw = conn.raw_connection if hasattr(conn, "raw_connection") else conn._instance
    cur = raw.cursor()
    try:
        cur.execute(sql, params or None)
        if not fetch:
            return None
        try:
            return cur.fetch_pandas_all()
        except Exception:
            rows = cur.fetchall()
            cols = [c[0] for c in cur.description or []]
            return pd.DataFrame(rows, columns=cols)
    finally:
        cur.close()


@dataclass(frozen=True)
class Identity:
    user: str
    role: str
    source: str  # "caller's rights" | "connection" | "local"
    snowflake: bool

    @property
    def display(self) -> str:
        return self.user


def hosted() -> bool:
    """True inside Snowflake-hosted runtimes (SPCS mounts a session token file)."""
    return os.path.exists("/snowflake/session/token") or bool(os.getenv("SNOWFLAKE_SERVICE_NAME"))


def identity() -> Identity:
    """Resolve the viewer from Snowflake itself (never from an editable client value).

    Inside Snowflake the owner connection would report the *app owner*, so it is never used
    as a fallback there: if caller's rights are unavailable the identity is 'unverified'
    and project storage is disabled to prevent cross-user exposure.
    """
    if "flowviz_identity" in st.session_state:
        return st.session_state["flowviz_identity"]
    ident = None
    caller = _caller_conn()
    try:
        if caller is not None:
            df = run("SELECT CURRENT_USER() AS U, CURRENT_ROLE() AS R", kind="caller")
            ident = Identity(str(df.iloc[0, 0]), str(df.iloc[0, 1]), "caller's rights", True)
        elif hosted():
            ident = Identity("unverified", "", "unverified", True)
        elif _owner_conn() is not None:
            df = run("SELECT CURRENT_USER() AS U, CURRENT_ROLE() AS R")
            ident = Identity(str(df.iloc[0, 0]), str(df.iloc[0, 1]), "connection", True)
    except Exception:
        ident = Identity("unverified", "", "unverified", True) if hosted() else None
    if ident is None:
        ident = Identity(os.getenv("USERNAME") or os.getenv("USER") or "local-user", "LOCAL", "local", False)
    st.session_state["flowviz_identity"] = ident
    return ident


def in_snowflake() -> bool:
    return identity().source == "caller's rights"
