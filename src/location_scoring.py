"""Score candidate search areas using mapped features and eligible café evidence."""

import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .cafe_sentiment import MIN_REVIEWS_FOR_COVERAGE


DEFAULT_WEIGHTS = {
    "pedestrian": 30.0,
    "competition": 25.0,
    "market_gap": 20.0,
    "accessibility": 15.0,
    "facilities": 10.0,
}
GEOGRAPHIC_WEIGHTS = {key: weight for key, weight in DEFAULT_WEIGHTS.items() if key != "market_gap"}
REFERENCE_RADIUS_M = 500.0
PEDESTRIAN_DENSITY_HALF_SCORE = 5.0
COMPETITION_INTENSITY_HALF_SCORE = 3.0
BUS_STOPS_HALF_SCORE = 3.0
METRO_DISTANCE_HALF_SCORE_M = 400.0
DEMAND_FOR_FULL_SCORE = 55.0
REVIEW_WEIGHT_LIMIT = 20
FACILITIES = {
    "nearby_offices": ("office object", "office objects", 0.35, 10.0),
    "nearby_universities": ("university object", "university objects", 0.25, 1.0),
    "nearby_residential_buildings": ("residential building", "residential buildings", 0.20, 12.0),
    "nearby_commercial_facilities": ("commercial facility", "commercial facilities", 0.20, 5.0),
}


@dataclass(frozen=True)
class GeographicFactor:
    score: float | None
    coverage: float


@dataclass(frozen=True)
class CafeEvidence:
    review_count: int
    independent_count: int
    eligible_probability: float | None


def _number(value):
    """Read a finite, nonnegative CSV or in-memory measurement."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and result >= 0 else None


def _rise(value, half_score):
    return 100 * (value / (value + half_score)) if value is not None else None


def _fall(value, half_score):
    return 100 * (half_score / (value + half_score)) if value is not None else None


def _geographic_factor(parts):
    known = [(weight, score) for weight, score in parts if score is not None]
    if not known:
        return GeographicFactor(None, 0.0)
    return GeographicFactor(
        math.fsum(weight * score for weight, score in known),
        math.fsum(weight for weight, _ in known),
    )


def _mapped_features(candidate):
    fields = (
        "feature_radius_m", "pedestrian_network_length_m", "competition_intensity",
        "nearby_transport_stops", "nearest_metro_distance_m", *FACILITIES,
    )
    measures = {field: _number(candidate.get(field)) for field in fields}
    radius = measures["feature_radius_m"] or None
    measures["feature_radius_m"] = radius
    length = measures["pedestrian_network_length_m"]
    density = length / 1_000 / (math.pi * (radius / 1_000) ** 2) if radius and length is not None else None
    count_scale = (REFERENCE_RADIUS_M / radius) ** 2 if radius else None

    def comparable_count(field):
        value = measures[field]
        return value * count_scale if value is not None and count_scale is not None else None

    pedestrian = _rise(density, PEDESTRIAN_DENSITY_HALF_SCORE)
    competition = _fall(measures["competition_intensity"], COMPETITION_INTENSITY_HALF_SCORE)
    factors = {
        "pedestrian": _geographic_factor(((1.0, pedestrian),)),
        "competition": _geographic_factor(((1.0, competition),)),
        "accessibility": _geographic_factor((
            (0.65, _rise(comparable_count("nearby_transport_stops"), BUS_STOPS_HALF_SCORE)),
            (0.35, _fall(measures["nearest_metro_distance_m"], METRO_DISTANCE_HALF_SCORE_M)),
        )),
        "facilities": _geographic_factor(
            (weight, _rise(comparable_count(field), half_score))
            for field, (_, _, weight, half_score) in FACILITIES.items()
        ),
    }
    missing = [field for field, value in measures.items() if value is None]
    return measures, factors, missing, density


def _list_field(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return ()
    if not isinstance(value, (list, tuple)):
        return ()
    return value


def _cafe_ids(value):
    return tuple(dict.fromkeys(
        cafe_id.strip() for cafe_id in _list_field(value) if isinstance(cafe_id, str) and cafe_id.strip()
    ))


def _nearby_cafes(candidate):
    identifiers = {cafe_id: (cafe_id,) for cafe_id in _cafe_ids(candidate.get("nearby_cafe_ids"))}
    for cafe in _list_field(candidate.get("nearby_cafe_name_distance_json")):
        if isinstance(cafe, Mapping) and (cafe_id := cafe.get("cafe_id")) in identifiers:
            identifiers[cafe_id] = tuple(dict.fromkeys((cafe_id, *_cafe_ids(cafe.get("alias_cafe_ids")))))
    return identifiers.values()


def _summaries_by_cafe(summaries):
    if summaries is None:
        return {}
    rows = (
        summaries.items() if isinstance(summaries, Mapping) else ((row.get("cafe_id"), row) for row in summaries)
    )
    result = {}
    for cafe_id, row in rows:
        if not isinstance(cafe_id, str) or not cafe_id.strip():
            raise ValueError("Each sentiment summary needs a café ID")
        cafe_id = cafe_id.strip()
        if cafe_id in result:
            raise ValueError(f"Repeated sentiment summary for {cafe_id}")
        review_count = int(_number(row.get("review_count")) or 0)
        independent = int(_number(row.get("independent_review_count")) or 0)
        probability = _number(row.get("shrunk_negative_probability"))
        sufficient = (
            independent >= MIN_REVIEWS_FOR_COVERAGE
            and probability is not None
            and probability <= 1
            and row.get("coverage") in ("available", None, "")
        )
        result[cafe_id] = CafeEvidence(review_count, independent, probability if sufficient else None)
    return result


def _sentiment_evidence(nearby_cafes, summaries):
    eligible = []
    total_reviews, total_independent = 0, 0
    supported_reviews = 0
    for aliases in nearby_cafes:
        # Alias IDs represent one café. Select its best supported summary once.
        available = (summaries[cafe_id] for cafe_id in aliases if cafe_id in summaries)
        summary = max(
            available,
            key=lambda evidence: (evidence.eligible_probability is not None, evidence.independent_count, evidence.review_count),
            default=None,
        )
        if summary is None:
            continue
        total_reviews += summary.review_count
        total_independent += summary.independent_count
        if summary.eligible_probability is not None:
            eligible.append((summary.eligible_probability, min(summary.independent_count, REVIEW_WEIGHT_LIMIT)))
            supported_reviews += summary.independent_count

    coverage = len(eligible) / len(nearby_cafes) if nearby_cafes else None
    negative = None
    market_gap = None
    if eligible:
        combined_weight = sum(weight for _, weight in eligible)
        negative = math.fsum(probability * weight for probability, weight in eligible) / combined_weight
        market_gap = 100 * max(0.0, 2 * negative - 1) * coverage

    status = "missing"
    if eligible:
        status = "available"
    elif total_reviews or total_independent:
        status = "insufficient"
    return {
        "market_gap_score": market_gap,
        "sentiment_status": status,
        "sentiment_coverage": coverage,
        "nearby_review_count": total_reviews,
        "nearby_independent_review_count": total_independent,
        "supported_review_count": supported_reviews,
        "supported_cafe_count": len(eligible),
        "nearby_negative_sentiment": negative,
        "nearby_positive_sentiment": 1 - negative if negative is not None else None,
    }


def _count_phrase(count, singular, plural=None):
    label = singular if count == 1 else (plural or f"{singular}s")
    return f"{count:,.0f} {label}"


def _location_explanation(candidate, measures, factors, sentiment, demand, missing, mode):
    facts, advantages, limitations = [], [], []
    feature_radius = measures["feature_radius_m"]
    pedestrian_length = measures["pedestrian_network_length_m"]
    if pedestrian_length is not None and feature_radius is not None:
        paragraph = f"The {feature_radius:g} m catchment contains {pedestrian_length:,.0f} m of mapped pedestrian infrastructure."
        facts.append(paragraph)
        if factors["pedestrian"].score >= 50:
            advantages.append(paragraph)

    count = _number(candidate.get("nearby_cafes_at_competition_radius"))
    radius = _number(candidate.get("competition_radius_m"))
    if count is not None and radius is not None:
        paragraph = f"The map shows {_count_phrase(count, 'café object')} within {radius:g} m."
        facts.append(paragraph)
        opportunity = factors["competition"].score
        if opportunity is not None and opportunity >= 70 and demand >= DEMAND_FOR_FULL_SCORE:
            advantages.append(paragraph)
        elif opportunity is not None and opportunity < 50:
            limitations.append(paragraph)
    nearest_cafe = _number(candidate.get("nearest_cafe_distance_m"))
    if nearest_cafe is not None:
        facts.append(f"The nearest mapped café is {nearest_cafe:,.0f} m away.")

    transit = measures["nearby_transport_stops"]
    metro = measures["nearest_metro_distance_m"]
    transit_facts = []
    if transit is not None and feature_radius is not None:
        transit_facts.append(f"{_count_phrase(transit, 'mapped bus stop')} within {feature_radius:g} m")
    if metro is not None:
        transit_facts.append(f"nearest mapped metro station {metro:,.0f} m away")
    if transit_facts:
        paragraph = f"Transit evidence includes {' and '.join(transit_facts)}."
        facts.append(paragraph)
        if factors["accessibility"].score >= 45:
            advantages.append(paragraph)

    facility_facts = [
        _count_phrase(measures[field], singular, plural)
        for field, (singular, plural, _, _) in FACILITIES.items()
        if measures[field] is not None
    ]
    if facility_facts and feature_radius is not None:
        paragraph = f"The {feature_radius:g} m catchment includes {', '.join(facility_facts)}."
        facts.append(paragraph)
        if factors["facilities"].score >= 40:
            advantages.append(paragraph)

    if demand < DEMAND_FOR_FULL_SCORE:
        limitations.append(f"The demand proxy is {demand:.1f}/100. It reduces the final suitability score.")
    if missing:
        limitations.append("Some geographic inputs are unavailable in this extract.")

    if sentiment["sentiment_status"] == "available":
        negative = sentiment["nearby_negative_sentiment"]
        covered = _count_phrase(sentiment["supported_cafe_count"], "café")
        independent = _count_phrase(sentiment["supported_review_count"], "independent review group")
        paragraph = f"The weighted negative sentiment estimate is {negative:.0%} across {covered} with {independent}."
        facts.append(paragraph)
        if sentiment["market_gap_score"] > 0 and mode == "sentiment_supported" and demand >= DEMAND_FOR_FULL_SCORE:
            advantages.append(paragraph)
    elif sentiment["sentiment_status"] == "insufficient":
        limitations.append(f"The mapped cafés need at least {MIN_REVIEWS_FOR_COVERAGE} independent review groups per café to support the sentiment score.")
    else:
        limitations.append("Local review sentiment is unavailable for this search area.")

    return {
        "explanation": " ".join([*facts, *limitations]),
        "advantages": advantages,
        "limitations": limitations,
    }


def _validated_weights(weights):
    supplied = {} if weights is None else weights
    if not isinstance(supplied, Mapping):
        raise ValueError("Weights must map factor names to nonnegative numbers")
    if unknown := supplied.keys() - DEFAULT_WEIGHTS.keys():
        raise ValueError(f"Unknown location score weights: {', '.join(sorted(map(str, unknown)))}")
    requested = {key: _number(supplied.get(key, default)) for key, default in DEFAULT_WEIGHTS.items()}
    if any(value is None for value in requested.values()):
        raise ValueError("Every score weight must be finite and nonnegative")
    if not any(requested[key] for key in GEOGRAPHIC_WEIGHTS):
        raise ValueError("At least one geographic factor needs a positive weight")
    return requested


def score_locations(
    candidates: Iterable[Mapping],
    cafe_sentiment: Iterable[Mapping] | Mapping[str, Mapping] | None = None,
    *,
    weights: Mapping[str, float] | None = None,
) -> list[dict]:
    """Add comparable suitability scores to one analysis, preserving input order.

    Factor weights are relative points. Supply all factors for a custom unit or
    use default-weight points when overriding only some factors. Fixed curves
    avoid changes in normalization when the set of candidates changes.
    """
    requested = _validated_weights(weights)
    summaries = _summaries_by_cafe(cafe_sentiment)
    observations = [
        (candidate, _sentiment_evidence(_nearby_cafes(candidate), summaries))
        for candidate in candidates
    ]
    use_sentiment = requested["market_gap"] > 0 and any(
        sentiment["market_gap_score"] is not None for _, sentiment in observations
    )
    mode = "sentiment_supported" if use_sentiment else "geography_only"
    active = requested if use_sentiment else {key: requested[key] for key in GEOGRAPHIC_WEIGHTS}
    largest = max(active.values())
    # Rescale before summing to accommodate equivalent weights in any finite unit.
    effective = {key: weight / largest for key, weight in active.items()}
    total_weight = math.fsum(effective.values())
    geographic_weight = sum(GEOGRAPHIC_WEIGHTS.values())
    output = []
    for candidate, sentiment in observations:
        measures, factors, missing, density = _mapped_features(candidate)
        component_scores = {key: factor.score for key, factor in factors.items()}
        component_scores["market_gap"] = sentiment["market_gap_score"]
        demand = 0.55 * (component_scores["pedestrian"] or 0) + 0.45 * (component_scores["facilities"] or 0)
        demand_gate = min(1.0, demand / DEMAND_FOR_FULL_SCORE)
        weighted = math.fsum(weight * (component_scores[key] or 0) for key, weight in effective.items())
        score = min(100.0, weighted / total_weight * demand_gate)
        geographic_coverage = math.fsum(
            weight * factors[key].coverage for key, weight in GEOGRAPHIC_WEIGHTS.items()
        ) / geographic_weight
        output.append({
            **candidate,
            **sentiment,
            **_location_explanation(candidate, measures, factors, sentiment, demand, missing, mode),
            "pedestrian_activity_score": component_scores["pedestrian"],
            "pedestrian_network_density_km_per_km2": density,
            "competition_score": component_scores["competition"],
            "accessibility_score": component_scores["accessibility"],
            "facilities_score": component_scores["facilities"],
            "demand_score": demand,
            "demand_gate": demand_gate,
            "final_location_score": score,
            "score_mode": mode,
            "geographic_coverage": geographic_coverage,
            "missing_geographic_fields": missing,
        })
    return output
