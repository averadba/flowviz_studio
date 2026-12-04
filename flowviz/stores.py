"""Project storage selection shared by pages."""
from __future__ import annotations

import streamlit as st

from flowviz import sf
from flowviz.persistence import LocalStore, SnowflakeStore, Store, StoreError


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
        else:
            store = LocalStore(ident)
            msg = "Offline mode — projects are stored locally in ~/.flowviz."
    except StoreError as exc:
        store, msg = None, str(exc)
    st.session_state["fv_store"], st.session_state["fv_store_msg"] = store, msg
    return store, msg
