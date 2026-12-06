# Legacy product review inspection

Inspected on 6 December 2026. The previous ReviewGuard project inspected the public `uzum_reviews_binary.csv` corpus of product reviews from Uzum Market. The CoffeeSpot AI inspection read revision `57502be9171c269d234e6772fcafd66ee353cd21` from GitHub and verified the file's SHA-256 hash. The upstream author reports manually collecting product reviews, mapping 5 stars to `pos` and 1 star to `neg`, and manually checking a sample of 100 examples. The three columns offer no way to identify which records were checked. [Upstream repository and collection notes](https://github.com/sssplash6/uzbek-sentiment-analysis), [pinned CSV](https://github.com/sssplash6/uzbek-sentiment-analysis/blob/57502be9171c269d234e6772fcafd66ee353cd21/uzum_reviews_binary.csv).

## Observed data

| Field | Meaning | Missing |
| --- | --- | ---: |
| `text` | Original product review text | 0 |
| `label` | Binary sentiment label derived from stars | 0 |
| `rating` | Original star rating, kept out of classifier inputs | 0 |

The file contains 1,172 rows. Exactly 930 are labeled positive (79.35%) and 242 negative (20.65%). All positives have 5 stars and all negatives have 1 star, so a model that sees the rating can recover the target directly. The CSV has no coordinates, venue identifiers, product identifiers, dates, or language labels. Geographic coverage and language proportions are unknown.

The first eight actual data records are represented below by their observed rating and label and by text-derived metadata. This records the sample without republishing original review text.

| Data row | Text length in characters | Observed writing system | Label | Stars |
| ---: | ---: | --- | --- | ---: |
| 1 | 6 | Latin | `pos` | 5 |
| 2 | 5 | Cyrillic | `pos` | 5 |
| 3 | 35 | Latin | `neg` | 1 |
| 4 | 11 | Latin | `pos` | 5 |
| 5 | 5 | Cyrillic | `pos` | 5 |
| 6 | 3 | Latin | `pos` | 5 |
| 7 | 44 | Latin | `pos` | 5 |
| 8 | 41 | Cyrillic | `pos` | 5 |

![Observed label, duplicate, and writing-system counts for Uzum Market product reviews](figures/legacy_review_inspection.png)

The chart uses the written characters as a coverage indicator. There are 813 records with only Latin letters, 337 with only Cyrillic, 9 with both and 13 without identifiable letters. The counts ignore the two apostrophe-shaped modifier characters U+02BB and U+02BC as writing-system indicators. Uzbek can use both Latin and Cyrillic, so these categories do not supply per-language counts.

## Repetition and evaluation leakage

| Duplicate key | Distinct values | Repeated groups | Rows in repeated groups | Copies beyond first |
| --- | ---: | ---: | ---: | ---: |
| Exact text | 1,004 | 104 | 272 | 168 |
| Unicode NFKC, casefold, and collapsed whitespace | 987 | 108 | 293 | 185 |

The repeated groups have no conflicting labels under either key. These checks count repeated strings and cannot determine whether the underlying reviews are fraudulent. The bundled `train.csv`, `val.csv`, and `test.csv` contain 937, 117, and 118 records. Train and test share 24 exact strings, rising to 26 under normalization. Across all three splits, 47 exact and 49 normalized keys appear in multiple splits. For any permitted future experiment, assign whole normalized duplicate groups to a single split and use that same split for every baseline. Product-level generalization cannot be assessed with this file because it lacks product identifiers.

Coffee shop reviews cover venue service, wait times and atmosphere. Models evaluated on e-commerce product feedback still need a separate evaluation on independently consented and manually labeled coffee shop reviews. No model was trained for this inspection.

## Rights and upstream project audit

The dataset publisher describes the corpus as open source and the repository includes an MIT license naming Samandar Norboev. The terms for buyers describe how customers post product reviews and when the marketplace removes them. The checked sources did not establish whether the publisher can grant downstream training or redistribution rights for the third-party review text. This audit used the public upstream files in memory and saved aggregate counts and text-derived metadata only. Confirm rights for the intended use before including raw reviews in training or distribution. [Upstream MIT license](https://github.com/sssplash6/uzbek-sentiment-analysis/blob/57502be9171c269d234e6772fcafd66ee353cd21/LICENSE), [Uzum Market buyer terms, section 6.8](https://uzum.uz/uz/termsofuse).

ReviewGuard's public default branch `main` contains a single `README.md` and two commits, `1681f56d` and `2cb1cfdb`. Its README preserves the multilingual E5 and logistic regression design, exact duplication concept, and dataset background. The public tree contains no implementation to migrate. The ReviewGuard URL resolved under its original name. The proposed public CoffeeSpot-AI URL returned HTTP 404 on the inspection date, so a CoffeeSpot AI repository root is still unverified. [ReviewGuard repository](https://github.com/sonix86/ReviewGuard), [commit history](https://github.com/sonix86/ReviewGuard/commits/main/).

## Reproduce the inspection

Run the following from the CoffeeSpot AI root with Python 3.11. The aggregate report requires only Python's standard library. The optional chart was produced with Matplotlib 3.10.8.

```powershell
python scripts/inspect_legacy_reviews.py --json reports/metrics/legacy_reviews.json --figure reports/figures/legacy_review_inspection.png
```

The script reads the binary and split CSVs from a fixed commit, confirms the main binary CSV's checksum, and writes the figure and [aggregate results](metrics/legacy_reviews.json).
