"""Project storage selection shared by pages."""
from __future__ import annotations

import os

import streamlit as st

from flowviz import sf
from flowviz.persistence import LocalStore, SnowflakeStore, Store, StoreError


def public_host() -> bool:
    """True on shared public hosting (Community Cloud mounts apps under /mount/src) or when forced."""
    return os.getenv("FLOWVIZ_PUBLIC") == "1" or os.path.isdir("/mount/src")


def get_store() -> tuple[Store | None, str]:
    """Return (store, message). Snowflake when configured; local files only outside Snowflake."""
    if "fv_store" in st.session_state:
        return st.session_state["fv_store"], st.session_state.get("fv_store_msg", "")
    ident = sf.identity()
    store, msg = None, ""
    try:
        if ident.snowflake and ident.source != "unverified":
            try:
                store = SnowflakeStore(ident)
                msg = f"Projects are stored in Snowflake ({store.t_projects})."
            except Exception as exc:
                if sf.hosted():
                    raise StoreError(f"Project tables are not reachable ({type(exc).__name__}). Ask an admin to run sql/setup.sql.")
                store = LocalStore(ident)
                msg = "Snowflake project tables not found — using local storage on this machine (run sql/setup.sql to enable Snowflake storage)."
        elif ident.source == "unverified":
            raise StoreError("Viewer identity could not be verified (caller's rights unavailable), so saving is disabled.")
        elif public_host():
            # Shared public host (e.g. Streamlit Community Cloud): visitors share one OS user, so a
            # disk store would leak projects between people. Use a private, session-only store.
            import tempfile
            import uuid

            sid = st.session_state.setdefault("fv_session_store_id", uuid.uuid4().hex)
            store = LocalStore(ident, root=os.path.join(tempfile.gettempdir(), "flowviz_sessions", sid))
            msg = "Public demo — projects are kept only for this browser session. Use Export → Config JSON or ZIP to keep them, and My projects → Import to restore."
        else:
            store = LocalStore(ident)
            msg = "Offline mode — projects are stored locally in ~/.flowviz."
    except StoreError as exc:
        store, msg = None, str(exc)
    st.session_state["fv_store"], st.session_state["fv_store_msg"] = store, msg
    return store, msg
