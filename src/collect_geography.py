"""Prepare the one-district OSM pilot from a cached Overpass response."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pyproj import Transformer
from shapely.geometry import LineString, Point, box, mapping, shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[1]
QUERY = ROOT / "config" / "yakkasaroy.overpassql"
OUTPUT = ROOT / "data" / "raw" / "osm_yakkasaroy"
CACHE = ROOT / "data" / ".cache" / "overpass_yakkasaroy.json.gz"
BOUNDARY_SOURCE = "https://www.openstreetmap.org/relation/2443769"
LICENSE_URL = "https://opendatacommons.org/licenses/odbl/1-0/"
DEFAULT_ENDPOINT = "https://overpass-api.de/api/interpreter"
CONTEXT_BUFFER_M = 1_000
QUERY_BOUNDS = (69.200, 41.243, 69.287, 41.322)
DISTRICT = "Yakkasaroy"
PROJECT = Transformer.from_crs("EPSG:4326", "EPSG:32642", always_xy=True)
TAG_FIELDS = (
    "amenity", "shop", "office", "building", "highway", "railway", "station", "subway",
    "bus", "public_transport", "cuisine", "access", "foot", "footway", "area", "surface",
    "bridge", "tunnel", "addr:street", "addr:housenumber",
)


def read_json(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def query_digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_response(payload):
    if payload.get("remark") or not payload.get("osm3s", {}).get("timestamp_osm_base"):
        raise ValueError(f"Incomplete Overpass response: {payload.get('remark', 'missing source timestamp')}")
    if not payload.get("elements"):
        raise ValueError("The Overpass response contains no elements")


def fetch_response(path, endpoint):
    """Perform a manual refresh; the application consumes the exported snapshot offline."""
    query_text = QUERY.read_text(encoding="utf-8")
    query = urlencode({"data": query_text})
    request = Request(
        f"{endpoint}?{query}",
        headers={"User-Agent": "CoffeeSpotAI/0.1 academic project", "Accept-Encoding": "gzip"},
    )
    with urlopen(request, timeout=180) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    payload = json.loads(body)
    validate_response(payload)
    capture = {
        "retrieved_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "endpoint": endpoint,
        "query_sha256": query_digest(query_text),
        "payload": payload,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as stream:
        json.dump(capture, stream, ensure_ascii=False, separators=(",", ":"))
    temporary.replace(path)
    return capture


def categories(tags):
    """Return independent POI categories for one map object."""
    values = []
    amenity, shop, building = (tags.get(key) for key in ("amenity", "shop", "building"))
    if amenity == "cafe":
        values.append("cafe")
    elif shop == "coffee":
        values.append("coffee_retail")
    if tags.get("office") not in (None, "no", "vacant", "disused"):
        values.append("office_site")
    if building == "office":
        values.append("office_building")
    if amenity in ("university", "college", "school"):
        values.append(amenity)
    elif building in ("university", "college"):
        values.append("higher_education_building")
    if building in ("apartments", "residential"):
        values.append("residential_building")
    if building in ("commercial", "retail"):
        values.append("commercial_building")
    if shop in ("mall", "supermarket", "department_store"):
        values.append(shop)
    if tags.get("highway") == "bus_stop" or (
        tags.get("bus") == "yes" and tags.get("public_transport") in ("platform", "stop_position")
    ):
        values.append("bus_stop_mapping")
    if tags.get("railway") in ("station", "halt") and (
        tags.get("station") == "subway" or tags.get("subway") == "yes"
    ):
        values.append("metro_station")
    if tags.get("railway") == "subway_entrance":
        values.append("metro_entrance")
    return values


def feature(element, geometry, properties):
    osm_type, osm_id = element["type"], element["id"]
    tags = element.get("tags", {})
    return {
        "type": "Feature",
        "geometry": mapping(geometry),
        "properties": {
            "osm_id": f"{osm_type}/{osm_id}",
            "name": tags.get("name") or tags.get("name:en") or tags.get("name:uz") or tags.get("name:ru"),
            "source": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
            "tags": {key: tags[key] for key in TAG_FIELDS if key in tags},
            **properties,
        },
    }


def collect_features(elements, district):
    if district.geom_type not in ("Polygon", "MultiPolygon") or not district.is_valid:
        raise ValueError("Expected a valid district polygon")
    projected = transform(PROJECT.transform, district)
    coverage = projected.buffer(CONTEXT_BUFFER_M)
    if not transform(PROJECT.transform, box(*QUERY_BOUNDS)).covers(coverage):
        raise ValueError("Query bounds do not cover the full projected district buffer")

    stats = Counter()
    points, streets = [], []
    for element in elements:
        tags = element.get("tags", {})
        if "geometry" in element:
            vertices = [(vertex["lon"], vertex["lat"]) for vertex in element["geometry"] if vertex]
            if len(vertices) < 2 or len(vertices) != len(element["geometry"]):
                stats["unusable_street_geometry"] += 1
                continue
            line = LineString(vertices)
            line_m = transform(PROJECT.transform, line)
            if line_m.intersects(coverage):
                in_district_length = line_m.intersection(projected).length
                streets.append(feature(element, line, {"length_in_district_m": round(in_district_length, 2)}))
            continue

        labels = categories(tags)
        if not labels:
            stats["unclassified_pois"] += 1
            continue
        center = element if element["type"] == "node" else element.get("center", {})
        if "lon" not in center or "lat" not in center:
            stats["pois_without_coordinates"] += 1
            continue
        point = Point(center["lon"], center["lat"])
        if not coverage.covers(transform(PROJECT.transform, point)):
            stats["pois_outside_buffer"] += 1
            continue
        points.append(feature(element, point, {
            "categories": labels,
            "district": DISTRICT if district.covers(point) else None,
            "position_method": "mapped_node" if element["type"] == "node" else "bbox_center",
        }))

    for features in (points, streets):
        features.sort(key=lambda record: record["properties"]["osm_id"])
        ids = [record["properties"]["osm_id"] for record in features]
        if len(ids) != len(set(ids)):
            raise ValueError("Unexpected repeated OpenStreetMap object IDs")
    if not points or not streets:
        raise ValueError("Expected both points of interest and street ways")
    return points, streets, stats


def write_cafes(path, points, retrieved_at):
    fields = (
        "cafe_id", "name", "latitude", "longitude", "district", "category", "coffee_shop_tag",
        "position_method", "source", "retrieval_date",
    )
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for item in points:
            props = item["properties"]
            if not {"cafe", "coffee_retail"}.intersection(props["categories"]):
                continue
            lon, lat = item["geometry"]["coordinates"]
            writer.writerow({
                "cafe_id": props["osm_id"],
                "name": props["name"],
                "latitude": lat,
                "longitude": lon,
                "district": props["district"],
                "category": "cafe" if "cafe" in props["categories"] else "coffee_retail",
                "coffee_shop_tag": "coffee_shop" in props["tags"].get("cuisine", "").split(";"),
                "position_method": props["position_method"],
                "source": props["source"],
                "retrieval_date": retrieved_at[:10],
            })


def save_snapshot(capture, output):
    payload = capture["payload"]
    validate_response(payload)
    if capture["query_sha256"] != query_digest(QUERY.read_text(encoding="utf-8")):
        raise ValueError("The cache was collected using a different Overpass query")
    boundary_path = output / "district.geojson"
    boundary = read_json(boundary_path)
    points, streets, stats = collect_features(payload["elements"], shape(boundary["geometry"]))

    for filename, features in (("pois.geojson", points), ("streets.geojson", streets)):
        write_json(output / filename, {"type": "FeatureCollection", "features": features})
    write_cafes(output / "cafes.csv", points, capture["retrieved_at"])
    metadata = {
        "district": DISTRICT,
        "boundary_source": BOUNDARY_SOURCE,
        "attribution": "© OpenStreetMap contributors",
        "license": LICENSE_URL,
        "endpoint": capture["endpoint"],
        "osm_data_at": payload["osm3s"]["timestamp_osm_base"],
        "retrieved_at": capture["retrieved_at"],
        "query_sha256": capture["query_sha256"],
        "output_crs": "EPSG:4326",
        "measurement_crs": "EPSG:32642",
        "context_buffer_m": CONTEXT_BUFFER_M,
        "input_rows": len(payload["elements"]),
        "point_rows": len(points),
        "street_rows": len(streets),
        "quality_counts": stats,
    }
    write_json(output / "metadata.json", metadata)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--refresh", action="store_true", help="Run one Overpass request and replace the cache")
    options = parser.parse_args()

    capture = fetch_response(options.cache, options.endpoint) if options.refresh else read_json(options.cache)
    metadata = save_snapshot(capture, options.output)
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
