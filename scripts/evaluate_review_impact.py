"""Measure how approved café aggregates affect the existing location ranking.

This is an impact comparison, not an independent estimate of model accuracy or
business suitability. It never changes the scoring weights or evidence gate.
"""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path

from src.cafe_sentiment import MIN_REVIEWS_FOR_COVERAGE
from src.dashboard_data import SUPPORTED_RADII, analyze_for_dashboard, available_districts, load_features
from src.location_scoring import DEFAULT_WEIGHTS
from src.rank_locations import average_ranks, compare_rankings, read_sentiment


TOLERANCE = 1e-9
CSV_FIELDS = (
    "district", "competition_radius_m", "candidate_id", "latitude", "longitude",
    "geography_rank", "review_supported_rank", "rank_change", "geography_score",
    "score_with_reviews", "score_change", "normalization_delta", "direct_review_contribution",
    "score_mode", "sentiment_status", "market_gap_score", "sentiment_coverage",
    "nearby_review_count", "nearby_independent_review_count", "supported_review_count",
    "supported_cafe_count", "nearby_negative_sentiment",
)


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _list(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return ()
    return value if isinstance(value, (list, tuple)) else ()


def _relevant_cafe_ids(features):
    identifiers = set()
    for row in features:
        nearby = {identifier for identifier in _list(row.get("nearby_cafe_ids")) if isinstance(identifier, str)}
        identifiers.update(nearby)
        for cafe in _list(row.get("nearby_cafe_name_distance_json")):
            if isinstance(cafe, dict) and cafe.get("cafe_id") in nearby:
                identifiers.update(identifier for identifier in _list(cafe.get("alias_cafe_ids")) if isinstance(identifier, str))
    return identifiers


def _review_counts(features, sentiments):
    relevant_ids = _relevant_cafe_ids(features)
    linked = [row for row in sentiments if row["cafe_id"] in relevant_ids and (_number(row.get("independent_review_count")) or 0) > 0]
    supported = [
        row for row in linked
        if (_number(row.get("independent_review_count")) or 0) >= MIN_REVIEWS_FOR_COVERAGE
        and (probability := _number(row.get("shrunk_negative_probability"))) is not None
        and probability <= 1
        and row.get("coverage") in ("available", None, "")
    ]
    return {
        "linked_cafe_summary_count": len(linked),
        "linked_cafe_ids": sorted(row["cafe_id"] for row in linked),
        "linked_review_count": sum(int(_number(row.get("review_count")) or 0) for row in linked),
        "linked_independent_review_count": sum(int(_number(row.get("independent_review_count")) or 0) for row in linked),
        "supported_cafe_summary_count": len(supported),
        "supported_cafe_ids": sorted(row["cafe_id"] for row in supported),
        "supported_independent_review_count": sum(int(_number(row.get("independent_review_count")) or 0) for row in supported),
        "counting_unit": "Unique input café summary IDs across candidate catchments; never summed across candidates.",
    }


def compare_reviews(features, sentiment_rows, *, district, radius_m=500, top=8):
    """Return impact metrics and one auditable numeric row per candidate."""
    features = tuple(features)
    sentiments = list(sentiment_rows)
    before, before_top = analyze_for_dashboard(features, weights=DEFAULT_WEIGHTS, top=top)
    after, after_top = analyze_for_dashboard(features, weights=DEFAULT_WEIGHTS, top=top, cafe_sentiment=sentiments)
    before_by_id = {row["candidate_id"]: row for row in before}
    after_by_id = {row["candidate_id"]: row for row in after}
    before_ranks = average_ranks(before, "final_location_score")
    after_ranks = average_ranks(after, "final_location_score")
    mode = after[0]["score_mode"] if after else None
    geographic_weight = sum(value for key, value in DEFAULT_WEIGHTS.items() if key != "market_gap")
    geographic_fraction = geographic_weight / sum(DEFAULT_WEIGHTS.values()) if mode == "sentiment_supported" else 1.0
    candidate_rows = []
    for candidate_id in sorted(before_by_id):
        reference, observed = before_by_id[candidate_id], after_by_id[candidate_id]
        geography_score = reference["final_location_score"]
        normalized_geography = geography_score * geographic_fraction
        direct = observed["final_location_score"] - normalized_geography
        if abs(direct) < TOLERANCE:
            direct = 0.0
        expected_direct = (
            (observed.get("market_gap_score") or 0) * DEFAULT_WEIGHTS["market_gap"]
            / sum(DEFAULT_WEIGHTS.values()) * observed["demand_gate"]
            if mode == "sentiment_supported" else 0.0
        )
        if not math.isclose(direct, expected_direct, abs_tol=TOLERANCE, rel_tol=TOLERANCE):
            raise ValueError("The review impact decomposition does not match the current score formula")
        candidate_rows.append({
            "district": district, "competition_radius_m": radius_m,
            "candidate_id": candidate_id, "latitude": reference["latitude"], "longitude": reference["longitude"],
            "geography_rank": before_ranks[candidate_id], "review_supported_rank": after_ranks[candidate_id],
            "rank_change": before_ranks[candidate_id] - after_ranks[candidate_id],
            "geography_score": geography_score, "score_with_reviews": observed["final_location_score"],
            "score_change": observed["final_location_score"] - geography_score,
            "normalization_delta": normalized_geography - geography_score,
            "direct_review_contribution": direct,
            **{key: observed.get(key) for key in CSV_FIELDS[13:]},
        })
    statuses = Counter(row["sentiment_status"] for row in after)
    direct_rows = [row for row in candidate_rows if row["direct_review_contribution"] > TOLERANCE]
    changed_ranks = sum(row["rank_change"] != 0 for row in candidate_rows)
    before_ids = [row["candidate_id"] for row in before_top]
    after_ids = [row["candidate_id"] for row in after_top]
    summary = {
        "district": district, "competition_radius_m": radius_m, "weights": dict(DEFAULT_WEIGHTS),
        "candidate_count": len(before), "shortlist_size": len(after_top),
        "geography_score_mode": before[0]["score_mode"] if before else None,
        "score_mode_with_reviews": mode,
        "candidate_sentiment_counts": {"available": statuses["available"], "limited": statuses["insufficient"], "missing": statuses["missing"]},
        **_review_counts(features, sentiments),
        "candidates_with_score_change": sum(abs(row["score_change"]) > TOLERANCE for row in candidate_rows),
        "candidates_with_direct_review_contribution": len(direct_rows),
        "maximum_direct_review_contribution": max((row["direct_review_contribution"] for row in candidate_rows), default=0.0),
        "candidates_with_changed_rank": changed_ranks,
        "ranking_changed": bool(changed_ranks),
        "shortlist_order_changed": before_ids != after_ids,
        "shortlist_members_changed": set(before_ids) != set(after_ids),
        "geography_shortlist_ids": before_ids, "review_supported_shortlist_ids": after_ids,
        "comparison": compare_rankings(before, after, before_top, after_top),
        "interpretation": (
            "Insufficient linked evidence: the geography-only score and ordering are unchanged."
            if mode != "sentiment_supported" else
            "Eligible reviews enable the common full-weight denominator. Separate its normalization delta from the direct review contribution."
        ),
    }
    return summary, candidate_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sentiment", type=Path, required=True, help="Approved café-level CSV from src.cafe_sentiment")
    parser.add_argument("--district", action="append", help="District slug; repeat to select several. Defaults to all available districts.")
    parser.add_argument("--radius", type=int, choices=SUPPORTED_RADII, default=500)
    parser.add_argument("--top", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True, help="New aggregate JSON report")
    parser.add_argument("--csv", type=Path, help="New per-candidate numeric comparison CSV")
    args = parser.parse_args()
    if not 1 <= args.top <= 10:
        parser.error("Choose a shortlist size from 1 to 10")
    try:
        destinations = [args.output, *([args.csv] if args.csv else [])]
        if len({path.resolve() for path in [args.sentiment, *destinations]}) != len(destinations) + 1:
            raise ValueError("Input and output paths must be distinct")
        for path in destinations:
            if path.exists():
                raise FileExistsError(f"Refusing to overwrite existing comparison output: {path}")
        available = available_districts()
        districts = list(dict.fromkeys(args.district or available))
        if not districts or any(district not in available for district in districts):
            raise ValueError("Choose available district slugs: " + ", ".join(available))
        sentiments = read_sentiment(args.sentiment)
        summaries, candidate_rows = [], []
        for district in districts:
            summary, rows = compare_reviews(load_features(args.radius, district=district), sentiments, district=district, radius_m=args.radius, top=args.top)
            summaries.append(summary)
            candidate_rows.extend(rows)
        report = {
            "schema_version": 1,
            "purpose": "Measured effect of supplied approved review aggregates; not an accuracy or profitability evaluation.",
            "sentiment_file": args.sentiment.name,
            "sentiment_sha256": hashlib.sha256(args.sentiment.read_bytes()).hexdigest(),
            "minimum_independent_reviews_per_cafe": MIN_REVIEWS_FOR_COVERAGE,
            "score_decomposition": "score_with_reviews = geography_score + normalization_delta + direct_review_contribution",
            "districts": summaries,
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        if args.csv:
            args.csv.parent.mkdir(parents=True, exist_ok=True)
            with args.csv.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
                writer.writeheader()
                writer.writerows(candidate_rows)
    except (OSError, csv.Error, ValueError) as error:
        parser.error(str(error))
    print(f"Compared {len(candidate_rows)} candidates across {len(summaries)} districts; {sum(row['ranking_changed'] for row in summaries)} district rankings changed.")


if __name__ == "__main__":
    main()
