"""Train and compare the three CoffeeSpot AI sentiment models."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.pipeline import make_pipeline

from .e5 import E5_MODEL, E5_REVISION, E5Encoder, sha256
from .review_data import LABELS, load_reviews, split_reviews


MODEL_LABELS = {"majority": "Majority", "tfidf": "TF-IDF + LR", "e5": "Multilingual E5 + LR"}
ARTIFACT_VERSION = 1
SCOPES = ("external_pilot", "tashkent_cafe")


def logistic_regression(c, seed):
    return LogisticRegression(C=c, class_weight="balanced", max_iter=2000, random_state=seed)


def classifiers(name, seed):
    if name == "majority":
        yield {"strategy": "most_frequent"}, DummyClassifier(strategy="most_frequent")
    elif name == "tfidf":
        for analyzer, ngram_range in (("word", (1, 2)), ("char_wb", (3, 5))):
            for c in (0.3, 1.0, 3.0, 10.0):
                options = {"analyzer": analyzer, "ngram_range": ngram_range, "C": c}
                vectorizer = TfidfVectorizer(analyzer=analyzer, ngram_range=ngram_range, sublinear_tf=True)
                yield options, make_pipeline(vectorizer, logistic_regression(c, seed))
    elif name == "e5":
        for c in (0.3, 1.0, 3.0, 10.0, 30.0):
            yield {"C": c}, logistic_regression(c, seed)


def train_best(options, train_features, train_labels, validation_features, validation_labels):
    trials = []
    best_score = -1.0
    best_model, best_parameters = None, None
    for parameters, model in options:
        try:
            model.fit(train_features, train_labels)
        except ValueError as error:
            if "empty vocabulary" not in str(error):
                raise
            trials.append(dict(parameters, status="empty_vocabulary"))
            continue
        prediction = model.predict(validation_features)
        score = f1_score(validation_labels, prediction, labels=LABELS, average="macro", zero_division=0)
        trials.append(dict(parameters, macro_f1=score))
        if score > best_score:
            best_score, best_model, best_parameters = score, model, parameters
    if best_model is None:
        raise ValueError("No configuration could be trained on the provided review text")
    return best_model, best_parameters, best_score, trials


def measure(truth, prediction):
    report = classification_report(truth, prediction, labels=LABELS, output_dict=True, zero_division=0)
    return {
        "accuracy": accuracy_score(truth, prediction),
        "macro_f1": report["macro avg"]["f1-score"],
        "by_class": {label: report[label] for label in LABELS},
        "confusion_matrix": confusion_matrix(truth, prediction, labels=LABELS).tolist(),
    }


def language_metrics(reviews, truth, prediction):
    results = {}
    for language in sorted({review.language for review in reviews if review.language}):
        mask = [review.language == language for review in reviews]
        labels = truth[mask]
        if len(labels) >= 20 and len(set(labels)) == len(LABELS):
            results[language] = {"rows": len(labels), **measure(labels, prediction[mask])}
    return results


def write_errors(path, reviews, predictions):
    fields = ("model", "review_id", "language", "expected_sentiment", "predicted_sentiment", "review_text")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        for model, labels in predictions.items():
            for review, predicted in zip(reviews, labels, strict=True):
                if review.sentiment_label != predicted:
                    writer.writerow((model, review.review_id, review.language, review.sentiment_label, predicted, review.review_text))


def write_split(path, reviews, splits):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("review_id", "duplicate_group_id", "cafe_id", "sentiment_label", "split"))
        for name in ("train", "validation", "test"):
            for index in getattr(splits, name):
                review = reviews[index]
                writer.writerow((review.review_id, review.duplicate_group_id, review.cafe_id, review.sentiment_label, name))


def write_chart(metrics, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    figure = plt.figure(figsize=(11.8, 6.6), layout="constrained")
    grid = figure.add_gridspec(2, 6)
    figure.suptitle(metrics["dataset"], fontsize=16, fontweight="bold")
    scores = figure.add_subplot(grid[0, :4])
    keys = list(metrics["models"])
    positions = np.arange(len(keys))
    for shift, key, shade, label in ((-0.16, "macro_f1", "#276853", "Macro F1"), (0.16, "accuracy", "#9A5B38", "Accuracy")):
        bars = scores.bar(positions + shift, [metrics["models"][name]["test"][key] for name in keys], 0.30, color=shade, label=label)
        scores.bar_label(bars, fmt="%.3f", padding=3)
    scores.set_xticks(positions, [MODEL_LABELS[key] for key in keys])
    scores.set(ylim=(0, 1.13), ylabel="Held-out score", title="Identical test split for all three models")
    scores.spines[["top", "right"]].set_visible(False)
    scores.legend(loc="upper left", frameon=False, ncols=2)

    distribution = figure.add_subplot(grid[0, 4:])
    split_names = list(metrics["partitions"])
    counts = [metrics["partitions"][name]["class_counts"] for name in split_names]
    negative = [count["negative"] for count in counts]
    positive = [count["positive"] for count in counts]
    for values, left, color, label in (
        (negative, 0, "#9A5B38", "Negative"), (positive, negative, "#276853", "Positive"),
    ):
        bars = distribution.barh(split_names, values, height=0.52, left=left, color=color, label=label)
        distribution.bar_label(bars, label_type="center", color="white", fontsize=9)
    distribution.invert_yaxis()
    distribution.set(title="Class counts by split", xlabel="Review sentences")
    distribution.spines[["top", "right"]].set_visible(False)
    distribution.legend(loc="lower right", frameon=False)

    largest_count = max(max(map(max, model["test"]["confusion_matrix"])) for model in metrics["models"].values())
    for column, key in enumerate(keys):
        axis = figure.add_subplot(grid[1, column * 2:column * 2 + 2])
        values = metrics["models"][key]["test"]["confusion_matrix"]
        axis.imshow(values, cmap="Greens", vmin=0, vmax=largest_count)
        for row, counts in enumerate(values):
            for col, count in enumerate(counts):
                axis.text(col, row, str(count), ha="center", va="center", color="white" if count > largest_count * 0.62 else "#222222")
        axis.set_xticks([0, 1], LABELS)
        axis.set_yticks([0, 1], LABELS)
        axis.set(title=MODEL_LABELS[key], xlabel="Predicted")
        if column == 0:
            axis.set_ylabel("Actual")
    figure.savefig(path, dpi=160, facecolor="white")
    plt.close(figure)


def train(reviews_path, dataset, scope, output_dir, metrics_path, chart_path, *, seed=42, batch_size=16):
    outputs = [metrics_path, chart_path, output_dir / "splits.csv", output_dir / "test_errors.csv"]
    outputs.extend(output_dir / f"{name}.joblib" for name in MODEL_LABELS)
    paths = {path.resolve() for path in outputs}
    if reviews_path.resolve() in paths or len(paths) != len(outputs):
        raise ValueError("The review source and training outputs must all have distinct paths")
    reviews = load_reviews(reviews_path)
    splits = split_reviews(reviews, seed=seed)
    partitions = {key: np.asarray(getattr(splits, key)) for key in ("train", "validation", "test")}
    labels = np.asarray([review.sentiment_label for review in reviews])
    texts = np.asarray([review.review_text for review in reviews], dtype=object)
    source_hash = sha256(reviews_path)
    metrics = {
        "dataset": dataset,
        "scope": scope,
        "data_sha256": source_hash,
        "sklearn_version": sklearn.__version__,
        "seed": seed,
        "rows": len(reviews),
        "class_counts": dict(Counter(labels)),
        "duplicate_groups": len({review.duplicate_group_id for review in reviews}),
        "split_strategy": splits.strategy,
        "partitions": {
            name: {"rows": len(indices), "class_counts": dict(Counter(labels[indices]))}
            for name, indices in partitions.items()
        },
        "encoder": {"name": E5_MODEL, "revision": E5_REVISION, "format": "ONNX FP32 CPU"},
        "models": {},
    }
    train_indices, validation_indices, test_indices = (partitions[key] for key in ("train", "validation", "test"))
    test_reviews = [reviews[index] for index in test_indices]
    print(f"Loaded {len(reviews)} labeled reviews. Split strategy: {splits.strategy}.", flush=True)
    print("Encoding review text with frozen multilingual E5 on CPU.", flush=True)
    features = {"majority": np.zeros((len(reviews), 1)), "tfidf": texts, "e5": E5Encoder().encode(texts, batch_size)}
    fitted = {}
    for name, data in features.items():
        print(f"Fitting {MODEL_LABELS[name]} and selecting settings on the validation split.", flush=True)
        model, parameters, validation_f1, trials = train_best(
            classifiers(name, seed), data[train_indices], labels[train_indices],
            data[validation_indices], labels[validation_indices],
        )
        fitted[name] = model
        metrics["models"][name] = {"parameters": parameters, "validation_macro_f1": validation_f1, "trials": trials}

    metrics["selected_model"] = max(fitted, key=lambda name: metrics["models"][name]["validation_macro_f1"])
    predictions = {}
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, model in fitted.items():
        prediction = model.predict(features[name][test_indices])
        predictions[name] = prediction
        metrics["models"][name]["test"] = measure(labels[test_indices], prediction)
        metrics["models"][name]["test_by_language"] = language_metrics(test_reviews, labels[test_indices], prediction)
        joblib.dump({
            "artifact_version": ARTIFACT_VERSION,
            "model_id": name,
            "model": model,
            "scope": scope,
            "dataset": dataset,
            "data_sha256": source_hash,
            "encoder_revision": E5_REVISION if name == "e5" else None,
        }, output_dir / f"{name}.joblib", compress=3)

    write_split(output_dir / "splits.csv", reviews, splits)
    write_errors(output_dir / "test_errors.csv", test_reviews, predictions)
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_chart(metrics, chart_path)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviews", type=Path, help="Labeled review CSV")
    parser.add_argument("--dataset", required=True, help="Human-readable dataset and geographic scope")
    parser.add_argument("--scope", required=True, choices=SCOPES)
    parser.add_argument("--artifacts-dir", type=Path, default=Path("data/private/sentiment_models"))
    parser.add_argument("--metrics", type=Path, default=Path("reports/metrics/model_evaluation.json"))
    parser.add_argument("--chart", type=Path, default=Path("reports/figures/model_evaluation.png"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    try:
        metrics = train(args.reviews, args.dataset, args.scope, args.artifacts_dir, args.metrics, args.chart, seed=args.seed, batch_size=args.batch_size)
    except (csv.Error, OSError, ValueError) as error:
        parser.error(str(error))
    for name, result in metrics["models"].items():
        print(f"{MODEL_LABELS[name]}: test macro F1 {result['test']['macro_f1']:.4f}, accuracy {result['test']['accuracy']:.4f}")
    print(f"Selected by validation macro F1: {MODEL_LABELS[metrics['selected_model']]}")


if __name__ == "__main__":
    main()
