import csv
import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from src.review_intake import (
    CONSENT_VERSION,
    MAX_REVIEW_CHARS,
    RETENTION_DAYS,
    ROOT,
    export_review_queue,
    intake_stats,
    load_pilot_cafes,
    submit_review,
    withdraw_review,
)


NOW = datetime(2026, 12, 7, 7, 0, tzinfo=timezone.utc)


@pytest.fixture
def intake(tmp_path):
    roster = tmp_path / "fixture_cafes.csv"
    roster.write_text(
        "cafe_id,name,address,latitude,longitude,verification_url\n"
        "fixture/1,Test café,Test address,41.28,69.26,https://example.org/fixture\n",
        encoding="utf-8",
    )
    return {
        "cafe_id": "fixture/1",
        "review_text": "  O‘zbekcha fikr. Кофе понравился!  ",
        "language": "mixed",
        "consent": True,
        "adult": True,
        "firsthand": True,
        "within_six_months": True,
        "visit_month": "2026-12",
        "db_path": tmp_path / "private" / "intake.sqlite3",
        "roster_path": roster,
        "now": NOW,
    }


def test_pilot_roster_returns_verified_branch_metadata(intake):
    [cafe] = load_pilot_cafes(intake["roster_path"])
    assert cafe["cafe_id"] == "fixture/1"
    assert cafe["latitude"] == 41.28 and cafe["longitude"] == 69.26
    assert cafe["verification_url"] == "https://example.org/fixture"


@pytest.mark.parametrize("field", ["consent", "adult", "firsthand", "within_six_months"])
def test_intake_requires_each_confirmation_without_opening_database(intake, field):
    with pytest.raises(ValueError, match="Consent and all three eligibility confirmations"):
        submit_review(**dict(intake, **{field: False}))
    assert not intake["db_path"].exists()


@pytest.mark.parametrize("fields", [
    {"cafe_id": "not-in-the-pilot"}, {"review_text": "   "}, {"review_text": "a" * (MAX_REVIEW_CHARS + 1)},
    {"language": "xyz"}, {"visit_month": "2026-05"}, {"visit_month": "2027-01"},
    {"visit_month": "2026-2"}, {"now": datetime(2026, 12, 7)},
])
def test_intake_rejects_invalid_branch_text_language_month_and_clock(intake, fields):
    with pytest.raises(ValueError):
        submit_review(**dict(intake, **fields))
    assert not intake["db_path"].exists()


def test_visit_month_uses_the_pilot_timezone_and_may_be_unspecified(intake):
    utc_november = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)
    submit_review(**dict(intake, now=utc_november))
    submit_review(**dict(intake, now=utc_november, visit_month=None))
    submit_review(**dict(intake, now=utc_november, visit_month="2026-06"))
    assert intake_stats(db_path=intake["db_path"], now=utc_november) == {"active_submissions": 3}


def test_only_digests_are_stored_and_status_exposes_only_a_count(intake):
    db_path = intake["db_path"]
    assert intake_stats(db_path=db_path, now=NOW) == {"active_submissions": 0}
    assert not db_path.exists()

    code = submit_review(**intake)
    another = submit_review(**intake)
    assert code != another
    assert len(code) == len(another) == 32
    with closing(sqlite3.connect(db_path)) as connection:
        rows = connection.execute(
            "SELECT review_id, withdrawal_digest, review_text, consent_version FROM submissions"
        ).fetchall()

    assert len({row[0] for row in rows}) == 2
    assert all(row[0] not in (code, another) for row in rows)
    assert {row[1] for row in rows} == {hashlib.sha256(value.encode("ascii")).hexdigest() for value in (code, another)}
    assert all(row[2] == intake["review_text"].strip() and row[3] == CONSENT_VERSION for row in rows)
    assert code.encode("ascii") not in db_path.read_bytes()
    assert intake_stats(db_path=db_path, now=NOW) == {"active_submissions": 2}


def test_withdrawal_is_exact_and_deletes_the_active_response(intake):
    code = submit_review(**intake)
    arguments = {"db_path": intake["db_path"], "now": NOW}
    changed = ("A" if code[0] != "A" else "B") + code[1:]
    assert not withdraw_review(changed, **arguments)
    assert not withdraw_review(code + " ", **arguments)
    assert intake_stats(**arguments) == {"active_submissions": 1}
    assert withdraw_review(code, **arguments)
    assert not withdraw_review(code, **arguments)
    assert intake_stats(**arguments) == {"active_submissions": 0}


def test_expiry_deletes_old_responses_at_ninety_days(intake):
    old = submit_review(**intake)
    recent = submit_review(**dict(intake, now=NOW + timedelta(days=1)))
    expiry = NOW + timedelta(days=RETENTION_DAYS)
    assert intake_stats(db_path=intake["db_path"], now=expiry - timedelta(microseconds=1)) == {"active_submissions": 2}
    assert intake_stats(db_path=intake["db_path"], now=expiry) == {"active_submissions": 1}
    assert not withdraw_review(old, db_path=intake["db_path"], now=expiry)
    assert withdraw_review(recent, db_path=intake["db_path"], now=expiry)


def test_private_export_preserves_template_schema_and_omits_codes(intake, tmp_path):
    code = submit_review(**intake)
    output = tmp_path / "private-queue.csv"
    assert export_review_queue(output, db_path=intake["db_path"], now=NOW) == 1
    with (ROOT / "data" / "templates" / "reviews_template.csv").open(encoding="utf-8", newline="") as source:
        template_header = next(csv.reader(source))
    with output.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        assert reader.fieldnames == template_header
        [row] = list(reader)
    assert row["review_text"] == intake["review_text"].strip()
    assert row["source"] == "consented_survey"
    assert all(row[field] == "" for field in ("rating", "sentiment_label", "label_source", "duplicate_group_id"))
    assert code not in output.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        export_review_queue(output, db_path=intake["db_path"], now=NOW)
    assert export_review_queue(tmp_path / "after-expiry.csv", db_path=intake["db_path"], now=NOW + timedelta(days=RETENTION_DAYS)) == 0
