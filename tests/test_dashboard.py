from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.dashboard_data import analyze_for_dashboard, load_features


APP = Path(__file__).resolve().parents[1] / "app.py"


def labels(app):
    return {item.label: item.value for item in app.metric}


def test_default_dashboard_shows_verified_pilot(monkeypatch):
    monkeypatch.delenv("COFFEESPOT_CAFE_SENTIMENT", raising=False)
    app = AppTest.from_file(APP, default_timeout=20).run()
    assert not app.exception
    assert labels(app)["Candidate areas scored"] == "278"
    assert labels(app)["Areas in the shortlist"] == "8"
    assert labels(app)["Scoring mode"] == "Geography only"
    assert labels(app)["Location score"] == "75.3/100"


def test_analysis_form_applies_radius_and_selection(monkeypatch):
    monkeypatch.delenv("COFFEESPOT_CAFE_SENTIMENT", raising=False)
    app = AppTest.from_file(APP, default_timeout=20).run()
    app.selectbox(key="competition-radius").set_value(300)
    app.slider(key="shortlist-size").set_value(5)
    analyze = next(button for button in app.button if button.label == "Analyze locations")
    analyze.click().run()
    assert not app.exception
    assert labels(app)["Areas in the shortlist"] == "5"
    assert any("300 m competition radius" in item.value for item in app.caption)

    _, shortlist = analyze_for_dashboard(load_features(300), top=5)
    other = shortlist[2]
    app.radio(key="selected-area").set_value(other["candidate_id"]).run()
    assert not app.exception
    assert labels(app)["Location score"] == f"{other['final_location_score']:.1f}/100"
    assert any(item.value == "Search area 3" for item in app.subheader)
