# Reviewed café branch linkage

Training provenance and the location of an inference review are different facts. The E5 artifacts retain their original `scope`, and prediction CSVs retain that value in `model_scope`. A model trained on an external corpus can score local text without becoming a locally trained model.

To use such predictions in the Tashkent map, provide the same reviewed branch-linkage CSV during prediction and aggregation. The manifest is a record of source checking; software cannot establish that a web page or a review actually refers to a branch. Check the evidence before marking a link confirmed. A chain's brand name alone is insufficient. Keep ambiguous reviews outside the approved manifest.

## Manifest fields

| Column | Required value |
| --- | --- |
| `review_id` | Unique source review identifier, identical to the inference CSV. |
| `cafe_id` | Exact approved mapped branch identifier, identical to the inference CSV and café allowlist. |
| `review_text_sha256` | Lowercase SHA-256 of `clean_review_text(text).encode("utf-8")`. Cleaning applies NFC normalization and trims surrounding whitespace; case and internal text remain intact. |
| `source` | Name of the actual review source. |
| `license` | Confirmed applicable license or documented permission. |
| `source_release_url` | Absolute HTTP(S) URL identifying the source release. |
| `linkage_status` | Exactly `confirmed_branch`. Unverified and ambiguous links are rejected. |
| `linkage_method` | `source_branch_identifier`, `review_branch_reference`, or `verified_single_location`. |
| `evidence_url` | Absolute HTTP(S) URL supporting the branch identification. |
| `checked_at` | ISO date or date-time when the linkage evidence was checked. |

Additional columns such as `linkage_note` are permitted. Use notes and the accompanying report to describe corroborating sources, temporal uncertainty and the limits of single-location evidence. No required field can be blank or marked unknown/pending. URLs cannot embed credentials. Review text and identifying information stay private.

The inference command checks every supplied review ID, branch and cleaned-text hash. It exports `review_scope=tashkent_cafe` with the original training `model_scope` and separate source, rights and linkage metadata. The entire manifest's SHA-256 identifies the exact reviewed file.

```powershell
.venv/Scripts/python.exe -m src.sentiment data/private/sentiment_models/e5_uzbek.joblib data/private/linked_reviews.csv data/private/linked_predictions.csv --linkage data/private/review_branch_links.csv
.venv/Scripts/python.exe -m src.cafe_sentiment data/private/linked_predictions.csv data/private/cafe_sentiment.csv --cafes data/raw/osm_yakkasaroy/cafes.csv --linkage data/private/review_branch_links.csv
```

Use the café snapshot corresponding to the approved branches, or a documented combined allowlist when branches span snapshots. Aggregation verifies every exported provenance field against the separately supplied manifest and checks each café against the allowlist. A bare review-scope label or copied metadata without that manifest cannot enable external-trained predictions in the local map. The café summary retains the reviewed target scope and manifest digest. Calls without linkage retain the earlier pilot/legacy API behavior, including rejection of external-pilot predictions against the local café allowlist.

The linkage workflow does not change sentiment probabilities, labels, model artifacts or the minimum evidence threshold. Five independent review groups remain the project's heuristic for available café-level evidence. Fewer observations are marked limited, absent reviews remain missing, and geographic scoring stays unchanged. A linkage is not a ground-truth sentiment label and does not establish model accuracy.
