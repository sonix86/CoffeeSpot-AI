"""Render the saved sentiment evaluation and explain the site-ranking method."""

import json
from pathlib import Path

import altair as alt
import streamlit as st

from .cafe_sentiment import MIN_REVIEWS_FOR_COVERAGE
from .geo_features import DEFAULT_ACCESS_M, DEFAULT_GRID_M, DEFAULT_RADIUS_M
from .location_scoring import DEFAULT_WEIGHTS, DEMAND_FOR_FULL_SCORE, GEOGRAPHIC_WEIGHTS


MODEL_NAMES = {
    "majority": "Majority class",
    "tfidf": "TF-IDF + logistic regression",
    "e5": "Multilingual E5 + logistic regression",
}
CLASSES = ["Negative", "Positive"]
PARTITIONS = {"train": "Training", "validation": "Validation", "test": "Test"}
UCI_BENCHMARK_SHA256 = "6b30a392952eecc6584e628caa2e24047e5ace9bfc251e979c5291f83c15a0b8"


def _class_chart(class_counts):
    values = [
        {"Sentiment": label, "Sentences": class_counts[label.lower()]}
        for label in CLASSES
    ]
    bars = alt.Chart(alt.Data(values=values)).encode(
        x=alt.X("Sentences:Q", axis=None, scale=alt.Scale(domain=[0, max(class_counts.values()) * 1.25])),
        y=alt.Y("Sentiment:N", sort=CLASSES, title=None, axis=alt.Axis(ticks=False, domain=False)),
        tooltip=["Sentiment:N", alt.Tooltip("Sentences:Q", format=",d")],
    )
    colored = bars.mark_bar(size=20, cornerRadiusEnd=4).encode(
        color=alt.Color("Sentiment:N", scale=alt.Scale(domain=CLASSES, range=["#b96544", "#54745b"]), legend=None),
    )
    labels = bars.mark_text(align="left", dx=8, fontSize=13).encode(text=alt.Text("Sentences:Q", format=",d"))
    st.altair_chart((colored + labels).properties(height=82).configure_view(stroke=None), width="stretch")


def _confusion_chart(matrix):
    data = [
        {"Actual": actual, "Predicted": predicted, "Sentences": matrix[row][column], "Correct": row == column}
        for row, actual in enumerate(CLASSES)
        for column, predicted in enumerate(CLASSES)
    ]
    cells = alt.Chart(alt.Data(values=data)).encode(
        x=alt.X("Predicted:N", sort=CLASSES, axis=alt.Axis(labelAngle=0, ticks=False, domain=False)),
        y=alt.Y("Actual:N", sort=CLASSES, axis=alt.Axis(ticks=False, domain=False)),
        tooltip=["Actual:N", "Predicted:N", "Sentences:Q"],
    )
    grid = cells.mark_rect(cornerRadius=5, stroke="#fffaf4", strokeWidth=6).encode(
        color=alt.condition("datum.Correct", alt.value("#dbe8dd"), alt.value("#f7e3d9")),
    )
    labels = cells.mark_text(fontSize=24, fontWeight="bold", color="#35261d").encode(text="Sentences:Q")
    st.altair_chart((grid + labels).properties(height=172).configure_view(stroke=None), width="stretch")


def render_model_evaluation(metrics_path: Path) -> None:
    st.title("Model evaluation")
    try:
        report = json.loads(Path(metrics_path).read_text(encoding="utf-8"))
        model_results = {key: report["models"][key] for key in MODEL_NAMES}
        selected_key = report["selected_model"]
        selected = model_results[selected_key]
        partitions = report["partitions"]
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError):
        st.warning("The saved sentiment evaluation could not be loaded.")
        return
    is_uci_benchmark = report.get("data_sha256") == UCI_BENCHMARK_SHA256
    st.caption(report["dataset"])
    if is_uci_benchmark:
        st.info("These results measure an external English benchmark. Performance on Tashkent café reviews, Uzbek, and Russian is still unmeasured.")
    elif report.get("scope") == "external_pilot":
        st.info("These results measure an external benchmark. Performance on Tashkent café reviews is still unmeasured.")

    total, held_out, final = st.columns(3)
    total.metric("Labeled sentences", f"{report['rows']:,}")
    held_out.metric("Held-out examples", f"{partitions['test']['rows']:,}")
    final.metric("Selected test macro F1", f"{selected['test']['macro_f1']:.4f}")

    st.subheader("Baseline comparison")
    comparison = [
        {
            "Model": MODEL_NAMES[key],
            "Validation macro F1": result["validation_macro_f1"],
            "Test macro F1": result["test"]["macro_f1"],
            "Test accuracy": result["test"]["accuracy"],
        }
        for key, result in model_results.items()
    ]
    st.dataframe(comparison, width="stretch", hide_index=True, column_config={
        "Validation macro F1": st.column_config.NumberColumn(format="%.4f"),
        "Test macro F1": st.column_config.NumberColumn(format="%.4f"),
        "Test accuracy": st.column_config.NumberColumn(format="percent"),
    })
    st.caption(
        f"Validation selected {MODEL_NAMES[selected_key]}. Macro F1 gives equal weight to both sentiment classes. "
        "Accuracy is the fraction of sentences classified correctly."
    )

    st.subheader("Held-out errors")
    variants = tuple(model_results)
    model_key = st.selectbox("Model to inspect", variants, index=variants.index(selected_key), format_func=MODEL_NAMES.__getitem__)
    test = model_results[model_key]["test"]
    matrix = test["confusion_matrix"]
    counts, breakdown = st.columns(2)
    with counts:
        st.caption(f"Confusion matrix · {matrix[0][0] + matrix[1][1]:,} correct predictions")
        _confusion_chart(matrix)
    with breakdown:
        st.caption("Class-level results")
        class_results = []
        for label in CLASSES:
            metrics = test["by_class"][label.lower()]
            class_results.append({
                "Sentiment": label, "Precision": metrics["precision"], "Recall": metrics["recall"], "F1": metrics["f1-score"],
            })
        st.dataframe(class_results, width="stretch", hide_index=True, column_config={
            field: st.column_config.NumberColumn(format="%.4f") for field in ("Precision", "Recall", "F1")
        })
        st.caption(f"{matrix[0][1]:,} negative sentences were labeled positive. {matrix[1][0]:,} positive sentences were labeled negative.")
    if is_uci_benchmark and model_key == "e5":
        st.markdown(
            "The reviewed E5 errors included a positive idiom read as negative, a food contamination report "
            "with little explicit sentiment, and a complaint expressed as a decision never to return."
        )

    st.subheader("Dataset and shared splits")
    distribution, splits = st.columns(2)
    with distribution:
        st.caption("Sentiment labels across all benchmark sentences")
        _class_chart(report["class_counts"])
    with splits:
        split_rows = [
            {
                "Split": label,
                "Sentences": partitions[key]["rows"],
                **{name: partitions[key]["class_counts"][name.lower()] for name in CLASSES},
            }
            for key, label in PARTITIONS.items()
        ]
        st.dataframe(split_rows, width="stretch", hide_index=True)
    st.caption(
        f"All models use the same splits. The run used seed {report['seed']} and kept each of the "
        f"{report['duplicate_groups']:,} normalized duplicate groups together. The model input was review text only."
    )
    if is_uci_benchmark:
        st.caption(
            "The source supplies manually labeled English sentences with clear polarity. Venue identifiers were unavailable. "
            "[UCI dataset and license](https://doi.org/10.24432/C57604) · "
            "[Multilingual E5 model card](https://huggingface.co/intfloat/multilingual-e5-small)"
        )


def render_methodology() -> None:
    st.title("Methodology")
    st.caption("How CoffeeSpot AI scores an area for a potential new café in Yakkasaroy.")
    geography, scoring, sentiment = st.tabs(["Map evidence", "Suitability score", "Review sentiment"])

    with geography:
        st.subheader("Where candidate points come from")
        st.write(
            f"The district is sampled with a {DEFAULT_GRID_M} m grid. The analysis keeps points inside the boundary, "
            f"outside mapped water or restricted areas, and within {DEFAULT_ACCESS_M} m of a qualifying street or path. "
            "Distances are measured in meters in UTM zone 42N. The saved OpenStreetMap extract also covers 1 km outside the district."
        )
        st.markdown(
            "- **Competition** counts nearby café groups. A nearer café contributes more to the competition penalty. "
            "Coffee retailers are tracked separately.\n"
            f"- **Facilities** counts mapped offices, universities, housing, and commercial objects within {DEFAULT_RADIUS_M} m.\n"
            "- **Transit** uses grouped bus access points and straight-line distance to the nearest mapped metro station.\n"
            "- **Pedestrian activity** is estimated from mapped path density. Pedestrian counts and walking routes remain unmeasured."
        )
        st.caption("Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).")

    with scoring:
        st.subheader("What moves the score")
        st.write(
            "Every component is scaled to 0–100 before weighting. Favorable geography includes denser pedestrian "
            "infrastructure, useful nearby facilities, accessible transit, and lighter competition."
        )
        labels = {
            "pedestrian": "Pedestrian infrastructure", "competition": "Competition opportunity",
            "accessibility": "Transit access", "facilities": "Nearby demand facilities", "market_gap": "Review-supported gap",
        }
        full_total = sum(DEFAULT_WEIGHTS.values())
        geographic_total = sum(GEOGRAPHIC_WEIGHTS.values())
        weights = [
            {
                "Component": label,
                "Geography-only weight": f"{GEOGRAPHIC_WEIGHTS[key] / geographic_total:.2%}" if key in GEOGRAPHIC_WEIGHTS else "Unavailable",
                "With review evidence": f"{DEFAULT_WEIGHTS[key] / full_total:.0%}",
            }
            for key, label in labels.items()
        ]
        st.dataframe(weights, width="stretch", hide_index=True)
        st.write(
            f"When the demand proxy falls below {DEMAND_FOR_FULL_SCORE:g} out of 100, the score is reduced in proportion to the demand. "
            "The proxy combines pedestrian infrastructure and nearby facilities. Missing geographic inputs reduce the score and the available-data indicator."
        )
        st.markdown(
            "**Shortlist stability.** The shortlist skips nearby points so users can compare distinct areas. "
            "Sensitivity checks change competition radius, weights, or grid spacing and look for alternative shortlisted "
            "points within 250 m. A stable area still needs a site visit to check access, premises, rent, and permits."
        )

    with sentiment:
        st.subheader("How reviews would affect the ranking")
        st.write(
            "The pretrained multilingual E5 encoder converts review text into vectors. A logistic regression model trained "
            "on those vectors estimates positive or negative sentiment. The café-level aggregator combines eligible predictions "
            "and accounts for review volume and duplicate groups."
        )
        st.write(
            f"A café needs at least {MIN_REVIEWS_FOR_COVERAGE} independent review groups. The market-gap estimate uses "
            "negative sentiment above 50%, scaled by the share of nearby cafés with sufficient review evidence."
        )
        st.info("The Yakkasaroy pilot currently uses geography alone. Eligible local review evidence is unavailable, so customer sentiment and complaints remain unmeasured.")
