"""Prepare an unlabeled Tashkent café research queue from pinned Sharh v4 data."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import unicodedata
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data" / "private" / "sharh"
DEFAULT_SOURCE = PRIVATE / "zenodo_v4_source.jsonl"
DEFAULT_OUTPUT = PRIVATE / "tashkent_cafe_review_queue.csv"
RECORD_URL = "https://doi.org/10.5281/zenodo.24057870"
FILE_URL = "https://zenodo.org/records/24057870/files/uzbek_multi_domain_absa.jsonl?download=1"
RELEASE_MD5 = "066dc4fb3c50e9535de20b091ab9d474"
RELEASE_ROWS = 3608
VENUE_REFERENCES = {
    "FreshCa.fe": "https://www.goldenpages.uz/uz/company/?Id=91523",
    "Pie Republic": "https://www.investinvisions.com/wp-content/uploads/2025/02/IIV_Broschuere_Follow-the-Impact_DE_2025.pdf#page=14",
    "Arrows & Sparrows Uzbekistan": "https://www.memoriesgroup.uz/our-projects",
}
FIELDS = (
    "review_id", "cafe_id", "review_text", "language", "rating", "sentiment_label",
    "label_source", "visit_month", "source", "duplicate_group_id", "business_name",
    "city", "venue_linkage", "venue_verification_url", "source_license", "source_release_url",
)


def normalized_text(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def load_release(path):
    if path.is_file():
        data = path.read_bytes()
    else:
        request = Request(FILE_URL, headers={"User-Agent": "CoffeeSpotAI/1.0 academic research"})
        with urlopen(request, timeout=50) as response:
            data = response.read()
    if hashlib.md5(data, usedforsecurity=False).hexdigest() != RELEASE_MD5:
        raise ValueError("The content does not match the official Zenodo v4 JSONL checksum")
    records = [json.loads(line) for line in data.splitlines() if line.strip()]
    if len(records) != RELEASE_ROWS:
        raise ValueError("The Sharh release has an unexpected record count")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(data)
    return records


def make_queue(records):
    approved_names = {normalized_text(name): name for name in VENUE_REFERENCES}
    rows = []
    seen = set()
    for record in records:
        venue = approved_names.get(normalized_text(record["business_name"]))
        if venue is None:
            continue
        text = record["text"].strip()
        review_id = f"sharh-v4-{record['review_id']}"
        if not text or review_id in seen:
            raise ValueError("An approved review has an empty text or duplicate source identifier")
        seen.add(review_id)
        rows.append({
            "review_id": review_id,
            "review_text": text,
            "source": "sharh_zenodo_v4_academic",
            "business_name": venue,
            "city": "Tashkent",
            "venue_linkage": "brand_city_match_branch_unverified",
            "venue_verification_url": VENUE_REFERENCES[venue],
            "source_license": "CC BY-NC 4.0",
            "source_release_url": RECORD_URL,
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        rows = make_queue(load_release(args.source))
        if not rows:
            raise ValueError("No reviews matched the approved café names")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Exported {len(rows)} private, unlabeled café review records.")
    for name, count in sorted(Counter(row["business_name"] for row in rows).items()):
        print(f"{name}: {count}")


if __name__ == "__main__":
    main()
