"""Load explicitly evidenced coffee competitors without changing their OSM tags.

The optional overlay is a curated FeatureCollection, not an OSM retagging rule.
Only project district snapshots consume it by default. An explicit overlay_path
allows isolated fixtures and other callers to opt in to the same validation.
"""

import csv
from datetime import date
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

from shapely.geometry import Point, shape
from shapely.ops import transform

from .collect_geography import CONTEXT_BUFFER_M, PROJECT, ROOT, read_json


DEFAULT_OVERLAY = ROOT / "data" / "raw" / "qualified_coffee_venues.geojson"
CAFE_FIELDS = (
    "cafe_id", "name", "latitude", "longitude", "district", "category", "coffee_shop_tag",
    "position_method", "source", "retrieval_date",
)
QUALIFICATION_FIELDS = (
    "qualified_category", "source_snapshot", "coffee_service_evidence_url", "branch_evidence_url",
    "checked_at", "qualification_note",
)
OSM_ID = re.compile(r"(?:node|way|relation)/[1-9][0-9]*\Z")


def _text(properties, field):
    value = properties.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Qualified coffee venue requires non-empty {field}")
    return value


def _web_url(properties, field):
    value = _text(properties, field)
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError(f"Qualified coffee venue requires an HTTP(S) {field}")
    return parsed


def _validated_feature(feature):
    if not isinstance(feature, dict) or feature.get("type") != "Feature":
        raise ValueError("Qualified coffee venues must contain GeoJSON Features")
    properties = feature.get("properties")
    if not isinstance(properties, dict):
        raise ValueError("Qualified coffee venue requires properties")
    identifier = _text(properties, "osm_id")
    if not OSM_ID.fullmatch(identifier):
        raise ValueError("Qualified coffee venue requires a real OSM node/way/relation ID")
    _text(properties, "name")
    tags = properties.get("original_osm_tags")
    if (
        not isinstance(tags, dict) or tags.get("amenity") != "restaurant"
        or any(not isinstance(key, str) or not isinstance(value, str) for key, value in tags.items())
    ):
        raise ValueError("Qualified coffee venue must retain original restaurant OSM tags")
    source = _web_url(properties, "source_osm_url")
    if (
        source.scheme != "https" or source.netloc not in {"openstreetmap.org", "www.openstreetmap.org"}
        or source.path != f"/{identifier}" or source.query or source.fragment
    ):
        raise ValueError("Qualified coffee venue source_osm_url must match its OSM ID")
    for field in QUALIFICATION_FIELDS:
        _text(properties, field)
    if properties["qualified_category"] != "coffee_serving_restaurant":
        raise ValueError("Unsupported qualified coffee venue category")
    _web_url(properties, "coffee_service_evidence_url")
    _web_url(properties, "branch_evidence_url")
    try:
        date.fromisoformat(properties["checked_at"])
    except ValueError as error:
        raise ValueError("Qualified coffee venue checked_at must be an ISO date") from error

    geometry = feature.get("geometry")
    coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
    if (
        not isinstance(geometry, dict) or geometry.get("type") != "Point"
        or not isinstance(coordinates, (list, tuple)) or len(coordinates) != 2
        or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
               for value in coordinates)
        or not -180 <= coordinates[0] <= 180 or not -90 <= coordinates[1] <= 90
    ):
        raise ValueError("Qualified coffee venue requires finite longitude/latitude Point coordinates")
    point = Point(*coordinates)
    projected = transform(PROJECT.transform, point)
    if not all(math.isfinite(value) for value in (projected.x, projected.y)):
        raise ValueError("Qualified coffee venue coordinates cannot be projected")
    return properties, point, projected


def _project_snapshot(snapshot):
    snapshot = Path(snapshot).resolve()
    return snapshot.parent == (ROOT / "data" / "raw").resolve() and snapshot.name.startswith("osm_")


def qualified_cafe_features(snapshot, *, overlay_path=None):
    """Return validated overlay cafes inside the snapshot's district context.

    Omitting overlay_path restricts use to the project's data/raw/osm_* snapshots.
    Passing a path is an explicit opt-in for other snapshots, including fixtures.
    Missing overlay files leave the snapshot unchanged.
    """
    snapshot = Path(snapshot)
    if overlay_path is None and not _project_snapshot(snapshot):
        return []
    path = Path(overlay_path) if overlay_path is not None else DEFAULT_OVERLAY
    if not path.is_file():
        return []
    layer = read_json(path)
    if layer.get("type") != "FeatureCollection" or not isinstance(layer.get("features"), list):
        raise ValueError("Qualified coffee venues must contain a GeoJSON FeatureCollection")
    validated, identifiers = [], set()
    for feature in layer["features"]:
        properties, point, projected = _validated_feature(feature)
        if properties["osm_id"] in identifiers:
            raise ValueError("Qualified coffee venues contain a repeated OSM ID")
        identifiers.add(properties["osm_id"])
        validated.append((properties, point, projected))
    if not validated:
        return []
    boundary = read_json(snapshot / "district.geojson")
    district = shape(boundary["geometry"])
    if district.geom_type not in {"Polygon", "MultiPolygon"} or district.is_empty or not district.is_valid:
        raise ValueError("Qualified coffee venues require a valid district polygon")
    context = transform(PROJECT.transform, district).buffer(CONTEXT_BUFFER_M)
    features = []
    for properties, point, projected in validated:
        if not context.covers(projected):
            continue
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [point.x, point.y]},
            "properties": {
                "osm_id": properties["osm_id"], "name": properties["name"],
                "source": properties["source_osm_url"],
                "tags": dict(properties["original_osm_tags"]), "categories": ["cafe"],
                "district": boundary["properties"]["district"] if district.covers(point) else None,
                "position_method": "mapped_node" if properties["osm_id"].startswith("node/") else "bbox_center",
                "qualification": {
                    key: value for key, value in properties.items()
                    if key not in {"osm_id", "name", "original_osm_tags"}
                },
            },
        })
    return features


def merge_qualified_cafes(snapshot, base_features, *, overlay_path=None):
    """Append qualified cafes only when their OSM IDs are absent from base POIs."""
    qualified = qualified_cafe_features(snapshot, overlay_path=overlay_path)
    if not qualified:
        return list(base_features)
    existing_ids = {feature["properties"].get("osm_id") for feature in base_features}
    additions = [
        feature for feature in qualified
        if feature["properties"]["osm_id"] not in existing_ids
    ]
    return [*base_features, *additions]


def approved_cafe_rows(snapshot, *, overlay_path=None):
    """Combine mapped cafe CSV rows with exactly the same qualified POI overlay."""
    snapshot = Path(snapshot)
    with (snapshot / "cafes.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = [{field: row.get(field, "") for field in CAFE_FIELDS} for row in csv.DictReader(stream)]
    existing_ids = {row["cafe_id"] for row in rows}
    pois_path = snapshot / "pois.geojson"
    if not pois_path.is_file():
        pois_path = pois_path.with_suffix(".geojson.gz")
    base_features = []
    if pois_path.is_file():
        layer = read_json(pois_path)
        if layer.get("type") != "FeatureCollection" or not isinstance(layer.get("features"), list):
            raise ValueError("pois must contain a GeoJSON FeatureCollection")
        base_features = layer["features"]
    features = merge_qualified_cafes(snapshot, base_features, overlay_path=overlay_path)
    for feature in features[len(base_features):]:
        properties = feature["properties"]
        if properties["osm_id"] in existing_ids:
            continue
        longitude, latitude = feature["geometry"]["coordinates"]
        rows.append({
            "cafe_id": properties["osm_id"], "name": properties["name"],
            "latitude": str(latitude), "longitude": str(longitude),
            "district": properties["district"] or "", "category": "cafe",
            "coffee_shop_tag": str("coffee_shop" in properties["tags"].get("cuisine", "").split(";")),
            "position_method": properties["position_method"], "source": properties["source"],
            "retrieval_date": properties["qualification"]["checked_at"],
        })
        existing_ids.add(properties["osm_id"])
    return rows
