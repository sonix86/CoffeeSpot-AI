"""Fit an Uzbek E5 classifier on the private Sharh v4 corpus for academic use."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import random
import re

import joblib
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold

from src.e5 import E5_REVISION, E5Encoder, sha256
from src.review_data import clean_review_text, normalized_duplicate_text
from src.train import ARTIFACT_VERSION, classifiers, logistic_regression, train_best


ARCHIVE_MD5 = "952930ef853e69f2cb385d8ea3b8ce3a"
SEED = 42
_UZBEK = re.compile(
    r"[ўқғҳ]|[og]'|\b(?:juda|yaxshi|ham|emas|yoq\w*|uchun|bilan|lekin|kerak|qil\w*|"
    r"bo'l\w*|zor|mazza\w*|narx\w*|ovqat\w*|xizmat\w*|yomon|hamma\w*)\b"
)


def venue_key(name):
    """Group terminal branch qualifiers and spelling/case variants of a brand."""
    brand = re.sub(r"\s*\([^)]*\)\s*$", "", normalized_duplicate_text(name))
    return re.sub(r"[\W_]+", "", brand)


def text_key(text):
    return " ".join(re.findall(r"[^\W_]+", normalized_duplicate_text(text)))


def load_source(path):
    data = path.read_bytes()
    if hashlib.md5(data, usedforsecurity=False).hexdigest() != ARCHIVE_MD5:
        raise ValueError("The input does not match the pinned Sharh v4 full JSON.")
    return {record["review_id"]: record for record in json.loads(data)}


def exclusions(records, files):
    venues, texts = set(), set()
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            if not {"review_id", "review_text"}.issubset(reader.fieldnames or ()):
                raise ValueError(f"{path} requires review_id and review_text columns.")
            seen = set()
            for row in reader:
                identifier = (row["review_id"] or "").strip().removeprefix("sharh-v4-")
                record = records.get(identifier)
                text = clean_review_text(row["review_text"] or "")
                if identifier in seen or record is None or text != clean_review_text(record["text"]):
                    raise ValueError(f"Invalid or repeated Sharh v4 exclusion in {path} on line {reader.line_num}.")
                seen.add(identifier)
                venues.add(venue_key(record["business_name"]))
                texts.add(text_key(record["text"]))
            if not seen:
                raise ValueError(f"No exclusion rows in {path}.")
    return venues, texts


def training_rows(records, excluded_venues, excluded_texts):
    """Sample weakly labeled rows with agreeing star ratings and aspect labels."""
    candidates = defaultdict(list)
    for record in records.values():
        text = clean_review_text(record["text"])
        venue = venue_key(record["business_name"])
        key = text_key(text)
        if not venue or venue in excluded_venues or key in excluded_texts:
            continue
        if not _UZBEK.search(normalized_duplicate_text(text)):
            continue
        rating = record["user_rating"]
        polarities = {aspect.get("polarity") for aspect in record["aspects"]}
        if rating in (1, 2) and polarities == {"negative"}:
            label = "negative"
        elif rating in (4, 5) and polarities == {"positive"}:
            label = "positive"
        else:
            continue
        candidates[key].append((record["business_category"], label, venue, text))

    categories = defaultdict(lambda: defaultdict(list))
    for matches in candidates.values():
        if len({row[1] for row in matches}) != 1:
            continue
        category, label, venue, text = matches[0]
        categories[category][label].append((text, label, venue))

    rng = random.Random(SEED)
    rows = []
    for category in sorted(categories):
        negative = categories[category]["negative"]
        positive = categories[category]["positive"]
        if negative and positive:
            rows.extend(negative)
            rows.extend(rng.sample(positive, min(len(positive), 3 * len(negative))))
    return rows


def train(source, exclude, output):
    if output.resolve() in {path.resolve() for path in [source, *exclude]}:
        raise ValueError("Model output must be distinct from all source and exclusion files.")
    if output.exists():
        raise FileExistsError(f"Model output already exists: {output}.")
    records = load_source(source)
    rows = training_rows(records, *exclusions(records, exclude))
    if not rows:
        raise ValueError("No eligible Uzbek training rows after exclusions.")
    texts, labels, venues = zip(*rows, strict=True)
    labels = np.asarray(labels)
    counts = dict(Counter(labels.tolist()))
    print(f"Fitting Uzbek E5 on {len(rows)} weakly labeled reviews: {counts}.", flush=True)
    splitter = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=SEED)
    splits = splitter.split(texts, labels, groups=venues)
    eligible = next((pair for pair in splits if all(len(set(labels[index])) == 2 for index in pair)), None)
    if eligible is None:
        raise ValueError("Could not find a two-class validation partition with disjoint brands.")
    fit, validation = eligible
    embeddings = E5Encoder().encode(texts)
    _, best, score, _ = train_best(
        classifiers("e5", SEED), embeddings[fit], labels[fit], embeddings[validation], labels[validation],
    )
    model = logistic_regression(best["C"], SEED).fit(embeddings, labels)
    artifact = {
        "artifact_version": ARTIFACT_VERSION, "model_id": "e5", "scope": "external_pilot",
        "model": model, "encoder_revision": E5_REVISION,
        "dataset": "Sharh v4 academic Uzbek reviews (weakly labeled by rating and aspect agreement)",
        "data_sha256": sha256(source), "exclusion_file_sha256": [sha256(path) for path in exclude],
        "training_counts": counts, "training_brands": len(set(venues)), "C": best["C"],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as file:
        joblib.dump(artifact, file, compress=3)
    print(f"Saved {output}. Brand-disjoint weak-label validation macro F1: {score:.3f}; C={best['C']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pinned Sharh v4 full archive JSON")
    parser.add_argument("--exclude", type=Path, action="append", required=True, help="Held-out review CSV; repeat for each set")
    parser.add_argument("--output", type=Path, required=True, help="New private joblib path")
    args = parser.parse_args()
    try:
        train(args.source, args.exclude, args.output)
    except (OSError, csv.Error, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
