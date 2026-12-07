"""The CoffeeSpot AI local decision-support dashboard."""

import csv
import io
import os
from pathlib import Path

import streamlit as st

from src.dashboard_data import analyze_for_dashboard, load_features
from src.dashboard_map import build_map, load_map_layers
from src.dashboard_pages import render_methodology, render_model_evaluation
from src.location_scoring import DEFAULT_WEIGHTS
from src.rank_locations import read_sentiment


ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT / "data" / "raw" / "osm_yakkasaroy"
MODEL_METRICS = ROOT / "reports" / "metrics" / "model_evaluation.json"
RADIUS_LABELS = {300: "300 m", 500: "500 m", 1_000: "1 km"}
WEIGHTS = {
    "pedestrian": ("Pedestrian infrastructure", 37.50),
    "competition": ("Low competition", 31.25),
    "accessibility": ("Transit accessibility", 18.75),
    "facilities": ("Demand facilities", 12.50),
}
MAP_LAYERS = ("Existing cafés", "Suitability", "Offices", "Universities", "Transit")


@st.cache_data(show_spinner=False)
def dashboard_analysis(radius, shortlist_size, weights, sentiment_source):
    sentiments = read_sentiment(sentiment_source[0]) if sentiment_source else None
    return analyze_for_dashboard(
        load_features(radius), weights=dict(weights), top=shortlist_size, cafe_sentiment=sentiments,
    )


@st.cache_resource(show_spinner=False)
def dashboard_map_layers():
    return load_map_layers(SNAPSHOT)


def analysis_settings(include_sentiment):
    controls = dict(WEIGHTS)
    if include_sentiment:
        controls = {key: (label, DEFAULT_WEIGHTS[key]) for key, (label, _) in controls.items()}
        controls["market_gap"] = ("Review-supported market gap", DEFAULT_WEIGHTS["market_gap"])
    defaults = tuple((key, value) for key, (_, value) in controls.items())
    radius, shortlist_size, weights = st.session_state.setdefault("analysis_settings", (500, 8, defaults))
    with st.sidebar.form("analysis-settings", border=False):
        st.header("Analysis settings")
        st.selectbox("District", ["Yakkasaray"], key="district")
        chosen_radius = st.selectbox(
            "Competition radius", options=list(RADIUS_LABELS), index=list(RADIUS_LABELS).index(radius),
            format_func=RADIUS_LABELS.__getitem__, key="competition-radius",
        )
        chosen_size = st.slider("Shortlist size", min_value=5, max_value=10, value=shortlist_size, key="shortlist-size")
        with st.expander("Scoring weights"):
            st.caption("Relative weights. Applied weights are normalized to 100%.")
            current_values = dict(weights)
            new_weights = tuple((key, st.number_input(
                title, min_value=0.0, max_value=100.0, value=current_values[key], step=0.25, key=f"weight-{key}",
            )) for key, (title, _) in controls.items())
        submitted = st.form_submit_button("Analyze locations", type="primary", width="stretch")
        if submitted:
            if sum(value for _, value in new_weights) <= 0:
                st.error("Set at least one scoring weight above zero.")
            else:
                st.session_state["analysis_settings"] = chosen_radius, chosen_size, new_weights
    return st.session_state["analysis_settings"]


def shortlist_csv(shortlist):
    fields = (
        "rank", "candidate_id", "latitude", "longitude", "final_location_score", "competition_radius_m",
        "nearby_cafes_at_competition_radius", "nearest_cafe_distance_m", "nearby_offices", "nearby_universities",
        "nearby_transport_stops", "nearest_metro_distance_m", "score_mode", "explanation", "osm_map_url",
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(shortlist)
    return stream.getvalue().encode("utf-8-sig")


def metric_value(value, suffix=""):
    return f"{value:,.0f}{suffix}" if value is not None else "Unavailable"


def score_components(area):
    factors = (
        ("Pedestrian infrastructure", "pedestrian_activity_score"),
        ("Competition opportunity", "competition_score"),
        ("Transit accessibility", "accessibility_score"),
        ("Demand facilities", "facilities_score"),
    )
    if area["score_mode"] == "sentiment_supported":
        factors += (("Review-supported market gap", "market_gap_score"),)
    for title, key in factors:
        score = area.get(key)
        if score is None:
            st.caption(f"{title} · Unavailable")
            continue
        st.progress(min(1.0, max(0.0, score / 100)), text=f"{title} · {score:.1f}/100")


def show_nearby_cafes(area):
    cafes = area.get("nearby_cafe_name_distance_json") or []
    if cafes:
        st.dataframe(
            [{"Mapped café": item["name"] or "Unnamed mapped café", "Distance (m)": round(item["distance_m"])} for item in cafes],
            width="stretch", hide_index=True,
        )
    else:
        st.info("The snapshot contains no mapped café in the current competition radius.")


def show_area(area):
    st.subheader(f"Search area {area['rank']}")
    st.caption(f"{area['district']} · {area['latitude']:.5f}, {area['longitude']:.5f}")
    with st.container(border=True, key="area-metrics"):
        first, second, third, fourth = st.columns(4)
        first.metric("Location score", f"{area['final_location_score']:.1f}/100")
        second.metric("Nearest mapped café", metric_value(area.get("nearest_cafe_distance_m"), " m"))
        third.metric("Nearest metro station", metric_value(area.get("nearest_metro_distance_m"), " m"))
        fourth.metric("Offices within 500 m", metric_value(area.get("nearby_offices")))

    evidence, nearby, coverage = st.tabs(["Score breakdown", "Nearby places", "Data coverage"])
    with evidence:
        breakdown, explanation = st.columns([1, 1.2], gap="large")
        with breakdown:
            score_components(area)
        with explanation:
            st.write(area["explanation"])
            st.link_button("Open area in OpenStreetMap", area["osm_map_url"])
    with nearby:
        universities, transit, cafes = st.columns(3)
        universities.metric("Universities within 500 m", metric_value(area.get("nearby_universities")))
        transit.metric("Bus access points within 500 m", metric_value(area.get("nearby_transport_stops")))
        cafes.metric("Mapped cafés in competition radius", metric_value(area.get("nearby_cafes_at_competition_radius")))
        show_nearby_cafes(area)
    with coverage:
        st.write(f"Available geographic inputs · {area['geographic_coverage']:.0%}")
        st.caption("This percentage describes available fields in the snapshot. Mapping completeness and current opening status need field verification.")
        if area["sentiment_status"] == "available":
            st.write(f"Local negative sentiment estimate · {area['nearby_negative_sentiment']:.0%}")
            st.caption(f"Based on {area['supported_review_count']} independent review groups across {area['supported_cafe_count']} nearby cafés.")
        else:
            state = "Insufficient coverage" if area["sentiment_status"] == "insufficient" else "Unavailable"
            st.write(f"Local café review sentiment · {state}")
        st.write("Pedestrian activity is estimated from the mapped network. Each point marks a search area for a site visit. Premises, rent and zoning need separate checks.")


def select_from_map(valid_ids):
    selection = st.session_state.get("candidate-map", {}).get("selection", {})
    for point in selection.get("points", []):
        data = point.get("customdata") or []
        if data and data[0] in valid_ids:
            st.session_state["selected-area"] = data[0]
            break


def explore_locations():
    st.html("""
        <section class="dashboard-intro">
            <div class="project-name">CoffeeSpot AI</div>
            <h1>Find an area for your next café</h1>
            <p>Explore Yakkasaray using mapped competition, transit, and local demand indicators.</p>
        </section>
    """)
    sentiment_file = os.environ.get("COFFEESPOT_CAFE_SENTIMENT")
    radius, shortlist_size, weights = analysis_settings(include_sentiment=bool(sentiment_file))
    try:
        source = Path(sentiment_file) if sentiment_file else None
        sentiment_source = (source, source.stat().st_mtime_ns) if source else None
        scores, shortlist = dashboard_analysis(radius, shortlist_size, weights, sentiment_source)
        layers = dashboard_map_layers()
    except (csv.Error, OSError, ValueError, KeyError) as error:
        st.error("The saved geographic snapshot is unavailable or could not be read.")
        st.caption(str(error))
        return
    if not shortlist:
        st.info("No eligible areas are available for these settings.")
        return

    with st.container(border=True, key="run-overview"):
        first, second, third = st.columns([1, 1.06, 1.35])
        first.metric("Candidate areas scored", len(scores))
        second.metric("Areas in the shortlist", len(shortlist))
        mode = "Geography + reviews" if shortlist[0]["score_mode"] == "sentiment_supported" else "Geography only"
        third.metric("Scoring mode", mode, help="The market-gap factor uses local café evidence when review coverage supports it.")

    by_id = {row["candidate_id"]: row for row in shortlist}
    if st.session_state.get("selected-area") not in by_id:
        st.session_state["selected-area"] = shortlist[0]["candidate_id"]
    map_column, results_column = st.columns([2.2, 1], gap="large")
    with map_column:
        st.subheader("Candidate map")
        layer_names = st.multiselect("Map layers", options=MAP_LAYERS, default=MAP_LAYERS[:2], key="map-layers")
        figure = build_map(
            layers, scores, shortlist, selected_candidate_id=st.session_state["selected-area"],
            show_cafes="Existing cafés" in layer_names, show_offices="Offices" in layer_names,
            show_universities="Universities" in layer_names, show_transit="Transit" in layer_names,
            show_suitability="Suitability" in layer_names, height=512,
        )
        st.plotly_chart(
            figure, key="candidate-map", width="stretch", theme=None,
            on_select=lambda: select_from_map(by_id), selection_mode="points",
            config={"displaylogo": False, "scrollZoom": True},
        )
    with results_column:
        with st.container(border=True, key="ranked-results"):
            st.subheader("Ranked areas")
            st.caption(f"{RADIUS_LABELS[radius]} competition radius · at least 450 m between areas")
            chosen = st.radio(
                "Choose a search area", options=list(by_id), key="selected-area", label_visibility="collapsed",
                format_func=lambda key: f"{by_id[key]['rank']}. {by_id[key]['latitude']:.5f}, {by_id[key]['longitude']:.5f} · {by_id[key]['final_location_score']:.1f}/100",
            )
            st.download_button(
                "Download shortlist CSV", data=shortlist_csv(shortlist), file_name=f"coffeespot-yakkasaray-{radius}m.csv",
                mime="text/csv", width="stretch", on_click="ignore",
            )
    show_area(by_id[chosen])


def main():
    st.set_page_config(page_title="CoffeeSpot AI", layout="wide", initial_sidebar_state="auto")
    st.html(ROOT / "assets" / "dashboard.css")
    page = st.navigation([
        st.Page(explore_locations, title="Explore locations", default=True),
        st.Page(lambda: render_model_evaluation(MODEL_METRICS), title="Model evaluation", url_path="model-evaluation"),
        st.Page(render_methodology, title="Methodology", url_path="methodology"),
    ], position="top")
    page.run()


if __name__ == "__main__":
    main()
