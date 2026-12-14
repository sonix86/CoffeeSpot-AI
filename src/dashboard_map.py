"""Render the district from checked-in OSM data and computed location scores."""

import math
from dataclasses import dataclass
from html import escape
from pathlib import Path

import plotly.graph_objects as go
from shapely import get_parts
from shapely.geometry import shape
from shapely.ops import transform

from .collect_geography import PROJECT, read_json
from .geo_features import SNAPSHOT, read_layer


BACKGROUND = "#f4f7f5"
DISTRICT_FILL = "#ffffff"
DISTRICT_OUTLINE = "#789083"
STREET = "#e2e9e4"
ARTERIAL = "#b4c5b9"
WATER = "#dcebef"
TEXT = "#203b2e"
GREEN = "#173c2c"
ACCENT = "#d98552"
GREEN_SCALE = ((0, "#dfe8e1"), (0.40, "#b9cdbd"), (0.65, "#719e80"), (1, "#246546"))
MAIN_ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary"}


@dataclass(frozen=True)
class MapLine:
    x: tuple[float | None, ...]
    y: tuple[float | None, ...]


@dataclass(frozen=True)
class MapPoint:
    x: float
    y: float
    name: str


@dataclass(frozen=True)
class MapLayers:
    district: str
    bounds: tuple[float, float, float, float]
    outline: MapLine
    local_streets: MapLine
    main_streets: MapLine
    water: MapLine
    points: dict[str, tuple[MapPoint, ...]]
    source_date: str


POI_STYLES = {
    "cafe": ("Mapped cafés", "café", "#c77a50", "circle", 6),
    "office_site": ("Offices", "office", "#8b83a1", "circle", 6),
    "university": ("Universities", "university", "#698594", "triangle-up", 10),
    "bus_stop_mapping": ("Bus stop mapping", "bus stop", "#5d9186", "square", 6),
    "metro_station": ("Metro stations", "metro station", "#48739d", "diamond", 11),
}


def line_coordinates(lines):
    x, y = [], []
    for line in lines:
        for first, second, *_ in line.coords:
            x.append(round(first, 1))
            y.append(round(second, 1))
        x.append(None)
        y.append(None)
    return MapLine(tuple(x), tuple(y))


def polygon_coordinates(geometry):
    return (
        ring for polygon in get_parts(geometry) if polygon.geom_type == "Polygon"
        for ring in (polygon.exterior, *polygon.interiors)
    )


def load_map_layers(snapshot: Path = SNAPSHOT) -> MapLayers:
    """Project and clip the recorded snapshot once, then reuse it between views."""
    snapshot = Path(snapshot)
    boundary = read_json(snapshot / "district.geojson")
    district = boundary["properties"]["district"]
    polygon = transform(PROJECT.transform, shape(boundary["geometry"]))
    surroundings = polygon.buffer(300)

    local, main = [], []
    for feature in read_layer(snapshot, "streets"):
        projected = transform(PROJECT.transform, shape(feature["geometry"]))
        clipped = projected.intersection(surroundings)
        highway = feature["properties"]["tags"].get("highway", "").removesuffix("_link")
        target = main if highway in MAIN_ROADS else local
        target.extend(line for line in get_parts(clipped) if line.geom_type == "LineString" and not line.is_empty)

    water = []
    for feature in read_layer(snapshot, "exclusions"):
        if feature["properties"].get("category") == "water":
            projected = transform(PROJECT.transform, shape(feature["geometry"]))
            water.extend(polygon_coordinates(projected.intersection(surroundings)))

    points = {key: [] for key in POI_STYLES}
    for feature in read_layer(snapshot, "pois"):
        props = feature["properties"]
        categories = [category for category in props["categories"] if category in points]
        if not categories:
            continue
        point = transform(PROJECT.transform, shape(feature["geometry"]))
        if not surroundings.covers(point):
            continue
        for category in categories:
            name = props.get("name") or f"Unnamed {POI_STYLES[category][1]}"
            points[category].append(MapPoint(round(point.x, 1), round(point.y, 1), name))

    metadata_path = snapshot / "metadata.json"
    metadata = read_json(metadata_path) if metadata_path.is_file() else {}
    return MapLayers(
        district, polygon.bounds, line_coordinates(polygon_coordinates(polygon)), line_coordinates(local),
        line_coordinates(main), line_coordinates(water), {key: tuple(values) for key, values in points.items()},
        str(metadata.get("osm_data_at") or "")[:10],
    )


def add_pois(figure, layers, category):
    points = layers.points[category]
    if not points:
        return
    label, _, color, symbol, size = POI_STYLES[category]
    figure.add_trace(go.Scattergl(
        x=[point.x for point in points], y=[point.y for point in points], mode="markers",
        name=label, text=[escape(point.name) for point in points],
        marker=dict(color=color, symbol=symbol, size=size, opacity=0.8, line=dict(color=DISTRICT_FILL, width=0.7)),
        hovertemplate=f"<b>%{{text}}</b><br>{label}<extra></extra>",
    ))


def plottable(rows):
    for row in rows:
        try:
            x, y, score = (float(row[name]) for name in ("easting_m", "northing_m", "final_location_score"))
        except (KeyError, TypeError, ValueError):
            continue
        if all(math.isfinite(value) for value in (x, y, score)):
            yield row, x, y, score


def candidate_trace(points, **kwargs):
    return go.Scattergl(
        x=[x for _, x, _, _ in points], y=[y for _, _, y, _ in points],
        customdata=[[str(row["candidate_id"]), score] for row, _, _, score in points], **kwargs,
    )


def add_candidates(figure, scored, shortlist, selected_candidate_id, show_suitability):
    scored = list(plottable(scored))
    shortlist = list(plottable(shortlist))
    if show_suitability and scored:
        figure.add_trace(candidate_trace(
            scored, mode="markers", name="Suitability grid", showlegend=False,
            marker=dict(
                size=6, opacity=0.52, color=[score for _, _, _, score in scored], colorscale=GREEN_SCALE,
                cmin=0, cmax=100, showscale=True,
                colorbar=dict(
                    title=dict(text="Area score", side="top", font=dict(size=12)),
                    orientation="h", thickness=7, lenmode="pixels", len=124, x=0.98, xanchor="right",
                    y=0.98, yanchor="top", tickvals=[0, 50, 100], tickfont=dict(size=12),
                    ticklabeloverflow="allow",
                    outlinewidth=0, bgcolor="rgba(255,255,255,0.92)", xpad=8, ypad=8,
                ),
            ),
            hovertemplate="Area score <b>%{customdata[1]:.1f} / 100</b><extra></extra>",
        ))

    if selected_candidate_id is not None:
        selected = next((item for item in shortlist + scored if item[0]["candidate_id"] == selected_candidate_id), None)
        if selected is not None:
            figure.add_trace(candidate_trace(
                [selected], mode="markers", marker=dict(color="rgba(217,133,82,0.15)", size=46,
                                                         line=dict(color=ACCENT, width=2.5)),
                name="Selected search area", showlegend=False, hoverinfo="skip",
            ))

    if shortlist:
        figure.add_trace(candidate_trace(
            shortlist, mode="markers+text", name="Shortlisted areas",
            marker=dict(color=GREEN, size=30, line=dict(color=DISTRICT_FILL, width=2.5)),
            text=[str(row["rank"]) for row, _, _, _ in shortlist], textposition="middle center",
            textfont=dict(color="white", size=14, family="Arial"),
            selected=dict(marker=dict(opacity=1)),
            unselected=dict(marker=dict(opacity=1)),
            hovertemplate="<b>Area %{text}</b><br>Area score %{customdata[1]:.1f} / 100<extra></extra>",
        ))


def build_map(
    layers, scored, shortlist, *, selected_candidate_id=None, show_cafes=True, show_offices=False,
    show_universities=False, show_transit=False, show_suitability=True, height=600,
) -> go.Figure:
    """Build an offline interactive map from metric features and ranking rows."""
    figure = go.Figure()
    figure.add_trace(go.Scatter(
        x=layers.outline.x, y=layers.outline.y, mode="lines", fill="toself", fillcolor=DISTRICT_FILL,
        line=dict(width=0), name=layers.district, hoverinfo="skip", showlegend=False,
    ))
    if layers.water.x:
        figure.add_trace(go.Scatter(
            x=layers.water.x, y=layers.water.y, mode="lines", fill="toself", fillcolor=WATER,
            line=dict(width=0), name="Mapped water", hoverinfo="skip", showlegend=False,
        ))
    for geometry, color, width in ((layers.local_streets, STREET, 0.9), (layers.main_streets, ARTERIAL, 1.4)):
        if geometry.x:
            figure.add_trace(go.Scattergl(
                x=geometry.x, y=geometry.y, mode="lines", line=dict(color=color, width=width),
                name="Mapped street network", hoverinfo="skip", showlegend=False,
            ))
    figure.add_trace(go.Scattergl(
        x=layers.outline.x, y=layers.outline.y, mode="lines", line=dict(color=DISTRICT_OUTLINE, width=1.5),
        name="District boundary", hoverinfo="skip", showlegend=False,
    ))

    for visible, key in ((show_cafes, "cafe"), (show_offices, "office_site"),
                         (show_universities, "university"), (show_transit, "bus_stop_mapping"), (show_transit, "metro_station")):
        if visible:
            add_pois(figure, layers, key)
    add_candidates(figure, scored, shortlist, selected_candidate_id, show_suitability)

    x_min, y_min, x_max, y_max = layers.bounds
    padding = 330
    source = '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>'
    if layers.source_date:
        source += f"<br>Map data {escape(layers.source_date)}"
    figure.update_layout(
        height=height, autosize=True, paper_bgcolor=BACKGROUND, plot_bgcolor=BACKGROUND,
        font=dict(color=TEXT, family="Arial", size=13), margin=dict(l=10, r=10, t=12, b=68),
        xaxis=dict(range=[x_min - padding, x_max + padding], visible=False, constrain="domain"),
        yaxis=dict(range=[y_min - padding, y_max + padding], visible=False, scaleanchor="x", scaleratio=1),
        dragmode="pan", clickmode="event+select", hovermode="closest", uirevision=layers.district, template="none",
        hoverlabel=dict(bgcolor="white", bordercolor="#dce6df", font=dict(color=TEXT, size=13)),
        legend=dict(orientation="h", x=0, y=-0.03, xanchor="left", yanchor="top", font=dict(size=12),
                    itemclick=False, itemdoubleclick=False),
        annotations=[
            dict(x=0.02, y=0.98, xref="paper", yref="paper", text="<b>N</b><br>↑", showarrow=False,
                 bgcolor="rgba(255,255,255,0.9)", borderpad=5, font=dict(size=14)),
            dict(x=1, y=0.005, xref="paper", yref="paper", text=source, xanchor="right", yanchor="bottom",
                 showarrow=False, bgcolor="rgba(255,255,255,0.9)", borderpad=4,
                 font=dict(size=12, color="#62786a")),
        ],
    )
    return figure
