"""FlowViz Studio — entry point (navigation + shared shell)."""
import streamlit as st

from flowviz import sf, state, ui

st.set_page_config(page_title="FlowViz Studio", page_icon=":material/insights:", layout="wide", initial_sidebar_state="collapsed")
ui.inject_css()
state.init()

pages = {
    "": [
        st.Page("app_pages/home.py", title="Home", icon=":material/home:", default=True),
        st.Page("app_pages/gallery.py", title="Chart gallery", icon=":material/grid_view:"),
        st.Page("app_pages/studio.py", title="Visualization studio", icon=":material/draw:"),
        st.Page("app_pages/projects.py", title="My projects", icon=":material/folder_open:"),
        st.Page("app_pages/samples.py", title="Sample data", icon=":material/dataset:"),
        st.Page("app_pages/help.py", title="Help", icon=":material/menu_book:"),
    ]
}
page = st.navigation(pages, position="top")

with st.sidebar:
    st.html("<div class='fv-brand'>Flow<span>Viz</span> Studio</div>")
    ident = sf.identity()
    st.caption(f"Signed in as **{ident.display}**" + (f" · {ident.role}" if ident.role else ""))
    st.caption(f"Identity source: {ident.source}")

page.run()
