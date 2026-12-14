import csv
import hashlib
import io
import json
from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

from src.dashboard_data import analyze_for_dashboard, load_features


APP = Path(__file__).resolve().parents[1] / "app.py"


def labels(app):
    return {item.label: item.value for item in app.metric}


def test_default_dashboard_shows_verified_pilot(monkeypatch):
    monkeypatch.delenv("COFFEESPOT_CAFE_SENTIMENT", raising=False)
    app = AppTest.from_file(APP, default_timeout=20).run()
    assert not app.exception
    assert labels(app)["Areas checked"] == "278"
    assert labels(app)["Recommended areas"] == "8"
    assert labels(app)["Area score"] == "75.3/100"
    chart, = app.get("plotly_chart")
    config = json.loads(chart.proto.config)
    assert config["scrollZoom"] is True
    assert config["displayModeBar"] is True


def test_controls_apply_radius_and_selection_without_a_submit_step(monkeypatch):
    monkeypatch.delenv("COFFEESPOT_CAFE_SENTIMENT", raising=False)
    app = AppTest.from_file(APP, default_timeout=20).run()
    app.selectbox(key="competition-radius").set_value(300)
    app.slider(key="shortlist-size").set_value(5)
    app.run()
    assert not app.exception
    assert labels(app)["Recommended areas"] == "5"

    _, shortlist = analyze_for_dashboard(load_features(300), top=5)
    other = shortlist[2]
    app.radio(key="selected-area").set_value(other["candidate_id"]).run()
    assert not app.exception
    assert labels(app)["Area score"] == f"{other['final_location_score']:.1f}/100"
    chart, = app.get("plotly_chart")
    figure = json.loads(chart.proto.spec)
    selected = next(trace for trace in figure["data"] if trace["name"] == "Selected search area")
    assert selected["customdata"][0][0] == other["candidate_id"]


def test_district_switch_changes_the_analysis_map_and_export(monkeypatch):
    monkeypatch.delenv("COFFEESPOT_CAFE_SENTIMENT", raising=False)
    downloads = []
    download_button = st.download_button

    def capture_download(label, data, *, file_name, **kwargs):
        downloads.append((file_name, data))
        return download_button(label, data, file_name=file_name, **kwargs)

    monkeypatch.setattr(st, "download_button", capture_download)
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception
    _, default_shortlist = analyze_for_dashboard(load_features(500))
    second_area = default_shortlist[1]["candidate_id"]
    app.radio(key="selected-area").set_value(second_area).run()
    assert app.radio(key="selected-area").value == second_area

    for district, label in (("bektemir", "Bektemir"), ("yakkasaroy", "Yakkasaray")):
        features = load_features(500, district=district)
        _, shortlist = analyze_for_dashboard(features)
        candidate_ids = [area["candidate_id"] for area in shortlist]
        expected = shortlist[0]

        app.selectbox(key="district").set_value(district).run()

        assert not app.exception
        assert labels(app)["Areas checked"] == str(len(features))
        assert labels(app)["Recommended areas"] == str(len(shortlist))
        assert labels(app)["Area score"] == f"{expected['final_location_score']:.1f}/100"
        assert app.radio(key="selected-area").value == candidate_ids[0]
        assert app.selectbox(key="district").value == district

        chart, = app.get("plotly_chart")
        figure = json.loads(chart.proto.spec)
        assert figure["layout"]["uirevision"] == expected["district"]
        trace = next(trace for trace in figure["data"] if trace["name"] == "Shortlisted areas")
        assert [item[0] for item in trace["customdata"]] == candidate_ids

        name, payload = downloads[-1]
        assert name == f"coffeespot-{label.lower()}-500m.csv"
        rows = list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))))
        assert [row["candidate_id"] for row in rows] == candidate_ids
        assert {row["district"] for row in rows} == {expected["district"]}


def _synthetic_branch_summary(tmp_path, independent_count):
    """A temporary numeric fixture; never used as collected review evidence."""
    path = tmp_path / "synthetic_aggregate.csv"
    coverage = "available" if independent_count >= 5 else "limited"
    path.write_text(
        "cafe_id,review_count,independent_review_count,shrunk_negative_probability,coverage\n"
        f"node/10039738128,{independent_count},{independent_count},0.9,{coverage}\n",
        encoding="utf-8",
    )
    return path


def test_sparse_linked_reviews_appear_without_changing_location_scores(tmp_path, monkeypatch):
    source = _synthetic_branch_summary(tmp_path, 2)
    monkeypatch.setenv("COFFEESPOT_CAFE_SENTIMENT", str(source))
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.selectbox(key="district").set_value("shayxontohur").run()
    assert not app.exception
    assert any("2 linked reviews" in caption.value for caption in app.caption)
    assert any("Coverage is below 5" in caption.value for caption in app.caption)
    assert "Customer reviews" not in {item.label for item in app.number_input}
    _, geographic = analyze_for_dashboard(load_features(500, district="shayxontohur"))
    assert labels(app)["Area score"] == f"{geographic[0]['final_location_score']:.1f}/100"
    evidence = next(item.value for item in app.dataframe if "Independent reviews" in item.value.columns)
    assert evidence.iloc[0]["Independent reviews"] == 2
    assert evidence.iloc[0]["Coverage"] == "Limited"


def test_zero_review_priority_reports_disabled_weighting_not_insufficient_coverage(tmp_path, monkeypatch):
    source = _synthetic_branch_summary(tmp_path, 5)
    monkeypatch.setenv("COFFEESPOT_CAFE_SENTIMENT", str(source))
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.selectbox(key="district").set_value("shayxontohur").run()
    assert not app.exception
    assert any(caption.value == "Scores include linked customer reviews." for caption in app.caption)
    app.number_input(key="weight-market_gap").set_value(0.0).run()
    assert not app.exception
    assert any("priority is zero" in caption.value for caption in app.caption)
    assert not any("Coverage is below 5" in caption.value for caption in app.caption)


def test_review_period_requires_current_aggregate_and_valid_dates(tmp_path):
    from app import review_source_period

    source = tmp_path / "aggregate.csv"
    source.write_text("Synthetic aggregate fixture.", encoding="utf-8")
    metadata = {
        "aggregate_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "source_review_period": {"start": "2025-03-07", "end": "2025-06-20"},
    }
    sidecar = source.with_suffix(".metadata.json")
    sidecar.write_text(json.dumps(metadata), encoding="utf-8")
    assert review_source_period(source) == ("2025-03-07", "2025-06-20")
    source.write_text("A changed aggregate.", encoding="utf-8")
    assert review_source_period(source) is None
    metadata["aggregate_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    metadata["source_review_period"]["end"] = "2025-01-01"
    sidecar.write_text(json.dumps(metadata), encoding="utf-8")
    assert review_source_period(source) is None


def test_actual_qualified_reviews_enable_scoring_and_show_historical_window(monkeypatch):
    monkeypatch.delenv("COFFEESPOT_CAFE_SENTIMENT", raising=False)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.selectbox(key="district").set_value("mirzo-ulugbek").run()
    assert not app.exception
    assert any(caption.value == "Scores include linked customer reviews." for caption in app.caption)
    assert any("2025-03-07 to 2025-06-20" in caption.value for caption in app.caption)
    evidence = next(item.value for item in app.dataframe if "Independent reviews" in item.value.columns)
    qualified = evidence[evidence["Café"] == "У Бабушки"]
    assert len(qualified) == 1
    assert qualified.iloc[0]["Independent reviews"] == 5
    assert qualified.iloc[0]["Coverage"] == "Available"
