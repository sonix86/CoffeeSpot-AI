"""Inspect the pinned Uzbek product-review corpus without saving review text."""

import argparse
import csv
import hashlib
import io
import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.request import urlopen


REVISION = "57502be9171c269d234e6772fcafd66ee353cd21"
RAW_DIRECTORY = (
    "https://raw.githubusercontent.com/sssplash6/uzbek-sentiment-analysis/"
    f"{REVISION}/"
)
EXPECTED_SHA256 = "9020bd2269814ffbfbb1af150e897e978dcb1a7e566e76d60fb5524def91fef3"


def read_csv(filename):
    with urlopen(RAW_DIRECTORY + filename, timeout=30) as response:
        data = response.read()
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    return hashlib.sha256(data).hexdigest(), reader.fieldnames, list(reader)


def normalized_text(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def alphabet_scripts(text):
    scripts = set()
    for character in text:
        if character.isalpha() and character not in "\u02bb\u02bc":
            name = unicodedata.name(character, "")
            prefix = name.split(" ", maxsplit=1)[0]
            scripts.add(prefix.title() if prefix in {"LATIN", "CYRILLIC"} else "Other")
    return " + ".join(sorted(scripts)) or "No alphabetic characters"


def duplicate_summary(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row["text"])].append(row["label"])
    repeated_groups = [labels for labels in groups.values() if len(labels) > 1]
    return {
        "distinct_texts": len(groups),
        "duplicates_after_first": len(rows) - len(groups),
        "repeated_groups": len(repeated_groups),
        "rows_in_repeated_groups": sum(map(len, repeated_groups)),
        "conflicting_label_groups": sum(len(set(labels)) > 1 for labels in repeated_groups),
    }


def split_overlap(splits, key):
    group_membership = defaultdict(set)
    for split_name, rows in splits.items():
        for row in rows:
            group_membership[key(row["text"])].add(split_name)
    return {
        "groups_in_multiple_splits": sum(len(parts) > 1 for parts in group_membership.values()),
        "train_test": sum({"train", "test"} <= parts for parts in group_membership.values()),
        "train_validation": sum({"train", "val"} <= parts for parts in group_membership.values()),
        "validation_test": sum({"val", "test"} <= parts for parts in group_membership.values()),
    }


def inspect():
    checksum, columns, rows = read_csv("uzum_reviews_binary.csv")
    if checksum != EXPECTED_SHA256:
        raise ValueError(f"Unexpected checksum for the pinned binary CSV: {checksum}")
    splits = {name: read_csv(f"{name}.csv")[2] for name in ("train", "val", "test")}
    return {
        "revision": REVISION,
        "sha256": checksum,
        "rows": len(rows),
        "columns": columns,
        "missing_values": {
            column: sum(not (row.get(column) or "").strip() for row in rows)
            for column in columns
        },
        "labels": dict(Counter(row["label"] for row in rows)),
        "matching_label_and_rating": {
            "pos_and_5_stars": sum(row["label"] == "pos" and row["rating"] == "5" for row in rows),
            "neg_and_1_star": sum(row["label"] == "neg" and row["rating"] == "1" for row in rows),
        },
        "scripts": dict(Counter(alphabet_scripts(row["text"]) for row in rows)),
        "exact_duplicates": duplicate_summary(rows, str),
        "normalized_duplicates": duplicate_summary(rows, normalized_text),
        "upstream_split_rows": {name: len(part) for name, part in splits.items()},
        "exact_split_overlap": split_overlap(splits, str),
        "normalized_split_overlap": split_overlap(splits, normalized_text),
        "first_eight_records": [
            {
                "row": index,
                "text_characters": len(row["text"]),
                "alphabet_scripts": alphabet_scripts(row["text"]),
                "label": row["label"],
                "rating": int(row["rating"]),
            }
            for index, row in enumerate(rows[:8], start=1)
        ],
    }


def save_figure(result, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 11, "text.color": "#30231b", "axes.labelcolor": "#30231b"})
    background = "#fffaf1"
    figure, axes = plt.subplots(1, 3, figsize=(12.8, 4.25), facecolor=background)
    figure.suptitle("Uzum Market product reviews", x=0.055, ha="left", fontsize=20, weight="bold")
    panels = [
        (
            "Rating-derived labels",
            ["Positive", "Negative"],
            [result["labels"]["pos"], result["labels"]["neg"]],
            ["#507153", "#a75536"],
        ),
        (
            "Duplicate copies beyond first",
            ["Exact", "Normalized"],
            [
                result[name]["duplicates_after_first"]
                for name in ("exact_duplicates", "normalized_duplicates")
            ],
            ["#7d5c45", "#a97754"],
        ),
        (
            "Writing systems in review text",
            ["Latin", "Cyrillic", "Cyrillic + Latin", "No letters"],
            [
                result["scripts"][name]
                for name in ("Latin", "Cyrillic", "Cyrillic + Latin", "No alphabetic characters")
            ],
            ["#507153"] * 4,
        ),
    ]
    for axis, (title, names, values, colors) in zip(axes, panels):
        axis.set_facecolor(background)
        axis.set_title(title, loc="left", weight="bold", fontsize=12, pad=12)
        bars = axis.barh(names, values, color=colors, height=0.58)
        axis.bar_label(bars, padding=4, fontsize=10, color="#30231b")
        axis.set_xlim(0, max(values) * 1.28)
        axis.invert_yaxis()
        axis.tick_params(axis="y", length=0, pad=6, colors="#30231b")
        axis.xaxis.set_visible(False)
        for spine in axis.spines.values():
            spine.set_visible(False)
    figure.text(
        0.055,
        0.075,
        f"{result['rows']:,} product reviews. Writing systems do not identify languages.",
        color="#624a3b",
        fontsize=10,
    )
    figure.tight_layout(rect=(0.04, 0.13, 0.98, 0.86), w_pad=2.0)
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=180, facecolor=background)
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure", type=Path, help="Save a PNG chart using Matplotlib.")
    parser.add_argument("--json", type=Path, help="Save aggregate data and redacted sample metadata.")
    options = parser.parse_args()
    results = inspect()
    report = json.dumps(results, indent=2) + "\n"
    if options.json:
        options.json.parent.mkdir(parents=True, exist_ok=True)
        options.json.write_text(report, encoding="utf-8")
    else:
        print(report, end="")
    if options.figure:
        save_figure(results, options.figure)
