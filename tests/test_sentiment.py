import csv
import json

import joblib
import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from src.sentiment import KEYWORD_FIELDS, PREDICTION_FIELDS, predict
from src.train import ARTIFACT_VERSION, classifiers, measure, train, train_best


def test_validation_words_never_enter_fitted_vocabulary():
    models = classifiers("tfidf", seed=42)
    word_settings = [(params, model) for params, model in models if params["analyzer"] == "word"]
    estimator, _, _, results = train_best(
        word_settings,
        ["good drinks", "nice coffee", "bad drinks", "terrible coffee"],
        ["positive", "positive", "negative", "negative"],
        ["good validationword", "bad validationword"],
        ["positive", "negative"],
    )
    assert "validationword" not in estimator.named_steps["tfidfvectorizer"].vocabulary_
    assert len(results) == 4


def test_metric_class_axis_is_negative_then_positive():
    result = measure(["negative", "negative", "positive"], ["negative", "positive", "positive"])
    assert result["confusion_matrix"] == [[1, 1], [0, 1]]
    assert result["by_class"]["negative"]["recall"] == 0.5
    assert result["by_class"]["positive"]["recall"] == 1.0


def test_training_rejects_output_path_that_would_overwrite_input(tmp_path):
    source = tmp_path / "reviews.csv"
    source.write_text("source data", encoding="utf-8")
    with pytest.raises(ValueError, match="distinct paths"):
        train(source, "Test dataset", "external_pilot", tmp_path, source, tmp_path / "chart.png")
    assert source.read_text(encoding="utf-8") == "source data"


def test_prediction_csv_is_text_only_and_carries_scope(tmp_path):
    texts = ["good tea", "good coffee", "terrible tea", "terrible coffee"]
    vectorizer = TfidfVectorizer().fit(texts)
    classifier = LogisticRegression().fit(vectorizer.transform(texts), ["positive"] * 2 + ["negative"] * 2)
    artifact = tmp_path / "sentiment.joblib"
    joblib.dump({
        "artifact_version": ARTIFACT_VERSION, "model_id": "tfidf", "scope": "external_pilot",
        "model": make_pipeline(vectorizer, classifier),
    }, artifact)
    source = tmp_path / "reviews.csv"
    source.write_text(
        "review_id,cafe_id,review_text,rating,duplicate_group_id\n"
        "a,cafe,good coffee,1,annotated\nb,cafe,GOOD COFFEE,5,\n",
        encoding="utf-8",
    )
    destination = tmp_path / "predictions.csv"
    assert predict(artifact, source, destination) == 2
    with destination.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        assert tuple(reader.fieldnames) == PREDICTION_FIELDS
        first, second = list(reader)
    assert first["duplicate_group_id"] == second["duplicate_group_id"]
    assert first["predicted_sentiment"] == second["predicted_sentiment"] == "positive"
    assert first["positive_probability"] == second["positive_probability"]
    assert first["model_scope"] == second["model_scope"] == "external_pilot"
    assert np.isclose(float(first["positive_probability"]) + float(first["negative_probability"]), 1)


def test_optional_keyword_columns_preserve_the_model_outputs(tmp_path):
    texts = ["good tea", "good coffee", "terrible tea", "terrible coffee"]
    estimator = make_pipeline(TfidfVectorizer(), LogisticRegression())
    estimator.fit(texts, ["positive"] * 2 + ["negative"] * 2)
    artifact = tmp_path / "sentiment.joblib"
    joblib.dump({
        "artifact_version": ARTIFACT_VERSION, "model_id": "tfidf", "scope": "external_pilot", "model": estimator,
    }, artifact)
    source = tmp_path / "reviews.csv"
    source.write_text("review_id,review_text\na,I don't like this coffee.\nb,Not bad.\n", encoding="utf-8")
    normal, annotated = tmp_path / "normal.csv", tmp_path / "annotated.csv"
    predict(artifact, source, normal)
    predict(artifact, source, annotated, keyword_check=True)
    with normal.open(newline="", encoding="utf-8") as stream:
        unchanged = list(csv.DictReader(stream))
    with annotated.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        assert tuple(reader.fieldnames) == PREDICTION_FIELDS + KEYWORD_FIELDS
        rows = list(reader)
    assert [{field: row[field] for field in PREDICTION_FIELDS} for row in rows] == unchanged
    assert [row["keyword_signal"] for row in rows] == ["negative_cue", "positive_cue"]
    assert all(json.loads(row["keyword_matches"]) for row in rows)
