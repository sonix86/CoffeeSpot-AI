"""Export the public geographic dashboard as static, browser-readable assets."""

import argparse
import json
from pathlib import Path
from shutil import copyfile

from plotly.io import to_json
from plotly.offline import get_plotlyjs

from app import area_landmark, review_evidence_counts, review_source_period
from src.collect_geography import PROJECT
from src.dashboard_data import SUPPORTED_RADII, available_districts, district_snapshot, load_feature_metadata, load_features
from src.dashboard_map import build_map, load_map_layers
from src.cafe_sentiment import MIN_REVIEWS_FOR_COVERAGE
from src.location_scoring import score_locations
from src.rank_locations import osm_map_url, read_sentiment


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "output" / "public-dashboard"
WEB_SOURCE = ROOT / "web"
REVIEW_AGGREGATE = ROOT / "data" / "processed" / "cafe_sentiment.csv"
PUBLIC_FIELDS = (
    "candidate_id", "district", "latitude", "longitude", "easting_m", "northing_m", "competition_radius_m",
    "nearby_cafes_at_competition_radius", "nearest_cafe_distance_m", "nearest_cafe_name", "nearby_offices",
    "nearby_universities", "nearby_transport_stops", "nearby_residential_buildings", "nearby_commercial_facilities",
    "nearest_metro_distance_m", "pedestrian_network_length_m", "nearby_cafe_name_distance_json",
    "pedestrian_activity_score", "competition_score", "accessibility_score", "facilities_score", "demand_gate",
    "final_location_score", "geographic_coverage", "explanation", "score_mode",
)
PUBLIC_REVIEW_FIELDS = (
    "market_gap_score", "sentiment_status", "sentiment_coverage", "nearby_independent_review_count",
    "supported_review_count", "supported_cafe_count", "nearby_negative_sentiment",
)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")


def export(output):
    review_period = review_source_period(REVIEW_AGGREGATE)
    if not review_period:
        raise ValueError("The public review export requires a dated, verified aggregate snapshot")
    period = dict(zip(("start", "end"), review_period, strict=True))
    sentiment_rows = read_sentiment(REVIEW_AGGREGATE)
    if not sentiment_rows or any(row.get("review_scope") != "tashkent_cafe" for row in sentiment_rows):
        raise ValueError("The public review export requires approved Tashkent café aggregates")
    data = output / "data"
    vendor = output / "vendor"
    data.mkdir(parents=True, exist_ok=True)
    vendor.mkdir(parents=True, exist_ok=True)
    districts = []
    for slug, label in available_districts().items():
        layers = load_map_layers(district_snapshot(slug))
        figure = build_map(layers, [], [], show_offices=True, show_universities=True, show_transit=True,
                           show_suitability=False, height=520)
        scenarios = {}
        review_evidence = {}
        for radius in SUPPORTED_RADII:
            features = load_features(radius, district=slug)
            scores = score_locations(features)
            with_reviews = score_locations(features, sentiment_rows)
            evidence = review_evidence_counts(with_reviews, sentiment_rows)
            review_evidence[str(radius)] = {
                "reviews": evidence["reviews"], "branches": evidence["branches"],
                "supportedBranches": evidence["supported_branches"],
            }
            rows = []
            for row, reviewed in zip(scores, with_reviews, strict=True):
                selection_x, selection_y = PROJECT.transform(row["longitude"], row["latitude"])
                review_fields = {"sentiment_status": reviewed["sentiment_status"]}
                if reviewed["sentiment_status"] != "missing":
                    review_fields.update({key: reviewed[key] for key in PUBLIC_REVIEW_FIELDS})
                    review_fields["sentiment_explanation"] = reviewed["explanation"]
                rows.append({
                    **{key: row.get(key) for key in PUBLIC_FIELDS},
                    **review_fields,
                    "selection_x": selection_x, "selection_y": selection_y,
                    "landmark": area_landmark(row | {"rank": 0}, layers), "osm_map_url": osm_map_url(row),
                })
            scenarios[str(radius)] = rows
        metadata = load_feature_metadata(district=slug)
        write_json(data / f"{slug}.json", {
            "district": slug, "name": label, "map": json.loads(to_json(figure)), "scenarios": scenarios,
            "sourceDate": layers.source_date, "metadata": metadata,
            "reviewPeriod": period, "reviewEvidence": review_evidence,
        })
        districts.append({"slug": slug, "name": label, "candidates": len(scenarios["500"]), "sourceDate": layers.source_date})
        print(f"Exported {slug}: {len(scenarios['500'])} candidate areas.", flush=True)
    write_json(data / "districts.json", {
        "defaultDistrict": "yakkasaroy", "districts": districts,
        "reviewSample": {
            "reviews": sum(int(row["independent_review_count"]) for row in sentiment_rows),
            "branches": len(sentiment_rows),
            "supportedBranches": sum(row.get("coverage") == "available" for row in sentiment_rows),
            "minimumGroupsPerBranch": MIN_REVIEWS_FOR_COVERAGE,
            "period": period,
        },
    })

    english = json.loads((ROOT / "reports" / "metrics" / "model_evaluation.json").read_text(encoding="utf-8"))
    uzbek = json.loads((ROOT / "reports" / "metrics" / "uzbek_sentiment_evaluation.json").read_text(encoding="utf-8"))
    write_json(data / "models.json", {
        "english": {"dataset": english["dataset"], "rows": english["rows"], "testRows": english["partitions"]["test"]["rows"],
                    "selectedModel": english["selected_model"], "models": {
                        key: {"test": result["test"]} for key, result in english["models"].items()
                    }},
        "uzbek": uzbek,
    })
    (vendor / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")
    (data / "LICENSE.txt").write_text(
        "Geographic data © OpenStreetMap contributors, available under ODbL 1.0.\n"
        "https://www.openstreetmap.org/copyright\nhttps://opendatacommons.org/licenses/odbl/1-0/\n"
        "The district files contain derived geographic features and original OSM IDs/names.\n"
        "Source dates, relation URLs and attribution are included in each district's metadata.\n",
        encoding="utf-8",
    )
    (data / "REVIEW-SOURCES.txt").write_text(
        "Noncommercial academic demonstration. Area-level review evidence is derived by café linkage, "
        "sentiment inference and aggregation. Raw reviews are kept outside the public site.\n"
        "Source: Sanatbek Matlatipov, An Annotated Corpus of Uzbek Business Reviews for Aspect-Based "
        "Sentiment Analysis, version 4.0. Reviews from Sharh, with Commeta's documented academic permission.\n"
        "https://doi.org/10.5281/zenodo.24057870\n"
        "CC BY-NC 4.0: https://creativecommons.org/licenses/by-nc/4.0/\n",
        encoding="utf-8",
    )
    for asset in WEB_SOURCE.iterdir():
        if asset.is_file():
            copyfile(asset, output / asset.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    export(args.output)


if __name__ == "__main__":
    main()
