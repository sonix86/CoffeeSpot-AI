from pyproj import Transformer

from src.rank_locations import average_ranks, baseline_score, compare_rankings, select_shortlist


TO_WGS84 = Transformer.from_crs("EPSG:32642", "EPSG:4326", always_xy=True)


def candidate(identifier, offset_m, score, **fields):
    longitude, latitude = TO_WGS84.transform(520_000 + offset_m, 4_568_000)
    return {
        "candidate_id": identifier, "latitude": latitude, "longitude": longitude,
        "final_location_score": score, **fields,
    }


def test_shortlist_keeps_best_point_in_a_cluster_and_skips_missing_scores():
    rows = [candidate("a", 0, 82), candidate("b", 200, 78), candidate("c", 700, 74), candidate("d", 1300, None)]
    selected = select_shortlist(reversed(rows), 8, 450)
    assert [(row["candidate_id"], row["rank"]) for row in selected] == [("a", 1), ("c", 2)]
    assert "rank" not in rows[0]


def test_shortlist_breaks_ties_by_candidate_id():
    rows = [candidate("c", 0, 75), candidate("b", 10, 75), candidate("a", 30, 75)]
    assert [row["candidate_id"] for row in select_shortlist(rows, 2, 0)] == ["a", "b"]
    assert average_ranks(rows, "final_location_score") == {"a": 2, "b": 2, "c": 2}


def test_reverse_ranking_has_negative_correlation_and_reports_overlap():
    reference = [candidate("a", 0, 90), candidate("b", 500, 80), candidate("c", 1000, 70)]
    baseline = [dict(row, baseline_score=index) for index, row in enumerate(reference)]
    top_reference = select_shortlist(reference, 2, 0)
    top_baseline = select_shortlist(baseline, 2, 0, "baseline_score")
    comparison = compare_rankings(reference, baseline, top_reference, top_baseline, scenario_field="baseline_score")
    assert comparison["spearman_rank_correlation"] == -1
    assert comparison["shortlist_overlap"] == 1
    assert comparison["retained_candidate_ids"] == ["b"]
    assert comparison["mean_distance_to_closest_scenario_shortlist_m"] == 250


def test_spearman_reranks_only_shared_points_when_candidate_grids_differ():
    shared = [candidate("a", 0, 50), candidate("b", 500, 60), candidate("c", 1000, 70)]
    reference = [*shared, candidate("d", 600, 61), candidate("e", 700, 62)]
    scenario = [*shared, candidate("f", 100, 51), candidate("g", 200, 52)]
    comparison = compare_rankings(reference, scenario, [], [])
    assert comparison["common_ranked_candidates"] == 3
    assert comparison["spearman_rank_correlation"] == 1


def test_baseline_rewards_mapped_demand_and_caps_distances():
    near = {"nearby_offices": 4, "nearby_universities": 1, "nearest_cafe_distance_m": 100}
    further = dict(near, nearest_cafe_distance_m=1_000)
    assert baseline_score(near) < baseline_score(dict(near, nearby_offices=8)) < baseline_score(further)
    assert baseline_score(further) == baseline_score(dict(further, nearest_cafe_distance_m=2_000))
    assert baseline_score(dict(near, nearest_cafe_distance_m=None)) < baseline_score(near)
