"""Rank candidate areas and measure shortlist sensitivity."""

import argparse
import csv
from itertools import groupby
import json
from math import hypot
from pathlib import Path
from statistics import correlation

from .collect_geography import OUTPUT as SNAPSHOT, ROOT
from .geo_features import build_candidate_features, projected_coordinates
from .location_scoring import DEFAULT_WEIGHTS, score_locations


PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
RADIUS_CHECKS = (300, 500, 1_000)
WEIGHT_CHECKS = {
    "lower_competition_priority": {
        "pedestrian": 25, "competition": 40, "market_gap": 20, "accessibility": 10, "facilities": 5,
    },
    "transit_priority": {
        "pedestrian": 25, "competition": 15, "market_gap": 20, "accessibility": 30, "facilities": 10,
    },
}


def select_shortlist(rows, limit, spacing_m, score_field="final_location_score"):
    """Take the strongest areas first and enforce separation in projected meters."""
    if limit < 1 or spacing_m < 0:
        raise ValueError("The shortlist needs a positive limit and nonnegative spacing")
    eligible = [row for row in rows if row.get(score_field) is not None]
    ordered = sorted(eligible, key=lambda row: (-row[score_field], row["candidate_id"]))
    selected = []
    locations = []
    for row in ordered:
        x, y = projected_coordinates(row)
        if all(hypot(x - other_x, y - other_y) >= spacing_m for other_x, other_y in locations):
            selected.append(dict(row, rank=len(selected) + 1))
            locations.append((x, y))
        if len(selected) == limit:
            break
    return selected


def osm_map_url(row):
    latitude, longitude = row["latitude"], row["longitude"]
    return f"https://www.openstreetmap.org/?mlat={latitude:.6f}&mlon={longitude:.6f}#map=18/{latitude:.6f}/{longitude:.6f}"


def baseline_score(row):
    """Combine local office and university counts with distance to a mapped café."""
    facilities = (row.get("nearby_offices") or 0) + (row.get("nearby_universities") or 0)
    distance = row.get("nearest_cafe_distance_m")
    distance_score = min(distance, 1_000) / 1_000 if distance is not None else 0
    return 50 * (facilities / (facilities + 8) + distance_score)


def average_ranks(rows, score_field):
    ranked = sorted(
        (row for row in rows if row.get(score_field) is not None),
        key=lambda row: row[score_field], reverse=True,
    )
    result = {}
    offset = 0
    for _, members in groupby(ranked, key=lambda row: row[score_field]):
        tied_rows = list(members)
        average = offset + (len(tied_rows) + 1) / 2
        result.update({row["candidate_id"]: average for row in tied_rows})
        offset += len(tied_rows)
    return result


def analysis_mode(rows):
    return rows[0]["score_mode"] if rows else None


def compare_rankings(reference, scenario, reference_top, scenario_top, *, scenario_field="final_location_score"):
    reference_by_id = {row["candidate_id"]: row for row in reference if row.get("final_location_score") is not None}
    scenario_by_id = {row["candidate_id"]: row for row in scenario if row.get(scenario_field) is not None}
    common = sorted(reference_by_id.keys() & scenario_by_id.keys())
    reference_ranks = average_ranks((reference_by_id[key] for key in common), "final_location_score")
    scenario_ranks = average_ranks((scenario_by_id[key] for key in common), scenario_field)
    reference_shortlist = {row["candidate_id"] for row in reference_top}
    scenario_shortlist = {row["candidate_id"] for row in scenario_top}
    retained = reference_shortlist & scenario_shortlist
    shortlist_union = reference_shortlist | scenario_shortlist
    overlap = len(retained)
    left = [reference_ranks[key] for key in common]
    right = [scenario_ranks[key] for key in common]
    coefficient = None
    if len(set(left)) > 1 and len(set(right)) > 1:
        coefficient = round(correlation(left, right), 6)
    shifts = []
    if reference_top and scenario_top:
        compared = [projected_coordinates(row) for row in scenario_top]
        for row in reference_top:
            x, y = projected_coordinates(row)
            shifts.append(min(hypot(x - bx, y - by) for bx, by in compared))
    nearby_ids = [row["candidate_id"] for row, distance in zip(reference_top, shifts) if distance <= 250]
    return {
        "common_ranked_candidates": len(common),
        "spearman_rank_correlation": coefficient,
        "shortlist_size": len(scenario_top),
        "shortlist_overlap": overlap,
        "shortlist_jaccard": round(overlap / len(shortlist_union), 6) if shortlist_union else None,
        "mean_distance_to_closest_scenario_shortlist_m": round(sum(shifts) / len(shifts), 1) if shifts else None,
        "reference_areas_within_250m_of_scenario": len(nearby_ids),
        "reference_candidates_within_250m_ids": nearby_ids,
        "reference_first_retained": bool(reference_top and reference_top[0]["candidate_id"] in scenario_shortlist),
        "retained_candidate_ids": sorted(retained),
        "scenario_shortlist_ids": [row["candidate_id"] for row in scenario_top],
    }


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No rows to export to {path.name}")
    fields = list(dict.fromkeys(field for row in rows for field in row))
    if "rank" in fields:
        fields.remove("rank")
        fields.insert(0, "rank")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                field: json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                if isinstance(value, (list, dict)) else value
                for field, value in row.items()
            })


def analyze(snapshot, *, radius_m, grid_spacing_m, top, separation_m, sentiment_rows=None, weights=None):
    candidates, geography_metadata = build_candidate_features(
        snapshot, competition_radius_m=radius_m, grid_spacing_m=grid_spacing_m,
    )
    if not candidates:
        raise ValueError("No eligible candidate areas were found in the snapshotted district")
    effective_weights = dict(DEFAULT_WEIGHTS, **(weights or {}))
    scores = score_locations(candidates, sentiment_rows, weights=effective_weights)
    shortlist = select_shortlist(scores, top, separation_m)
    if not shortlist:
        raise ValueError("No eligible candidates have a location score")
    for row in shortlist:
        row["osm_map_url"] = osm_map_url(row)

    baseline_rows = [dict(row, baseline_score=baseline_score(row)) for row in candidates]
    baseline_top = select_shortlist(baseline_rows, top, separation_m, "baseline_score")
    baseline_comparison = compare_rankings(scores, baseline_rows, shortlist, baseline_top, scenario_field="baseline_score")
    sensitivity_runs = []
    for radius in RADIUS_CHECKS:
        if radius == radius_m:
            continue
        radius_candidates, _ = build_candidate_features(
            snapshot, competition_radius_m=radius, grid_spacing_m=grid_spacing_m,
        )
        changed = score_locations(radius_candidates, sentiment_rows, weights=effective_weights)
        changed_top = select_shortlist(changed, top, separation_m)
        sensitivity_runs.append({
            "name": f"competition_{radius}m", "competition_radius_m": radius,
            "weights": effective_weights, "score_mode": analysis_mode(changed),
            **compare_rankings(scores, changed, shortlist, changed_top),
        })
    for name, setting in WEIGHT_CHECKS.items():
        changed = score_locations(candidates, sentiment_rows, weights=setting)
        changed_top = select_shortlist(changed, top, separation_m)
        sensitivity_runs.append({
            "name": name, "competition_radius_m": radius_m, "weights": setting, "score_mode": analysis_mode(changed),
            **compare_rankings(scores, changed, shortlist, changed_top),
        })
    comparison_spacing = 250 if grid_spacing_m != 250 else 200
    alternate_grid, _ = build_candidate_features(
        snapshot, competition_radius_m=radius_m, grid_spacing_m=comparison_spacing,
    )
    changed = score_locations(alternate_grid, sentiment_rows, weights=effective_weights)
    changed_top = select_shortlist(changed, top, separation_m)
    sensitivity_runs.append({
        "name": f"candidate_grid_{comparison_spacing}m", "competition_radius_m": radius_m,
        "grid_spacing_m": comparison_spacing, "weights": effective_weights, "score_mode": analysis_mode(changed),
        **compare_rankings(scores, changed, shortlist, changed_top),
    })
    for row in shortlist:
        candidate_id = row["candidate_id"]
        row["sensitivity_scenario_count"] = len(sensitivity_runs)
        row["sensitivity_same_point_count"] = sum(candidate_id in run["retained_candidate_ids"] for run in sensitivity_runs)
        row["sensitivity_nearby_area_count"] = sum(
            candidate_id in run["reference_candidates_within_250m_ids"] for run in sensitivity_runs
        )
    return scores, shortlist, {
        "candidate_count": len(candidates),
        "scoreable_candidate_count": len(average_ranks(scores, "final_location_score")),
        "shortlist_size": len(shortlist),
        "score_mode": shortlist[0]["score_mode"],
        "competition_radius_m": radius_m,
        "grid_spacing_m": grid_spacing_m,
        "shortlist_minimum_separation_m": separation_m,
        "weights": effective_weights,
        "sentiment_supplied": bool(sentiment_rows),
        "reference_shortlist_ids": [row["candidate_id"] for row in shortlist],
        "geography": geography_metadata,
        "baseline": baseline_comparison,
        "sensitivity": sensitivity_runs,
    }


def read_sentiment(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        required = {"cafe_id", "independent_review_count", "shrunk_negative_probability", "coverage"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Use the café-level CSV produced by src.cafe_sentiment")
        return list(reader)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    parser.add_argument("--output-dir", type=Path, default=PROCESSED)
    parser.add_argument("--reports-dir", type=Path, default=REPORTS)
    parser.add_argument("--sentiment", type=Path, help="Approved local café aggregates from src.cafe_sentiment")
    parser.add_argument("--weights", type=Path, help="Optional JSON object with scoring weights")
    parser.add_argument("--radius", type=int, default=500, help="Competition radius in meters")
    parser.add_argument("--grid-spacing", type=int, default=200, help="Candidate grid spacing in meters")
    parser.add_argument("--separation", type=int, default=450, help="Minimum distance between final areas in meters")
    parser.add_argument("--top", type=int, default=8, help="Maximum number of final recommendations")
    args = parser.parse_args()
    if not 100 <= args.radius <= 1_000 or args.grid_spacing < 50 or args.separation < 0 or not 1 <= args.top <= 10:
        parser.error("Use radius 100–1000 m, grid spacing at least 50 m, nonnegative separation and a shortlist size of 1–10")
    try:
        sentiment = read_sentiment(args.sentiment) if args.sentiment else None
        weights = json.loads(args.weights.read_text(encoding="utf-8")) if args.weights else None
        if weights is not None and not isinstance(weights, dict):
            raise ValueError("Scoring weights must be a JSON object")
        scores, shortlist, summary = analyze(
            args.snapshot, radius_m=args.radius, grid_spacing_m=args.grid_spacing,
            top=args.top, separation_m=args.separation, sentiment_rows=sentiment, weights=weights,
        )
        args.output_dir.mkdir(parents=True, exist_ok=True)
        metrics = args.reports_dir / "metrics" / "location_ranking.json"
        figure = args.reports_dir / "figures" / "location_recommendations.png"
        metrics.parent.mkdir(parents=True, exist_ok=True)
        write_csv(args.output_dir / "candidate_scores.csv", scores)
        write_csv(args.output_dir / "location_recommendations.csv", shortlist)
        metrics.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        from .ranking_figure import write_ranking_figure

        write_ranking_figure(args.snapshot, scores, shortlist, summary, figure)
    except (csv.Error, OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Scored {summary['scoreable_candidate_count']} candidates. Exported {len(shortlist)} ranked areas ({summary['score_mode']}).")


if __name__ == "__main__":
    main()
