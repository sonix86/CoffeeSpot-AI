import csv
import gzip
import json

import pytest

from src.dashboard_data import (
    DEFAULT_DATA_DIR,
    FEATURE_BUNDLE,
    SUPPORTED_RADII,
    analyze_for_dashboard,
    available_districts,
    district_snapshot,
    feature_bundle_path,
    load_feature_metadata,
    load_features,
)


def test_dashboard_default_matches_verified_ranking():
    features = load_features()
    scores, shortlist = analyze_for_dashboard(features)
    path = DEFAULT_DATA_DIR / "location_recommendations.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        reference = list(csv.DictReader(stream))

    assert len(scores) == load_feature_metadata()["candidate_counts"]["retained"]
    assert len(shortlist) == 8
    assert [row["candidate_id"] for row in shortlist] == [row["candidate_id"] for row in reference]
    assert [row["final_location_score"] for row in shortlist] == pytest.approx([
        float(row["final_location_score"]) for row in reference
    ])
    assert all(row["score_mode"] == "geography_only" and row["market_gap_score"] is None for row in scores)
    assert all(row["osm_map_url"].startswith("https://www.openstreetmap.org/") for row in shortlist)
    assert [row["rank"] for row in shortlist] == list(range(1, 9))
    assert all("rank" not in row for row in scores)


def test_radius_choices_work_from_precomputed_features(monkeypatch):
    def cannot_rebuild(*args, **kwargs):
        pytest.fail("Dashboard runtime must consume the precomputed features")

    monkeypatch.setattr("src.geo_features.build_candidate_features", cannot_rebuild)
    shortlist_ids = []
    for radius in SUPPORTED_RADII:
        features = load_features(radius)
        metadata = load_feature_metadata(radius)
        scores, shortlist = analyze_for_dashboard(features, top=5)
        assert {row["competition_radius_m"] for row in scores} == {radius}
        assert len(scores) == metadata["candidate_counts"]["retained"]
        assert len(shortlist) == 5
        assert metadata["competition_radius_m"] == radius
        shortlist_ids.append(tuple(row["candidate_id"] for row in shortlist))
    assert len(set(shortlist_ids)) == len(SUPPORTED_RADII)


def test_empty_and_geography_missing_do_not_create_recommendations():
    assert analyze_for_dashboard(()) == ([], [])
    features = [{"candidate_id": "unknown", "latitude": 41.28, "longitude": 69.26}]
    scores, shortlist = analyze_for_dashboard(features)
    assert len(scores) == 1 and scores[0]["geographic_coverage"] == 0
    assert shortlist == []


def test_invalid_dashboard_controls_report_actionable_errors():
    with pytest.raises(ValueError, match="competition radii"):
        load_features(700)
    with pytest.raises(ValueError, match="shortlist size"):
        analyze_for_dashboard((), top=0)
    with pytest.raises(ValueError, match="Minimum separation"):
        analyze_for_dashboard((), min_separation_m=float("nan"))


def test_missing_bundle_raises_readable_error(tmp_path):
    with pytest.raises(ValueError, match="Could not read the precomputed dashboard features"):
        load_features(data_dir=tmp_path)


@pytest.mark.parametrize("payload", [b"not a gzip file", bytes.fromhex("1f8b080000000000000307")])
def test_corrupt_bundle_raises_readable_error(tmp_path, payload):
    (tmp_path / FEATURE_BUNDLE).write_bytes(payload)
    with pytest.raises(ValueError, match="Could not read the precomputed dashboard features"):
        load_features(data_dir=tmp_path)


def test_bundle_rejects_invalid_candidate_coordinates(tmp_path):
    payload = {
        "schema_version": 1,
        "district": "Yakkasaroy",
        "scenarios": {"500": {
            "metadata": {},
            "features": [{"candidate_id": "example", "latitude": 95, "longitude": 69.26}],
        }},
    }
    with gzip.open(tmp_path / FEATURE_BUNDLE, "wt", encoding="utf-8") as stream:
        json.dump(payload, stream)
    with pytest.raises(ValueError, match="invalid coordinates"):
        load_features(data_dir=tmp_path)


def test_district_selection_requires_its_snapshot_and_keeps_bundles_separate(tmp_path):
    raw = tmp_path / "raw"
    processed = tmp_path / "processed"
    processed.mkdir()
    for district, name in (("bektemir", "Bektemir"), ("sergeli", "Sergeli")):
        snapshot = district_snapshot(district, raw_dir=raw)
        snapshot.mkdir(parents=True)
        for file in ("district.geojson", "pois.geojson.gz", "streets.geojson.gz", "metadata.json"):
            (snapshot / file).touch()
        if district == "bektemir":
            (snapshot / "exclusions.geojson").touch()
        with gzip.open(feature_bundle_path(district, data_dir=processed), "wt", encoding="utf-8") as stream:
            json.dump({"schema_version": 1, "district": name, "scenarios": {"500": {
                "metadata": {"district": name},
                "features": [{"candidate_id": district, "latitude": 41.28, "longitude": 69.26,
                              "district": name, "competition_radius_m": 500}],
            }}}, stream)

    assert available_districts(raw_dir=raw, data_dir=processed) == {"bektemir": "Bektemir"}
    assert load_features(district="bektemir", data_dir=processed)[0]["candidate_id"] == "bektemir"
    assert load_features(district="sergeli", data_dir=processed)[0]["candidate_id"] == "sergeli"
    with pytest.raises(ValueError, match="Unsupported Tashkent district"):
        load_features(district="../elsewhere", data_dir=processed)
