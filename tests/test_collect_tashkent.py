import pytest

from src.collect_geography import read_json
from src.collect_tashkent import build_district_snapshots, timezone_timestamp


def test_provenance_time_requires_offset():
    assert timezone_timestamp("2026-12-11T22:00:00+05:00") == "2026-12-11T22:00:00+05:00"
    with pytest.raises(ValueError, match="UTC offsets"):
        timezone_timestamp("2026-12-11T22:00:00")


def test_dated_pbf_export_preserves_pilot_and_uses_context(tmp_path):
    osmium = pytest.importorskip("osmium")
    from osmium.osm import mutable

    source_path = tmp_path / "fixture.osm.pbf"
    output_root = tmp_path / "output"
    pilot = output_root / "osm_yakkasaroy"
    pilot.mkdir(parents=True)
    sentinel = pilot / "keep.txt"
    sentinel.write_text("original", encoding="utf-8")

    header = osmium.io.Header()
    header.set("osmosis_replication_timestamp", "2026-12-10T17:00:00Z")
    points = [
        (69.25, 41.29), (69.265, 41.29), (69.265, 41.305), (69.25, 41.305),
        (69.259, 41.299), (69.256, 41.293), (69.26, 41.293), (69.26, 41.295), (69.256, 41.295),
        (69.270, 41.299), (69.290, 41.299),
    ]
    with osmium.SimpleWriter(str(source_path), header=header) as writer:
        for node_id, coordinates in enumerate(points, 1):
            tags = {"amenity": "cafe", "name": f"Fixture {node_id}"} if node_id in {5, 10, 11} else {}
            writer.add_node(mutable.Node(id=node_id, location=coordinates, tags=tags))
        writer.add_way(mutable.Way(id=100, nodes=[1, 2, 3, 4, 1]))
        writer.add_way(mutable.Way(id=101, nodes=[4, 5, 2], tags={"highway": "footway"}))
        writer.add_way(mutable.Way(id=102, nodes=[6, 7, 8, 9, 6], tags={"natural": "water"}))
        writer.add_relation(mutable.Relation(
            id=2447560, members=[("w", 100, "outer")],
            tags={"type": "boundary", "admin_level": "6", "boundary": "administrative", "name": "Fixture district"},
        ))

    arguments = {"source_url": "https://example.test/fixture", "retrieved_at": "2026-12-11T22:00:00+05:00"}
    districts = {"bektemir": ("Bektemir", 2447560)}
    metadata = build_district_snapshots(source_path, output_root, districts, **arguments)["bektemir"]
    snapshot = output_root / "osm_bektemir"
    assert sentinel.read_text(encoding="utf-8") == "original"
    assert metadata["osm_data_at"] == "2026-12-10T17:00:00Z"
    assert metadata["point_rows"] == 2
    assert metadata["street_rows"] == 1
    assert metadata["polygon_rows"] == 1
    pois = read_json(snapshot / "pois.geojson.gz")["features"]
    assert {f["properties"]["osm_id"]: f["properties"]["district"] for f in pois} == {"node/5": "Bektemir", "node/10": None}
    assert read_json(snapshot / "streets.geojson.gz")["features"][0]["properties"]["length_in_district_m"] > 0
    with pytest.raises(ValueError, match="existing districts"):
        build_district_snapshots(source_path, output_root, districts, **arguments)
