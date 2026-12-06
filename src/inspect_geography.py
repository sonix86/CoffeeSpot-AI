"""Inspect the published pilot snapshot and regenerate its dataset figures offline."""

import json
from collections import Counter
from itertools import combinations
import unicodedata

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.ticker import MaxNLocator
from shapely import get_parts
from shapely.geometry import shape
from shapely.ops import transform

from src.collect_geography import OUTPUT, PROJECT, ROOT, read_json


REPORT = ROOT / "reports"
BACKGROUND = "#f8f5ee"
TEXT = "#31241c"
PALETTE = {
    "cafe": "#a34e2c",
    "office_site": "#6665a2",
    "university": "#2f766b",
    "residential_building": "#ab8d55",
    "bus_stop_mapping": "#3f6e9d",
    "metro_station": "#20284d",
}


def nearby_name_matches(records, limit_m=30):
    named = {}
    for feature in records:
        props = feature["properties"]
        if props["name"]:
            normalized = " ".join(unicodedata.normalize("NFKC", props["name"]).casefold().split())
            point_m = transform(PROJECT.transform, shape(feature["geometry"]))
            named.setdefault(normalized, []).append((props["osm_id"], point_m))
    candidates = []
    for name, locations in named.items():
        for (first_id, first), (second_id, second) in combinations(locations, 2):
            distance = first.distance(second)
            if distance <= limit_m:
                candidates.append({"name": name, "ids": [first_id, second_id], "distance_m": round(distance, 1)})
    return candidates


def counts(records):
    return Counter(category for item in records for category in item["properties"]["categories"])


def coverage_plot(boundary, points, streets, target, source_label):
    fig, ax = plt.subplots(figsize=(8.5, 6.5), layout="constrained", facecolor=BACKGROUND)
    ax.set_facecolor(BACKGROUND)
    bd_m = transform(PROJECT.transform, boundary)
    for polygon in (bd_m.geoms if bd_m.geom_type == "MultiPolygon" else [bd_m]):
        ax.fill(*polygon.exterior.xy, color="#f0e8d8", zorder=0)
        ax.plot(*polygon.exterior.xy, color="#705f50", linewidth=1.5, zorder=2)
        for hole in polygon.interiors:
            ax.fill(*hole.xy, color=BACKGROUND, zorder=1)

    street_lines = []
    for street in streets:
        if street["properties"]["length_in_district_m"] > 0:
            projected = transform(PROJECT.transform, shape(street["geometry"]))
            inside = projected.intersection(bd_m)
            street_lines.extend(list(line.coords) for line in get_parts(inside) if line.geom_type == "LineString")
    ax.add_collection(LineCollection(street_lines, colors="#d0c0ab", linewidths=0.35, alpha=0.65))

    for category, label, size, marker in (
        ("office_site", "Office mapping", 11, "o"),
        ("bus_stop_mapping", "Bus stop mapping", 15, "s"),
        ("university", "University mapping", 25, "^"),
        ("cafe", "Café-tagged object", 19, "o"),
        ("metro_station", "Metro station", 40, "D"),
    ):
        coordinates = [
            PROJECT.transform(*item["geometry"]["coordinates"])
            for item in points if category in item["properties"]["categories"]
        ]
        if coordinates:
            x, y = zip(*coordinates)
            ax.scatter(x, y, s=size, c=PALETTE[category], marker=marker, alpha=0.9,
                       edgecolors=BACKGROUND, linewidths=0.3, label=label, zorder=3)

    min_x, min_y, max_x, max_y = bd_m.bounds
    ax.set_xlim(min_x - 350, max_x + 350)
    ax.set_ylim(min_y - 500, max_y + 250)
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.legend(loc="upper left", frameon=True, facecolor=BACKGROUND, edgecolor="#dfd5c4", fontsize=8)
    ax.plot([min_x, min_x + 1_000], [min_y - 170, min_y - 170], color=TEXT, linewidth=2.2)
    ax.text(min_x + 500, min_y - 210, "1 km", color=TEXT, ha="center", va="top", fontsize=8)
    ax.set_title("Mapped features in Yakkasaroy, Tashkent", loc="left", fontsize=17, color=TEXT, pad=10)
    ax.text(0, 0, source_label, color="#615146", fontsize=8, transform=ax.transAxes)
    fig.savefig(target, dpi=180, facecolor=BACKGROUND)
    plt.close(fig)


def count_plot(by_category, target, source_label):
    rows = (
        ("residential_building", "Residential building"), ("office_site", "Office mapping"),
        ("bus_stop_mapping", "Bus stop mapping"), ("cafe", "Café-tagged object"),
        ("university", "University mapping"), ("metro_station", "Metro station"),
    )
    values = [by_category[key] for key, _ in rows]
    labels = [label for _, label in rows]
    fig, ax = plt.subplots(figsize=(7.9, 3.2), facecolor=BACKGROUND)
    fig.subplots_adjust(left=0.27, right=0.92, bottom=0.20, top=0.83)
    ax.set_facecolor(BACKGROUND)
    bars = ax.barh(labels, values, color=[PALETTE[key] for key, _ in rows], height=0.62)
    ax.bar_label(bars, padding=4, color=TEXT, fontsize=10)
    ax.invert_yaxis()
    ax.xaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
    ax.set_xlim(0, max(values) * 1.14)
    ax.tick_params(length=0, labelcolor=TEXT, labelsize=9)
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#e5dbcc", linewidth=0.65)
    ax.set_xlabel("OpenStreetMap objects within the district", fontsize=9, color=TEXT)
    fig.text(0.055, 0.88, "Selected mapped features in Yakkasaroy", fontsize=16, color=TEXT, weight="bold")
    fig.text(0.055, 0.035, source_label, color="#615146", fontsize=8)
    fig.savefig(target, dpi=180, facecolor=BACKGROUND)
    plt.close(fig)


def main():
    boundary = shape(read_json(OUTPUT / "district.geojson")["geometry"])
    points = read_json(OUTPUT / "pois.geojson")["features"]
    streets = read_json(OUTPUT / "streets.geojson")["features"]
    metadata = read_json(OUTPUT / "metadata.json")
    source_label = f"© OpenStreetMap contributors · ODbL 1.0 · {metadata['osm_data_at'][:10]} snapshot"
    inside = [point for point in points if point["properties"]["district"]]
    cafes = [point for point in inside if "cafe" in point["properties"]["categories"]]
    streets_inside = [row for row in streets if row["properties"]["length_in_district_m"] > 0]
    by_category = counts(inside)
    stats = {
        "district_area_km2": round(transform(PROJECT.transform, boundary).area / 1e6, 2),
        "district_point_rows": len(inside),
        "district_street_ways": len(streets_inside),
        "district_point_counts": by_category,
        "district_street_counts": Counter(row["properties"]["tags"]["highway"] for row in streets_inside),
        "district_point_positions": Counter(row["properties"]["position_method"] for row in inside),
        "district_missing_names": sum(row["properties"]["name"] is None for row in inside),
        "district_missing_cafe_names": sum(row["properties"]["name"] is None for row in cafes),
        "district_cafes_with_coffee_shop_cuisine_tag": sum(
            "coffee_shop" in row["properties"]["tags"].get("cuisine", "").split(";") for row in cafes
        ),
        "district_cafes_missing_cuisine": sum("cuisine" not in row["properties"]["tags"] for row in cafes),
        "duplicate_osm_ids_in_point_export": len(points) - len({p["properties"]["osm_id"] for p in points}),
        "same_named_cafe_pairs_up_to_30m": nearby_name_matches(cafes),
        "same_named_bus_mapping_pairs_up_to_30m": nearby_name_matches([
            point for point in inside if "bus_stop_mapping" in point["properties"]["categories"]
        ]),
        "context_point_counts": counts(points),
    }
    (REPORT / "metrics").mkdir(parents=True, exist_ok=True)
    (REPORT / "figures").mkdir(parents=True, exist_ok=True)
    (REPORT / "metrics" / "geography.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    coverage_plot(boundary, inside, streets, REPORT / "figures" / "geography_coverage.png", source_label)
    count_plot(by_category, REPORT / "figures" / "geography_counts.png", source_label)
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
