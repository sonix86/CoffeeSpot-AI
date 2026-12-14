import json
import math
import tempfile
import unittest
from pathlib import Path

from shapely import STRtree
from shapely.geometry import LineString, Point, box, mapping
from shapely.ops import transform

from src.collect_exclusions import area_geometry
from src.geo_features import (
    UNPROJECT, Place, build_candidate_features, competition_features,
    deduplicate_named_places, generate_grid, infrastructure_length, walking_tags,
)


class GeographicFeatureTests(unittest.TestCase):
    def test_grid_excludes_boundary_water_and_points_far_from_walking_ways(self):
        district = box(0, 0, 600, 600)
        street = LineString([(160, 100), (160, 500)])
        water = box(180, 180, 220, 220)
        grid, counts = generate_grid(district, STRtree([street]), STRtree([water]), 200, 60)

        self.assertEqual(counts, {
            "in_district": 4, "excluded_by_area": 1, "excluded_by_street_proximity": 2, "retained": 1,
        })
        self.assertEqual(grid, [(Point(200, 400), 40)])

    def test_walking_tag_filter_applies_restrictions_and_screens_major_roads(self):
        for access in ("private", "no", "customers"):
            self.assertFalse(walking_tags({"highway": "footway", "access": access}))
        self.assertFalse(walking_tags({"highway": "residential", "foot": "no"}))
        self.assertFalse(walking_tags({"highway": "pedestrian", "area": "yes"}))
        self.assertFalse(walking_tags({"highway": "motorway", "foot": "yes"}))
        self.assertFalse(walking_tags({"highway": "service"}))
        self.assertTrue(walking_tags({"highway": "footway"}))
        self.assertTrue(walking_tags({"highway": "residential"}))
        self.assertTrue(walking_tags({"highway": "service", "foot": "designated"}))

    def test_competition_counts_and_weights_use_straight_line_distances_in_meters(self):
        point = Point(0, 0)
        one = Place("node/1", "Coffee One", 60, 80, ("cafe",), coffee_shop=True)
        two = Place("node/2", None, 0, 400, ("cafe",))
        three = Place("node/3", "Coffee Three", 600, 0, ("cafe",))

        near = competition_features(point, [one, two, three], {}, 500)
        small = competition_features(point, [one, two, three], {}, 50)
        self.assertEqual((near["nearby_cafes_300m"], near["nearby_cafes_500m"], near["nearby_cafes_1000m"]), (1, 2, 3))
        self.assertEqual(near["nearby_cafe_ids"], ["node/1", "node/2"])
        self.assertEqual(near["nearby_coffee_shop_tagged"], 1)
        self.assertEqual(near["nearby_unnamed_cafes"], 1)
        self.assertAlmostEqual(near["competition_intensity"], 1.0)
        self.assertGreater(near["competition_intensity"], small["competition_intensity"])
        self.assertEqual(small["nearby_cafe_ids"], [])
        self.assertEqual(small["nearest_cafe_id"], "node/1")
        self.assertEqual(small["nearest_cafe_name"], "Coffee One")
        self.assertEqual(small["nearest_cafe_distance_m"], 100)

    def test_nearby_same_named_places_are_grouped_with_traceable_aliases(self):
        records = [
            Place("way/1", "Café A", 25, 0, ("cafe",), approximate_position=True),
            Place("node/2", " CAFÉ A ", 0, 0, ("cafe",)),
            Place("node/3", "Café A", 300, 0, ("cafe",)),
            Place("node/4", None, 0, 0, ("cafe",)),
            Place("node/5", None, 0, 0, ("cafe",)),
        ]
        unique, aliases = deduplicate_named_places(records)
        self.assertEqual({place.osm_id for place in unique}, {"node/2", "node/3", "node/4", "node/5"})
        self.assertEqual(aliases, {"node/2": ["way/1"]})

    def test_qualified_restaurant_is_explicit_in_nearby_evidence(self):
        place = Place("node/1", "Synthetic Restaurant", 0, 100, ("cafe",), qualified_restaurant=True)
        nearby = competition_features(Point(0, 0), [place], {}, 500)
        self.assertEqual(nearby["nearby_cafe_name_distance_json"][0]["venue_type"], "Restaurant serving coffee")
        self.assertEqual(nearby["nearby_coffee_shop_tagged"], 0)

    def test_pedestrian_proxy_clips_way_length_to_the_search_radius(self):
        line = LineString([(-100, 0), (100, 0)])
        tree = STRtree([line])
        self.assertEqual(infrastructure_length(Point(0, 0), tree, 25), 50)
        self.assertEqual(infrastructure_length(Point(0, 200), tree, 25), 0)
        self.assertIsNone(infrastructure_length(Point(0, 0), STRtree([]), 25))

    def test_missing_point_layers_present_unknowns_and_missing_streets_yield_no_sites(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory)
            district = box(500010, 4560010, 500390, 4560390)
            to_lon_lat = lambda geometry: mapping(transform(UNPROJECT.transform, geometry))
            boundary = {"type": "Feature", "geometry": to_lon_lat(district), "properties": {"district": "Example"}}
            (snapshot / "district.geojson").write_text(json.dumps(boundary), encoding="utf-8")
            rows, metadata = build_candidate_features(snapshot)
            self.assertEqual(rows, [])
            self.assertEqual(metadata["layers"]["walkable_ways"], 0)

            street = LineString([(500200, 4560010), (500200, 4560390)])
            feature = {"type": "Feature", "geometry": to_lon_lat(street), "properties": {"tags": {"highway": "footway"}}}
            streets = {"type": "FeatureCollection", "features": [feature]}
            (snapshot / "streets.geojson").write_text(json.dumps(streets), encoding="utf-8")
            (candidate,), metadata = build_candidate_features(snapshot)
            self.assertEqual((candidate["easting_m"], candidate["northing_m"]), (500200, 4560200))
            self.assertTrue(math.isclose(candidate["pedestrian_network_length_m"], 380))
            self.assertIsNone(candidate["nearby_cafes_500m"])
            self.assertIsNone(candidate["nearby_offices"])
            self.assertIsNone(candidate["nearest_metro_distance_m"])
            self.assertEqual(candidate["nearby_cafe_ids"], [])
            self.assertFalse(metadata["layers"]["exclusions_layer_available"])

    def test_exclusion_multipolygon_preserves_holes(self):
        element = {"type": "relation", "tags": {"type": "multipolygon"}, "members": []}
        for role, low, high in (("outer", 0, 10), ("inner", 3, 7)):
            coords = [(low, low), (low, high), (high, high), (high, low), (low, low)]
            element["members"].append({"type": "way", "role": role, "geometry": [
                {"lon": x, "lat": y} for x, y in coords
            ]})
        area = area_geometry(element)
        self.assertEqual(area.area, 84)
        self.assertTrue(area.contains(Point(1, 1)))
        self.assertFalse(area.contains(Point(5, 5)))


if __name__ == "__main__":
    unittest.main()
