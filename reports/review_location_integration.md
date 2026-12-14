# Real reviews and location-ranking integration

This report records the initial 12 December run. See the later [17-review analysis](review_supported_run.md) for the current local pipeline, and the [intermediate collection update](review_collection_expansion.md) for the preserved three-review run.

## Observed result on 12 December 2026

The local application now automatically loads reviewed café aggregates and passes them into geographic scoring. Two real Sharh reviews were linked to one mapped café and scored by the frozen Uzbek-adapted E5 classifier. They are retained as limited evidence. Comparing all **7,449 candidates across twelve districts at 500 m** found **zero changed scores, ranks or shortlists**. No café reaches the existing five-independent-review threshold, so every district correctly stays in `geography_only` mode.

The software connection is implemented; the data requirement for an observed review-supported ranking is still open. The threshold was preserved. This comparison measures integration and impact, not business profitability or sentiment accuracy. [Measured impact](metrics/review_location_impact.json), [per-candidate comparison](../data/processed/review_location_impact.csv), [source and training-overlap audit](metrics/review_linkage_audit.json)

## Branch identification

The pinned full Sharh archive contains 5,038 records. The focused audit examined **52 records across eight café-like business names**. The source lacks review dates and per-review addresses. Fifty records remain excluded because their branch or mapped object cannot be established. The private decision file records the approved source records and exclusion counts. [Branch linkage method](../docs/review_linkage.md)

Both approved records use the deposited business name **Arrows & Sparrows Uzbekistan**. The café's own branch directory lists that country-specific name at **Cafe 6, Tashkent City Park**. Its brand history and the local operator independently place it near the park fountain. Named OSM node `node/10039738128` lies in the same park, in Shayxontohur. The linkage method is `verified_single_location`: corroborated single-venue inference, not a branch address supplied inside each review. Review timing and historical branch changes remain unknown. [Official branches](https://www.arrowsparrows.com/stockists), [brand history](https://www.arrowsparrows.com/description), [local operator](https://www.memoriesgroup.uz/our-projects), [mapped café](https://www.openstreetmap.org/node/10039738128)

Unresolved records include Pie Republic, Giotto, Chaykof, Cake Lab, Socials, Yalpiz and FreshCa.fe. A single mapped object does not prove a brand has only one venue. FreshCa.fe has a published address but no matching approved map object in the current snapshots. Cake Lab's official directory confirms multiple branches without resolving the six corpus records. Other investigated Astera Sea reviews concern swimming and family recreation; Tandiriy feedback concerns tandoor food without adequate coffee-service and branch evidence. Neither was added to the café pilot. [Cake Lab branches](https://cakelab.uz/uz/branches)

## Provenance and prediction

Inference validates each reviewed ID, café ID and SHA-256 of the NFC-normalized, trimmed text. Aggregation separately validates the same manifest and mapped café allowlist. Altered text, wrong branch IDs, unconfirmed links and copied target flags without the manifest are rejected. [Manifest contract](../docs/review_linkage.md)

The artifact and prediction `model_scope` remain `external_pilot`. Verified inference records separately carry `review_scope=tashkent_cafe`. No classifier metadata or probabilities were relabeled to bypass scope checks. Only text enters inference; ratings and aspect annotations are not input features. Reconstructing the 239-row weakly labeled training sample confirmed that neither the approved brand nor either approved text occurred in it. This is not an accuracy estimate.

Both reviews were predicted positive. Their mean negative model probability is **0.086911**. They form **two independent groups**, below the five-group scoring gate. In Shayxontohur, 20 of 603 candidate catchments contain this limited evidence; 583 have none. No branch complaint rate or market-gap contribution is inferred.

Raw texts, individual predictions and the text-specific manifest stay in Git-ignored `data/private/linked_cafe_reviews`. The app receives the café-level aggregate. Usage remains noncommercial academic research under the release's CC BY-NC 4.0 and documented platform permission. Neither hosted website was updated in this task. [Source rights](../docs/review_source_update.md)

## Score comparison

With adequate evidence, the scorer uses a common full-weight denominator across the district. The impact report separates normalization from the direct review contribution:

`score_with_reviews = geography_score + normalization_delta + direct_review_contribution`

A common rescaling is therefore not reported as a location-specific sentiment benefit. All changes are zero for the current sparse sample. The UI shows linked counts and limited status. With adequate coverage it also displays a map-only comparison and direct contribution; setting review priority to zero disables sentiment weighting.

## Reproduce

Install the model dependencies. To reproduce this historical run, obtain the permission-documented Sharh archive, the reviewed decisions for the two-record run, the frozen classifier and the district feature bundles used on 12 December. Supply these local inputs separately and use a fresh output directory and comparison filenames. [Branch linkage method](../docs/review_linkage.md)

```powershell
.venv/Scripts/python.exe -m scripts.prepare_linked_cafe_reviews --source data/private/sharh/zenodo_v4_full.json --decisions data/private/sharh/sharh_branch_links_20261212.json --output data/private/linked_cafe_reviews_reproduction
.venv/Scripts/python.exe -m src.sentiment data/private/sentiment_models/e5_uzbek.joblib data/private/linked_cafe_reviews_reproduction/reviews.csv data/private/linked_cafe_reviews_reproduction/predictions.csv --linkage data/private/linked_cafe_reviews_reproduction/linkage.csv
.venv/Scripts/python.exe -m src.cafe_sentiment data/private/linked_cafe_reviews_reproduction/predictions.csv data/private/linked_cafe_reviews_reproduction/aggregates.csv --cafes data/private/linked_cafe_reviews_reproduction/cafes.csv --linkage data/private/linked_cafe_reviews_reproduction/linkage.csv
.venv/Scripts/python.exe -m scripts.evaluate_review_impact --sentiment data/private/linked_cafe_reviews_reproduction/aggregates.csv --output reports/metrics/review_location_impact_reproduction.json --csv data/private/linked_cafe_reviews_reproduction/impact.csv
```

The app automatically loads `data/processed/cafe_sentiment.csv`. Set `COFFEESPOT_CAFE_SENTIMENT` to another approved aggregate file to override it, or to an empty string to disable loading.

## Remaining evidence

Additional original, permission-documented reviews must identify the actual branch, or come from a permitted source with reliable branch IDs. Three more independent usable reviews of this Arrows & Sparrows venue would reach the current sample-size gate. That does not guarantee reordered recommendations: the model outputs and surrounding competitors determine the result. Recruit feedback neutrally, preserve ambiguous branch status, and keep model predictions separate from manually verified sentiment labels.

## Verification

The complete project suite finished with **144 passed and one skipped**. The optional PBF collector check was skipped because its collection-only dependency is unavailable in the active environment. Linkage tests cover altered texts, branch mismatches, ambiguous approvals, forged target metadata, allowlist checks and the external-trained inference round trip. UI checks cover sparse samples and disabling review weighting with adequate test-fixture coverage. Both real reviews were processed by the frozen E5 artifact, and the actual all-district impact command completed. Raw private review files were confirmed Git-ignored.
