"""Smoke-test every dashboard view, dark mode, and interactive buttons with AppTest."""
import pytest
from streamlit.testing.v1 import AppTest

PAGES = ["Summary", "Water map", "Tanks", "Farmer groups", "Compare", "Technical"]
TECH = ["Agent messages", "Shared notice board", "Experiments"]


def _app(scenario="s2_dry_yala"):
    at = AppTest.from_file("../src/tankmas/dashboard/app.py", default_timeout=90).run()
    assert not at.exception, at.exception
    next(s for s in at.sidebar.selectbox if s.label == "Situation").select(scenario).run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page):
    at = _app()
    next(r for r in at.radio if r.label == "View").set_value(page).run()
    assert not at.exception, (page, at.exception)


@pytest.mark.parametrize("tech", TECH)
def test_technical_views_render(tech):
    at = _app()
    next(r for r in at.radio if r.label == "View").set_value("Technical").run()
    next(r for r in at.radio if r.label == "Technical view").set_value(tech).run()
    assert not at.exception, (tech, at.exception)


def test_no_coordination_summary():
    at = _app("s3_extreme_rain")
    next(r for r in at.sidebar.radio if r.label == "Approach").set_value("uncoordinated").run()
    assert not at.exception, at.exception


def test_agent_failure_water_map():
    at = _app("s4_agent_failure")
    next(r for r in at.radio if r.label == "View").set_value("Water map").run()
    assert not at.exception, at.exception


def test_new_tank_joins_summary():
    at = _app("s5_new_tank_joins")
    assert not at.exception, at.exception


def test_compare_all_variants():
    at = _app("s2_dry_yala")
    next(r for r in at.radio if r.label == "View").set_value("Compare").run()
    next(t for t in at.toggle if "4 coordination variants" in t.label).set_value(True).run()
    assert not at.exception, at.exception


@pytest.mark.parametrize("page", PAGES)
def test_dark_mode_renders(page):
    at = _app()
    next(t for t in at.sidebar.toggle if "Dark mode" in t.label).set_value(True).run()
    next(r for r in at.radio if r.label == "View").set_value(page).run()
    assert not at.exception, (page, at.exception)


def test_action_buttons_navigate():
    at = _app()
    next(b for b in at.button if b.key == "kpi_cmp_btn").click().run()
    assert next(r for r in at.radio if r.label == "View").value == "Compare"
    next(b for b in at.button if b.key == "top_back").click().run()
    assert next(r for r in at.radio if r.label == "View").value == "Summary"
    next(b for b in at.button if b.key == "kpi_tank_btn").click().run()
    assert next(r for r in at.radio if r.label == "View").value == "Tanks"
    next(b for b in at.button if b.key == "qt_T3").click().run()
    assert next(s for s in at.selectbox if s.key == "selected_tank").value == "T3"
    next(b for b in at.button if b.key == "top_theme").click().run()
    assert next(t for t in at.sidebar.toggle if "Dark mode" in t.label).value is True
