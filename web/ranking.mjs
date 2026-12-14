export const DEFAULT_WEIGHTS = Object.freeze({
  pedestrian: 30,
  competition: 25,
  market_gap: 20,
  accessibility: 15,
  facilities: 10,
});

const COMPONENT_FIELDS = {
  pedestrian: "pedestrian_activity_score",
  competition: "competition_score",
  market_gap: "market_gap_score",
  accessibility: "accessibility_score",
  facilities: "facilities_score",
};
const MINIMUM_SEPARATION_M = 450;

// Compensated summation keeps the calculation close to Python fsum.
function sum(values) {
  let total = 0;
  let correction = 0;
  for (const value of values) {
    const updated = total + value;
    correction += Math.abs(total) >= Math.abs(value)
      ? (total - updated) + value
      : (value - updated) + total;
    total = updated;
  }
  return total + correction;
}

function validatedWeights(weights) {
  if (!weights || typeof weights !== "object" || Array.isArray(weights)) {
    throw new TypeError("Scoring priorities must be an object.");
  }
  if (Object.keys(weights).some(key => !Object.hasOwn(COMPONENT_FIELDS, key))) {
    throw new RangeError("The scoring priorities contain an unknown factor.");
  }
  const requested = { ...DEFAULT_WEIGHTS, ...weights };
  const values = Object.values(requested);
  if (values.some(value => typeof value !== "number" || !Number.isFinite(value) || value < 0)) {
    throw new RangeError("Every scoring priority must be a finite, nonnegative number.");
  }
  if (!Object.entries(requested).some(([key, value]) => key !== "market_gap" && value > 0)) {
    throw new RangeError("Give at least one geographic factor a priority above zero.");
  }
  return requested;
}

function normalizedWeights(entries) {
  const largest = Math.max(...entries.map(([, value]) => value));
  return entries.map(([key, value]) => [key, value / largest]);
}

function weightedScore(row, weights, totalWeight) {
  const weighted = sum(weights.map(([key, weight]) => weight * (row[COMPONENT_FIELDS[key]] ?? 0)));
  return Math.min(100, weighted / totalWeight * row.demand_gate);
}

function coordinates(row) {
  const x = row.selection_x ?? row.easting_m;
  const y = row.selection_y ?? row.northing_m;
  if (!Number.isFinite(x) || !Number.isFinite(y)) {
    throw new RangeError(`Area ${row.candidate_id} has invalid map coordinates.`);
  }
  return [x, y];
}

function mapUrl(row) {
  const latitude = row.latitude.toFixed(6);
  const longitude = row.longitude.toFixed(6);
  return `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=18/${latitude}/${longitude}`;
}

export function rankAreas(rows, weights = DEFAULT_WEIGHTS, count = 8) {
  if (!Array.isArray(rows)) {
    throw new TypeError("Areas must be an array of feature records.");
  }
  if (!Number.isInteger(count) || count < 1 || count > 10) {
    throw new RangeError("Choose between 1 and 10 recommended areas.");
  }
  const requested = validatedWeights(weights);
  const useReviews = requested.market_gap > 0 && rows.some(row => row.market_gap_score != null);
  const mode = useReviews ? "sentiment_supported" : "geography_only";
  const entries = Object.entries(requested);
  const geographic = normalizedWeights(entries.filter(([key]) => key !== "market_gap"));
  const geographicTotal = sum(geographic.map(([, weight]) => weight));
  const effective = useReviews ? normalizedWeights(entries) : geographic;
  const totalWeight = useReviews ? sum(effective.map(([, weight]) => weight)) : geographicTotal;
  const geographicFraction = useReviews
    ? sum(effective.filter(([key]) => key !== "market_gap").map(([, weight]) => weight)) / totalWeight
    : 1;
  const scores = rows.map(row => {
    if (!Number.isFinite(row.demand_gate) || row.demand_gate < 0 || row.demand_gate > 1) {
      throw new RangeError(`Area ${row.candidate_id} has an invalid demand adjustment.`);
    }
    const geographicScore = weightedScore(row, geographic, geographicTotal);
    const finalScore = useReviews ? weightedScore(row, effective, totalWeight) : geographicScore;
    return {
      ...row,
      final_location_score: finalScore,
      score_mode: mode,
      geography_only_score: geographicScore,
      direct_review_contribution: Math.max(0, finalScore - geographicScore * geographicFraction),
    };
  });

  const ordered = scores.filter(row => row.geographic_coverage > 0).sort((first, second) => {
    const difference = second.final_location_score - first.final_location_score;
    if (difference !== 0) return difference;
    if (first.candidate_id < second.candidate_id) return -1;
    if (first.candidate_id > second.candidate_id) return 1;
    return 0;
  });
  const shortlist = [];
  const locations = [];
  for (const row of ordered) {
    const [x, y] = coordinates(row);
    const separated = locations.every(([otherX, otherY]) => (
      Math.hypot(x - otherX, y - otherY) >= MINIMUM_SEPARATION_M
    ));
    if (separated) {
      shortlist.push({ ...row, rank: shortlist.length + 1, osm_map_url: mapUrl(row) });
      locations.push([x, y]);
    }
    if (shortlist.length === count) break;
  }
  return { scores, shortlist };
}
