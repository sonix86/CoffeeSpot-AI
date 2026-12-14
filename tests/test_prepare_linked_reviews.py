"""Synthetic source fixtures test linkage preparation without the private corpus."""

import csv
import json

import pytest

from scripts import prepare_linked_cafe_reviews as preparation
from src.review_linkage import read_linkage_manifest


@pytest.fixture
def source_fixture(tmp_path, monkeypatch):
    rows = {"r1": {"business_name": "Test Cafe", "text": "A synthetic test review.", "user_rating": 1}}
    monkeypatch.setattr(preparation, "load_source", lambda _: rows)
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "cafes.csv").write_text("cafe_id,name,category\nnode/1,Test Cafe,cafe\n", encoding="utf-8")
    monkeypatch.setattr(preparation, "district_snapshot", lambda _: snapshot)
    decisions = {
        "checked_at": "2026-12-12", "source": "synthetic_test_fixture", "license": "test_permission",
        "source_release_url": "https://example.invalid/release",
        "approved": [{
            "business_name": "Test Cafe", "review_ids": ["r1"], "cafe_id": "node/1", "district": "test",
            "linkage_method": "source_branch_identifier", "evidence_url": "https://example.invalid/branch",
            "linkage_note": "Synthetic fixture; never used as project evidence.",
        }], "excluded": [],
    }
    path = tmp_path / "decisions.json"
    path.write_text(json.dumps(decisions), encoding="utf-8")
    return tmp_path, rows, decisions, path


def test_preparation_keeps_text_and_excludes_rating_inputs(source_fixture):
    root, _, _, decisions = source_fixture
    output = root / "prepared"
    report = preparation.prepare(root / "unused.json", decisions, output)
    assert report["approved_reviews"] == 1
    with (output / "reviews.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == ["review_id", "cafe_id", "review_text"]
        (review,) = reader
    manifest = read_linkage_manifest(output / "linkage.csv")
    assert manifest.provenance_for(review["review_id"], review["cafe_id"], text=review["review_text"])
    with pytest.raises(FileExistsError):
        preparation.prepare(root / "unused.json", decisions, output)


def test_preparation_rejects_source_brand_mismatch(source_fixture):
    root, rows, _, path = source_fixture
    rows["r1"]["business_name"] = "A different brand"
    with pytest.raises(ValueError, match="Source business differs"):
        preparation.prepare(root / "unused.json", path, root / "prepared")
    assert not (root / "prepared").exists()


def test_preparation_rejects_an_unmapped_branch(source_fixture):
    root, _, decisions, path = source_fixture
    decisions["approved"][0]["cafe_id"] = "node/999"
    path.write_text(json.dumps(decisions), encoding="utf-8")
    with pytest.raises(ValueError, match="absent from its cafe allowlist"):
        preparation.prepare(root / "unused.json", path, root / "prepared")


def test_preparation_checks_repeated_source_ids_and_exclusion_counts(source_fixture):
    root, _, decisions, path = source_fixture
    decisions["approved"][0]["review_ids"] = ["r1", "r1"]
    path.write_text(json.dumps(decisions), encoding="utf-8")
    with pytest.raises(ValueError, match="Repeated source ID"):
        preparation.prepare(root / "unused.json", path, root / "repeated")
    decisions["approved"][0]["review_ids"] = ["r1"]
    decisions["excluded"] = [{"business_name": "Not present", "expected_reviews": 1, "reason": "test"}]
    path.write_text(json.dumps(decisions), encoding="utf-8")
    with pytest.raises(ValueError, match="Source count changed"):
        preparation.prepare(root / "unused.json", path, root / "changed")


def test_preparation_preserves_each_branch_evidence_check_date(source_fixture):
    root, _, decisions, path = source_fixture
    decisions["checked_at"] = "2026-12-13"
    decisions["approved"][0]["checked_at"] = "2026-12-12"
    path.write_text(json.dumps(decisions), encoding="utf-8")
    output = root / "dated"
    preparation.prepare(root / "unused.json", path, output)
    manifest = read_linkage_manifest(output / "linkage.csv")
    assert manifest.records["sharh-v4-r1"]["checked_at"] == "2026-12-12"


def test_pending_and_promotional_texts_cannot_enter_approved_inference(source_fixture):
    root, rows, decisions, path = source_fixture
    rows.update({
        "p1": {"business_name": "Pending Cafe", "text": "Synthetic pending customer text."},
        "p2": {"business_name": "Pending Cafe", "text": "Synthetic business advertisement."},
    })
    decisions["excluded"] = [{
        "business_name": "Pending Cafe", "expected_reviews": 2, "reason": "Unverified branch.",
        "candidate_cafe_id": "node/999", "pending_review_ids": ["p1"],
        "rejected_review_ids": {"p2": "Promotional copy."},
    }]
    path.write_text(json.dumps(decisions), encoding="utf-8")
    output = root / "queues"
    report = preparation.prepare(root / "unused.json", path, output)
    assert report["approved_reviews"] == 1
    assert report["pending_review_count"] == 1
    assert report["rejected_non_review_count"] == 1
    with (output / "reviews.csv").open(encoding="utf-8", newline="") as stream:
        assert [row["review_id"] for row in csv.DictReader(stream)] == ["sharh-v4-r1"]
    with (output / "pending_reviews.csv").open(encoding="utf-8", newline="") as stream:
        (pending,) = list(csv.DictReader(stream))
    assert "cafe_id" not in pending
    assert pending["linkage_status"] == "pending"
    assert pending["candidate_cafe_id"] == "node/999"
    assert "sharh-v4-p1" not in read_linkage_manifest(output / "linkage.csv").records


def test_partially_approved_business_is_counted_once(source_fixture):
    root, rows, decisions, path = source_fixture
    rows["ad"] = {"business_name": "Test Cafe", "text": "Synthetic business invitation."}
    decisions["excluded"] = [{
        "business_name": "Test Cafe", "expected_reviews": 2,
        "reason": "The other record is promotional.", "rejected_review_ids": {"ad": "Promotional copy."},
    }]
    path.write_text(json.dumps(decisions), encoding="utf-8")
    report = preparation.prepare(root / "unused.json", path, root / "partial")
    assert report["approved_reviews"] == 1
    assert report["reviewed_cafe_like_records"] == 2
    assert report["excluded"][0]["review_count"] == 1
    assert report["excluded"][0]["source_review_count"] == 2
