import json

from src.dashboard_map import build_map, load_map_layers


def test_map_uses_snapshot_and_shows_ranked_candidates_with_selectable_ids(tmp_path):
    ring = [[69.24, 41.27], [69.25, 41.27], [69.25, 41.28], [69.24, 41.28], [69.24, 41.27]]
    district = {"type": "Feature", "properties": {"district": "Test district"},
                "geometry": {"type": "Polygon", "coordinates": [ring]}}
    (tmp_path / "district.geojson").write_text(json.dumps(district), encoding="utf-8")
    street = {"type": "Feature", "properties": {"tags": {"highway": "residential"}},
              "geometry": {"type": "LineString", "coordinates": [[69.242, 41.273], [69.248, 41.277]]}}
    (tmp_path / "streets.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": [street]}), encoding="utf-8",
    )
    venue = {"type": "Feature", "properties": {"name": "Sample", "categories": ["cafe", "office_site"]},
             "geometry": {"type": "Point", "coordinates": [69.245, 41.275]}}
    (tmp_path / "pois.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": [venue]}), encoding="utf-8",
    )
    layers = load_map_layers(tmp_path)
    assert len(layers.points["cafe"]) == 1
    assert layers.local_streets.x[-1] is None

    cafe = layers.points["cafe"][0]
    candidate = {"candidate_id": "site-1", "rank": "1", "easting_m": str(cafe.x), "northing_m": str(cafe.y),
                 "final_location_score": "73.2"}
    figure = build_map(layers, [candidate], [candidate], selected_candidate_id="site-1", show_cafes=False,
                       show_offices=True)
    traces = {trace.name: trace for trace in figure.data}
    assert "Mapped cafés" not in traces
    assert traces["Offices"].type == "scattergl"
    assert traces["Shortlisted areas"].text == ("1",)
    assert traces["Shortlisted areas"].customdata[0][0] == "site-1"
    assert traces["Suitability grid"].marker.cmax == 100
    assert figure.layout.yaxis.scaleanchor == "x"
    assert "Selected search area" in traces
    assert "OpenStreetMap contributors" in figure.layout.annotations[-1].text


def test_map_can_render_empty_results_and_missing_optional_snapshot_layers(tmp_path):
    ring = [[69.24, 41.27], [69.25, 41.27], [69.25, 41.28], [69.24, 41.28], [69.24, 41.27]]
    district = {"type": "Feature", "properties": {"district": "Test district"},
                "geometry": {"type": "Polygon", "coordinates": [ring]}}
    (tmp_path / "district.geojson").write_text(json.dumps(district), encoding="utf-8")

    figure = build_map(load_map_layers(tmp_path), [], [], show_transit=True, show_suitability=False)
    assert [trace.name for trace in figure.data] == ["Test district", "District boundary"]
