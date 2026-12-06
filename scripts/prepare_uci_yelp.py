"""Prepare the UCI Yelp restaurant sentence benchmark for local training."""

import argparse
import csv
import hashlib
import io
import zipfile
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen


ARCHIVE_URL = "https://archive.ics.uci.edu/static/public/331/sentiment%2Blabelled%2Bsentences.zip"
RESTAURANT_MEMBER = "sentiment labelled sentences/yelp_labelled.txt"
SOURCE_SHA256 = "c76468b7b5c6e56a0804d728345c5f84aa2142ddb214420f61cc9cfd4c00d2ea"
SOURCE_NAME = "uci_sentiment_labelled_sentences_yelp.tsv"
CSV_NAME = "uci_yelp_reviews.csv"
CSV_FIELDS = (
    "review_id", "cafe_id", "review_text", "language", "sentiment_label", "label_source", "source",
)
LABELS = {"0": "negative", "1": "positive"}


def source_bytes(path: Path) -> bytes:
    if path.is_file():
        content = path.read_bytes()
    else:
        with urlopen(ARCHIVE_URL, timeout=30) as response:
            archive_data = response.read()
        with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:
            content = archive.read(RESTAURANT_MEMBER)
    if hashlib.sha256(content).hexdigest() != SOURCE_SHA256:
        raise ValueError("The Yelp sentence file does not match the verified UCI snapshot.")
    return content


def parse_reviews(content: bytes) -> list[tuple[str, ...]]:
    rows = []
    for line_number, line in enumerate(content.decode("utf-8-sig").splitlines(), start=1):
        if not line.strip():
            continue
        text, separator, label_code = line.rpartition("\t")
        label = LABELS.get(label_code.strip())
        if not separator or not text.strip() or not label:
            raise ValueError(f"Invalid review or label on source line {line_number}.")
        rows.append((
            f"uci-yelp-{line_number:04d}", "", text.strip(), "en", label, "manual_uci",
            "uci_sentiment_labelled_sentences_yelp",
        ))
    if Counter(row[4] for row in rows) != {"positive": 500, "negative": 500}:
        raise ValueError("The UCI Yelp source must contain 500 sentences per class.")
    return rows


def prepare(directory: Path) -> Path:
    source = directory / SOURCE_NAME
    exported = directory / CSV_NAME
    content = source_bytes(source)
    rows = parse_reviews(content)

    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as temporary:
        staging = Path(temporary)
        if not source.exists():
            staged_source = staging / SOURCE_NAME
            staged_source.write_bytes(content)
            staged_source.replace(source)
        staged_csv = staging / CSV_NAME
        with staged_csv.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(CSV_FIELDS)
            writer.writerows(rows)
        staged_csv.replace(exported)
    return exported


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("data/private"))
    directory = parser.parse_args().directory
    destination = prepare(directory)
    print(f"Prepared 1,000 English restaurant sentences (500 per class) in {destination}.")


if __name__ == "__main__":
    main()
