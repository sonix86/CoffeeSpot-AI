import csv
import subprocess
import sys

import joblib
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from src.cafe_sentiment import read_predictions, summarize_cafes
from src.review_linkage import read_linkage_manifest, review_text_sha256
from src.sentiment import PREDICTION_FIELDS, predict
from src.train import ARTIFACT_VERSION


def write_csv(path, rows, fields=None):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def link(review_id="r1", text="good coffee", cafe_id="node/1", **changes):
    return {
        "review_id": review_id, "cafe_id": cafe_id, "review_text_sha256": review_text_sha256(text),
        "source": "Fixture source", "license": "CC BY-NC 4.0",
        "source_release_url": "https://example.org/release/1",
        "linkage_status": "confirmed_branch", "linkage_method": "source_branch_identifier",
        "evidence_url": "https://example.org/branches/1", "checked_at": "2026-12-12",
        **changes,
    }


@pytest.fixture
def artifact(tmp_path):
    model = make_pipeline(TfidfVectorizer(), LogisticRegression(random_state=42))
    model.fit(["good coffee", "good tea", "terrible coffee", "terrible tea"], ["positive"] * 2 + ["negative"] * 2)
    path = tmp_path / "external.joblib"
    joblib.dump({
        "artifact_version": ARTIFACT_VERSION, "model_id": "tfidf", "scope": "external_pilot", "model": model,
    }, path)
    return path


def test_text_hash_uses_classifier_cleaning():
    assert review_text_sha256("  cafe\u0301  ") == review_text_sha256("café")
    assert review_text_sha256("good coffee") != review_text_sha256("Good coffee")


@pytest.mark.parametrize("change", [
    {"linkage_status": "ambiguous"}, {"linkage_status": "unverified"},
    {"linkage_method": "same_brand"}, {"license": ""}, {"source": "unknown"},
    {"source_release_url": "not-a-url"}, {"evidence_url": "https://user:password@example.org"},
    {"checked_at": "12/12/2026"}, {"checked_at": "2026-99-99"}, {"review_text_sha256": "abc"},
])
def test_manifest_rejects_unconfirmed_or_incomplete_evidence(tmp_path, change):
    manifest = tmp_path / "links.csv"
    write_csv(manifest, [link(**change)])
    with pytest.raises(ValueError):
        read_linkage_manifest(manifest)


def test_manifest_rejects_repeated_review_ids_and_accepts_notes(tmp_path):
    manifest = tmp_path / "links.csv"
    write_csv(manifest, [link(), link()])
    with pytest.raises(ValueError, match="Repeated review_id"):
        read_linkage_manifest(manifest)
    write_csv(manifest, [{**link(), "linkage_note": "Fixture evidence, not a real review."}])
    assert read_linkage_manifest(manifest).records["r1"]["cafe_id"] == "node/1"


@pytest.mark.parametrize("review_id,cafe_id,text,error", [
    ("different", "node/1", "good coffee", "absent"),
    ("r1", "node/2", "good coffee", "approved café branch"),
    ("r1", "node/1", "terrible coffee", "text differs"),
])
def test_prediction_rejects_changed_id_branch_or_text(tmp_path, artifact, review_id, cafe_id, text, error):
    source, manifest, output = [tmp_path / name for name in ("reviews.csv", "links.csv", "out.csv")]
    write_csv(source, [{"review_id": review_id, "cafe_id": cafe_id, "review_text": text}])
    write_csv(manifest, [link()])
    with pytest.raises(ValueError, match=error):
        predict(artifact, source, output, linkage=manifest)
    assert not output.exists()


def test_verified_target_preserves_training_scope_and_model_predictions(tmp_path, artifact):
    source, manifest, linked, ordinary = [tmp_path / name for name in ("reviews.csv", "links.csv", "linked.csv", "plain.csv")]
    write_csv(source, [{"review_id": "r1", "cafe_id": "node/1", "review_text": "good coffee", "rating": 1}])
    write_csv(manifest, [link()])
    predict(artifact, source, ordinary)
    predict(artifact, source, linked, linkage=manifest)
    with ordinary.open(encoding="utf-8", newline="") as stream:
        (base,) = list(csv.DictReader(stream))
    with linked.open(encoding="utf-8", newline="") as stream:
        (scored,) = list(csv.DictReader(stream))
    assert {field: scored[field] for field in PREDICTION_FIELDS} == base
    assert scored["model_scope"] == joblib.load(artifact)["scope"] == "external_pilot"
    assert scored["review_scope"] == "tashkent_cafe"
    assert scored["review_text_sha256"] == review_text_sha256("good coffee")
    assert scored["linkage_manifest_sha256"] == read_linkage_manifest(manifest).sha256
    assert "review_text" not in scored and "rating" not in scored

    with pytest.raises(ValueError, match="reviewed linkage manifest"):
        summarize_cafes(read_predictions(linked), {"node/1"})
    summaries = summarize_cafes(read_predictions(linked), {"node/1", "node/2"}, linkage=read_linkage_manifest(manifest))
    observed, missing = summaries
    assert observed["review_count"] == observed["independent_review_count"] == 1
    assert observed["coverage"] == "limited"
    assert observed["review_scope"] == "tashkent_cafe"
    assert missing["coverage"] == "missing" and missing["review_scope"] == ""


def test_aggregation_rejects_bare_target_relabel_and_altered_evidence(tmp_path, artifact):
    source, manifest, output = [tmp_path / name for name in ("reviews.csv", "links.csv", "out.csv")]
    write_csv(source, [{"review_id": "r1", "cafe_id": "node/1", "review_text": "good coffee"}])
    write_csv(manifest, [link()])
    predict(artifact, source, output, linkage=manifest)
    with output.open(encoding="utf-8", newline="") as stream:
        (scored,) = list(csv.DictReader(stream))
    scored["linkage_evidence_url"] = "https://example.org/different-branch"
    write_csv(output, [scored])
    with pytest.raises(ValueError, match="provenance does not match"):
        summarize_cafes(read_predictions(output), {"node/1"}, linkage=read_linkage_manifest(manifest))
    with pytest.raises(ValueError, match="requires an approved café allowlist"):
        summarize_cafes(read_predictions(output), linkage=read_linkage_manifest(manifest))

    bare = {field: scored[field] for field in PREDICTION_FIELDS}
    bare["review_scope"] = "tashkent_cafe"
    write_csv(output, [bare])
    with pytest.raises(ValueError, match="reviewed linkage manifest"):
        summarize_cafes(read_predictions(output), {"node/1"})
    with pytest.raises(ValueError, match="provenance does not match"):
        summarize_cafes(read_predictions(output), {"node/1"}, linkage=read_linkage_manifest(manifest))


def test_prediction_cannot_overwrite_approved_manifest(tmp_path, artifact):
    source, manifest = tmp_path / "reviews.csv", tmp_path / "links.csv"
    write_csv(source, [{"review_id": "r1", "cafe_id": "node/1", "review_text": "good coffee"}])
    write_csv(manifest, [link()])
    before = manifest.read_bytes()
    with pytest.raises(ValueError, match="separate destination"):
        predict(artifact, source, manifest, linkage=manifest)
    assert manifest.read_bytes() == before


def test_verified_aggregation_still_rejects_repeated_predictions(tmp_path, artifact):
    source, manifest, output = [tmp_path / name for name in ("reviews.csv", "links.csv", "out.csv")]
    write_csv(source, [{"review_id": "r1", "cafe_id": "node/1", "review_text": "good coffee"}])
    write_csv(manifest, [link()])
    predict(artifact, source, output, linkage=manifest)
    (review,) = list(read_predictions(output))
    with pytest.raises(ValueError, match="Repeated review_id"):
        summarize_cafes([review, review], {"node/1"}, linkage=read_linkage_manifest(manifest))


def test_reviewed_cli_workflow_keeps_duplicate_groups_and_coverage_gate(tmp_path, artifact):
    source, manifest, predictions, cafes, output = [
        tmp_path / name for name in ("reviews.csv", "links.csv", "predictions.csv", "cafes.csv", "summary.csv")
    ]
    texts = ["good coffee", "GOOD COFFEE", "good tea", "terrible coffee", "terrible tea", "terrible latte"]
    reviews = [{"review_id": f"r{i}", "cafe_id": "node/1", "review_text": text} for i, text in enumerate(texts)]
    write_csv(source, reviews)
    write_csv(manifest, [link(row["review_id"], row["review_text"]) for row in reviews])
    write_csv(cafes, [{"cafe_id": "node/1", "category": "cafe"}])
    first = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "src.sentiment", str(artifact), str(source), str(predictions), "--linkage", str(manifest)],
        check=True, capture_output=True, encoding="utf-8",
    )
    assert "Scored 6 reviews" in first.stdout
    subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "src.cafe_sentiment", str(predictions), str(output), "--cafes", str(cafes), "--linkage", str(manifest)],
        check=True, capture_output=True, encoding="utf-8",
    )
    with output.open(encoding="utf-8", newline="") as stream:
        (summary,) = list(csv.DictReader(stream))
    assert summary["review_count"] == "6"
    assert summary["independent_review_count"] == "5"
    assert summary["coverage"] == "available"
    assert summary["review_scope"] == "tashkent_cafe"
    assert summary["linkage_manifest_sha256"] == read_linkage_manifest(manifest).sha256
