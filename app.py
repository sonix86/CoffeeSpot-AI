"""The CoffeeSpot AI local decision-support dashboard."""

import csv
from datetime import date
import hashlib
import io
import json
import math
import os
import re
from html import escape
from pathlib import Path

import streamlit as st

from src.dashboard_data import (
    DEFAULT_DISTRICT,
    analyze_for_dashboard,
    available_districts,
    district_snapshot,
    load_features,
)
from src.dashboard_map import build_map, load_map_layers
from src.dashboard_pages import render_methodology, render_model_evaluation
from src.cafe_sentiment import MIN_REVIEWS_FOR_COVERAGE
from src.location_scoring import DEFAULT_WEIGHTS
from src.rank_locations import read_sentiment


ROOT = Path(__file__).resolve().parent
MODEL_METRICS = ROOT / "reports" / "metrics" / "model_evaluation.json"
DEFAULT_CAFE_SENTIMENT = ROOT / "data" / "processed" / "cafe_sentiment.csv"
RADIUS_LABELS = {300: "300 m", 500: "500 m", 1_000: "1 km"}
WEIGHTS = {
    "pedestrian": ("Walking paths", 37.50),
    "competition": ("Less competition", 31.25),
    "accessibility": ("Public transport", 18.75),
    "facilities": ("Nearby activity", 12.50),
}
MAP_LAYERS = ("Cafés", "Area scores", "Offices", "Universities", "Public transport")


@st.cache_data(show_spinner=False)
def dashboard_analysis(district, radius, shortlist_size, weights, sentiment_source):
    sentiments = read_sentiment(sentiment_source[0]) if sentiment_source else None
    scores, shortlist = analyze_for_dashboard(
        load_features(radius, district=district), weights=dict(weights), top=shortlist_size, cafe_sentiment=sentiments,
    )
    supported = bool(scores and scores[0]["score_mode"] == "sentiment_supported")
    reference = analyze_for_dashboard(
        load_features(radius, district=district), weights=dict(weights), top=shortlist_size,
    )[0] if supported else scores
    geography = {row["candidate_id"]: row["final_location_score"] for row in reference}
    requested = dict(DEFAULT_WEIGHTS, **dict(weights))
    fraction = (
        sum(value for key, value in requested.items() if key != "market_gap") / sum(requested.values())
        if supported else 1.0
    )
    for row in [*scores, *shortlist]:
        row["geography_only_score"] = geography[row["candidate_id"]]
        row["direct_review_contribution"] = max(
            0.0, row["final_location_score"] - row["geography_only_score"] * fraction,
        )
    return scores, shortlist


def configured_sentiment_path():
    configured = os.environ.get("COFFEESPOT_CAFE_SENTIMENT")
    if configured is not None:
        return Path(configured) if configured.strip() else None
    return DEFAULT_CAFE_SENTIMENT if DEFAULT_CAFE_SENTIMENT.is_file() else None


def review_source_period(source):
    """Display dated evidence only when its sidecar matches the exact aggregate."""
    try:
        metadata = json.loads(source.with_suffix(".metadata.json").read_text(encoding="utf-8"))
        if metadata.get("aggregate_sha256") != hashlib.sha256(source.read_bytes()).hexdigest():
            return None
        period = metadata["source_review_period"]
        start, end = date.fromisoformat(period["start"]), date.fromisoformat(period["end"])
        return (start.isoformat(), end.isoformat()) if start <= end else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def review_evidence_counts(scores, summaries):
    """Count each linked café once across the selected district's catchments."""
    nearby_ids = set()
    names = {}
    aliases = {}
    for area in scores:
        nearby_ids.update(area.get("nearby_cafe_ids") or [])
        for cafe in area.get("nearby_cafe_name_distance_json") or []:
            cafe_id = cafe.get("cafe_id")
            if cafe_id in nearby_ids:
                group = (cafe_id, *(cafe.get("alias_cafe_ids") or []))
                nearby_ids.update(group)
                for identifier in group:
                    names[identifier] = cafe.get("name") or "Unnamed café"
                    aliases[identifier] = cafe_id
    linked = [row for row in summaries if row["cafe_id"] in nearby_ids and int(row["independent_review_count"]) > 0]
    grouped = {}
    for row in linked:
        identifier = aliases.get(row["cafe_id"], row["cafe_id"])
        grouped.setdefault(identifier, []).append(row)
    linked = [max(rows, key=lambda row: (
        row["coverage"] == "available", int(row["independent_review_count"]), int(row.get("review_count") or 0),
    )) for rows in grouped.values()]
    return {
        "branches": len(linked),
        "reviews": sum(int(row["independent_review_count"]) for row in linked),
        "supported_branches": sum(row["coverage"] == "available" for row in linked),
        "cafes": [{
            "Café": names.get(row["cafe_id"], row["cafe_id"]),
            "Independent reviews": int(row["independent_review_count"]),
            "Coverage": row["coverage"].capitalize(),
        } for row in linked],
    }


@st.cache_resource(show_spinner=False)
def dashboard_map_layers(district):
    return load_map_layers(district_snapshot(district))


def analysis_settings(districts, include_sentiment):
    controls = dict(WEIGHTS)
    if include_sentiment:
        controls = {key: (label, DEFAULT_WEIGHTS[key]) for key, (label, _) in controls.items()}
        controls["market_gap"] = ("Customer reviews", DEFAULT_WEIGHTS["market_gap"])
    defaults = tuple((key, value) for key, (_, value) in controls.items())
    signature = tuple(controls)
    if st.session_state.get("weight-controls") != signature:
        previous = st.session_state.get("analysis_settings", (500, 8, defaults))
        st.session_state["analysis_settings"] = previous[0], previous[1], defaults
        for key in (*WEIGHTS, "market_gap"):
            st.session_state.pop(f"weight-{key}", None)
        st.session_state["weight-controls"] = signature
    radius, shortlist_size, weights = st.session_state.setdefault("analysis_settings", (500, 8, defaults))
    active_district = st.session_state.get("analyzed-district", DEFAULT_DISTRICT)
    if active_district not in districts:
        active_district = next(iter(districts))
    if "district" in st.session_state and st.session_state["district"] not in districts:
        del st.session_state["district"]
    with st.container(border=True, key="search-controls"):
        district_options = list(districts)
        district_column, radius_column, count_column = st.columns([1.7, 1, 1], gap="large")
        with district_column:
            chosen_district = st.selectbox(
                "District", options=district_options, index=district_options.index(active_district),
                format_func=districts.__getitem__, key="district",
            )
        with radius_column:
            chosen_radius = st.selectbox(
                "Café search radius", options=list(RADIUS_LABELS), index=list(RADIUS_LABELS).index(radius),
                format_func=RADIUS_LABELS.__getitem__, key="competition-radius",
                help="Count competing cafés within this distance of each area. Other nearby activity uses a 500 m radius.",
            )
        with count_column:
            chosen_size = st.slider("Areas to show", min_value=5, max_value=10, value=shortlist_size, key="shortlist-size")
        with st.expander("Adjust scoring priorities"):
            st.caption("Give more weight to the factors that matter to you. Results update automatically.")
            current_values = dict(weights)
            columns = st.columns(len(controls))
            new_weights = []
            for column, (key, (title, default)) in zip(columns, controls.items(), strict=True):
                with column:
                    new_weights.append((key, st.number_input(
                        title, min_value=0.0, max_value=100.0, value=current_values.get(key, default),
                        step=0.25, key=f"weight-{key}",
                    )))
        if any(value > 0 for key, value in new_weights if key != "market_gap"):
            weights = tuple(new_weights)
        else:
            st.warning("Set at least one map factor above zero. The last valid priorities are being used.")
        if chosen_district != active_district:
            st.session_state.pop("selected-area", None)
        st.session_state["analyzed-district"] = chosen_district
        st.session_state["analysis_settings"] = chosen_radius, chosen_size, weights
    return chosen_district, chosen_radius, chosen_size, weights


def shortlist_csv(shortlist):
    fields = (
        "rank", "candidate_id", "district", "latitude", "longitude", "final_location_score", "competition_radius_m",
        "nearby_cafes_at_competition_radius", "nearest_cafe_distance_m", "nearby_offices", "nearby_universities",
        "nearby_transport_stops", "nearest_metro_distance_m", "score_mode", "explanation", "osm_map_url",
        "sentiment_status", "nearby_independent_review_count", "supported_review_count", "sentiment_coverage",
        "nearby_negative_sentiment", "geography_only_score", "direct_review_contribution",
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(shortlist)
    return stream.getvalue().encode("utf-8-sig")


def metric_value(value, suffix=""):
    return f"{value:,.0f}{suffix}" if value is not None else "No data"


def area_landmark(area, layers):
    """Name areas using nearby mapped landmarks while keeping coordinates in details."""
    matches = []
    for points in layers.points.values():
        for point in points:
            if point.name.startswith("Unnamed ") or len(point.name) > 50:
                continue
            distance = math.hypot(point.x - area["easting_m"], point.y - area["northing_m"])
            if distance <= 800:
                matches.append((distance, point.name))
    if not matches:
        return f"Area {area['rank']}"
    _, name = min(matches)
    return f"Near {name}"


def area_option(area, name):
    name = re.sub(r"([\\`*_{}\[\]<>])", r"\\\1", name)
    cafes = area.get("nearby_cafes_at_competition_radius")
    competition = "Café data unavailable" if cafes is None else f"{cafes} café{'s' if cafes != 1 else ''} nearby"
    return f"**{area['rank']}. {name}**  \n{area['final_location_score']:.1f}/100 · {competition}"


def score_components(area):
    factors = (
        ("Walking paths", "pedestrian_activity_score"),
        ("Less competition", "competition_score"),
        ("Public transport", "accessibility_score"),
        ("Nearby activity", "facilities_score"),
    )
    if area["score_mode"] == "sentiment_supported":
        factors += (("Customer review opportunity", "market_gap_score"),)
    for title, key in factors:
        score = area.get(key)
        if score is None:
            st.caption(f"{title} · No data")
            continue
        st.progress(min(1.0, max(0.0, score / 100)), text=f"{title} · {score:.1f}/100")


def show_nearby_cafes(area):
    cafes = area.get("nearby_cafe_name_distance_json") or []
    if cafes:
        show_types = any(item.get("venue_type") for item in cafes)
        rows = [
            {"Café": item["name"] or "Unnamed café", "Distance (m)": round(item["distance_m"]),
             **({"Type": item.get("venue_type", "Mapped café")} if show_types else {})}
            for item in cafes
        ]
        st.dataframe(
            rows,
            width="stretch", hide_index=True,
        )
        if show_types:
            st.caption("Restaurant entries have separately documented coffee service; their original map tags are preserved.")
    else:
        st.info("No cafés are recorded on the map within this search radius.")


def show_area(area, district_label, landmark):
    with st.container(border=True, key="area-details"):
        title, score = st.columns([2.5, 1], vertical_alignment="center")
        with title:
            st.subheader(f"Area {area['rank']}")
            st.write(landmark)
            st.caption(district_label)
        score.metric("Area score", f"{area['final_location_score']:.1f}/100", help="A comparison score from mapped factors and eligible linked customer reviews. Higher scores indicate more favorable evidence.")
        with st.container(key="area-metrics"):
            first, second, third = st.columns(3)
            first.metric("Nearest café", metric_value(area.get("nearest_cafe_distance_m"), " m"))
            second.metric("Metro station", metric_value(area.get("nearest_metro_distance_m"), " m"))
            third.metric("Offices nearby", metric_value(area.get("nearby_offices")))
        st.link_button("View on OpenStreetMap", area["osm_map_url"], width="stretch")

    evidence, nearby, coverage = st.tabs(["Why this area", "Nearby cafés", "Data details"])
    with evidence:
        st.caption("Higher values help the area score. Nearby activity includes offices, housing, shops and universities.")
        score_components(area)
        if area["score_mode"] == "sentiment_supported":
            st.caption(
                f"Map-only comparison: {area['geography_only_score']:.1f}/100. "
                f"Direct review contribution: {area['direct_review_contribution']:.2f} points."
            )
            with st.expander("How reviews affect this score"):
                st.write(
                    "The review-supported mode reserves part of the score for customer evidence. "
                    "Its geographic contribution therefore uses a different denominator from the map-only score. "
                    "The direct review contribution is shown separately. A missing or small review sample provides no contribution."
                )
        with st.expander("Full scoring explanation"):
            st.write(area["explanation"])
    with nearby:
        st.caption(f"Cafés within {RADIUS_LABELS[area['competition_radius_m']]}. Distances are measured in a straight line.")
        show_nearby_cafes(area)
    with coverage:
        st.write(f"Map input availability · {area['geographic_coverage']:.0%}")
        st.caption("This describes available fields. The map may have missing or outdated places.")
        if area["sentiment_status"] == "available":
            st.write(f"Local negative sentiment estimate · {area['nearby_negative_sentiment']:.0%}")
            st.caption(f"Based on {area['supported_review_count']} independent review groups across {area['supported_cafe_count']} nearby cafés.")
        elif area["sentiment_status"] == "insufficient":
            st.write(f"Linked customer reviews · {area['nearby_independent_review_count']} independent reviews, limited coverage")
            st.caption(
                f"A café needs at least {MIN_REVIEWS_FOR_COVERAGE} independent review groups before its predictions "
                "can contribute to location scoring. Their predictions provide no direct score contribution yet."
            )
        else:
            state = "Insufficient coverage" if area["sentiment_status"] == "insufficient" else "Unavailable"
            st.write(f"Linked customer reviews · {state}")
        st.caption(f"Coordinates · {area['latitude']:.5f}, {area['longitude']:.5f}")
        st.write("Check premises, rent, access and permits during a site visit. Walking paths provide an estimate of pedestrian activity.")


def select_from_map(valid_ids):
    selection = st.session_state.get("candidate-map", {}).get("selection", {})
    for point in selection.get("points", []):
        data = point.get("customdata") or []
        if data and data[0] in valid_ids:
            st.session_state["selected-area"] = data[0]
            break


def explore_locations():
    districts = available_districts()
    if not districts:
        st.title("Find your café location")
        st.info("No district data is available.")
        return
    st.html("""
        <section class="dashboard-intro">
            <h1>Find your café location.</h1>
            <p>Choose a district and compare areas worth a closer look.</p>
        </section>
    """)
    try:
        source = configured_sentiment_path()
        sentiment_source = (source, source.stat().st_mtime_ns) if source else None
        sentiment_rows = read_sentiment(source) if source else []
        source_period = review_source_period(source) if source else None
        include_sentiment = any(
            row["coverage"] == "available" and int(row["independent_review_count"]) >= MIN_REVIEWS_FOR_COVERAGE
            for row in sentiment_rows
        )
        district, radius, shortlist_size, weights = analysis_settings(districts, include_sentiment=include_sentiment)
        district_label = districts[district]
        scores, shortlist = dashboard_analysis(district, radius, shortlist_size, weights, sentiment_source)
        layers = dashboard_map_layers(district)
    except (csv.Error, OSError, ValueError, KeyError) as error:
        st.error("The saved geographic or linked-review data could not be read.")
        st.caption(str(error))
        return
    if not shortlist:
        st.info("No eligible areas are available for these settings.")
        return
    review_counts = review_evidence_counts(scores, sentiment_rows)

    with st.container(key="run-overview"):
        first, second, status = st.columns([1, 1, 2], vertical_alignment="center")
        first.metric("Areas checked", f"{len(scores):,}")
        second.metric("Recommended areas", len(shortlist))
        with status:
            st.html(f'<div class="result-context"><strong>{escape(district_label)}</strong><span>{RADIUS_LABELS[radius]} café search radius</span></div>')
            if shortlist[0]["score_mode"] == "sentiment_supported":
                st.caption("Scores include linked customer reviews.")
            elif review_counts["supported_branches"]:
                st.caption("Linked review evidence is available. Customer review priority is zero, so scores use mapped factors.")
            elif review_counts["reviews"]:
                st.caption(
                    f"{review_counts['reviews']} linked reviews across {review_counts['branches']} café(s). "
                    f"Coverage is below {MIN_REVIEWS_FOR_COVERAGE} independent reviews per café; scores use mapped factors."
                )
            else:
                st.caption("Based on mapped places and transport. No eligible linked customer reviews in these search areas.")

    if review_counts["reviews"]:
        with st.expander("Linked customer review evidence"):
            st.dataframe(review_counts["cafes"], width="stretch", hide_index=True)
            if source_period:
                st.caption(
                    f"Historical review posting window: {source_period[0]} to {source_period[1]}. "
                    "Individual visit dates are unavailable; this sample may not reflect current service."
                )
            st.caption(
                f"Only reviews linked to checked café branches are included. At least {MIN_REVIEWS_FOR_COVERAGE} "
                "independent review groups per café are needed for scoring. Counts describe the collected sample, "
                "and model predictions may contain errors."
            )

    by_id = {row["candidate_id"]: row for row in shortlist}
    if st.session_state.get("selected-area") not in by_id:
        st.session_state["selected-area"] = shortlist[0]["candidate_id"]
    landmarks = {key: area_landmark(area, layers) for key, area in by_id.items()}
    with st.container(key="explorer-layout"):
        map_column, results_column = st.columns([1.75, 1], gap="large")
        with map_column:
            with st.container(border=True, key="map-panel"):
                heading, options = st.columns([2, 1], vertical_alignment="center")
                heading.subheader("Explore the map")
                with options:
                    with st.popover("Map layers", width="stretch"):
                        layer_names = st.multiselect("Show on map", options=MAP_LAYERS, default=MAP_LAYERS[:2], key="map-layers")
                st.caption("Choose a numbered area. Its score and nearby places appear below the map.")
                figure = build_map(
                    layers, scores, shortlist, selected_candidate_id=st.session_state["selected-area"],
                    show_cafes="Cafés" in layer_names, show_offices="Offices" in layer_names,
                    show_universities="Universities" in layer_names, show_transit="Public transport" in layer_names,
                    show_suitability="Area scores" in layer_names, height=520,
                )
                st.plotly_chart(
                    figure, key="candidate-map", width="stretch", theme=None,
                    on_select=lambda: select_from_map(by_id), selection_mode="points",
                    config={
                        "displaylogo": False, "scrollZoom": True, "displayModeBar": True,
                        "modeBarButtonsToRemove": [
                            "zoom2d", "pan2d", "select2d", "lasso2d", "autoScale2d", "toImage",
                        ],
                    },
                )
        with results_column:
            with st.container(border=True, key="ranked-results"):
                st.subheader("Areas to consider")
                st.caption("Choose an area to compare its surroundings. Higher scores rank first.")
                with st.container(height=445, border=False, key="area-list"):
                    chosen = st.radio(
                        "Choose an area", options=list(by_id), key="selected-area", label_visibility="collapsed",
                        format_func=lambda key: area_option(by_id[key], landmarks[key]),
                    )
                export_district = district_label.lower().replace(" ", "-")
                st.download_button(
                    "Save this shortlist", data=shortlist_csv(shortlist), file_name=f"coffeespot-{export_district}-{radius}m.csv",
                    mime="text/csv", width="stretch", on_click="ignore",
                )
    st.caption("Each point is a search area for a site visit. Scores compare mapped context and any eligible linked reviews.")
    show_area(by_id[chosen], district_label, landmarks[chosen])


def main():
    st.set_page_config(page_title="CoffeeSpot AI", layout="wide", initial_sidebar_state="collapsed")
    st.html(ROOT / "assets" / "dashboard.css")
    pages = [
        st.Page(explore_locations, title="Locations", default=True),
        st.Page(render_methodology, title="How it works", url_path="methodology"),
        st.Page(lambda: render_model_evaluation(MODEL_METRICS), title="Model results", url_path="model-evaluation"),
    ]
    page = st.navigation(pages, position="hidden")
    with st.container(key="topbar"):
        brand, navigation = st.columns([1, 1.5], vertical_alignment="center")
        brand.html('<div class="wordmark">CoffeeSpot<span> AI</span></div>')
        with navigation:
            links = st.columns(3, gap="small")
            for column, destination in zip(links, pages, strict=True):
                column.page_link(destination, width="stretch")
    page.run()


if __name__ == "__main__":
    main()
