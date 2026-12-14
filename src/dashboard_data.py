"""Load precomputed OpenStreetMap features and rank them without network calls."""

import argparse
import gzip
import json
import math
import zlib
from collections.abc import Iterable, Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile

from .location_scoring import score_locations


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = ROOT / "data" / "processed"
DEFAULT_RAW_DIR = ROOT / "data" / "raw"
DEFAULT_DISTRICT = "yakkasaroy"
DEFAULT_SNAPSHOT = DEFAULT_RAW_DIR / f"osm_{DEFAULT_DISTRICT}"
FEATURE_BUNDLE = "dashboard_features.json.gz"
SUPPORTED_RADII = (300, 500, 1_000)
DEFAULT_RADIUS_M = 500
DEFAULT_SEPARATION_M = 450
DISTRICTS = {
    DEFAULT_DISTRICT: "Yakkasaroy",
    "bektemir": "Bektemir",
    "chilonzor": "Chilonzor",
    "mirobod": "Mirobod",
    "mirzo-ulugbek": "Mirzo Ulugbek",
    "olmazor": "Olmazor",
    "sergeli": "Sergeli",
    "shayxontohur": "Shayxontohur",
    "uchtepa": "Uchtepa",
    "yangihayot": "Yangihayot",
    "yashnobod": "Yashnobod",
    "yunusobod": "Yunusobod",
}
SNAPSHOT_FILES = ("district.geojson", "exclusions.geojson", "metadata.json")
MAP_LAYERS = ("pois.geojson", "streets.geojson")
SCHEMA_VERSION = 1


def district_name(district):
    try:
        return DISTRICTS[district]
    except KeyError as error:
        raise ValueError(f"Unsupported Tashkent district: {district}") from error


def district_snapshot(district, *, raw_dir=DEFAULT_RAW_DIR):
    district_name(district)
    return Path(raw_dir) / f"osm_{district}"


def feature_bundle_path(district, *, data_dir=DEFAULT_DATA_DIR):
    district_name(district)
    name = FEATURE_BUNDLE if district == DEFAULT_DISTRICT else f"dashboard_features_{district}.json.gz"
    return Path(data_dir) / name


def available_districts(*, raw_dir=DEFAULT_RAW_DIR, data_dir=DEFAULT_DATA_DIR):
    """Offer districts that have both map layers and an offline analysis bundle."""
    available = {}
    for district, name in DISTRICTS.items():
        snapshot = district_snapshot(district, raw_dir=raw_dir)
        has_snapshot = all((snapshot / file_name).is_file() for file_name in SNAPSHOT_FILES)
        has_layers = all(
            (snapshot / name).is_file() or (snapshot / f"{name}.gz").is_file() for name in MAP_LAYERS
        )
        if has_snapshot and has_layers and feature_bundle_path(district, data_dir=data_dir).is_file():
            available[district] = "Yakkasaray" if district == DEFAULT_DISTRICT else name
    return available


def _read_scenario(radius_m, data_dir, district):
    if radius_m not in SUPPORTED_RADII:
        raise ValueError("The dashboard supports competition radii of 300, 500 and 1,000 m")
    path = feature_bundle_path(district, data_dir=data_dir)
    name = district_name(district)
    try:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            bundle = json.load(stream)
    except (OSError, EOFError, UnicodeError, json.JSONDecodeError, zlib.error) as error:
        raise ValueError(f"Could not read the precomputed dashboard features from {path.name}") from error

    if not isinstance(bundle, dict) or bundle.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("The dashboard feature bundle has an unsupported schema")
    if bundle.get("district") != name or not isinstance(bundle.get("scenarios"), dict):
        raise ValueError(f"The dashboard feature bundle needs a {name} analysis")
    scenario = bundle["scenarios"].get(str(int(radius_m)))
    if not isinstance(scenario, dict):
        raise ValueError(f"The dashboard feature bundle is missing its {radius_m:g} m analysis")
    if not isinstance(scenario.get("features"), list) or not isinstance(scenario.get("metadata"), dict):
        raise ValueError("The dashboard analysis needs a feature list and source metadata")
    return scenario


def _valid_coordinate(value, limit):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and -limit <= value <= limit


def _validate_features(features, radius_m=None, district=None):
    seen = set()
    for row in features:
        if not isinstance(row, Mapping):
            raise ValueError("Each dashboard candidate must be a feature row")
        key = row.get("candidate_id")
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("Dashboard candidates need unique nonempty IDs")
        seen.add(key)
        if not _valid_coordinate(row.get("latitude"), 90) or not _valid_coordinate(row.get("longitude"), 180):
            raise ValueError(f"Dashboard candidate {key} has invalid coordinates")
        if radius_m is not None and (row.get("district") != district or row.get("competition_radius_m") != radius_m):
            raise ValueError(f"Dashboard candidate {key} does not belong to the selected analysis")


def load_features(radius_m=DEFAULT_RADIUS_M, *, district=DEFAULT_DISTRICT, data_dir=DEFAULT_DATA_DIR) -> tuple[dict, ...]:
    """Read one precomputed competition scenario from the local feature bundle."""
    features = _read_scenario(radius_m, data_dir, district)["features"]
    _validate_features(features, radius_m, district_name(district))
    return tuple(features)


def load_feature_metadata(radius_m=DEFAULT_RADIUS_M, *, district=DEFAULT_DISTRICT, data_dir=DEFAULT_DATA_DIR) -> dict:
    """Return the source provenance and generation settings for the scenario."""
    return _read_scenario(radius_m, data_dir, district)["metadata"]


def analyze_for_dashboard(
    features: Iterable[Mapping], *, weights=None, top=8,
    min_separation_m=DEFAULT_SEPARATION_M, cafe_sentiment=None,
) -> tuple[list[dict], list[dict]]:
    """Return all scored candidates and the diversified shortlist for display."""
    if not isinstance(top, int) or isinstance(top, bool) or not 1 <= top <= 10:
        raise ValueError("Choose a shortlist size from 1 to 10")
    if (
        not isinstance(min_separation_m, (int, float)) or isinstance(min_separation_m, bool)
        or not math.isfinite(min_separation_m) or min_separation_m < 0
    ):
        raise ValueError("Minimum separation must be a finite nonnegative distance in meters")
    features = tuple(features)
    _validate_features(features)
    scores = score_locations(features, cafe_sentiment, weights=weights)
    eligible = [row for row in scores if row["geographic_coverage"] > 0]
    if not eligible:
        return scores, []

    from .rank_locations import osm_map_url, select_shortlist

    shortlist = select_shortlist(eligible, top, min_separation_m)
    for row in shortlist:
        row["osm_map_url"] = osm_map_url(row)
    return scores, shortlist


def build_feature_bundle(snapshot=None, output=None, *, district=DEFAULT_DISTRICT) -> Path:
    """Generate the reproducible dashboard artifact from the bundled OSM files."""
    from .geo_features import build_candidate_features

    snapshot = district_snapshot(district) if snapshot is None else Path(snapshot)
    output = feature_bundle_path(district) if output is None else Path(output)
    name = district_name(district)
    scenarios = {}
    for radius in SUPPORTED_RADII:
        features, metadata = build_candidate_features(snapshot, competition_radius_m=radius)
        if metadata.get("district") != name or not features:
            raise ValueError(f"Expected eligible {name} candidates in {snapshot}")
        _validate_features(features, radius, name)
        scenarios[str(radius)] = {"features": features, "metadata": metadata}
    bundle = {"schema_version": SCHEMA_VERSION, "district": name, "scenarios": scenarios}
    payload = json.dumps(bundle, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with temporary.open("wb") as stream:
            with gzip.GzipFile(filename="", mode="wb", mtime=0, fileobj=stream) as archive:
                archive.write(payload)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", required=True, help="Build the dashboard feature bundle")
    parser.add_argument("--district", choices=DISTRICTS, default=DEFAULT_DISTRICT)
    parser.add_argument("--snapshot", type=Path, help="Local geographic snapshot directory")
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    try:
        output = build_feature_bundle(arguments.snapshot, arguments.output, district=arguments.district)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
