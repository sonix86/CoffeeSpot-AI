"""Build a cached mapped water and restricted-area exclusion layer."""

import argparse
import gzip
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from shapely.geometry import LineString, Polygon, mapping, shape
from shapely.ops import polygonize_full, unary_union

from .collect_geography import LICENSE_URL, OUTPUT, ROOT, read_json, validate_response, write_json


QUERY = ROOT / "config" / "yakkasaroy-exclusions.overpassql"
ENDPOINT = "https://maps.vk.com/osm/tools/overpass/api/interpreter"


def points(geometry):
    if not geometry or any(vertex is None for vertex in geometry):
        return []
    return [(vertex["lon"], vertex["lat"]) for vertex in geometry]


def ring_area(lines):
    polygons, cuts, dangles, invalid = polygonize_full(lines)
    if any(not group.is_empty for group in (cuts, dangles, invalid)):
        return None
    return unary_union(polygons)


def area_geometry(element):
    if element["type"] == "way":
        ring = points(element.get("geometry"))
        return Polygon(ring) if len(ring) >= 4 and ring[0] == ring[-1] else None

    if element["type"] != "relation" or element["tags"].get("type") != "multipolygon":
        return None
    rings = {"inner": [], "outer": []}
    for member in element.get("members", []):
        role = member.get("role") or "outer"
        if role not in rings:
            continue
        coordinates = points(member.get("geometry"))
        if member["type"] != "way" or len(coordinates) < 2:
            return None
        rings[role].append(LineString(coordinates))
    outer, inner = (ring_area(rings[role]) for role in ("outer", "inner"))
    if outer is None or inner is None:
        return None
    return outer.difference(inner)


def exclusion_export(payload, district, endpoint, retrieved_at):
    validate_response(payload)
    features = []
    unusable = 0
    for element in payload["elements"]:
        geometry = area_geometry(element)
        if geometry is None or geometry.geom_type not in ("Polygon", "MultiPolygon") or geometry.is_empty or not geometry.is_valid:
            unusable += 1
            continue
        if not geometry.intersects(district):
            continue
        tags = element["tags"]
        water = tags.get("natural") == "water" or tags.get("waterway") == "riverbank" or tags.get("landuse") == "reservoir"
        kind = element["type"]
        osm_id = element["id"]
        features.append({
            "type": "Feature", "geometry": mapping(geometry), "properties": {
                "osm_id": f"{kind}/{osm_id}", "category": "water" if water else "restricted_area",
                "source": f"https://www.openstreetmap.org/{kind}/{osm_id}",
            },
        })
    features.sort(key=lambda feature: feature["properties"]["osm_id"])
    return {
        "type": "FeatureCollection", "features": features, "properties": {
            "osm_data_at": payload["osm3s"]["timestamp_osm_base"], "retrieved_at": retrieved_at,
            "endpoint": endpoint, "attribution": "© OpenStreetMap contributors", "license": LICENSE_URL,
            "returned_objects": len(payload["elements"]), "unusable_polygon_objects": unusable,
        },
    }


def download_response(endpoint):
    query_string = urlencode({"data": QUERY.read_text(encoding="utf-8")})
    request = Request(f"{endpoint}?{query_string}", headers={
        "User-Agent": "CoffeeSpotAI/0.1 academic project", "Accept-Encoding": "gzip",
    })
    with urlopen(request, timeout=90) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return json.loads(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--response", type=Path, help="Previously retrieved complete Overpass JSON")
    source.add_argument("--refresh", action="store_true", help="Make a one-off Overpass request")
    parser.add_argument("--endpoint", default=ENDPOINT)
    parser.add_argument("--snapshot", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        if args.response:
            payload = read_json(args.response)
            completed_at = datetime.fromtimestamp(args.response.stat().st_mtime)
        else:
            payload = download_response(args.endpoint)
            completed_at = datetime.now()
        district = shape(read_json(args.snapshot / "district.geojson")["geometry"])
        layer = exclusion_export(payload, district, args.endpoint, completed_at.astimezone().isoformat(timespec="seconds"))
        path = args.snapshot / "exclusions.geojson"
        write_json(path, layer)
        print(f"Wrote {len(layer['features'])} polygon features to {path}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
