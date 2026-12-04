"""Headless UI tests with Streamlit's AppTest (offline mode, local project store)."""
import io

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from pathlib import Path

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PAGES = ["home", "gallery", "studio", "projects", "samples", "help"]


def app(page: str | None = None) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=180)
    if page and page != "home":
        at.switch_page(f"app_pages/{page}.py")
    return at


@pytest.fixture(autouse=True)
def _store(local_store_dir, monkeypatch):
    import os

    monkeypatch.chdir(os.path.dirname(os.path.dirname(__file__)))


@pytest.mark.parametrize("page", PAGES)
def test_page_loads(page):
    at = app(page).run()
    assert not at.exception, at.exception


def _plotly_json(at):
    els = at.get("plotly_chart")
    return els[0].proto.spec if els else None


def test_studio_renders_chart_and_controls_update_it():
    at = app("studio").run()
    before = _plotly_json(at)
    assert before
    at.toggle(key="fv_o_directed").set_value(True).run() if any(t.key == "fv_o_directed" for t in at.toggle) else None
    at.text_input(key="fv_s_title").set_value("Hello FlowViz").run()
    after = _plotly_json(at)
    assert "Hello FlowViz" in after and after != before
    assert not at.exception


def test_undo_redo():
    at = app("studio").run()
    at.text_input(key="fv_s_title").set_value("First").run()
    at.text_input(key="fv_s_title").set_value("Second").run()
    undo = next(b for b in at.button if b.label == "Undo")
    undo.click().run()
    assert at.text_input(key="fv_s_title").value == "First"
    redo = next(b for b in at.button if b.label == "Redo")
    redo.click().run()
    assert at.text_input(key="fv_s_title").value == "Second"


@pytest.mark.parametrize("chart", ["chord", "alluvial", "parallel_sets", "circular_sankey", "geo_flow", "edge_bundling", "arc_diagram", "bipartite", "adjacency_matrix",
                                   "sunburst", "circle_packing", "parallel_coordinates", "upset", "streamgraph", "bump_chart", "force_network"])
def test_switch_chart_type(chart):
    at = app("studio").run()
    at.selectbox(key="fv_chart_select").set_value(chart).run()
    assert not at.exception, at.exception
    # switching keeps the current dataset; charts that can't use it must show a helpful message, not crash
    if chart == "force_network":
        return
    assert at.get("plotly_chart") or at.warning


def test_sample_load_and_manual_entry():
    at = app("studio").run()
    at.selectbox(key="fv_chart_select").set_value("sunburst").run()
    at.button(key="fv_load_sample").click().run()
    assert at.get("plotly_chart") and not at.exception
    at.segmented_control(key="fv_data_method").set_value("Manual").run()
    assert at.get("arrow_data_frame") or at.get("data_editor") is not None
    assert not at.exception


def test_transform_step_added():
    at = app("studio").run()
    at.segmented_control(key="fv_data_method").set_value("Transform").run()
    at.selectbox(key="fv_tr_op").set_value("threshold").run()
    at.number_input(key="fv_tr_min").set_value(100.0).run()
    at.button(key="fv_tr_add").click().run()
    assert not at.exception
    assert at.session_state["fv_cfg"]["transforms"][0]["op"] == "threshold"


def test_save_and_reopen_project():
    from flowviz import persistence, sf

    at = app("studio").run()
    at.text_input(key="fv_s_title").set_value("Saved title").run()
    # offline mode resolves the OS user as identity; use the same identity the app uses
    import os

    ident = sf.Identity(os.getenv("USERNAME") or os.getenv("USER") or "local-user", "LOCAL", "local", False)
    store = persistence.LocalStore(ident)
    pid = store.save("Proj", "", at.session_state["fv_cfg"], None, {"kind": "sample", "id": "energy_flow"})
    at2 = app("projects").run()
    assert any("Proj" in m.value for m in at2.markdown)
    at2.session_state["fv_open_project"] = pid
    at2.run()
    assert not at2.exception


def test_gallery_search_filters():
    at = app("gallery").run()
    at.text_input(key="gal_q").set_value("sunburst").run()
    from flowviz import registry

    chart_names = {f"**{c.name}**" for c in registry.all_charts()}
    names = [m.value for m in at.markdown if m.value in chart_names]
    assert names == ["**Sunburst Chart**"]
