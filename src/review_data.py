"""Load labeled reviews and keep related records in the same evaluation split."""

import csv
import hashlib
import json
import random
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path


LABELS = ("negative", "positive")
SPLIT_FRACTIONS = (0.70, 0.15, 0.15)
SPLIT_NAMES = ("train", "validation", "test")
_APOSTROPHES = str.maketrans("\u2018\u2019\u02bb\u02bc", "''''")
_LABEL_ALIASES = {"neg": "negative", "pos": "positive"}
_EXCLUDED_LABELS = {"", "mixed", "neutral"}
_NEGATIVE_FLAG = 1
_POSITIVE_FLAG = 2
_KNOWN_VENUE_FLAG = 4
_CLASS_FLAGS = _NEGATIVE_FLAG | _POSITIVE_FLAG


@dataclass(frozen=True)
class Review:
    review_id: str
    cafe_id: str | None
    review_text: str
    language: str | None
    sentiment_label: str
    duplicate_group_id: str
    label_source: str | None = None


@dataclass(frozen=True)
class ReviewSplits:
    train: tuple[int, ...]
    validation: tuple[int, ...]
    test: tuple[int, ...]
    strategy: str


def clean_review_text(value: str) -> str:
    """Preserve punctuation, case, internal spacing, and script for model input."""
    return unicodedata.normalize("NFC", value).strip()


def normalized_duplicate_text(value: str) -> str:
    """Fold display variants for grouping while retaining words and punctuation."""
    normalized = unicodedata.normalize("NFKC", value).casefold().translate(_APOSTROPHES)
    return " ".join(normalized.split())


def _connected_groups(keys_by_record: Iterable[Iterable[tuple[str, str]]]) -> list[list[int]]:
    parents: list[int] = []

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    first_seen: dict[tuple[str, str], int] = {}
    for index, keys in enumerate(keys_by_record):
        parents.append(index)
        for key in keys:
            previous = first_seen.setdefault(key, index)
            parents[root(index)] = root(previous)

    groups: dict[int, list[int]] = defaultdict(list)
    for index in range(len(parents)):
        groups[root(index)].append(index)
    return list(groups.values())


def _group_keys(review: Review, *, use_venue: bool = False) -> list[tuple[str, str]]:
    keys = [("text", normalized_duplicate_text(review.review_text))]
    if review.duplicate_group_id:
        keys.append(("duplicate", review.duplicate_group_id))
    if use_venue and review.cafe_id:
        keys.append(("venue", review.cafe_id))
    return keys


def duplicate_group_ids(text_and_group: Sequence[tuple[str, str]]) -> list[str]:
    """Return stable group IDs from normalized text and optional curated links."""
    normalized = [normalized_duplicate_text(text) for text, _ in text_and_group]
    keys = [
        [("text", normalized_text), ("duplicate", group)] if group else [("text", normalized_text)]
        for normalized_text, (_, group) in zip(normalized, text_and_group, strict=True)
    ]
    groups = _connected_groups(keys)
    group_ids = [""] * len(text_and_group)
    for indices in groups:
        texts = sorted({normalized[index] for index in indices})
        encoded = json.dumps(texts, ensure_ascii=False).encode("utf-8")
        group_id = hashlib.sha256(encoded).hexdigest()
        for index in indices:
            group_ids[index] = group_id
    return group_ids


def load_reviews(path: str | Path) -> list[Review]:
    """Read eligible binary labels and assign duplicate groups. Ratings are ignored.

    A supplied duplicate group can represent reviewed near-duplicates. Normalized
    text matches always link records, even when supplied groups disagree.
    """
    reviews = []
    used_ids: set[str] = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, restval="", strict=True)
        required_columns = {"review_id", "review_text", "sentiment_label"}
        columns = reader.fieldnames or []
        missing = required_columns.difference(columns)
        if missing:
            raise ValueError(f"Review CSV is missing required columns: {', '.join(sorted(missing))}.")
        if len(set(columns)) != len(columns):
            raise ValueError("Review CSV contains repeated column names.")

        for row in reader:
            if None in row:
                raise ValueError(f"Review CSV line {reader.line_num} has more values than columns.")
            label = row["sentiment_label"].strip().casefold()
            label = _LABEL_ALIASES.get(label, label)
            if label in _EXCLUDED_LABELS:
                continue
            if label not in LABELS:
                raise ValueError(f"Review CSV line {reader.line_num} has an unsupported sentiment label.")

            review_id = row["review_id"].strip()
            review_text = clean_review_text(row["review_text"])
            if not review_id or not review_text:
                raise ValueError(f"Review CSV line {reader.line_num} needs a review ID and nonempty text.")
            if review_id in used_ids:
                raise ValueError(f"Review CSV line {reader.line_num} repeats a review ID.")
            used_ids.add(review_id)
            reviews.append(Review(
                review_id=review_id,
                cafe_id=row.get("cafe_id", "").strip() or None,
                review_text=review_text,
                language=row.get("language", "").strip() or None,
                sentiment_label=label,
                duplicate_group_id=row.get("duplicate_group_id", "").strip(),
                label_source=row.get("label_source", "").strip() or None,
            ))

    if not reviews:
        raise ValueError("Review CSV contains no eligible positive or negative reviews.")
    group_ids = duplicate_group_ids([(review.review_text, review.duplicate_group_id) for review in reviews])
    return [replace(review, duplicate_group_id=group) for review, group in zip(reviews, group_ids, strict=True)]


def _coverage_anchors(
    groups_by_coverage: dict[int, list[int]], required: int, rng: random.Random
) -> tuple[tuple[int, int], ...] | None:
    """Find one valid set of anchor groups per split, if one exists."""
    group_types = list(groups_by_coverage)
    rng.shuffle(group_types)
    # One group of each coverage type in a given split is enough.
    candidates = [
        rng.sample(groups_by_coverage[mask], min(len(SPLIT_NAMES), len(groups_by_coverage[mask])))
        for mask in group_types
    ]

    @cache
    def search(
        split: int, covered: int, available: tuple[int, ...]
    ) -> tuple[tuple[int, int], ...] | None:
        if split == len(SPLIT_NAMES):
            return ()
        if covered == required:
            return search(split + 1, 0, available)

        # Any feasible split has a group covering this first missing feature.
        missing = required & ~covered
        first_missing = missing & -missing
        for index, mask in enumerate(group_types):
            if available[index] and mask & first_missing:
                remaining = list(available)
                remaining[index] -= 1
                tail = search(split, covered | mask, tuple(remaining))
                if tail is not None:
                    return ((split, candidates[index][remaining[index]]),) + tail
        return None

    return search(0, 0, tuple(map(len, candidates)))


def _allocate_groups(
    reviews: Sequence[Review], *, use_venue: bool, seed: int
) -> list[tuple[int, ...]] | None:
    groups = _connected_groups(_group_keys(review, use_venue=use_venue) for review in reviews)
    counts = []
    groups_by_coverage: dict[int, list[int]] = defaultdict(list)
    required = _CLASS_FLAGS | (_KNOWN_VENUE_FLAG if use_venue else 0)
    for group_index, group in enumerate(groups):
        positive = sum(reviews[index].sentiment_label == "positive" for index in group)
        negative = len(group) - positive
        counts.append((negative, positive))
        covered = (_NEGATIVE_FLAG if negative else 0) | (_POSITIVE_FLAG if positive else 0)
        if use_venue and any(reviews[index].cafe_id for index in group):
            covered |= _KNOWN_VENUE_FLAG
        groups_by_coverage[covered].append(group_index)

    totals = tuple(map(sum, zip(*counts)))
    rng = random.Random(seed)

    def cost(count: Sequence[int], split: int) -> float:
        return sum(
            (number / total - SPLIT_FRACTIONS[split]) ** 2 for number, total in zip(count, totals)
        )

    best_groups: list[list[int]] = []
    best_cost = float("inf")
    # Different anchor groups can produce different balances under the same constraints.
    for _ in range(24):
        anchors = _coverage_anchors(groups_by_coverage, required, rng)
        if anchors is None:
            return None
        assignments = [[] for _ in SPLIT_NAMES]
        assigned_counts = [[0, 0] for _ in SPLIT_NAMES]

        def assign(split: int, group: int) -> None:
            assignments[split].append(group)
            assigned_counts[split][0] += counts[group][0]
            assigned_counts[split][1] += counts[group][1]

        for split, group in anchors:
            assign(split, group)

        anchored = {group for _, group in anchors}
        remaining = [index for index in range(len(groups)) if index not in anchored]
        rng.shuffle(remaining)
        remaining.sort(key=lambda index: len(groups[index]), reverse=True)
        for group in remaining:
            negative, positive = counts[group]

            def added_cost(split: int) -> float:
                current = assigned_counts[split]
                proposed = (current[0] + negative, current[1] + positive)
                return cost(proposed, split) - cost(current, split)

            assign(min(range(len(SPLIT_NAMES)), key=added_cost), group)

        score = sum(cost(count, split) for split, count in enumerate(assigned_counts))
        if score < best_cost:
            best_cost = score
            best_groups = assignments

    return [
        tuple(sorted(index for group in partition for index in groups[group])) for partition in best_groups
    ]


def split_reviews(reviews: Sequence[Review], seed: int = 42) -> ReviewSplits:
    """Aim for 70/15/15 with both labels in each split and no duplicate overlap.

    Prefer three disjoint sets of known venues. Fall back to duplicate-only
    grouping if venue grouping cannot support both labels and a known venue in
    each split. Every eligible review is assigned to one split.
    """
    if {review.sentiment_label for review in reviews} != set(LABELS):
        raise ValueError("Both positive and negative labels are required to split the reviews.")

    partitions = _allocate_groups(reviews, use_venue=True, seed=seed)
    if partitions is not None:
        return ReviewSplits(*partitions, strategy="venue_and_duplicate_groups")

    partitions = _allocate_groups(reviews, use_venue=False, seed=seed)
    if partitions is None:
        raise ValueError(
            "Train, validation, and test each need both labels. "
            "Collect more independently worded reviews in both classes or inspect duplicate groups."
        )
    return ReviewSplits(*partitions, strategy="duplicate_groups")
