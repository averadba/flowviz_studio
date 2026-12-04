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

# ------------------------------------------------------------------ footer (all pages)
AUTHOR, EMAIL = "A. Vera", "alexisvera@gmail.com"
st.divider()
with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(f"FlowViz Studio · © 2026 {AUTHOR} · Contact: [{EMAIL}](mailto:{EMAIL})")
    with st.popover("Legal", icon=":material/gavel:", type="tertiary"):
        st.markdown(f"""
**Terms of use.** FlowViz Studio is provided "as is", without warranty of any kind, express or implied,
including fitness for a particular purpose. The author is not liable for any damages arising from its use
or from decisions made with charts it produces. You are responsible for having the right to use, upload
and share any data you work with.

**Privacy.** Uploaded and entered data is processed in your session and is not sent to third-party
services. In Snowflake, projects are stored in your organization's account and are visible only to you.
On the public demo, projects last only for your browser session.

**Sample data** is synthetic and does not describe real people, companies or events.

**Third-party components.** Streamlit, Plotly, Apache ECharts, NetworkX, pandas, NumPy and SciPy are
used under their open-source licenses. Map data: Natural Earth (public domain).
Snowflake and Streamlit are trademarks of Snowflake Inc.; this app is not affiliated with or endorsed by Snowflake.

**Contact:** {AUTHOR} — [{EMAIL}](mailto:{EMAIL})
""")
