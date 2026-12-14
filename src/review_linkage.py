"""Validate reviewed, text-specific links between real reviews and café branches."""

import csv
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import io
from pathlib import Path
import re
from types import MappingProxyType
from urllib.parse import urlsplit

from .review_data import clean_review_text


LINKAGE_COLUMNS = (
    "review_id", "cafe_id", "review_text_sha256", "source", "license", "source_release_url",
    "linkage_status", "linkage_method", "evidence_url", "checked_at",
)
LINKAGE_METHODS = frozenset({
    "source_branch_identifier", "review_branch_reference", "verified_single_location",
})
TARGET_PROVENANCE_FIELDS = (
    "review_scope", "linkage_manifest_sha256", "review_text_sha256", "linkage_status",
    "linkage_method", "review_source", "review_license", "source_release_url",
    "linkage_evidence_url", "linkage_checked_at",
)
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_UNVERIFIED = frozenset({"unknown", "pending", "unverified", "none", "n/a"})


def review_text_sha256(text):
    """Hash exactly the NFC-normalized, trimmed text supplied to the classifier."""
    return hashlib.sha256(clean_review_text(text).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class LinkageManifest:
    records: Mapping[str, Mapping[str, str]]
    sha256: str

    def provenance_for(self, review_id, cafe_id, *, text=None):
        record = self.records.get(review_id)
        if record is None:
            raise ValueError(f"Review {review_id} is absent from the reviewed linkage manifest")
        if record["cafe_id"] != cafe_id:
            raise ValueError(f"Review {review_id} does not match its approved café branch")
        if text is not None and review_text_sha256(text) != record["review_text_sha256"]:
            raise ValueError(f"Review {review_id} text differs from the approved text hash")
        return {
            "review_scope": "tashkent_cafe",
            "linkage_manifest_sha256": self.sha256,
            "review_text_sha256": record["review_text_sha256"],
            "linkage_status": record["linkage_status"],
            "linkage_method": record["linkage_method"],
            "review_source": record["source"],
            "review_license": record["license"],
            "source_release_url": record["source_release_url"],
            "linkage_evidence_url": record["evidence_url"],
            "linkage_checked_at": record["checked_at"],
        }


def _checked_url(value, context, field):
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        parsed.port
    except ValueError as error:
        raise ValueError(f"{context} has an invalid {field}") from error
    if (
        parsed.scheme not in {"https", "http"} or not hostname or parsed.username or parsed.password
        or any(character.isspace() for character in value)
    ):
        raise ValueError(f"{context} needs an absolute HTTP(S) {field} without credentials")


def read_linkage_manifest(path):
    """Read a manually reviewed manifest; extra evidence-note columns are allowed."""
    path = Path(path)
    payload = path.read_bytes()
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
    columns = reader.fieldnames or []
    if len(columns) != len(set(columns)):
        raise ValueError("The linkage manifest has repeated column names")
    if missing := set(LINKAGE_COLUMNS).difference(columns):
        raise ValueError(f"The linkage manifest is missing columns: {', '.join(sorted(missing))}")
    records = {}
    for row in reader:
        context = f"{path.name} row {reader.line_num}"
        if None in row or any(row.get(field) is None for field in columns):
            raise ValueError(f"{context} has an invalid number of fields")
        record = {field: row[field].strip() for field in LINKAGE_COLUMNS}
        if any(not value or value.casefold() in _UNVERIFIED for value in record.values()):
            raise ValueError(f"{context} requires non-empty, confirmed linkage metadata")
        review_id = record["review_id"]
        if review_id in records:
            raise ValueError(f"Repeated review_id in linkage manifest: {review_id}")
        if not _HASH.fullmatch(record["review_text_sha256"]):
            raise ValueError(f"{context} requires a lowercase SHA-256 review_text_sha256")
        if record["linkage_status"] != "confirmed_branch":
            raise ValueError(f"{context} requires confirmed_branch linkage; ambiguous branches are ineligible")
        if record["linkage_method"] not in LINKAGE_METHODS:
            raise ValueError(f"{context} has an unrecognized branch linkage_method")
        for field in ("source_release_url", "evidence_url"):
            _checked_url(record[field], context, field)
        checked_at = record["checked_at"]
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", checked_at):
                date.fromisoformat(checked_at)
            else:
                if not re.match(r"\d{4}-\d{2}-\d{2}T", checked_at):
                    raise ValueError("Use an ISO date or date-time")
                datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError(f"{context} requires an ISO checked_at date or date-time") from error
        records[review_id] = MappingProxyType(record)
    if not records:
        raise ValueError("The linkage manifest contains no confirmed review links")
    return LinkageManifest(MappingProxyType(records), hashlib.sha256(payload).hexdigest())


def validate_prediction_provenance(review_id, cafe_id, provenance, manifest):
    """Check exported target evidence against the separately supplied manifest."""
    expected = manifest.provenance_for(review_id, cafe_id)
    if any(provenance.get(field, "") != value for field, value in expected.items()):
        raise ValueError(f"Review {review_id} prediction provenance does not match the reviewed linkage manifest")
