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
        color=alt.Color("Sentiment:N", scale=alt.Scale(domain=CLASSES, range=["#b96b4e", "#35694c"]), legend=None),
    )
    labels = bars.mark_text(align="left", dx=8, fontSize=14).encode(text=alt.Text("Sentences:Q", format=",d"))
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
    grid = cells.mark_rect(cornerRadius=8, stroke="#ffffff", strokeWidth=6).encode(
        color=alt.condition("datum.Correct", alt.value("#e4eee7"), alt.value("#f8e7df")),
    )
    labels = cells.mark_text(fontSize=24, fontWeight="bold", color="#173c2c").encode(text="Sentences:Q")
    st.altair_chart((grid + labels).properties(height=172).configure_view(stroke=None), width="stretch")


def render_model_evaluation(metrics_path: Path) -> None:
    st.title("Review model quality")
    st.write("See how well the model recognizes positive feedback and complaints.")
    try:
        report = json.loads(Path(metrics_path).read_text(encoding="utf-8"))
        model_results = {key: report["models"][key] for key in MODEL_NAMES}
        selected_key = report["selected_model"]
        selected = model_results[selected_key]
        partitions = report["partitions"]
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError):
        st.warning("The saved sentiment evaluation could not be loaded.")
        return
    benchmark, uzbek = st.tabs(["English benchmark", "Uzbek pilot"])
    with benchmark:
        st.caption(report["dataset"])
        if report.get("scope") == "external_pilot":
            st.info("These scores describe an external restaurant benchmark. Local café performance needs its own review sample.")
        with st.container(border=True, key="model-summary"):
            accuracy, tested, balanced = st.columns(3)
            accuracy.metric("Reviews classified correctly", f"{selected['test']['accuracy']:.0%}")
            tested.metric("Reviews in the test", f"{partitions['test']['rows']:,}")
            balanced.metric("Balanced F1 score", f"{selected['test']['macro_f1']:.3f}",
                            help="Macro F1 gives equal weight to recognizing positive and negative reviews. Higher is better.")
        st.subheader("Compare models")
        comparison = [
            {
                "Model": MODEL_NAMES[key],
                "Correct predictions": result["test"]["accuracy"],
                "Balanced F1": result["test"]["macro_f1"],
                "Validation F1": result["validation_macro_f1"],
            }
            for key, result in model_results.items()
        ]
        st.dataframe(comparison, width="stretch", hide_index=True, column_config={
            "Correct predictions": st.column_config.NumberColumn(format="percent"),
            "Balanced F1": st.column_config.NumberColumn(format="%.3f"),
            "Validation F1": st.column_config.NumberColumn(format="%.3f"),
        })
        st.caption(f"Validation results selected {MODEL_NAMES[selected_key]} for the final test.")

        with st.expander("Explore model mistakes"):
            variants = tuple(model_results)
            model_key = st.selectbox("Choose a model", variants, index=variants.index(selected_key), format_func=MODEL_NAMES.__getitem__)
            test = model_results[model_key]["test"]
            matrix = test["confusion_matrix"]
            st.write(f"{matrix[0][1]:,} complaints were classified as positive. {matrix[1][0]:,} positive reviews were classified as negative.")
            counts, breakdown = st.columns(2)
            with counts:
                st.caption("Actual labels and model answers")
                _confusion_chart(matrix)
            with breakdown:
                st.caption("Results for each sentiment")
                class_results = []
                for label in CLASSES:
                    metrics = test["by_class"][label.lower()]
                    class_results.append({
                        "Sentiment": label, "Precision": metrics["precision"], "Recall": metrics["recall"], "F1": metrics["f1-score"],
                    })
                st.dataframe(class_results, width="stretch", hide_index=True, column_config={
                    field: st.column_config.NumberColumn(format="%.3f") for field in ("Precision", "Recall", "F1")
                })
            if report.get("data_sha256") == UCI_BENCHMARK_SHA256 and model_key == "e5":
                st.write(
                    "Reviewed errors included a positive idiom, a food contamination complaint with little explicit sentiment, "
                    "and a reviewer saying they would never return."
                )

        with st.expander("Dataset, sources and test setup"):
            distribution, splits = st.columns(2)
            with distribution:
                st.caption(f"Labels across {report['rows']:,} sentences")
                _class_chart(report["class_counts"])
            with splits:
                split_rows = [
                    {"Split": label, "Sentences": partitions[key]["rows"],
                     **{name: partitions[key]["class_counts"][name.lower()] for name in CLASSES}}
                    for key, label in PARTITIONS.items()
                ]
                st.dataframe(split_rows, width="stretch", hide_index=True)
            st.write(
                f"All models use the same splits and seed {report['seed']}. Each of the "
                f"{report['duplicate_groups']:,} normalized duplicate groups stays together. The classifier receives review text."
            )
            if report.get("data_sha256") == UCI_BENCHMARK_SHA256:
                st.caption(
                    "The source supplies manually labeled English sentences with clear polarity. Venue identifiers were unavailable. "
                    "[UCI dataset and license](https://doi.org/10.24432/C57604) · "
                    "[Multilingual E5 model card](https://huggingface.co/intfloat/multilingual-e5-small)"
                )
    with uzbek:
        _render_uzbek_pilot(Path(metrics_path).with_name("uzbek_sentiment_evaluation.json"))


def _render_uzbek_pilot(path):
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        datasets = {item["dataset"]: item for item in report["datasets"]}
        held_out = datasets["uzbek_holdout"]
        adapted = held_out["models"]["adapted"]
        original = datasets["original_complaints"]
        matrix = adapted["confusion_matrix"]
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError):
        st.info("The Uzbek pilot evaluation is not available in this snapshot.")
        return
    st.subheader("Uzbek review check")
    st.write(f"Tested on {held_out['binary_rows']} original reviews from {held_out['binary_businesses']} food-service businesses excluded from training.")
    negative_count = held_out["rows_by_label"]["negative"]
    positive_count = held_out["rows_by_label"]["positive"]
    with st.container(border=True, key="uzbek-summary"):
        complaints, praise, balanced = st.columns(3)
        complaints.metric("Complaints recognized", f"{matrix[0][0]} / {negative_count}")
        praise.metric("Positive reviews recognized", f"{matrix[1][1]} / {positive_count}")
        balanced.metric("Balanced F1 score", f"{adapted['macro_f1']:.3f}")
    st.write(
        "Both versions achieved the same results on this test. "
        f"The original complaint sample improved from {original['models']['baseline']['confusion_matrix'][0][0]} "
        f"to {original['models']['adapted']['confusion_matrix'][0][0]} detected complaints out of "
        f"{original['rows_by_label']['negative']}."
    )
    st.caption("This small, selected sample includes restaurants and other food-service businesses. More café reviews are needed to estimate performance across Tashkent.")
    with st.expander("Compare samples and review the labels"):
        sample_names = {"uzbek_holdout": "New Uzbek test", "original_complaints": "Original complaints",
                        "sharh_annotation_check": "Earlier café praise"}
        rows = []
        for key, label in sample_names.items():
            if key not in datasets:
                continue
            sample = datasets[key]
            before = sample["models"]["baseline"]["confusion_matrix"]
            after = sample["models"]["adapted"]["confusion_matrix"]
            rows.append({"Review sample": label, "Reviews scored": sample["binary_rows"],
                         "Baseline correct": before[0][0] + before[1][1],
                         "Adapted correct": after[0][0] + after[1][1]})
        st.dataframe(rows, width="stretch", hide_index=True)
        st.write(
            "Reviewers assigned overall sentiment from the complete texts before inference. "
            "Seven mixed reviews in the original complaint sample were excluded from binary scoring. "
            "The earlier café praise check uses the student's 11 definite positive labels."
        )
        st.write(
            "The adapted classifier was trained on the Sharh academic corpus using agreement between ratings and aspect annotations as weak labels. "
            "Evaluation businesses and normalized duplicate texts were excluded from training."
        )
        st.caption("[Sharh academic corpus and license](https://doi.org/10.5281/zenodo.24057870)")


def render_methodology() -> None:
    st.title("How recommendations work")
    st.write("Use the score to compare areas and decide which ones to visit.")
    with st.container(border=True, key="method-overview"):
        meaning, comparison, visit = st.columns(3)
        with meaning:
            st.markdown("**Read the score**")
            st.write("A higher score means stronger mapped conditions for a café.")
        with comparison:
            st.markdown("**Compare the surroundings**")
            st.write("Look at nearby cafés, public transport and places that may attract customers.")
        with visit:
            st.markdown("**Check the area in person**")
            st.write("Confirm pedestrian activity, suitable premises, rent and permits.")
    geography, scoring, sentiment = st.tabs(["Map data", "Score details", "Customer reviews"])

    with geography:
        st.subheader("What the map considers")
        st.dataframe([
            {"Factor": "Competition", "What is measured": "Nearby café groups, with a larger effect for closer cafés"},
            {"Factor": "Public transport", "What is measured": "Bus access points and distance to the nearest mapped metro station"},
            {"Factor": "Nearby activity", "What is measured": f"Offices, universities, housing and commercial objects within {DEFAULT_RADIUS_M} m"},
            {"Factor": "Walking environment", "What is measured": "Mapped pedestrian path density"},
        ], width="stretch", hide_index=True)
        st.caption("Pedestrian activity is estimated from map features. Measured footfall and walking routes are still unavailable.")
        st.subheader("How an area reaches the shortlist")
        st.write(
            f"The district is sampled with a {DEFAULT_GRID_M} m grid. The analysis keeps points inside the boundary, "
            f"outside mapped water or restricted areas, and within {DEFAULT_ACCESS_M} m of a qualifying street or path."
        )
        with st.expander("Map sources and distance measurements"):
            st.write(
                "Distances use meters in UTM zone 42N. Metro distance is a straight line. "
                "The saved OpenStreetMap extract includes 1 km outside the selected district so nearby places across its border can contribute. "
                "Coffee retailers are tracked separately from café groups."
            )
            st.caption("Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).")

    with scoring:
        st.subheader("What raises the score")
        st.write(
            "The score combines the walking environment, nearby activity, transport access and lower café competition. "
            "Each factor uses a 0–100 scale."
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
                "Map-based ranking": f"{GEOGRAPHIC_WEIGHTS[key] / geographic_total:.2%}" if key in GEOGRAPHIC_WEIGHTS else "Pending review data",
                "Ranking with reviews": f"{DEFAULT_WEIGHTS[key] / full_total:.0%}",
            }
            for key, label in labels.items()
        ]
        st.dataframe(weights, width="stretch", hide_index=True)
        with st.expander("Scoring rules and stability checks"):
            st.write(
                f"When estimated demand falls below {DEMAND_FOR_FULL_SCORE:g} out of 100, the score is reduced in proportion to demand. "
                "The estimate combines pedestrian infrastructure and nearby facilities. Missing geographic inputs reduce the score and the available-data indicator."
            )
            st.write(
                "The shortlist keeps areas apart so users can compare distinct locations. "
                "Sensitivity checks change the competition radius, weights or grid spacing and look for alternative shortlisted points within 250 m."
            )

    with sentiment:
        st.subheader("When customer feedback affects the score")
        st.info("Review-based scoring becomes available when enough eligible feedback is linked to nearby cafés. Each area shows its review coverage.")
        st.write(
            "The pretrained multilingual E5 encoder converts review text into vectors. A logistic regression model trained "
            "on those vectors estimates positive or negative sentiment. The café-level aggregator combines eligible predictions "
            "and accounts for review volume and duplicate groups."
        )
        st.write(
            f"A café needs at least {MIN_REVIEWS_FOR_COVERAGE} independent review groups. The market-gap estimate uses "
            "negative sentiment above 50%, scaled by the share of nearby cafés with sufficient review evidence."
        )
