"""Prepare private branch-linked inference inputs from the pinned academic source."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from scripts.train_sharh_uzbek import load_source
from src.cafe_sentiment import read_cafe_ids
from src.dashboard_data import district_snapshot
from src.qualified_cafes import approved_cafe_rows
from src.review_data import clean_review_text
from src.review_linkage import LINKAGE_COLUMNS, read_linkage_manifest, review_text_sha256


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data/private/sharh/zenodo_v4_full.json"
DEFAULT_DECISIONS = ROOT / "config/sharh_branch_links.json"
DEFAULT_OUTPUT = ROOT / "data/private/linked_cafe_reviews"


def prepare(source, decisions_path, output):
    """Require reviewed decisions, exact source IDs and real mapped branch IDs."""
    records = load_source(source)
    decisions = json.loads(decisions_path.read_text(encoding="utf-8"))
    counts = Counter(row["business_name"] for row in records.values())
    inputs, links, cafes = [], [], {}
    accepted_ids = set()
    for approval in decisions["approved"]:
        name, cafe_id = approval["business_name"], approval["cafe_id"]
        snapshot = district_snapshot(approval["district"])
        cafe_file = snapshot / "cafes.csv"
        if cafe_id not in read_cafe_ids(cafe_file):
            qualified = next((
                row for row in approved_cafe_rows(snapshot)
                if row["cafe_id"] == cafe_id and row["category"] != "coffee_retail"
            ), None)
            if qualified is None:
                raise ValueError(f"Approved branch {cafe_id} is absent from its cafe allowlist")
            cafes[cafe_id] = qualified
        else:
            with cafe_file.open(encoding="utf-8-sig", newline="") as stream:
                for cafe in csv.DictReader(stream):
                    if cafe["cafe_id"] == cafe_id:
                        cafes[cafe_id] = cafe
        source_ids = set(approval["review_ids"])
        if len(source_ids) != len(approval["review_ids"]):
            raise ValueError(f"Repeated source ID in approval for {name}")
        for identifier in approval["review_ids"]:
            if identifier in accepted_ids or identifier not in records:
                raise ValueError(f"Missing or repeated approved source ID {identifier}")
            accepted_ids.add(identifier)
            row = records[identifier]
            if row["business_name"] != name:
                raise ValueError(f"Source business differs from approved name for {identifier}")
            text = clean_review_text(row["text"])
            if not text:
                raise ValueError(f"Empty approved source text for {identifier}")
            review_id = f"sharh-v4-{identifier}"
            inputs.append({"review_id": review_id, "cafe_id": cafe_id, "review_text": text})
            links.append({
                "review_id": review_id, "cafe_id": cafe_id,
                "review_text_sha256": review_text_sha256(text),
                "source": decisions["source"], "license": decisions["license"],
                "source_release_url": decisions["source_release_url"],
                "linkage_status": "confirmed_branch", "linkage_method": approval["linkage_method"],
                "evidence_url": approval["evidence_url"], "checked_at": approval.get("checked_at", decisions["checked_at"]),
                "linkage_note": approval["linkage_note"],
            })
    if not inputs:
        raise ValueError("There are no confirmed branch-linked reviews")
    rejected, pending_inputs, rejected_inputs = [], [], []
    decided_ids = set(accepted_ids)
    accepted_by_business = Counter(records[identifier]["business_name"] for identifier in accepted_ids)
    for exclusion in decisions["excluded"]:
        actual = counts[exclusion["business_name"]]
        if actual != exclusion["expected_reviews"]:
            raise ValueError(f"Source count changed for {exclusion['business_name']}")
        unapproved_count = actual - accepted_by_business[exclusion["business_name"]]
        if unapproved_count < 0:
            raise ValueError("Approved review count exceeds its source business count")
        rejected.append({
            "business_name": exclusion["business_name"], "review_count": unapproved_count,
            "source_review_count": actual, "reason": exclusion["reason"],
        })
        pending = exclusion.get("pending_review_ids", [])
        non_reviews = exclusion.get("rejected_review_ids", {})
        for identifier, status, reason in [
            *((identifier, "pending", exclusion["reason"]) for identifier in pending),
            *((identifier, "rejected", reason) for identifier, reason in non_reviews.items()),
        ]:
            row = records.get(identifier)
            if identifier in decided_ids or row is None or row["business_name"] != exclusion["business_name"]:
                raise ValueError(f"Invalid or repeated pending/rejected source ID {identifier}")
            decided_ids.add(identifier)
            item = {
                "review_id": f"sharh-v4-{identifier}", "review_text": clean_review_text(row["text"]),
                "business_name": row["business_name"], "linkage_status": status, "reason": reason,
                "candidate_cafe_id": exclusion.get("candidate_cafe_id", ""),
                "source": decisions["source"], "license": decisions["license"],
                "source_release_url": decisions["source_release_url"],
            }
            (pending_inputs if status == "pending" else rejected_inputs).append(item)
    if output.exists():
        raise FileExistsError(f"Choose a new output directory; preserving existing files in {output}")
    output.mkdir(parents=True)
    files = [
        ("reviews.csv", ("review_id", "cafe_id", "review_text"), inputs),
        ("linkage.csv", (*LINKAGE_COLUMNS, "linkage_note"), links),
        ("cafes.csv", tuple(next(iter(cafes.values()))), list(cafes.values())),
    ]
    for filename, rows in (("pending_reviews.csv", pending_inputs), ("rejected_reviews.csv", rejected_inputs)):
        if rows:
            files.append((filename, tuple(rows[0]), rows))
    for filename, fields, rows in files:
        with (output / filename).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    manifest = read_linkage_manifest(output / "linkage.csv")
    for row in inputs:
        manifest.provenance_for(row["review_id"], row["cafe_id"], text=row["review_text"])
    report = {
        "checked_at": decisions["checked_at"], "source_release_url": decisions["source_release_url"],
        "reviewed_cafe_like_records": len(inputs) + sum(row["review_count"] for row in rejected),
        "approved_reviews": len(inputs), "approved_branches": len(cafes),
        "pending_review_count": len(pending_inputs), "rejected_non_review_count": len(rejected_inputs),
        "linkage_manifest_sha256": manifest.sha256,
        "approval_methods": sorted({row["linkage_method"] for row in links}),
        "source_review_period": decisions.get("source_review_period"),
        "excluded": rejected,
        "limitation": "Linkage is not a sentiment label or an independent model evaluation. Corpus review dates are unavailable.",
    }
    (output / "preparation.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--decisions", type=Path, default=DEFAULT_DECISIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        report = prepare(args.source, args.decisions, args.output)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    print(f"Prepared {report['approved_reviews']} real reviews for {report['approved_branches']} verified branches; "
          f"{report['reviewed_cafe_like_records'] - report['approved_reviews']} records remain excluded.")
    print(f"Private files: {args.output}")


if __name__ == "__main__":
    main()
