"""Compile binary review predictions into café-level sentiment evidence."""

import argparse
import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from .review_linkage import TARGET_PROVENANCE_FIELDS, read_linkage_manifest, validate_prediction_provenance


PREDICTION_COLUMNS = {
    "review_id", "cafe_id", "negative_probability", "positive_probability", "predicted_sentiment",
}
SUMMARY_COLUMNS = (
    "cafe_id", "review_count", "independent_review_count", "predicted_negative_count",
    "mean_negative_probability", "pooled_negative_probability", "shrunk_negative_probability",
    "evidence_fraction", "coverage",
)
MIN_REVIEWS_FOR_COVERAGE = 5
TARGET_SUMMARY_FIELDS = ("review_scope", "linkage_manifest_sha256")


@dataclass(frozen=True)
class ReviewPrediction:
    review_id: str
    cafe_id: str
    negative_probability: float
    predicted_sentiment: str
    duplicate_group_id: str = ""
    model_scope: str = ""
    target_provenance: tuple = ()


def csv_rows(path, required_columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        missing = required_columns.difference(fields)
        if missing:
            raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        if len(fields) != len(set(fields)):
            raise ValueError(f"{path.name} has repeated column names")
        for row in reader:
            if None in row or any(row[field] is None for field in required_columns):
                raise ValueError(f"{path.name} row {reader.line_num} has an invalid number of fields")
            yield row, f"{path.name} row {reader.line_num}"


def read_predictions(path):
    for row, context in csv_rows(path, PREDICTION_COLUMNS):
        review_id, cafe_id = row["review_id"].strip(), row["cafe_id"].strip()
        label = row["predicted_sentiment"].strip()
        if not review_id or not cafe_id:
            raise ValueError(f"{context} requires a review_id and a cafe_id")
        if label not in {"negative", "positive"}:
            raise ValueError(f"{context} requires a binary predicted_sentiment")
        try:
            negative = float(row["negative_probability"])
            positive = float(row["positive_probability"])
        except ValueError as error:
            raise ValueError(f"{context} has an invalid sentiment probability") from error
        total = negative + positive
        if not (0 <= negative <= 1 and 0 <= positive <= 1 and math.isclose(total, 1, rel_tol=0, abs_tol=1e-6)):
            raise ValueError(f"{context} requires finite probabilities between 0 and 1 that add to 1")
        group_id = (row.get("duplicate_group_id") or "").strip()
        model_scope = (row.get("model_scope") or "").strip()
        if model_scope not in {"", "external_pilot", "tashkent_cafe"}:
            raise ValueError(f"{context} has an invalid model_scope")
        provenance = tuple((field, (row.get(field) or "").strip()) for field in TARGET_PROVENANCE_FIELDS)
        if not any(value for _, value in provenance):
            provenance = ()
        yield ReviewPrediction(review_id, cafe_id, negative / total, label, group_id, model_scope, provenance)


def read_cafe_ids(path):
    seen, cafe_ids = set(), set()
    for row, context in csv_rows(path, {"cafe_id"}):
        cafe_id = row["cafe_id"].strip()
        if not cafe_id or cafe_id in seen:
            raise ValueError(f"{context} requires a unique, non-empty cafe_id")
        seen.add(cafe_id)
        if (row.get("category") or "").strip() != "coffee_retail":
            cafe_ids.add(cafe_id)
    return cafe_ids


def summarize_cafes(predictions, cafe_ids=None, prior_strength=5.0, *, linkage=None):
    if not math.isfinite(prior_strength) or prior_strength <= 0:
        raise ValueError("Prior strength must be positive and finite")
    if linkage is not None and cafe_ids is None:
        raise ValueError("Reviewed branch linkage requires an approved café allowlist")

    reviews_by_cafe = defaultdict(list)
    review_ids = set()
    for review in predictions:
        if review.review_id in review_ids:
            raise ValueError(f"Repeated review_id: {review.review_id}")
        verified_target = False
        if review.target_provenance and linkage is None:
            raise ValueError("A reviewed linkage manifest is required to validate local target provenance")
        if linkage is not None:
            validate_prediction_provenance(
                review.review_id, review.cafe_id, dict(review.target_provenance), linkage,
            )
            verified_target = True
        if cafe_ids is not None:
            if review.model_scope == "external_pilot" and not verified_target:
                raise ValueError("external_pilot predictions need verified local target linkage for the local café allowlist")
            if review.cafe_id not in cafe_ids:
                raise ValueError(f"Prediction refers to an unapproved cafe_id: {review.cafe_id}")
        review_ids.add(review.review_id)
        reviews_by_cafe[review.cafe_id].append(review)

    all_cafe_ids = sorted(reviews_by_cafe if cafe_ids is None else cafe_ids)
    probabilities_by_cafe = {}
    for cafe_id in all_cafe_ids:
        by_group = defaultdict(list)
        for review in reviews_by_cafe[cafe_id]:
            # Preserve separate namespaces for group IDs and ungrouped review IDs.
            key = ("group", review.duplicate_group_id) if review.duplicate_group_id else ("review", review.review_id)
            by_group[key].append(review.negative_probability)
        probabilities_by_cafe[cafe_id] = [math.fsum(values) / len(values) for values in by_group.values()]

    pooled_count = sum(map(len, probabilities_by_cafe.values()))
    pooled_probability = (
        math.fsum(value for values in probabilities_by_cafe.values() for value in values) / pooled_count
        if pooled_count else None
    )

    summaries = []
    for cafe_id in all_cafe_ids:
        reviews = reviews_by_cafe[cafe_id]
        probabilities = probabilities_by_cafe[cafe_id]
        count = len(probabilities)
        if count:
            total = math.fsum(probabilities)
            mean = total / count
            shrunk = (total + prior_strength * pooled_probability) / (count + prior_strength)
            coverage = "available" if count >= MIN_REVIEWS_FOR_COVERAGE else "limited"
        else:
            mean = shrunk = None
            coverage = "missing"

        summary = {
            "cafe_id": cafe_id,
            "review_count": len(reviews),
            "independent_review_count": count,
            "predicted_negative_count": sum(review.predicted_sentiment == "negative" for review in reviews),
            "mean_negative_probability": mean,
            "pooled_negative_probability": pooled_probability if count else None,
            "shrunk_negative_probability": shrunk,
            "evidence_fraction": count / (count + prior_strength),
            "coverage": coverage,
        }
        if linkage is not None:
            summary.update({
                "review_scope": "tashkent_cafe" if reviews else "",
                "linkage_manifest_sha256": linkage.sha256 if reviews else "",
            })
        summaries.append(summary)
    return summaries


def write_summaries(path, summaries):
    summaries = list(summaries)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            target_fields = TARGET_SUMMARY_FIELDS if any("review_scope" in row for row in summaries) else ()
            writer = csv.DictWriter(stream, fieldnames=SUMMARY_COLUMNS + target_fields)
            writer.writeheader()
            writer.writerows(summaries)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path, help="CSV of eligible in-domain café review predictions")
    parser.add_argument("output", type=Path, help="Path for the café-level CSV")
    parser.add_argument("--cafes", type=Path, help="CSV allowlist with a cafe_id column")
    parser.add_argument("--linkage", type=Path, help="Same reviewed linkage CSV used during prediction")
    parser.add_argument("--prior-strength", type=float, default=5.0, help="Equivalent pooled review count")
    options = parser.parse_args()

    inputs = (options.predictions, options.cafes, options.linkage)
    if any(path is not None and path.resolve() == options.output.resolve() for path in inputs):
        parser.error("The output path must differ from the input paths")
    try:
        cafe_ids = read_cafe_ids(options.cafes) if options.cafes is not None else None
        linkage = read_linkage_manifest(options.linkage) if options.linkage is not None else None
        summaries = summarize_cafes(
            read_predictions(options.predictions), cafe_ids, options.prior_strength, linkage=linkage,
        )
        write_summaries(options.output, summaries)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote {len(summaries)} café summaries to {options.output}")


if __name__ == "__main__":
    main()
