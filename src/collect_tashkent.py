"""Export reusable district snapshots from one dated OpenStreetMap PBF extract."""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely import STRtree
from shapely.geometry import LineString, Point, box, mapping, shape
from shapely.ops import transform

from .collect_geography import CONTEXT_BUFFER_M, LICENSE_URL, PROJECT, ROOT, categories, feature, write_cafes, write_json


DEFAULT_OUTPUT_ROOT = ROOT / "data" / "raw"
ATTRIBUTION = "© OpenStreetMap contributors"
CITY_BOUNDS = (68.95, 41.10, 69.60, 41.55)
CITY_BOX = box(*CITY_BOUNDS)
# City relation 2216724 lists these administrative subareas. The municipal roster
# defines the scope and does not include the separate Yangi Toshkent territory.
DISTRICT_RELATIONS = {
    "bektemir": ("Bektemir", 2447560), "chilonzor": ("Chilonzor", 2441810), "mirobod": ("Mirobod", 2447634),
    "mirzo-ulugbek": ("Mirzo Ulugbek", 5620904), "olmazor": ("Olmazor", 2441651), "sergeli": ("Sergeli", 2447546),
    "shayxontohur": ("Shayxontohur", 2439529), "uchtepa": ("Uchtepa", 2434059),
    "yakkasaroy": ("Yakkasaroy", 2443769), "yangihayot": ("Yangihayot", 12030887),
    "yashnobod": ("Yashnobod", 1751444), "yunusobod": ("Yunusobod", 2448072),
}
COLLECTION_TAGS = ("amenity", "shop", "office", "building", "highway", "public_transport", "railway",
                   "natural", "waterway", "landuse", "leisure", "boundary")
STREET_TYPES = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
    "tertiary", "tertiary_link", "unclassified", "residential", "living_street", "service", "pedestrian", "footway",
    "path", "steps",
}


@dataclass
class CityObjects:
    boundaries: dict = field(default_factory=dict)
    pois: list = field(default_factory=list)
    streets: list = field(default_factory=list)
    exclusions: list = field(default_factory=list)
    issues: Counter = field(default_factory=Counter)


def exclusion_category(tags):
    if tags.get("natural") == "water" or tags.get("waterway") == "riverbank" or tags.get("landuse") == "reservoir":
        return "water"
    if tags.get("landuse") == "military" or (
        tags.get("access") in {"no", "private"} and ("landuse" in tags or "leisure" in tags)
    ):
        return "restricted_area"
    return None


def bbox_center(geometry):
    west, south, east, north = geometry.bounds
    return Point((west + east) / 2, (south + north) / 2)


def intersects_city_bounds(coordinates):
    x, y = zip(*coordinates)
    west, south, east, north = CITY_BOUNDS
    return min(x) <= east and max(x) >= west and min(y) <= north and max(y) >= south


def add_poi(pois, osm_type, osm_id, tags, geometry, labels):
    center = geometry if osm_type == "node" else bbox_center(geometry)
    if CITY_BOX.covers(center):
        pois.append((center, feature({"type": osm_type, "id": osm_id, "tags": tags}, center, {
            "categories": labels, "position_method": "mapped_node" if osm_type == "node" else "bbox_center",
        })))


def read_city_objects(path, district_relations):
    try:
        import osmium
    except ImportError as error:
        raise ValueError("Geographic collection requires the optional osmium==4.3.2 package") from error

    processor = osmium.FileProcessor(str(path)).with_areas(osmium.filter.KeyFilter(*COLLECTION_TAGS))
    processor.with_filter(osmium.filter.KeyFilter(*COLLECTION_TAGS))
    factory = osmium.geom.GeoJSONFactory()
    result = CityObjects()
    data_at = processor.header.get("osmosis_replication_timestamp") or processor.header.get("timestamp")
    for entity in processor:
        tags = dict(entity.tags)
        if isinstance(entity, osmium.osm.Area):
            osm_type = "way" if entity.from_way() else "relation"
            osm_id = entity.orig_id()
            district = district_relations.get(osm_id) if osm_type == "relation" else None
            exclusion = exclusion_category(tags)
            labels = categories(tags) if osm_type == "relation" and district is None else []
            if district is None and exclusion is None and not labels:
                continue
            try:
                polygon = shape(json.loads(factory.create_multipolygon(entity)))
            except (RuntimeError, ValueError) as error:
                if district is not None:
                    raise ValueError(f"Could not construct OSM boundary relation {osm_id} for {district}") from error
                result.issues["unusable_polygon_objects"] += 1
                continue
            if polygon.is_empty or not polygon.is_valid:
                if district is not None:
                    raise ValueError(f"OSM boundary relation {osm_id} for {district} is invalid")
                result.issues["unusable_polygon_objects"] += 1
                continue
            if district is not None:
                if tags.get("boundary") != "administrative":
                    raise ValueError(f"Expected an administrative boundary for {district} at OSM relation {osm_id}")
                result.boundaries[district] = (polygon, osm_id, tags)
            elif polygon.intersects(CITY_BOX):
                if exclusion is not None:
                    result.exclusions.append((polygon, feature({"type": osm_type, "id": osm_id, "tags": tags}, polygon, {
                        "category": exclusion,
                    })))
                if labels:
                    add_poi(result.pois, osm_type, osm_id, tags, polygon, labels)
            continue

        labels = categories(tags)
        if isinstance(entity, osmium.osm.Node) and labels and entity.location.valid():
            add_poi(result.pois, "node", entity.id, tags, Point(entity.lon, entity.lat), labels)
        elif isinstance(entity, osmium.osm.Way):
            is_street = tags.get("highway") in STREET_TYPES
            if not is_street and not labels:
                continue
            locations = list(entity.nodes)
            if len(locations) < 2 or not all(node.location.valid() for node in locations):
                result.issues["unusable_way_objects"] += 1
                continue
            coordinates = [(node.lon, node.lat) for node in locations]
            if not intersects_city_bounds(coordinates):
                continue
            line = LineString(coordinates)
            if line.is_empty or not line.is_valid:
                result.issues["unusable_way_objects"] += 1
                continue
            if labels:
                add_poi(result.pois, "way", entity.id, tags, line, labels)
            if is_street:
                result.streets.append((line, feature({"type": "way", "id": entity.id, "tags": tags}, line, {})))
    return result, data_at


class ProjectedLayer:
    def __init__(self, entries):
        self.features = [record for _, record in entries]
        self.tree = STRtree([transform(PROJECT.transform, geometry) for geometry, _ in entries])

    def intersecting(self, area):
        matches = self.tree.query(area, predicate="intersects")
        for index in sorted(matches, key=lambda idx: self.features[idx]["properties"]["osm_id"]):
            yield self.tree.geometries[index], self.features[index]


def with_properties(record, **properties):
    return {**record, "properties": {**record["properties"], **properties}}


def write_layer(path, features, properties=None):
    ids = [item["properties"]["osm_id"] for item in features]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path.name} contains repeated OpenStreetMap object IDs")
    result = {"type": "FeatureCollection", "features": features}
    if properties is not None:
        result["properties"] = properties
    if path.suffix != ".gz":
        write_json(path, result)
        return
    payload = (json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
    with path.open("wb") as stream:
        with gzip.GzipFile(filename="", mode="wb", mtime=0, fileobj=stream) as archive:
            archive.write(payload)


def write_district(path, name, boundary, layers, source, issues):
    shape_wgs84, relation_id, boundary_tags = boundary
    polygon = transform(PROJECT.transform, shape_wgs84)
    buffer = polygon.buffer(CONTEXT_BUFFER_M)
    if not transform(PROJECT.transform, CITY_BOX).covers(buffer):
        raise ValueError(f"Collector bounding box does not contain the full context for {name}")
    pois = [with_properties(item, district=name if polygon.covers(point) else None)
            for point, item in layers["pois"].intersecting(buffer)]
    streets = [with_properties(item, length_in_district_m=round(line.intersection(polygon).length, 2))
               for line, item in layers["streets"].intersecting(buffer)]
    exclusions = [item for _, item in layers["exclusions"].intersecting(polygon)]
    if not pois or not streets or not any(item["properties"]["district"] for item in pois):
        raise ValueError(f"Missing in-district OpenStreetMap points or nearby streets for {name}")
    boundary_source = f"https://www.openstreetmap.org/relation/{relation_id}"
    metadata = {
        **source, "district": name, "boundary_source": boundary_source, "context_buffer_m": CONTEXT_BUFFER_M,
        "output_crs": "EPSG:4326", "measurement_crs": "EPSG:32642", "point_rows": len(pois),
        "street_rows": len(streets), "quality_counts": dict(issues), "quality_counts_scope": "OSM extract before district filtering",
    }
    path.mkdir()
    write_json(path / "district.geojson", {
        "type": "Feature", "geometry": mapping(shape_wgs84), "properties": {
            "district": name, "osm_id": f"relation/{relation_id}", "source": boundary_source,
            "admin_level": boundary_tags.get("admin_level"), "osm_name": boundary_tags.get("name"),
            "geometry_source": source["source"], "osm_data_at": source["osm_data_at"],
            "retrieved_at": source["retrieved_at"],
        },
    })
    write_layer(path / "pois.geojson.gz", pois)
    write_layer(path / "streets.geojson.gz", streets)
    write_layer(path / "exclusions.geojson", exclusions, {**source, "polygon_rows": len(exclusions)})
    write_cafes(path / "cafes.csv", pois, source["retrieved_at"])
    write_json(path / "metadata.json", metadata)
    return metadata | {"polygon_rows": len(exclusions)}


def timezone_timestamp(value):
    date = datetime.fromisoformat(value)
    if date.utcoffset() is None:
        raise ValueError("Provenance dates must be ISO 8601 timestamps with UTC offsets")
    return value


def build_district_snapshots(pbf, output_root, districts, *, source_url, retrieved_at):
    retrieved_at = timezone_timestamp(retrieved_at)
    output_root.mkdir(parents=True, exist_ok=True)
    targets = {slug: output_root / f"osm_{slug}" for slug in districts}
    existing = [str(target) for target in targets.values() if target.exists()]
    if existing:
        raise ValueError("Choose a fresh output root or omit existing districts: " + ", ".join(existing))

    result, data_at = read_city_objects(pbf, {relation_id: name for name, relation_id in districts.values()})
    if not data_at:
        raise ValueError("OpenStreetMap extract lacks a published data timestamp in the PBF header")
    missing = sorted(name for name, _ in districts.values() if name not in result.boundaries)
    if missing:
        raise ValueError("Could not find valid OSM boundary geometry for: " + ", ".join(missing))
    timezone_timestamp(data_at)
    with pbf.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    source = {
        "source": source_url, "source_method": "dated Geofabrik OpenStreetMap PBF extract", "source_sha256": checksum,
        "osm_data_at": data_at, "retrieved_at": retrieved_at, "attribution": ATTRIBUTION, "license": LICENSE_URL,
    }
    layers = {name: ProjectedLayer(getattr(result, name)) for name in ("pois", "streets", "exclusions")}
    summaries = {}
    with TemporaryDirectory(prefix=".osm-tashkent-", dir=output_root) as directory:
        staging = Path(directory)
        for slug, (name, _) in districts.items():
            summaries[slug] = write_district(staging / slug, name, result.boundaries[name], layers, source, result.issues)
        for slug, target in targets.items():
            if target.exists():
                raise ValueError(f"Snapshot appeared during collection: {target}")
            (staging / slug).rename(target)
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pbf", required=True, type=Path, help="Complete dated Geofabrik Uzbekistan PBF")
    parser.add_argument("--source", required=True, help="Published URL for the exact file used")
    parser.add_argument("--retrieved-at", required=True, help="Download completion time in ISO 8601 format")
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--district", choices=DISTRICT_RELATIONS, action="append", help="Limit collection to these districts")
    args = parser.parse_args()
    selected = args.district or [slug for slug in DISTRICT_RELATIONS if slug != "yakkasaroy"]
    districts = {slug: DISTRICT_RELATIONS[slug] for slug in selected}
    try:
        summaries = build_district_snapshots(args.pbf, args.output_root, districts, source_url=args.source,
                                             retrieved_at=args.retrieved_at)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    for slug, summary in summaries.items():
        print(f"{slug}: {summary['point_rows']} POIs, {summary['street_rows']} street ways, "
              f"{summary['polygon_rows']} exclusion polygons")


if __name__ == "__main__":
    main()
