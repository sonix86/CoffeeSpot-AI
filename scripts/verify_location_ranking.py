"""Check the exported pilot shortlists against coordinates in the source snapshot."""

import argparse
import csv
from itertools import combinations
import json
from pathlib import Path

from pyproj import Geod
from shapely import STRtree
from shapely.geometry import Point, shape

from src.collect_geography import PROJECT, read_json
from src.geo_features import SNAPSHOT, metric_line, read_layer, walking_tags
from src.rank_locations import PROCESSED, REPORTS


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


def position(row):
    return float(row["longitude"]), float(row["latitude"])


def verify(snapshot, processed, ranking_metrics):
    candidates = read_rows(processed / "candidate_scores.csv")
    shortlist = read_rows(processed / "location_recommendations.csv")
    district = shape(read_json(snapshot / "district.geojson")["geometry"])
    positions = [Point(*position(row)) for row in candidates]
    points_inside = sum(district.contains(point) for point in positions)
    if points_inside != len(candidates) or len(candidates) != ranking_metrics["candidate_count"]:
        raise ValueError("Scored candidates do not match the count of exported points inside the district")
    exclusions = STRtree([shape(item["geometry"]) for item in read_layer(snapshot, "exclusions")])
    violations = sum(exclusions.query(point, predicate="intersects").size > 0 for point in positions)
    if violations or any(not 0 <= float(row["final_location_score"]) <= 100 for row in candidates):
        raise ValueError("A scored point is in an excluded area or has a score outside 0–100")
    shortlist_ids = [row["candidate_id"] for row in shortlist]
    candidate_positions = {row["candidate_id"]: position(row) for row in candidates}
    if shortlist_ids != ranking_metrics["reference_shortlist_ids"] or any(
        candidate_positions.get(row["candidate_id"]) != position(row) for row in shortlist
    ):
        raise ValueError("The exported shortlist does not match the score table and ranking record")

    geodesic = Geod(ellps="WGS84")
    pair_distances = [geodesic.inv(*position(left), *position(right))[2] for left, right in combinations(shortlist, 2)]
    if pair_distances and min(pair_distances) < ranking_metrics["shortlist_minimum_separation_m"] - 1:
        raise ValueError("Two shortlisted areas violate the minimum separation")

    places = {
        item["properties"]["osm_id"]: item["geometry"]["coordinates"]
        for item in read_layer(snapshot, "pois") if "cafe" in item["properties"]["categories"]
    }
    walkable_lines = [metric_line(line) for line in read_layer(snapshot, "streets") if walking_tags(line["properties"]["tags"])]
    cafe_distance_errors = []
    street_distance_errors = []
    for row in shortlist:
        longitude, latitude = position(row)
        if nearby := row["nearest_cafe_id"]:
            measured = geodesic.inv(longitude, latitude, *places[nearby])[2]
            cafe_distance_errors.append(abs(measured - float(row["nearest_cafe_distance_m"])))
        point = Point(*PROJECT.transform(longitude, latitude))
        street_distance = min(line.distance(point) for line in walkable_lines)
        street_distance_errors.append(abs(street_distance - float(row["nearest_walkable_street_distance_m"])))
    if max(cafe_distance_errors, default=0) > 1 or max(street_distance_errors, default=0) > 0.1:
        raise ValueError("At least one reported café or street distance exceeds the verification tolerance")

    return {
        "candidates_inside_district": points_inside,
        "candidates_inside_excluded_areas": int(violations),
        "shortlist_count": len(shortlist),
        "minimum_shortlist_geodesic_separation_m": round(min(pair_distances), 2) if pair_distances else None,
        "cafes_with_geodesic_checks": len(cafe_distance_errors),
        "largest_cafe_distance_difference_m": round(max(cafe_distance_errors), 3) if cafe_distance_errors else None,
        "street_distances_checked": len(street_distance_errors),
        "largest_street_distance_difference_m": round(max(street_distance_errors), 3) if street_distance_errors else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    parser.add_argument("--processed", type=Path, default=PROCESSED)
    parser.add_argument("--reports", type=Path, default=REPORTS)
    args = parser.parse_args()
    metrics = args.reports / "metrics"
    results = verify(args.snapshot, args.processed, read_json(metrics / "location_ranking.json"))
    value = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    (metrics / "location_validation.json").write_text(value, encoding="utf-8")
    print(value, end="")


if __name__ == "__main__":
    main()
