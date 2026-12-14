# Branch-linked review expansion | 13 December 2026

This report preserves the intermediate three-review run. The later [17-review analysis](review_supported_run.md) resolves the pending venue qualification and adds historical Tandiriy evidence.

## Added evidence

One additional real, permission-documented Sharh record has been admitted to local inference. There are now **three independent review groups across two corroborated café branches**. These are new linkages within the existing 5,038-record corpus; no increase in the source corpus size is claimed.

| Branch | Mapped ID | Independent reviews | Model predictions | Scoring coverage |
| --- | --- | ---: | --- | --- |
| Arrows & Sparrows Uzbekistan, Tashkent City Park | `node/10039738128` | 2 | 2 positive | Limited |
| Podushechnaya, Osiyo Street | `node/5300318537` | 1 | 1 negative | Limited |

The additional record uses the deposited name `Подушечная`. The frozen Uzbek-adapted E5 classifier predicted a negative label. Independent sentiment annotations would be needed to assess accuracy.

The operator's own menu includes espresso, americano, cappuccino and latte; its branch catalogue lists Podushechnaya separately from Sholi and Sholi Park. A founder interview describes the single café on Osiyo Street, consistent with the named café already in the OpenStreetMap snapshot. The linkage is recorded as corroborated single-location inference, with unknown individual review timing. [Operator menu](https://ilhomgroup.uz/b/padushechnaya), [operator branches](https://ilhomgroup.uz/branches), [founder interview](https://www.spot.uz/ru/2023/07/07/podushechnaya/), [mapped café](https://www.openstreetmap.org/node/5300318537)

Each branch retains its own evidence-check date: 12 December for the earlier Arrows decision and 13 December for Podushechnaya. Ratings and aspect labels are absent from inference inputs. The artifact's checksum is unchanged, its training scope remains `external_pilot`, and the reviewed target scope is separately `tashkent_cafe`. Reconstructing the 239-row training set found neither approved brand nor any of the three approved texts in training. [Branch linkage method](../docs/review_linkage.md)

## Pending and rejected material

The focused audit now covers **59 records across ten café-like names**: three approved, fifty previously unresolved records, five pending records and one promotional record excluded from independent customer evidence. This is a focused subset of the full corpus, not a claim that all 5,038 records are café reviews. [Branch linkage method](../docs/review_linkage.md)

The five pending `У бабушки` texts are saved privately in a separate queue without approved `cafe_id` values. One commercial invitation is saved separately as rejected promotional material. A same-name QR menu offers coffee, but its public restaurant metadata has no address, phone or social link that establishes it as the mapped Mirzo Ulugbek venue. The location listing and former group page do not establish that menu-to-branch connection. These six records do not enter approved prediction inputs or café scoring. [Location listing](https://www.afisha.uz/ru/places/u-babushki), [former group page](https://bekgroup.uz/about/), [unresolved coffee menu](https://menu.instalacarte.com/menu/s/ru/Kafe-U-Babuski/zernovoi-kofe/all)

The author's older raw CSV was also investigated. Its 5,058 rows contained no new normalized business/text pairs relative to the pinned 5,038-record corpus; the excess rows were duplicates. They were not added as independent evidence. Other investigated restaurant-review releases lacked branch identifiers, and map-review aggregators did not supply independently established reuse permission. [Author's raw CSV](https://github.com/SanatbekMatlatipov/UzABSA-LLM/blob/main/data/raw/reviews.csv)

Raw texts, individual predictions, pending/rejected queues and the reviewed linkage manifest stay in Git-ignored `data/private/linked_cafe_reviews_20261213_expanded`. The original two-review run is preserved in `data/private/linked_cafe_reviews`, including its aggregate snapshot. The local app now reads the updated three-review aggregate; neither hosted website was changed. The source remains noncommercial academic material under the recorded CC BY-NC 4.0 and platform permission. [Source rights](../docs/review_source_update.md)

## Actual ranking impact

The comparison reran all **7,449 candidates in twelve districts at 500 m**. **Zero scores, ranks or shortlists changed.** Mirzo Ulugbek has 13 candidate catchments with the new limited evidence; Shayxontohur has 20 with the earlier two reviews. All remaining catchments lack linked evidence. Each branch remains below the unchanged requirement of five independent review groups. This is a project heuristic, not a university-mandated sample size.

The comparison separates direct sentiment contribution from score-denominator changes. No direct market-gap contribution or sentiment-supported ordering is claimed from this sparse sample. Adding more reviews does not guarantee that recommendations will reorder. [Measured comparison](metrics/review_location_impact_20261213.json), [per-candidate comparison](../data/processed/review_location_impact_20261213.csv)

## Reproduction and verification

Install the model dependencies. To reproduce this historical run, obtain the permission-documented Sharh archive, the reviewed decisions for the three-record run, the frozen classifier and the district feature bundles used in the intermediate comparison. Supply these local inputs separately and use a fresh output directory and filenames. [Branch linkage method](../docs/review_linkage.md)

```powershell
.venv/Scripts/python.exe -m scripts.prepare_linked_cafe_reviews --source data/private/sharh/zenodo_v4_full.json --decisions data/private/sharh/sharh_branch_links_20261213_expanded.json --output data/private/linked_cafe_reviews_reproduce_20261213
.venv/Scripts/python.exe -m src.sentiment data/private/sentiment_models/e5_uzbek.joblib data/private/linked_cafe_reviews_reproduce_20261213/reviews.csv data/private/linked_cafe_reviews_reproduce_20261213/predictions.csv --linkage data/private/linked_cafe_reviews_reproduce_20261213/linkage.csv
.venv/Scripts/python.exe -m src.cafe_sentiment data/private/linked_cafe_reviews_reproduce_20261213/predictions.csv data/private/linked_cafe_reviews_reproduce_20261213/aggregates.csv --cafes data/private/linked_cafe_reviews_reproduce_20261213/cafes.csv --linkage data/private/linked_cafe_reviews_reproduce_20261213/linkage.csv
.venv/Scripts/python.exe -m scripts.evaluate_review_impact --sentiment data/private/linked_cafe_reviews_reproduce_20261213/aggregates.csv --output reports/metrics/review_location_impact_reproduce_20261213.json --csv data/private/linked_cafe_reviews_reproduce_20261213/impact.csv
```

The full suite completed with **147 passed**, including the optional PBF collector test using the existing collection dependency directory. Tests also verify per-branch check dates and that pending/promotional texts cannot enter approved inference. Actual E5 inference and the all-district impact comparison were executed. The next data milestone is enough independently grouped, verified feedback for at least one café; the five pending texts remain excluded until their evidence is resolved.
