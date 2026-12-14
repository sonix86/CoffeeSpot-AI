"""Generate site-search candidates and calculate mapped geographic features."""

import argparse
import csv
import json
import math
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from pyproj import Transformer
from shapely import STRtree, intersection, length
from shapely.geometry import Point, shape
from shapely.ops import transform

from .collect_geography import OUTPUT as SNAPSHOT, PROJECT, ROOT, read_json


UNPROJECT = Transformer.from_crs("EPSG:32642", "EPSG:4326", always_xy=True)
DEFAULT_OUTPUT = ROOT / "data" / "processed" / "candidate_features.csv"
DEFAULT_GRID_M = 200
DEFAULT_RADIUS_M = 500
DEFAULT_ACCESS_M = 60
NEAR_DUPLICATE_M = 30
PEDESTRIAN_WAYS = {"footway", "pedestrian", "path", "steps", "living_street"}
LOCAL_ROADS = {"residential", "unclassified", "secondary", "tertiary"}
FOOT_ACCESS = {"yes", "designated", "permissive", "official", "public"}
RESTRICTED = {"no", "private", "customers", "permit", "delivery", "agricultural", "forestry", "use_sidepath"}
POINT_LAYERS = {
    "nearby_offices": {"office_site"},
    "nearby_office_buildings": {"office_building"},
    "nearby_universities": {"university"},
    "nearby_residential_buildings": {"residential_building"},
    "nearby_shopping_centers": {"mall"},
    "nearby_commercial_facilities": {"commercial_building", "mall", "supermarket", "department_store"},
    "nearby_transport_stops": {"bus_stop_mapping"},
    "nearby_metro_entrances": {"metro_entrance"},
}
LIST_FIELDS = {"nearby_cafe_ids", "nearby_cafe_name_distance_json"}
FEATURE_FIELDS = (
    "candidate_id", "latitude", "longitude", "easting_m", "northing_m", "district",
    "nearby_cafes_300m", "nearby_cafes_500m", "nearby_cafes_1000m",
    "nearest_cafe_distance_m", "nearest_cafe_id", "nearest_cafe_name",
    "competition_radius_m", "nearby_cafes_at_competition_radius", "competition_intensity",
    "nearby_cafe_ids", "nearby_coffee_shop_tagged", "nearby_unnamed_cafes", "feature_radius_m",
    *POINT_LAYERS,
    "nearest_metro_distance_m", "nearest_walkable_street_distance_m", "pedestrian_network_length_m",
    "nearby_cafe_name_distance_json",
)


def projected_coordinates(row):
    return PROJECT.transform(float(row["longitude"]), float(row["latitude"]))


@dataclass(frozen=True)
class Place:
    osm_id: str
    name: str | None
    x: float
    y: float
    categories: tuple[str, ...]
    coffee_shop: bool = False
    approximate_position: bool = False
    qualified_restaurant: bool = False


def walking_tags(tags):
    """Screen mapped way types and access tags for plausible pedestrian access."""
    highway = tags.get("highway")
    access, foot = tags.get("access"), tags.get("foot")
    if tags.get("area") == "yes" or access in RESTRICTED or foot in RESTRICTED:
        return False
    if highway in PEDESTRIAN_WAYS or highway in LOCAL_ROADS:
        return True
    return highway in {"primary", "service"} and (foot in FOOT_ACCESS or access in FOOT_ACCESS)


def read_layer(directory, name):
    directory = Path(directory)
    path = directory / f"{name}.geojson"
    if not path.is_file():
        path = path.with_suffix(".geojson.gz")
    features = []
    if path.is_file():
        layer = read_json(path)
        if layer.get("type") != "FeatureCollection" or not isinstance(layer.get("features"), list):
            raise ValueError(f"{path.name} must contain a GeoJSON FeatureCollection")
        features = layer["features"]
    if name == "pois":
        from .qualified_cafes import merge_qualified_cafes

        return merge_qualified_cafes(directory, features)
    return features


def load_places(features):
    places = []
    for feature in features:
        props = feature["properties"]
        point = shape(feature["geometry"])
        if point.geom_type != "Point" or point.is_empty:
            raise ValueError("POI features must have non-empty Point geometry")
        x, y = PROJECT.transform(point.x, point.y)
        cuisine = props.get("tags", {}).get("cuisine", "").split(";")
        places.append(Place(
            props["osm_id"], props.get("name"), x, y, tuple(props["categories"]),
            any(value.strip() == "coffee_shop" for value in cuisine), props.get("position_method") == "bbox_center",
            props.get("qualification", {}).get("qualified_category") == "coffee_serving_restaurant",
        ))
    return places


def deduplicate_named_places(places):
    """Conservatively merge nearby, same-named map objects without losing aliases."""
    def preference(place):
        return (not place.coffee_shop, place.approximate_position, place.osm_id)

    by_name = {}
    for place in sorted(places, key=preference):
        name = " ".join(unicodedata.normalize("NFKC", place.name or "").casefold().split())
        by_name.setdefault(name, []).append(place)

    kept = []
    aliases = {}
    for name, matches in by_name.items():
        representatives = []
        for place in matches:
            representative = next((
                item for item in representatives
                if name and math.hypot(place.x - item.x, place.y - item.y) <= NEAR_DUPLICATE_M
            ), None)
            if representative is None:
                representatives.append(place)
            else:
                aliases.setdefault(representative.osm_id, []).append(place.osm_id)
        kept.extend(representatives)
    return kept, aliases


def metric_line(feature):
    geometry = shape(feature["geometry"])
    if geometry.geom_type not in ("LineString", "MultiLineString") or geometry.is_empty:
        raise ValueError("Street features must have non-empty line geometry")
    return transform(PROJECT.transform, geometry)


def generate_grid(district, walk_tree, exclusion_tree, spacing_m, max_walk_distance_m):
    x_min, y_min, x_max, y_max = district.bounds
    grid = []
    counts = {"in_district": 0, "excluded_by_area": 0, "excluded_by_street_proximity": 0, "retained": 0}
    for x in range(math.ceil(x_min / spacing_m) * spacing_m, math.floor(x_max) + 1, spacing_m):
        for y in range(math.ceil(y_min / spacing_m) * spacing_m, math.floor(y_max) + 1, spacing_m):
            point = Point(x, y)
            if not district.contains(point):
                continue
            counts["in_district"] += 1
            if exclusion_tree.query(point, predicate="intersects").size:
                counts["excluded_by_area"] += 1
                continue
            _, distances = walk_tree.query_nearest(point, max_distance=max_walk_distance_m, return_distance=True)
            if not distances.size:
                counts["excluded_by_street_proximity"] += 1
                continue
            grid.append((point, float(distances[0])))
    counts["retained"] = len(grid)
    return grid, counts


def nearby_count(point, places, radius):
    if not places:
        return None
    x, y = point.x, point.y
    return sum(math.hypot(place.x - x, place.y - y) <= radius for place in places)


def competition_features(point, cafes, aliases, radius):
    x, y = point.x, point.y
    distances = sorted(
        ((math.hypot(place.x - x, place.y - y), place) for place in cafes),
        key=lambda pair: (pair[0], pair[1].osm_id),
    )
    nearby = [(distance, place) for distance, place in distances if distance <= radius]
    return {
        **{
            f"nearby_cafes_{distance_m}m": sum(distance <= distance_m for distance, _ in distances) if cafes else None
            for distance_m in (300, 500, 1000)
        },
        "nearest_cafe_distance_m": round(distances[0][0], 2) if distances else None,
        "nearest_cafe_id": distances[0][1].osm_id if distances else None,
        "nearest_cafe_name": distances[0][1].name if distances else None,
        "nearby_cafes_at_competition_radius": len(nearby) if cafes else None,
        "competition_intensity": round(math.fsum(1 - distance / radius for distance, _ in nearby), 6) if cafes else None,
        "nearby_cafe_ids": [place.osm_id for _, place in nearby],
        "nearby_coffee_shop_tagged": sum(place.coffee_shop for _, place in nearby) if cafes else None,
        "nearby_unnamed_cafes": sum(not place.name for _, place in nearby) if cafes else None,
        "nearby_cafe_name_distance_json": [
            {"cafe_id": place.osm_id, "name": place.name, "distance_m": round(distance, 2),
             "alias_cafe_ids": aliases.get(place.osm_id, []),
             **({"venue_type": "Restaurant serving coffee"} if place.qualified_restaurant else {})}
            for distance, place in nearby
        ],
    }


def infrastructure_length(point, path_tree, radius):
    if not len(path_tree.geometries):
        return None
    indices = path_tree.query(point, predicate="dwithin", distance=radius)
    segments = intersection(path_tree.geometries[indices], point.buffer(radius))
    return round(float(length(segments).sum()), 2)


def metric_exclusion(feature):
    geometry = shape(feature["geometry"])
    if geometry.geom_type not in ("Polygon", "MultiPolygon") or geometry.is_empty or not geometry.is_valid:
        raise ValueError("Exclusion features must have valid polygonal geometry")
    return transform(PROJECT.transform, geometry)


def build_candidate_features(
    snapshot: Path = SNAPSHOT, *, competition_radius_m=DEFAULT_RADIUS_M, grid_spacing_m=DEFAULT_GRID_M,
    feature_radius_m=DEFAULT_RADIUS_M, max_walk_distance_m=DEFAULT_ACCESS_M,
) -> tuple[list[dict], dict]:
    snapshot = Path(snapshot)
    if not isinstance(grid_spacing_m, int) or grid_spacing_m <= 0:
        raise ValueError("Grid spacing must be a positive whole number of meters")
    radii = (competition_radius_m, feature_radius_m, max_walk_distance_m)
    if not all(math.isfinite(radius) and radius > 0 for radius in radii):
        raise ValueError("Radii and street proximity must be positive and finite")
    provenance_path = snapshot / "metadata.json"
    provenance = read_json(provenance_path) if provenance_path.is_file() else {}
    context_m = provenance.get("context_buffer_m", 1000)
    if max(radii) > context_m:
        raise ValueError(f"Radii and street proximity must fit the OSM context buffer of {context_m} m")

    boundary = read_json(snapshot / "district.geojson")
    district = boundary["properties"]["district"]
    geographic_polygon = shape(boundary["geometry"])
    if geographic_polygon.geom_type not in ("Polygon", "MultiPolygon") or geographic_polygon.is_empty or not geographic_polygon.is_valid:
        raise ValueError("Candidate generation requires a valid district polygon")
    metric_polygon = transform(PROJECT.transform, geographic_polygon)

    exclusion_path = snapshot / "exclusions.geojson"
    exclusions = [metric_exclusion(feature) for feature in read_layer(snapshot, "exclusions")]
    exclusion_provenance = read_json(exclusion_path).get("properties") if exclusion_path.is_file() else None
    walkable, pedestrian = [], []
    streets = read_layer(snapshot, "streets")
    for feature in streets:
        tags = feature["properties"]["tags"]
        if walking_tags(tags):
            street = metric_line(feature)
            walkable.append(street)
            if tags["highway"] in PEDESTRIAN_WAYS:
                pedestrian.append(street)
    path_tree = STRtree(pedestrian)
    grid, counts = generate_grid(metric_polygon, STRtree(walkable), STRtree(exclusions), grid_spacing_m, max_walk_distance_m)

    poi_features = read_layer(snapshot, "pois")
    qualifications = [feature for feature in poi_features if feature["properties"].get("qualification")]
    all_places = load_places(poi_features)
    source_cafes = [place for place in all_places if "cafe" in place.categories]
    cafes, cafe_aliases = deduplicate_named_places(source_cafes)
    metros = [place for place in all_places if "metro_station" in place.categories]
    by_field = {
        field: [place for place in all_places if categories.intersection(place.categories)]
        for field, categories in POINT_LAYERS.items()
    }
    bus_before = len(by_field["nearby_transport_stops"])
    by_field["nearby_transport_stops"], _ = deduplicate_named_places(by_field["nearby_transport_stops"])

    rows = []
    slug = "-".join(district.casefold().split())
    for point, street_distance in grid:
        x, y = int(point.x), int(point.y)
        longitude, latitude = UNPROJECT.transform(x, y)
        metro_distance = min((math.hypot(place.x - x, place.y - y) for place in metros), default=None)
        row = {
            "candidate_id": f"{slug}-{x}-{y}",
            "latitude": round(latitude, 9),
            "longitude": round(longitude, 9),
            "easting_m": x,
            "northing_m": y,
            "district": district,
            "competition_radius_m": competition_radius_m,
            "feature_radius_m": feature_radius_m,
            "nearest_metro_distance_m": round(metro_distance, 2) if metro_distance is not None else None,
            "nearest_walkable_street_distance_m": round(street_distance, 2),
            "pedestrian_network_length_m": infrastructure_length(point, path_tree, feature_radius_m),
        }
        row.update(competition_features(point, cafes, cafe_aliases, competition_radius_m))
        row.update({name: nearby_count(point, places, feature_radius_m) for name, places in by_field.items()})
        if context_m < 1_000:
            row["nearby_cafes_1000m"] = None
        if context_m < 500:
            row["nearby_cafes_500m"] = None
        if context_m < 300:
            row["nearby_cafes_300m"] = None
        rows.append(row)

    metadata = {
        "district": district,
        "osm_data_at": provenance.get("osm_data_at"),
        "osm_retrieved_at": provenance.get("retrieved_at"),
        "attribution": provenance.get("attribution", "© OpenStreetMap contributors"),
        "license": provenance.get("license"),
        "measurement_crs": "EPSG:32642",
        "output_crs": "EPSG:4326",
        "context_buffer_m": context_m,
        "grid_spacing_m": grid_spacing_m,
        "competition_radius_m": competition_radius_m,
        "feature_radius_m": feature_radius_m,
        "max_walk_distance_m": max_walk_distance_m,
        "candidate_counts": counts,
        "layers": {
            "all_road_ways": len(streets), "walkable_ways": len(walkable), "pedestrian_ways": len(pedestrian),
            "excluded_area_polygons": len(exclusions), "exclusions_layer_available": exclusion_path.is_file(),
            "all_poi_objects": len(all_places), "cafe_tagged_objects": len(source_cafes) - len(qualifications),
            "cafe_groups": len(cafes), "coffee_retail_objects": sum("coffee_retail" in place.categories for place in all_places),
            "bus_mapped_objects": bus_before, "bus_access_groups": len(by_field["nearby_transport_stops"]),
            "metro_stations": len(metros), **{field: len(places) for field, places in by_field.items()},
        },
        "exclusion_provenance": exclusion_provenance,
    }
    if qualifications:
        metadata["layers"]["qualified_coffee_venue_objects"] = len(qualifications)
        metadata["layers"]["coffee_competitor_objects"] = len(source_cafes)
        metadata["qualified_coffee_venues"] = [
            {"osm_id": feature["properties"]["osm_id"], **feature["properties"]["qualification"]}
            for feature in qualifications
        ]
    return rows, metadata


def write_features(path, rows, metadata):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FEATURE_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                field: json.dumps(value, ensure_ascii=False, separators=(",", ":")) if field in LIST_FIELDS else value
                for field, value in row.items()
            })
    path.with_suffix(".json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--grid-spacing-m", type=int, default=DEFAULT_GRID_M)
    parser.add_argument("--competition-radius-m", type=float, default=DEFAULT_RADIUS_M)
    parser.add_argument("--feature-radius-m", type=float, default=DEFAULT_RADIUS_M)
    parser.add_argument("--max-walk-distance-m", type=float, default=DEFAULT_ACCESS_M)
    args = parser.parse_args()
    if args.output.suffix.casefold() != ".csv":
        parser.error("Output must be a CSV file")
    if args.output.with_suffix(".json").resolve() == (args.snapshot / "metadata.json").resolve():
        parser.error("The candidate feature metadata must use a separate file from the snapshot metadata")
    try:
        rows, metadata = build_candidate_features(
            args.snapshot, competition_radius_m=args.competition_radius_m, grid_spacing_m=args.grid_spacing_m,
            feature_radius_m=args.feature_radius_m, max_walk_distance_m=args.max_walk_distance_m,
        )
        write_features(args.output, rows, metadata)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote {len(rows)} candidate locations and feature metadata to {args.output.parent}")


if __name__ == "__main__":
    main()
