"""Compare trusted E5 sentiment artifacts on manually labeled Sharh CSVs."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import joblib

from src.review_data import LABELS, clean_review_text, normalized_duplicate_text
from src.sentiment import predictions_for
from src.train import measure


def read_labels(path):
    records = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        columns = reader.fieldnames or []
        if len(columns) != len(set(columns)):
            raise ValueError(f"{path.name} has repeated column names")
        label_column = "label" if "label" in columns else "sentiment_label"
        required = {"review_id", "review_text", "business_name", label_column}
        if not required.issubset(columns):
            raise ValueError(f"{path.name} requires review_id, review_text, business_name and label")
        for row in reader:
            context = f"{path.name} line {reader.line_num}"
            if None in row or any(row[column] is None for column in required):
                raise ValueError(f"{context} has the wrong number of fields")
            review_id = row["review_id"].strip()
            text = clean_review_text(row["review_text"])
            if not review_id or not text or review_id in seen:
                raise ValueError(f"{context} requires a unique review_id and nonempty review_text")
            label = row[label_column].strip().casefold() or "missing"
            if label not in (*LABELS, "mixed", "neutral", "missing"):
                raise ValueError(f"{context} has an unsupported label")
            seen.add(review_id)
            records.append((review_id, text, label, normalized_duplicate_text(row["business_name"])))
    return records


def measure_subset(expected, predicted):
    if not expected:
        return None
    metrics = measure(expected, predicted)
    absent = set(LABELS).difference(expected)
    if absent:
        metrics["macro_f1"] = None
        for label in absent:
            metrics["by_class"][label].update(precision=None, recall=None, **{"f1-score": None})
    return metrics


def evaluate(baseline_path, adapted_path, sources, batch_size=16):
    artifacts = {"baseline": joblib.load(baseline_path), "adapted": joblib.load(adapted_path)}
    if any(artifact.get("model_id") != "e5" for artifact in artifacts.values()):
        raise ValueError("The baseline and adapted artifacts must both be E5 classifiers")

    summaries = []
    inputs = []
    for source in sources:
        records = read_labels(source)
        first = len(inputs)
        expected = []
        for review_id, text, label, _ in records:
            if label in LABELS:
                inputs.append({"review_id": review_id, "review_text": text, "cafe_id": "", "duplicate_group_id": ""})
                expected.append(label)
        counts = Counter(record[2] for record in records)
        businesses = [record[3] for record in records if record[2] in LABELS]
        summary = {
            "dataset": source.stem,
            "rows": len(records),
            "binary_rows": len(expected),
            "rows_by_label": {label: counts[label] for label in (*LABELS, "mixed", "neutral", "missing")},
            "binary_businesses": len(set(businesses) - {""}),
            "binary_rows_missing_business": businesses.count(""),
            "models": {},
        }
        summaries.append((summary, expected, slice(first, len(inputs))))

    for name, artifact in artifacts.items():
        predicted = [row["predicted_sentiment"] for row in predictions_for(artifact, inputs, batch_size)]
        for summary, expected, part in summaries:
            summary["models"][name] = measure_subset(expected, predicted[part])
    return {"class_order": list(LABELS), "datasets": [summary for summary, _, _ in summaries]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Trusted baseline E5 .joblib file")
    parser.add_argument("adapted", type=Path, help="Trusted adapted E5 .joblib file")
    parser.add_argument("reviews", nargs="+", type=Path, help="Manually labeled CSV files")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--output", type=Path, help="Write aggregate JSON here instead of stdout")
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    if args.output and args.output.resolve() in {path.resolve() for path in (args.baseline, args.adapted, *args.reviews)}:
        parser.error("The JSON output path must differ from the artifact and review input paths")

    try:
        result = evaluate(args.baseline, args.adapted, args.reviews, args.batch_size)
        payload = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output is None:
            print(payload)
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(payload + "\n", encoding="utf-8")
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
