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
DEFAULT_SNAPSHOT = ROOT / "data" / "raw" / "osm_yakkasaroy"
FEATURE_BUNDLE = "dashboard_features.json.gz"
SUPPORTED_RADII = (300, 500, 1_000)
DEFAULT_RADIUS_M = 500
DEFAULT_SEPARATION_M = 450
DISTRICT = "Yakkasaroy"
SCHEMA_VERSION = 1


def _read_scenario(radius_m, data_dir):
    if radius_m not in SUPPORTED_RADII:
        raise ValueError("The dashboard supports competition radii of 300, 500 and 1,000 m")
    path = Path(data_dir) / FEATURE_BUNDLE
    try:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            bundle = json.load(stream)
    except (OSError, EOFError, UnicodeError, json.JSONDecodeError, zlib.error) as error:
        raise ValueError(f"Could not read the precomputed dashboard features from {path.name}") from error

    if not isinstance(bundle, dict) or bundle.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("The dashboard feature bundle has an unsupported schema")
    if bundle.get("district") != DISTRICT or not isinstance(bundle.get("scenarios"), dict):
        raise ValueError("The dashboard feature bundle needs a Yakkasaroy analysis")
    scenario = bundle["scenarios"].get(str(int(radius_m)))
    if not isinstance(scenario, dict):
        raise ValueError(f"The dashboard feature bundle is missing its {radius_m:g} m analysis")
    if not isinstance(scenario.get("features"), list) or not isinstance(scenario.get("metadata"), dict):
        raise ValueError("The dashboard analysis needs a feature list and source metadata")
    return scenario


def _valid_coordinate(value, limit):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and -limit <= value <= limit


def _validate_features(features, radius_m=None):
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
        if radius_m is not None and (row.get("district") != DISTRICT or row.get("competition_radius_m") != radius_m):
            raise ValueError(f"Dashboard candidate {key} does not belong to the selected analysis")


def load_features(radius_m=DEFAULT_RADIUS_M, *, data_dir=DEFAULT_DATA_DIR) -> tuple[dict, ...]:
    """Read one precomputed competition scenario from the local feature bundle."""
    features = _read_scenario(radius_m, data_dir)["features"]
    _validate_features(features, radius_m)
    return tuple(features)


def load_feature_metadata(radius_m=DEFAULT_RADIUS_M, *, data_dir=DEFAULT_DATA_DIR) -> dict:
    """Return the source provenance and generation settings for the scenario."""
    return _read_scenario(radius_m, data_dir)["metadata"]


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


def build_feature_bundle(snapshot=DEFAULT_SNAPSHOT, output=DEFAULT_DATA_DIR / FEATURE_BUNDLE) -> Path:
    """Generate the reproducible dashboard artifact from the bundled OSM files."""
    from .geo_features import build_candidate_features

    scenarios = {}
    for radius in SUPPORTED_RADII:
        features, metadata = build_candidate_features(snapshot, competition_radius_m=radius)
        _validate_features(features, radius)
        scenarios[str(radius)] = {"features": features, "metadata": metadata}
    bundle = {"schema_version": SCHEMA_VERSION, "district": DISTRICT, "scenarios": scenarios}
    payload = json.dumps(bundle, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    output = Path(output)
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
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT, help="Local geographic snapshot directory")
    parser.add_argument("--output", type=Path, default=DEFAULT_DATA_DIR / FEATURE_BUNDLE)
    arguments = parser.parse_args()
    try:
        output = build_feature_bundle(arguments.snapshot, arguments.output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
