"""Render a static, attributed map of the geographic shortlist."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from shapely import get_parts
from shapely.geometry import shape
from shapely.ops import transform

from .collect_geography import PROJECT, read_json
from .geo_features import projected_coordinates


PAPER = "#f8f5ee"
INK = "#30271e"
MUTED = "#655d53"
ACCENT = "#265b48"
CAFE = "#9e5033"


def draw_base_map(axis, snapshot):
    district = read_json(snapshot / "district.geojson")
    polygon = transform(PROJECT.transform, shape(district["geometry"]))
    for part in get_parts(polygon):
        axis.fill(*part.exterior.xy, color="#eee7d7", zorder=0)
        axis.plot(*part.exterior.xy, color="#786653", linewidth=1.4, zorder=2)
        for hole in part.interiors:
            axis.fill(*hole.xy, color=PAPER, zorder=1)
    lines = []
    for street in read_json(snapshot / "streets.geojson")["features"]:
        if street["properties"]["length_in_district_m"] > 0:
            geometry = transform(PROJECT.transform, shape(street["geometry"])).intersection(polygon)
            lines.extend(list(line.coords) for line in get_parts(geometry) if line.geom_type == "LineString")
    axis.add_collection(LineCollection(lines, color="#c7b8a1", linewidth=0.33, alpha=0.7, zorder=1))

    cafes = [
        PROJECT.transform(*item["geometry"]["coordinates"])
        for item in read_json(snapshot / "pois.geojson")["features"]
        if item["properties"]["district"] and "cafe" in item["properties"]["categories"]
    ]
    if cafes:
        x, y = zip(*cafes)
        axis.scatter(x, y, s=23, color="none", edgecolors=CAFE, linewidth=0.8, alpha=0.85, zorder=4)
    min_x, min_y, max_x, max_y = polygon.bounds
    axis.set(xlim=(min_x - 320, max_x + 230), ylim=(min_y - 520, max_y + 280), aspect="equal")
    axis.set_axis_off()
    axis.plot([min_x, min_x + 1_000], [min_y - 215, min_y - 215], color=INK, lw=2.3)
    axis.text(min_x + 500, min_y - 275, "1 km", color=MUTED, ha="center", va="top", fontsize=8)
    axis.annotate("N", (max_x - 30, max_y - 25), (max_x - 30, max_y - 445),
                  ha="center", va="top", color=MUTED, fontsize=9,
                  arrowprops={"arrowstyle": "-|>", "color": MUTED, "lw": 1})


def draw_shortlist(axis, shortlist):
    axis.set_axis_off()
    axis.text(0, 0.98, "Ranked search areas", size=17, color=INK, weight="bold", va="top", transform=axis.transAxes)
    axis.text(0, 0.927, "Mapped surroundings within the analysis radii", size=9, color=MUTED, va="top", transform=axis.transAxes)
    step = 0.82 / len(shortlist)
    for row in shortlist:
        rank = row["rank"]
        y = 0.864 - (rank - 1) * step
        axis.text(0.025, y, str(rank), color="white", weight="bold", size=9, ha="center", va="center",
                  transform=axis.transAxes, bbox={"boxstyle": "circle,pad=.36", "fc": ACCENT, "ec": "none"})
        axis.text(0.09, y, f"{row['latitude']:.5f}, {row['longitude']:.5f}", color=INK, weight="bold", size=11,
                  va="center", transform=axis.transAxes)
        axis.text(0.98, y, f"{row['final_location_score']:.1f}/100", color=ACCENT, weight="bold", size=11,
                  va="center", ha="right", transform=axis.transAxes)
        cafes = row.get("nearby_cafes_at_competition_radius")
        distance = row.get("nearest_cafe_distance_m")
        nearest = "nearest café unavailable" if distance is None else f"nearest café {distance:.0f} m"
        count_text = "café count unavailable" if cafes is None else f"{cafes} mapped {'café' if cafes == 1 else 'cafés'}"
        axis.text(0.09, y - 0.03, f"{count_text}  ·  {nearest}", color=MUTED, size=8.8,
                  va="center", transform=axis.transAxes)
        axis.axhline(y - step * 0.62, xmin=0.075, xmax=0.98, color="#d9d1c3", linewidth=0.65)


def write_ranking_figure(snapshot, scores, shortlist, summary, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, (map_axis, details) = plt.subplots(
        1, 2, figsize=(12, 8), gridspec_kw={"width_ratios": [1.35, 1]}, facecolor=PAPER,
    )
    figure.subplots_adjust(left=0.045, right=0.96, top=0.85, bottom=0.105, wspace=0.06)
    figure.text(0.05, 0.946, f"Coffee shop search areas in {shortlist[0]['district']}", size=22,
                color=INK, weight="bold", va="top")
    score_mode = "Geography only" if summary["score_mode"] == "geography_only" else "Geography and available café sentiment"
    config = f"{summary['competition_radius_m']:,} m competition radius  ·  {summary['scoreable_candidate_count']} scored areas"
    figure.text(0.05, 0.897, f"{score_mode}  ·  {config}", size=10.5, color=MUTED, va="top")
    draw_base_map(map_axis, snapshot)
    eligible = [row for row in scores if row.get("final_location_score") is not None]
    x, y = zip(*(projected_coordinates(row) for row in eligible))
    markers = map_axis.scatter(x, y, c=[row["final_location_score"] for row in eligible], s=21,
                               cmap="YlGn", vmin=0, vmax=100, linewidth=0.2, edgecolors="#8a9374", zorder=3)
    for row in shortlist:
        x, y = projected_coordinates(row)
        map_axis.scatter(x, y, s=153, color=ACCENT, edgecolors="white", linewidth=0.95, zorder=5)
        map_axis.text(x, y, str(row["rank"]), color="white", fontsize=9, weight="bold",
                      ha="center", va="center", zorder=6)
    map_axis.legend(handles=[
        Line2D([], [], marker="o", color="none", markeredgecolor=CAFE, markerfacecolor="none", label="Mapped cafés"),
        Line2D([], [], marker="o", color="none", markeredgecolor="white", markerfacecolor=ACCENT, label="Shortlisted areas"),
    ], loc="upper left", frameon=False, fontsize=9, labelcolor=MUTED)
    draw_shortlist(details, shortlist)
    color_axis = figure.add_axes([0.122, 0.081, 0.37, 0.013])
    colorbar = figure.colorbar(markers, cax=color_axis, orientation="horizontal", ticks=[0, 25, 50, 75, 100])
    colorbar.ax.tick_params(labelsize=8, colors=MUTED)
    colorbar.set_label("Location score", size=8, color=MUTED)
    figure.text(0.05, 0.019, "© OpenStreetMap contributors · ODbL 1.0 · www.openstreetmap.org/copyright", size=8, color=MUTED)
    figure.savefig(path, dpi=155)
    plt.close(figure)
