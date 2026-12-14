"""Test-only invented fixtures validate impact accounting, not model performance."""

import pytest

from scripts.evaluate_review_impact import compare_reviews


def candidate(identifier, longitude, **changes):
    return {
        "candidate_id": identifier, "latitude": 41.28, "longitude": longitude, "district": "Test fixture",
        "feature_radius_m": 500, "pedestrian_network_length_m": 12000,
        "competition_radius_m": 500, "competition_intensity": 2,
        "nearby_cafes_at_competition_radius": 1, "nearest_cafe_distance_m": 80,
        "nearby_cafe_ids": ["node/1"], "nearby_transport_stops": 6,
        "nearest_metro_distance_m": 230, "nearby_offices": 24, "nearby_universities": 1,
        "nearby_residential_buildings": 25, "nearby_commercial_facilities": 6,
        **changes,
    }


def aggregate(*, independent=5, probability=.9, reviews=None):
    return {
        "cafe_id": "node/1", "review_count": independent if reviews is None else reviews,
        "independent_review_count": independent, "shrunk_negative_probability": probability,
        "coverage": "available" if independent >= 5 else "limited",
    }


def test_sparse_and_missing_evidence_never_create_an_impact():
    features = [candidate("a", 69.24), candidate("b", 69.25, nearby_cafe_ids=[])]
    for sentiments in ([], [aggregate(independent=2, reviews=30)]):
        summary, rows = compare_reviews(features, sentiments, district="test")
        assert summary["score_mode_with_reviews"] == "geography_only"
        assert summary["ranking_changed"] is False
        assert summary["candidates_with_score_change"] == 0
        assert summary["candidates_with_direct_review_contribution"] == 0
        assert all(row["score_change"] == row["normalization_delta"] == row["direct_review_contribution"] == 0 for row in rows)
    assert summary["linked_review_count"] == 30
    assert summary["linked_independent_review_count"] == 2
    assert summary["candidate_sentiment_counts"] == {"available": 0, "limited": 1, "missing": 1}


def test_direct_review_contribution_is_separate_from_global_denominator():
    features = [candidate("a", 69.24), candidate("b", 69.25, nearby_cafe_ids=[])]
    summary, rows = compare_reviews(features, [aggregate()], district="test")
    observed, missing = rows
    assert summary["score_mode_with_reviews"] == "sentiment_supported"
    assert observed["direct_review_contribution"] == pytest.approx(16)
    assert observed["score_mode"] == "sentiment_supported"
    assert observed["sentiment_status"] == "available"
    assert missing["sentiment_status"] == "missing"
    assert missing["direct_review_contribution"] == 0
    assert missing["score_change"] < 0
    assert summary["candidates_with_direct_review_contribution"] == 1
    for row in rows:
        assert row["normalization_delta"] == pytest.approx(-.2 * row["geography_score"])
        assert row["score_with_reviews"] == pytest.approx(row["geography_score"] + row["normalization_delta"] + row["direct_review_contribution"])


def test_eligible_positive_reviews_change_denominator_without_claiming_rank_change():
    features = [candidate("a", 69.24), candidate("b", 69.25, nearby_cafe_ids=[])]
    summary, rows = compare_reviews(features, [aggregate(probability=.2)], district="test")
    assert summary["score_mode_with_reviews"] == "sentiment_supported"
    assert summary["candidates_with_direct_review_contribution"] == 0
    assert summary["candidates_with_score_change"] == 2
    assert summary["ranking_changed"] is False
    assert summary["shortlist_order_changed"] is False
    assert all(row["direct_review_contribution"] == 0 for row in rows)


def test_counts_are_unique_cafe_summaries_not_repeated_candidate_observations():
    features = [candidate("a", 69.24), candidate("b", 69.25)]
    summary, _ = compare_reviews(features, [aggregate(independent=7, reviews=9)], district="test")
    assert summary["candidate_sentiment_counts"]["available"] == 2
    assert summary["linked_cafe_summary_count"] == 1
    assert summary["linked_review_count"] == 9
    assert summary["supported_independent_review_count"] == 7


def test_sufficient_complaints_can_change_rank_but_not_by_normalization_alone():
    features = [
        candidate("a", 69.24, nearby_cafe_ids=[]),
        candidate("b", 69.25, competition_intensity=3),
    ]
    summary, rows = compare_reviews(features, [aggregate(probability=1)], district="test")
    assert summary["geography_shortlist_ids"] == ["a", "b"]
    assert summary["review_supported_shortlist_ids"] == ["b", "a"]
    assert summary["ranking_changed"] is True
    assert summary["shortlist_members_changed"] is False
    assert summary["shortlist_order_changed"] is True
    assert {row["candidate_id"]: row["rank_change"] for row in rows} == {"a": -1, "b": 1}
