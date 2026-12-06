import csv

import pytest

from src.review_data import Review, clean_review_text, load_reviews, normalized_duplicate_text, split_reviews


FIELDS = (
    "review_id", "cafe_id", "review_text", "language", "rating",
    "sentiment_label", "label_source", "duplicate_group_id",
)


def write_reviews(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def review(review_id, label, *, venue=None, text=None, group=None):
    return Review(
        review_id=str(review_id),
        cafe_id=venue,
        review_text=text or f"Fixture review {review_id}",
        language=None,
        sentiment_label=label,
        duplicate_group_id=group or f"fixture-group-{review_id}",
    )


def split_rows(reviews, splits):
    indices = (splits.train, splits.validation, splits.test)
    assert sorted(index for partition in indices for index in partition) == list(range(len(reviews)))
    rows = [[reviews[index] for index in partition] for partition in indices]
    assert all({row.sentiment_label for row in partition} == {"negative", "positive"} for partition in rows)
    duplicate_groups = [{row.duplicate_group_id for row in partition} for partition in rows]
    text_groups = [{normalized_duplicate_text(row.review_text) for row in partition} for partition in rows]
    assert sum(map(len, duplicate_groups)) == len(set.union(*duplicate_groups))
    assert sum(map(len, text_groups)) == len(set.union(*text_groups))
    return rows


def test_model_text_preserves_script_case_punctuation_and_internal_space():
    assert clean_review_text("  Oʻzbekcha!  Кофе?\nCafe\u0301.  ") == "Oʻzbekcha!  Кофе?\nCafé."
    assert normalized_duplicate_text(" O‘ZBEKCHA!  \t КОФЕ?\nCafe\u0301. ") == "o'zbekcha! кофе? café."


def test_loader_ignores_rating_and_excludes_nonbinary_labels(tmp_path):
    rows = [
        {"review_id": "1", "review_text": "  Кофе вкусный! ", "sentiment_label": "POS", "rating": "invalid"},
        {"review_id": "2", "review_text": "Bad", "language": "en", "sentiment_label": "negative", "rating": "5"},
        {"review_id": "3", "review_text": "Mixed opinion", "sentiment_label": "mixed"},
        {"review_id": "4", "review_text": "General information", "sentiment_label": "neutral"},
        {"review_id": "5", "review_text": "Pending label"},
    ]
    first = load_reviews(write_reviews(tmp_path / "reviews.csv", rows))
    rows[0]["rating"] = "1"
    rows[1]["rating"] = "7"
    second = load_reviews(write_reviews(tmp_path / "changed_ratings.csv", rows))

    assert first == second
    assert [row.sentiment_label for row in first] == ["positive", "negative"]
    assert [row.review_text for row in first] == ["Кофе вкусный!", "Bad"]
    assert first[0].language is None
    assert first[1].language == "en"
    assert all(not hasattr(row, "rating") for row in first)


def test_loader_links_exact_normalized_and_curated_duplicate_groups(tmp_path):
    texts_and_groups = [
        ("OʻZBEK   qahvasi!", ""),
        ("OʻZBEK   qahvasi!", ""),
        ("o’zbek qahvasi!", "near-duplicate-case"),
        ("o'zbek qahvasi", "near-duplicate-case"),
        ("Farq qiladi", ""),
    ]
    rows = [
        {"review_id": str(index), "review_text": text, "duplicate_group_id": group, "sentiment_label": "positive"}
        for index, (text, group) in enumerate(texts_and_groups)
    ]
    records = load_reviews(write_reviews(tmp_path / "reviews.csv", rows))
    reversed_records = load_reviews(write_reviews(tmp_path / "reversed.csv", reversed(rows)))
    assert [item.duplicate_group_id for item in records] == [item.duplicate_group_id for item in reversed_records[::-1]]
    assert len({item.duplicate_group_id for item in records[:4]}) == 1
    assert records[4].duplicate_group_id != records[0].duplicate_group_id


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([], "no eligible"),
        ([{"review_id": "1", "review_text": "Review", "sentiment_label": "unrated"}], "unsupported sentiment"),
        ([{"review_id": "1", "review_text": "  ", "sentiment_label": "negative"}], "nonempty text"),
        ([{"review_id": "1", "review_text": "Review", "sentiment_label": "negative"}] * 2, "repeats a review ID"),
    ],
)
def test_loader_rejects_invalid_training_data(tmp_path, rows, message):
    with pytest.raises(ValueError, match=message):
        load_reviews(write_reviews(tmp_path / "invalid.csv", rows))


def test_loader_requires_review_text_and_label_headers(tmp_path):
    path = tmp_path / "missing_fields.csv"
    path.write_text("review_id,rating\n1,5\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required columns: review_text, sentiment_label"):
        load_reviews(path)


def test_split_keeps_venues_and_transitive_duplicates_together():
    venues = ("a", "b", "c", "d", "e")
    records = [review(f"{venue}-{label}", label, venue=venue) for venue in venues for label in ("positive", "negative")]
    # A shared review in two venues joins both venue groups.
    records.extend([
        review("a-extra", "positive", venue="a", text="Same extra review"),
        review("b-extra", "positive", venue="b", text="SAME EXTRA REVIEW"),
        review("unknown", "negative"),
    ])
    splits = split_reviews(records, seed=19)
    assert splits.strategy == "venue_and_duplicate_groups"
    assert splits == split_reviews(records, seed=19)

    venue_sets = [{row.cafe_id for row in part if row.cafe_id} for part in split_rows(records, splits)]
    assert all(venue_sets)
    assert sum(map(len, venue_sets)) == len(set.union(*venue_sets))
    assert any({"a", "b"} <= venues for venues in venue_sets)


def test_split_can_combine_single_label_venue_groups_with_unmatched_reviews():
    records = [review(f"known-{index}", "positive", venue=f"venue-{index}") for index in range(3)]
    records.extend(review(f"unknown-{index}", "negative") for index in range(3))
    splits = split_reviews(records)
    assert splits.strategy == "venue_and_duplicate_groups"
    assert all(len(part) == 2 for part in split_rows(records, splits))


@pytest.mark.parametrize("venue", [None, "only-venue"])
def test_split_falls_back_to_duplicate_groups_without_venue_holdout(venue):
    records = [review(index, "positive" if index % 2 else "negative", venue=venue) for index in range(8)]
    records.append(review("duplicate", "negative", venue=venue, text="FIXTURE REVIEW 0"))
    splits = split_reviews(records)
    assert splits.strategy == "duplicate_groups"
    split_rows(records, splits)


def test_split_rejects_insufficient_independent_groups():
    records = [review(index, "positive" if index % 2 else "negative", text="Repeat") for index in range(6)]
    with pytest.raises(ValueError, match="each need both labels"):
        split_reviews(records)


def test_split_requires_both_binary_labels():
    with pytest.raises(ValueError, match="Both positive and negative labels"):
        split_reviews([review("one", "positive")])
