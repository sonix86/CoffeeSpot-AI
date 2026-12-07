import json

import pytest

from src.location_scoring import DEFAULT_WEIGHTS, score_locations


def area(**overrides):
    return {
        "candidate_id": "candidate-a",
        "feature_radius_m": "500",
        "pedestrian_network_length_m": "12000",
        "competition_radius_m": "500",
        "competition_intensity": "2",
        "nearby_cafes_at_competition_radius": "2",
        "nearest_cafe_distance_m": "80",
        "nearby_cafe_ids": '["node/1", "node/2"]',
        "nearby_transport_stops": "6",
        "nearest_metro_distance_m": "230",
        "nearby_offices": "24",
        "nearby_universities": "1",
        "nearby_residential_buildings": "25",
        "nearby_commercial_facilities": "6",
        **overrides,
    }


def cafe(cafe_id, *, negative, independent, review_count=None, **overrides):
    return {
        "cafe_id": cafe_id,
        "review_count": review_count if review_count is not None else independent,
        "independent_review_count": independent,
        "shrunk_negative_probability": negative,
        "coverage": "available" if independent >= 5 else "limited",
        **overrides,
    }


def test_geography_only_formula_scores_between_zero_and_one_hundred():
    [result] = score_locations([area()])
    assert result["score_mode"] == "geography_only"
    assert result["demand_gate"] == 1
    assert result["geographic_coverage"] == 1
    assert result["market_gap_score"] is None
    expected = (
        30 * result["pedestrian_activity_score"]
        + 25 * result["competition_score"]
        + 15 * result["accessibility_score"]
        + 10 * result["facilities_score"]
    ) / 80
    assert result["final_location_score"] == pytest.approx(expected)
    for field in ("pedestrian_activity_score", "competition_score", "accessibility_score", "facilities_score", "final_location_score"):
        assert 0 <= result[field] <= 100


def test_more_competition_reduces_opportunity_and_suitability():
    sparse, moderate, dense = score_locations([area(competition_intensity=pressure) for pressure in (0, 3, 8)])
    assert [row["competition_score"] for row in (sparse, moderate, dense)] == pytest.approx([100, 50, 300 / 11])
    assert sparse["final_location_score"] > moderate["final_location_score"] > dense["final_location_score"]


def test_zero_competition_and_negative_sentiment_cannot_carry_weak_demand():
    [quiet] = score_locations([area(
        competition_intensity=0,
        nearby_cafes_at_competition_radius=0,
        nearby_cafe_ids=[],
        pedestrian_network_length_m=0,
        nearby_offices=0,
        nearby_universities=0,
        nearby_residential_buildings=0,
        nearby_commercial_facilities=0,
    )])
    assert quiet["competition_score"] == 100
    assert quiet["demand_gate"] == quiet["final_location_score"] == 0

    [dissatisfied] = score_locations([area(
        pedestrian_network_length_m=300,
        nearby_offices=0,
        nearby_universities=0,
        nearby_residential_buildings=0,
        nearby_commercial_facilities=0,
        nearby_cafe_ids=["node/1"],
    )], [cafe("node/1", negative=1, independent=20)])
    assert dissatisfied["market_gap_score"] == 100
    assert dissatisfied["demand_gate"] < 0.1
    assert dissatisfied["final_location_score"] < 10


def test_missing_geographic_inputs_are_distinct_from_counted_zero():
    observed_zero, unknown, completely_missing = score_locations([
        area(competition_intensity=0, nearby_offices=0),
        area(competition_intensity="NaN", nearby_offices=None),
        {},
    ])
    assert observed_zero["geographic_coverage"] == 1
    assert observed_zero["competition_score"] == 100
    assert unknown["competition_score"] is None
    assert unknown["missing_geographic_fields"] == ["competition_intensity", "nearby_offices"]
    assert 0 < unknown["geographic_coverage"] < 1
    assert unknown["final_location_score"] < observed_zero["final_location_score"]
    assert completely_missing["geographic_coverage"] == completely_missing["final_location_score"] == 0
    assert score_locations([]) == []


def test_feature_radius_normalization_preserves_equivalent_mapped_density():
    scores = score_locations([area(), area(
        feature_radius_m=1_000,
        pedestrian_network_length_m=48_000,
        nearby_transport_stops=24,
        nearby_offices=96,
        nearby_universities=4,
        nearby_residential_buildings=100,
        nearby_commercial_facilities=24,
    )])
    for field in ("pedestrian_activity_score", "accessibility_score", "facilities_score", "final_location_score"):
        assert scores[0][field] == pytest.approx(scores[1][field])


def test_duplicate_review_volume_does_not_pass_evidence_gate():
    [without_reviews] = score_locations([area()])
    [with_too_few_independent] = score_locations(
        [area()], [cafe("node/1", negative=0.95, independent=2, review_count=50)],
    )
    assert without_reviews["score_mode"] == with_too_few_independent["score_mode"] == "geography_only"
    assert without_reviews["sentiment_status"] == "missing"
    assert with_too_few_independent["sentiment_status"] == "insufficient"
    assert with_too_few_independent["nearby_review_count"] == 50
    assert with_too_few_independent["nearby_independent_review_count"] == 2
    assert with_too_few_independent["market_gap_score"] is None
    assert without_reviews["final_location_score"] == with_too_few_independent["final_location_score"]


def test_one_analysis_uses_same_denominator_when_sentiment_coverage_differs():
    missing, satisfied, dissatisfied = score_locations([
        area(nearby_cafe_ids=["node/0"]),
        area(nearby_cafe_ids=["node/1"]),
        area(nearby_cafe_ids=["node/2"]),
    ], [cafe("node/1", negative=0.3, independent=5), cafe("node/2", negative=0.9, independent=5)])
    assert {row["score_mode"] for row in (missing, satisfied, dissatisfied)} == {"sentiment_supported"}
    assert missing["market_gap_score"] is None
    assert missing["nearby_negative_sentiment"] is None
    assert satisfied["market_gap_score"] == 0
    assert missing["final_location_score"] == satisfied["final_location_score"]
    assert dissatisfied["market_gap_score"] == pytest.approx(80)
    assert dissatisfied["final_location_score"] - satisfied["final_location_score"] == pytest.approx(16)


def test_market_gap_scales_with_coverage_and_caps_the_review_volume_weight():
    [result] = score_locations([area(nearby_cafe_ids=["node/1", "node/2", "node/3", "node/1"])], [
        cafe("node/1", negative=0.9, independent=200), cafe("node/2", negative=0.6, independent=5),
    ])
    assert result["supported_review_count"] == 205
    assert result["nearby_negative_sentiment"] == pytest.approx(0.84)
    assert result["nearby_positive_sentiment"] == pytest.approx(0.16)
    assert result["sentiment_coverage"] == pytest.approx(2 / 3)
    assert result["market_gap_score"] == pytest.approx(68 * 2 / 3)


def test_mapped_aliases_select_one_supported_summary_per_physical_cafe():
    details = [{"cafe_id": "node/1", "alias_cafe_ids": ["node/1", "way/4"]}]
    [result] = score_locations([area(nearby_cafe_name_distance_json=json.dumps(details))], {
        "node/1": cafe("node/1", negative=0.4, independent=6),
        "way/4": cafe("way/4", negative=0.8, independent=10),
    })
    assert result["supported_cafe_count"] == 1
    assert result["nearby_independent_review_count"] == 10
    assert result["nearby_negative_sentiment"] == pytest.approx(0.8)
    assert result["sentiment_coverage"] == pytest.approx(0.5)
    assert result["market_gap_score"] == pytest.approx(30)


def test_explanations_show_actual_inputs_and_missing_sentiment():
    [result] = score_locations([area(nearby_cafes_at_competition_radius=1, nearest_cafe_distance_m=47.5)])
    assert "1 café object within 500 m" in result["explanation"]
    assert "nearest mapped café is 48 m away" in result["explanation"]
    assert "12,000 m of mapped pedestrian infrastructure" in result["explanation"]
    assert "1 university object" in result["explanation"]
    assert "Local review sentiment is unavailable" in result["explanation"]


def test_custom_weights_are_relative_and_invalid_values_are_rejected():
    [default] = score_locations([area()])
    [fractional] = score_locations([area()], weights={key: value / 100 for key, value in DEFAULT_WEIGHTS.items()})
    assert default["final_location_score"] == pytest.approx(fractional["final_location_score"])
    [override] = score_locations([area()], weights={"competition": 100})
    assert override["final_location_score"] != pytest.approx(default["final_location_score"])
    for weights in ({"competition": -1}, {"competition": "NaN"}, {"unknown": 5}, dict.fromkeys(DEFAULT_WEIGHTS, 0)):
        with pytest.raises(ValueError):
            score_locations([area()], weights=weights)
