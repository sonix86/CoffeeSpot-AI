# Café sentiment aggregation

The sentiment classifier supplies per-review predictions. Before mapping them, link eligible reviews to verified Tashkent café records using stable `cafe_id` values. Keep product reviews and café reviews from foreign pilot datasets separate from the Tashkent evidence, even when a place has a similar name. Use the café allowlist to catch ID assignment errors. The allowlist checks IDs, excludes the `coffee_retail` category and rejects predictions marked `model_scope=external_pilot` unless a separately supplied, reviewed branch-linkage manifest verifies the local target records. The original model training scope remains unchanged. The [reviewed linkage workflow](review_linkage.md) validates review IDs, branches, text hashes and exported evidence before allowing this transfer-inference path. The legacy API continues to accept `tashkent_cafe` and older inputs with an empty or absent scope field. Reviewers still need to verify provenance and each café linkage before inference.

```powershell
python -m src.cafe_sentiment data/private/local_predictions.csv data/private/cafe_sentiment.csv --cafes data/raw/osm_yakkasaroy/cafes.csv
```

The input requires `review_id`, `cafe_id`, `negative_probability`, `positive_probability` and `predicted_sentiment`. The prediction label is `positive` or `negative`. Input probabilities must be finite and sum to one within `0.000001`. If provided, `duplicate_group_id` collapses repeated evidence within each café into one vote equal to the group's mean probability. Without a group ID, a review receives one vote. A repeated `review_id` is rejected because a row should identify a distinct review record. The export can be generated with an empty prediction file containing just the header.

| Output | Meaning |
| --- | --- |
| `cafe_id` | Stable café identifier used to join mapped evidence. |
| `review_count` | Input prediction records for the café. |
| `independent_review_count` | Count of unique duplicate groups and ungrouped review records. This is an operational evidence count. |
| `predicted_negative_count` | Input records whose classifier label is `negative`, including repeated groups. |
| `mean_negative_probability` | Equal-weight mean of the per-group and ungrouped prediction probabilities. |
| `pooled_negative_probability` | Equal-weight mean across all eligible group estimates, including the current café. |
| `shrunk_negative_probability` | Weighted average of the café estimate and the pooled estimate. |
| `evidence_fraction` | Fraction of the café's own evidence in the weighted average. |
| `coverage` | `missing` for 0 independent reviews, `limited` for 1–4 and `available` from 5 onward. |

The default applies five pooled pseudo-reviews. With `n` independent observations, the café receives weight `n / (n + 5)` and the pooled estimate receives the remainder. This pulls sparse café averages toward the project-wide mean. A one-café batch has the same local and pooled mean, so the reported evidence fraction and sample count carry the small-sample warning. Use `--prior-strength` to vary the pooling during sensitivity analysis. The prior and five-review threshold are documented heuristics and should be revisited when independent in-domain data is available.

An approved café with no linked predictions has a zero count, `missing` coverage and blank probability fields. The downstream ranking should omit sentiment as an observed factor when those fields are blank, and use the evidence fraction to moderate sparse observations. The scores summarize classifier outputs and may reflect model or sampling bias. They do not measure a café's underlying negative-review rate directly. Theme counts require appropriately collected local review text and their own validation.
