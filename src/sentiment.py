"""Score an unlabeled CSV with a locally trained sentiment artifact."""

import argparse
import csv
import json
from pathlib import Path

import joblib
import numpy as np

from .e5 import E5_REVISION, E5Encoder
from .review_data import clean_review_text, duplicate_group_ids
from .review_linkage import TARGET_PROVENANCE_FIELDS, read_linkage_manifest
from .sentiment_keywords import keyword_signals
from .train import ARTIFACT_VERSION, MODEL_LABELS, SCOPES


PREDICTION_FIELDS = (
    "review_id", "cafe_id", "duplicate_group_id", "predicted_sentiment",
    "negative_probability", "positive_probability", "model_scope",
)
KEYWORD_FIELDS = ("keyword_signal", "keyword_matches")


def read_prediction_inputs(path):
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        columns = reader.fieldnames or []
        if not {"review_id", "review_text"}.issubset(columns):
            raise ValueError("Prediction CSV requires review_id and review_text columns")
        if len(set(columns)) != len(columns):
            raise ValueError("Prediction CSV contains repeated column names")
        for row in reader:
            if None in row:
                raise ValueError(f"Prediction CSV line {reader.line_num} has more values than columns")
            review_id = (row.get("review_id") or "").strip()
            review_text = clean_review_text(row.get("review_text") or "")
            if not review_id or not review_text or review_id in seen:
                raise ValueError(f"CSV line {reader.line_num} needs a unique review_id and non-empty review_text")
            seen.add(review_id)
            rows.append({
                "review_id": review_id, "cafe_id": (row.get("cafe_id") or "").strip(),
                "duplicate_group_id": (row.get("duplicate_group_id") or "").strip(), "review_text": review_text,
            })
    group_ids = duplicate_group_ids([(row["review_text"], row["duplicate_group_id"]) for row in rows])
    for row, group in zip(rows, group_ids, strict=True):
        row["duplicate_group_id"] = group
    return rows


def predictions_for(artifact, rows, batch_size=16, *, linkage=None):
    name = artifact.get("model_id")
    scope = artifact.get("scope")
    if artifact.get("artifact_version") != ARTIFACT_VERSION or name not in MODEL_LABELS or scope not in SCOPES:
        raise ValueError("Unrecognized sentiment artifact. Use a trusted file created with src.train.")
    if not rows:
        return []

    provenance = [
        linkage.provenance_for(row["review_id"], row["cafe_id"], text=row["review_text"])
        if linkage is not None else {}
        for row in rows
    ]

    texts = [row["review_text"] for row in rows]
    if name == "e5":
        if artifact.get("encoder_revision") != E5_REVISION:
            raise ValueError("The model artifact requires a different E5 encoder revision")
        features = E5Encoder().encode(texts, batch_size)
    elif name == "majority":
        features = np.zeros((len(rows), 1))
    else:
        features = texts

    estimator = artifact["model"]
    negative, positive = (list(estimator.classes_).index(label) for label in ("negative", "positive"))
    probabilities = estimator.predict_proba(features)
    labels = estimator.predict(features)
    return [
        {
            "review_id": row["review_id"], "cafe_id": row["cafe_id"],
            "duplicate_group_id": row["duplicate_group_id"], "predicted_sentiment": label,
            "negative_probability": float(probability[negative]), "positive_probability": float(probability[positive]),
            "model_scope": scope,
            **target,
        }
        for row, label, probability, target in zip(rows, labels, probabilities, provenance, strict=True)
    ]


def predict(artifact_path, source, destination, batch_size=16, *, keyword_check=False, linkage=None):
    inputs = (source, artifact_path, linkage)
    if any(path is not None and path.resolve() == destination.resolve() for path in inputs):
        raise ValueError("Choose a separate destination path for predictions")
    rows = read_prediction_inputs(source)
    manifest = read_linkage_manifest(linkage) if linkage is not None else None
    artifact = joblib.load(artifact_path)
    predictions = predictions_for(artifact, rows, batch_size, linkage=manifest)
    fields = PREDICTION_FIELDS + (TARGET_PROVENANCE_FIELDS if manifest is not None else ())
    if keyword_check:
        fields += KEYWORD_FIELDS
        for row, prediction in zip(rows, predictions, strict=True):
            cues = keyword_signals(row["review_text"])
            prediction["keyword_signal"] = cues["keyword_signal"]
            prediction["keyword_matches"] = json.dumps(cues["keyword_matches"], ensure_ascii=False)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(predictions)
    return len(predictions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path, help="Trusted local .joblib file created by src.train")
    parser.add_argument("reviews", type=Path, help="CSV with review_id and review_text")
    parser.add_argument("predictions", type=Path, help="Destination CSV for predictions")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--keyword-check", action="store_true", help="Include separate phrase cues for manual review")
    parser.add_argument("--linkage", type=Path, help="Reviewed, text-hashed branch linkage manifest CSV")
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    try:
        count = predict(
            args.artifact, args.reviews, args.predictions, args.batch_size,
            keyword_check=args.keyword_check, linkage=args.linkage,
        )
    except (csv.Error, OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Scored {count} reviews.")


if __name__ == "__main__":
    main()
