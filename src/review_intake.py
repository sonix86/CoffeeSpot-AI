"""Collect and withdraw consented café responses on the operator's computer."""

import argparse
import csv
import hashlib
import os
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from .review_data import clean_review_text


ROOT = Path(__file__).resolve().parents[1]
PRIVATE_DIR = ROOT / "data" / "private"
DEFAULT_DB = PRIVATE_DIR / "review_intake.sqlite3"
DEFAULT_EXPORT = PRIVATE_DIR / "review_queue.csv"
DEFAULT_ROSTER = ROOT / "data" / "templates" / "pilot_cafes.csv"
RETENTION_DAYS = 90
MAX_REVIEW_CHARS = 2_000
CONSENT_VERSION = "coffee-review-pilot-v1"
LANGUAGES = ("uz-Latn", "uz-Cyrl", "ru", "en", "mixed", "other", "und")
ROSTER_FIELDS = ("cafe_id", "name", "address", "latitude", "longitude", "verification_url")
QUEUE_FIELDS = (
    "review_id", "cafe_id", "review_text", "language", "rating", "sentiment_label",
    "label_source", "visit_month", "source", "duplicate_group_id",
)
_PILOT_TIMEZONE = timezone(timedelta(hours=5), "Tashkent")
_MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")
_CODE = re.compile(r"[A-Za-z0-9_-]{32}")
_SCHEMA = """
    CREATE TABLE IF NOT EXISTS submissions (
        review_id TEXT PRIMARY KEY,
        cafe_id TEXT NOT NULL,
        review_text TEXT NOT NULL,
        language TEXT NOT NULL,
        visit_month TEXT,
        consent_version TEXT NOT NULL,
        submitted_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        withdrawal_digest TEXT NOT NULL UNIQUE
    )
"""


def load_pilot_cafes(path: str | Path = DEFAULT_ROSTER) -> list[dict]:
    """Read the verified branches eligible for collection."""
    cafes, seen = [], set()
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        fields = reader.fieldnames or ()
        if not set(ROSTER_FIELDS).issubset(fields) or len(fields) != len(set(fields)):
            raise ValueError("The pilot café roster needs all required columns with unique names")
        for row in reader:
            if None in row or any(not (row[field] or "").strip() for field in ROSTER_FIELDS):
                raise ValueError(f"Pilot café roster row {reader.line_num} has a missing or unexpected value")
            cafe = {field: row[field].strip() for field in ROSTER_FIELDS}
            if cafe["cafe_id"] in seen:
                raise ValueError(f"Pilot café roster row {reader.line_num} repeats a café ID")
            seen.add(cafe["cafe_id"])
            try:
                latitude, longitude = float(cafe["latitude"]), float(cafe["longitude"])
            except ValueError as error:
                raise ValueError(f"Pilot café roster row {reader.line_num} has invalid coordinates") from error
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError(f"Pilot café roster row {reader.line_num} has invalid coordinates")
            url = urlsplit(cafe["verification_url"])
            if url.scheme != "https" or not url.hostname:
                raise ValueError(f"Pilot café roster row {reader.line_num} needs an HTTPS verification link")
            cafes.append(dict(cafe, latitude=latitude, longitude=longitude))
    return cafes


def _current_time(now):
    if now is None:
        return datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("The intake clock must be a timezone-aware datetime")
    return now.astimezone(timezone.utc)


def _timestamp(value):
    return value.isoformat(timespec="microseconds")


def _visit_month(value, now):
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not _MONTH.fullmatch(value):
        raise ValueError("Enter the visit month in YYYY-MM format or leave it blank")
    year, month = map(int, value.split("-"))
    local = now.astimezone(_PILOT_TIMEZONE)
    months_ago = 12 * (local.year - year) + local.month - month
    if year < 1 or not 0 <= months_ago <= 6:
        raise ValueError("Choose a visit month within the last six months")
    return value


def _create_private_file(path):
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    return os.fdopen(descriptor, "w", encoding="utf-8", newline="")


@contextmanager
def _active_database(db_path, now, *, create=False):
    path = Path(db_path)
    if create:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            with _create_private_file(path):
                pass
        except FileExistsError:
            pass
    elif not path.exists():
        yield None
        return

    uri = f"{path.resolve().as_uri()}?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as connection, connection:
        connection.execute("PRAGMA secure_delete = ON")
        connection.execute(_SCHEMA)
        connection.execute("DELETE FROM submissions WHERE expires_at <= ?", (_timestamp(now),))
        yield connection


def _digest(code):
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def submit_review(
    *, cafe_id: str, review_text: str, language: str, consent: bool, adult: bool,
    firsthand: bool, within_six_months: bool, visit_month: str | None = None,
    db_path: str | Path = DEFAULT_DB, roster_path: str | Path = DEFAULT_ROSTER,
    now: datetime | None = None,
) -> str:
    """Store a consented response and return its secret withdrawal code once."""
    if not all(value is True for value in (consent, adult, firsthand, within_six_months)):
        raise ValueError("Consent and all three eligibility confirmations are required")
    if not isinstance(review_text, str):
        raise ValueError("Enter feedback in your own words")
    text = clean_review_text(review_text)
    if not text or len(text) > MAX_REVIEW_CHARS or "\x00" in text:
        raise ValueError(f"Enter original feedback of 1 to {MAX_REVIEW_CHARS:,} characters")
    if language not in LANGUAGES:
        raise ValueError("Choose a supported review language")
    now = _current_time(now)
    visit_month = _visit_month(visit_month, now)
    if not isinstance(cafe_id, str) or cafe_id not in {cafe["cafe_id"] for cafe in load_pilot_cafes(roster_path)}:
        raise ValueError("Choose one of the verified pilot café branches")

    code = secrets.token_urlsafe(24)
    expires_at = now + timedelta(days=RETENTION_DAYS)
    with _active_database(db_path, now, create=True) as connection:
        connection.execute(
            """INSERT INTO submissions (
                review_id, cafe_id, review_text, language, visit_month, consent_version,
                submitted_at, expires_at, withdrawal_digest
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (uuid4().hex, cafe_id, text, language, visit_month, CONSENT_VERSION,
             _timestamp(now), _timestamp(expires_at), _digest(code)),
        )
    return code


def withdraw_review(code: str, *, db_path: str | Path = DEFAULT_DB, now: datetime | None = None) -> bool:
    """Remove an active response using its exact case-sensitive secret code."""
    with _active_database(db_path, _current_time(now)) as connection:
        if connection is None or not isinstance(code, str) or not _CODE.fullmatch(code):
            return False
        cursor = connection.execute("DELETE FROM submissions WHERE withdrawal_digest = ?", (_digest(code),))
        return cursor.rowcount == 1


def intake_stats(*, db_path: str | Path = DEFAULT_DB, now: datetime | None = None) -> dict:
    """Return the active submission count without participant metadata."""
    with _active_database(db_path, _current_time(now)) as connection:
        count = 0 if connection is None else connection.execute("SELECT COUNT(*) FROM submissions").fetchone()[0]
    return {"active_submissions": count}


def export_review_queue(
    path: str | Path = DEFAULT_EXPORT, *, db_path: str | Path = DEFAULT_DB, now: datetime | None = None,
) -> int:
    """Create a private CSV snapshot for operator redaction and manual labeling."""
    path = Path(path)
    if path.resolve() == Path(db_path).resolve():
        raise ValueError("The CSV destination must differ from the intake database")
    with _active_database(db_path, _current_time(now)) as connection:
        if connection is None:
            rows = []
        else:
            rows = connection.execute(
                """SELECT review_id, cafe_id, review_text, language, visit_month
                   FROM submissions ORDER BY submitted_at, review_id"""
            ).fetchall()

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stream = _create_private_file(path)
    try:
        with stream:
            writer = csv.DictWriter(stream, fieldnames=QUEUE_FIELDS)
            writer.writeheader()
            for record in rows:
                writer.writerow(dict(
                    zip(("review_id", "cafe_id", "review_text", "language", "visit_month"), record),
                    source="consented_survey",
                ))
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true", help="Show the number of active responses")
    action.add_argument("--export", nargs="?", type=Path, const=DEFAULT_EXPORT,
                        help="Write a private review queue at a new CSV path")
    parser.add_argument("--database", type=Path, default=DEFAULT_DB, help="Private intake database")
    args = parser.parse_args()
    try:
        if args.status:
            count = intake_stats(db_path=args.database)["active_submissions"]
            print(f"Active consented submissions: {count}")
        else:
            count = export_review_queue(args.export, db_path=args.database)
            print(f"Wrote {count} active responses to a private review queue.")
    except FileExistsError:
        parser.exit(1, "The CSV destination exists. Choose a new private file.\n")
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
