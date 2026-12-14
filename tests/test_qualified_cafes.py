"""Synthetic qualification fixtures never serve as project venue evidence."""

from copy import deepcopy
import csv
import json

import pytest
from shapely.geometry import Point, box, mapping
from shapely.ops import transform

from scripts import prepare_linked_cafe_reviews as preparation
from src import qualified_cafes
from src.collect_geography import CONTEXT_BUFFER_M, ROOT
from src.geo_features import UNPROJECT, load_places, read_layer
from src.qualified_cafes import approved_cafe_rows, merge_qualified_cafes, qualified_cafe_features


def venue(identifier="node/123", x=500200, y=4560200):
    point = transform(UNPROJECT.transform, Point(x, y))
    return {
        "type": "Feature", "geometry": mapping(point),
        "properties": {
            "osm_id": identifier, "name": "Synthetic Restaurant",
            "original_osm_tags": {"amenity": "restaurant", "cuisine": "regional", "name": "Synthetic Restaurant"},
            "source_osm_url": f"https://www.openstreetmap.org/{identifier}",
            "source_snapshot": "synthetic-test-snapshot.json",
            "qualified_category": "coffee_serving_restaurant",
            "coffee_service_evidence_url": "https://example.invalid/menu",
            "branch_evidence_url": "https://example.invalid/branch",
            "checked_at": "2026-12-13",
            "qualification_note": "Synthetic test fixture; never used as project evidence.",
        },
    }


@pytest.fixture
def snapshot_overlay(tmp_path):
    snapshot = tmp_path / "osm_fixture"
    snapshot.mkdir()
    boundary = {
        "type": "Feature", "properties": {"district": "Fixture"},
        "geometry": mapping(transform(UNPROJECT.transform, box(500000, 4560000, 500400, 4560400))),
    }
    (snapshot / "district.geojson").write_text(json.dumps(boundary), encoding="utf-8")
    (snapshot / "cafes.csv").write_text(
        ",".join(qualified_cafes.CAFE_FIELDS) + "\n"
        "node/9,Base Cafe,41.1,69.1,Fixture,cafe,False,mapped_node,https://www.openstreetmap.org/node/9,2026-12-01\n",
        encoding="utf-8",
    )
    (snapshot / "pois.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
    overlay = tmp_path / "qualifications.geojson"
    overlay.write_text(json.dumps({"type": "FeatureCollection", "features": [venue()]}), encoding="utf-8")
    return snapshot, overlay


def write_overlay(path, features):
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")


def test_qualification_adds_cafe_category_and_preserves_restaurant_tags(snapshot_overlay):
    snapshot, overlay = snapshot_overlay
    original = json.loads(overlay.read_text(encoding="utf-8"))["features"][0]
    (feature,) = qualified_cafe_features(snapshot, overlay_path=overlay)
    properties = feature["properties"]
    assert properties["categories"] == ["cafe"]
    assert properties["tags"] == original["properties"]["original_osm_tags"]
    assert properties["tags"]["amenity"] == "restaurant"
    assert properties["district"] == "Fixture"
    assert properties["qualification"]["qualified_category"] == "coffee_serving_restaurant"
    assert properties["qualification"]["coffee_service_evidence_url"] == "https://example.invalid/menu"
    (place,) = load_places([feature])
    assert place.categories == ("cafe",)
    assert not place.coffee_shop
    assert json.loads(overlay.read_text(encoding="utf-8"))["features"] == [original]


@pytest.mark.parametrize(("field", "value"), [
    ("osm_id", "synthetic/123"), ("osm_id", "node/0"), ("osm_id", "node/-12"),
    ("name", " "), ("source_snapshot", ""), ("qualification_note", ""),
    ("original_osm_tags", {"amenity": "cafe"}),
    ("source_osm_url", "https://www.openstreetmap.org/node/999"),
    ("coffee_service_evidence_url", ""), ("coffee_service_evidence_url", "file:///local/menu"),
    ("branch_evidence_url", "https://"), ("qualified_category", "all_restaurants"),
    ("checked_at", "2026-02-30"),
])
def test_invalid_qualification_provenance_is_rejected(snapshot_overlay, field, value):
    snapshot, overlay = snapshot_overlay
    feature = venue()
    feature["properties"][field] = value
    write_overlay(overlay, [feature])
    with pytest.raises(ValueError, match="Qualified coffee venue|Unsupported qualified"):
        qualified_cafe_features(snapshot, overlay_path=overlay)


@pytest.mark.parametrize("coordinates", [
    [float("nan"), 41], [69, float("inf")], [181, 41], [69, -91], [69], [True, 41], ["69", 41],
])
def test_invalid_coordinates_are_rejected(snapshot_overlay, coordinates):
    snapshot, overlay = snapshot_overlay
    feature = venue()
    feature["geometry"]["coordinates"] = coordinates
    write_overlay(overlay, [feature])
    with pytest.raises(ValueError, match="finite longitude/latitude"):
        qualified_cafe_features(snapshot, overlay_path=overlay)


def test_existing_pois_are_preserved_and_duplicate_qualifications_are_rejected(snapshot_overlay):
    snapshot, overlay = snapshot_overlay
    existing = {
        "type": "Feature", "geometry": venue()["geometry"],
        "properties": {"osm_id": "node/123", "name": "Original", "tags": {"amenity": "restaurant"}, "categories": []},
    }
    unchanged = deepcopy(existing)
    assert merge_qualified_cafes(snapshot, [existing], overlay_path=overlay) == [unchanged]
    assert existing == unchanged
    (snapshot / "pois.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": [existing]}), encoding="utf-8",
    )
    assert [row["cafe_id"] for row in approved_cafe_rows(snapshot, overlay_path=overlay)] == ["node/9"]
    write_overlay(overlay, [venue(), venue()])
    with pytest.raises(ValueError, match="repeated OSM ID"):
        qualified_cafe_features(snapshot, overlay_path=overlay)


def test_overlay_uses_projected_district_context_not_only_district(snapshot_overlay):
    snapshot, overlay = snapshot_overlay
    write_overlay(overlay, [
        venue("node/1"), venue("way/2", x=500400 + CONTEXT_BUFFER_M - 10),
        venue("relation/3", x=500400 + CONTEXT_BUFFER_M + 10),
    ])
    features = qualified_cafe_features(snapshot, overlay_path=overlay)
    assert [feature["properties"]["osm_id"] for feature in features] == ["node/1", "way/2"]
    assert [feature["properties"]["district"] for feature in features] == ["Fixture", None]
    assert features[1]["properties"]["position_method"] == "bbox_center"
    rows = approved_cafe_rows(snapshot, overlay_path=overlay)
    assert [row["cafe_id"] for row in rows] == ["node/9", "node/1", "way/2"]
    assert set(rows[1]) == set(qualified_cafes.CAFE_FIELDS)
    assert rows[1]["category"] == "cafe"
    assert rows[1]["source"] == "https://www.openstreetmap.org/node/1"


def test_missing_overlay_and_nonproject_snapshot_leave_inputs_unchanged(snapshot_overlay, monkeypatch):
    snapshot, overlay = snapshot_overlay
    monkeypatch.setattr(qualified_cafes, "DEFAULT_OVERLAY", overlay)
    assert qualified_cafe_features(snapshot) == []
    assert read_layer(snapshot, "pois") == []
    assert [row["cafe_id"] for row in approved_cafe_rows(snapshot)] == ["node/9"]
    assert qualified_cafe_features(snapshot, overlay_path=overlay.with_name("missing.geojson")) == []


def test_missing_overlay_preserves_map_points_without_optional_osm_ids(snapshot_overlay):
    snapshot, overlay = snapshot_overlay
    point = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [69.245, 41.275]},
             "properties": {"name": "Synthetic map point", "categories": ["cafe"]}}
    assert merge_qualified_cafes(snapshot, [point], overlay_path=overlay.with_name("missing.geojson")) == [point]


def test_project_snapshot_read_layer_merges_only_pois(snapshot_overlay, monkeypatch):
    _, overlay = snapshot_overlay
    snapshot = ROOT / "data" / "raw" / "osm_yakkasaroy"
    monkeypatch.setattr(qualified_cafes, "DEFAULT_OVERLAY", overlay.with_name("missing.geojson"))
    base = read_layer(snapshot, "pois")
    longitude, latitude = base[0]["geometry"]["coordinates"]
    feature = venue("relation/99999999999999999999")
    feature["geometry"]["coordinates"] = [longitude, latitude]
    write_overlay(overlay, [feature])
    monkeypatch.setattr(qualified_cafes, "DEFAULT_OVERLAY", overlay)
    merged = read_layer(snapshot, "pois")
    assert len(merged) == len(base) + 1
    assert merged[:-1] == base
    assert merged[-1]["properties"]["tags"]["amenity"] == "restaurant"
    assert all("qualification" not in row["properties"] for row in read_layer(snapshot, "streets"))


def test_preparer_accepts_qualified_allowlist_and_rejects_arbitrary_branch(snapshot_overlay, tmp_path, monkeypatch):
    snapshot, overlay = snapshot_overlay
    monkeypatch.setattr(preparation, "district_snapshot", lambda _: snapshot)
    monkeypatch.setattr(preparation, "approved_cafe_rows", lambda path: approved_cafe_rows(path, overlay_path=overlay))
    monkeypatch.setattr(preparation, "load_source", lambda _: {
        "r1": {"business_name": "Synthetic Restaurant", "text": "Synthetic customer review."},
    })
    decisions = {
        "checked_at": "2026-12-13", "source": "synthetic_test_fixture", "license": "test_permission",
        "source_release_url": "https://example.invalid/release", "excluded": [],
        "approved": [{
            "business_name": "Synthetic Restaurant", "review_ids": ["r1"], "cafe_id": "node/123", "district": "fixture",
            "linkage_method": "source_branch_identifier", "evidence_url": "https://example.invalid/branch",
            "linkage_note": "Synthetic fixture; never used as project evidence.",
        }],
    }
    path = tmp_path / "decisions.json"
    path.write_text(json.dumps(decisions), encoding="utf-8")
    output = tmp_path / "prepared"
    report = preparation.prepare(tmp_path / "unused", path, output)
    assert report["approved_branches"] == 1
    with (output / "cafes.csv").open(encoding="utf-8", newline="") as stream:
        (row,) = list(csv.DictReader(stream))
    assert row["cafe_id"] == "node/123"
    assert row["category"] == "cafe"
    decisions["approved"][0]["cafe_id"] = "node/999"
    path.write_text(json.dumps(decisions), encoding="utf-8")
    with pytest.raises(ValueError, match="absent from its cafe allowlist"):
        preparation.prepare(tmp_path / "unused", path, tmp_path / "rejected")
