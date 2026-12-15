# CoffeeSpot AI project status

- Sofiya Raxmankulova, Webster University in Tashkent
- CSAI-3210, Introduction to Artificial Intelligence
- Professor Mukhammadmuso Abduzhabbarov

## Phase 0 | Local and repository audit | 6 December 2026

- The starting workspace contained only `.git`. The `master` branch had no commits, tracked files, configured remote, or Git author identity. No local datasets, source files, dependencies or deployment existed.
- Python 3.11.1 and Git were available. The default `python` resolved to 3.11.1, while the Windows `py` launcher defaulted to 3.14. Use `python` after validating its version, or use `py -3.11`, for the initial project.
- Public [ReviewGuard](https://github.com/sonix86/ReviewGuard) remained at its original root, with two commits and a README. The planning notes, previous experiment description and leakage lesson are relevant. There was no implementation to carry over.
- The prospective public URL `https://github.com/sonix86/CoffeeSpot-AI` returned 404. This does not establish whether a private repository exists. No CoffeeSpot AI GitHub root is verified.

## Phase 1 | Initial data feasibility | 6 December 2026

- Started in Yakkasaray because the district and its mapped boundary can be cross-checked. The pilot saved a WGS84 polygon, 1,965 POI objects including 745 inside the district, and 10,499 mapped street ways including 3,614 intersecting the district with positive length. The extract keeps 1 km of context around the boundary. Inside the district were 91 café-tagged objects, including 13 unnamed objects and 14 with the `coffee_shop` cuisine tag. [Geographic inspection and coverage map](reports/geography.md)
- OpenStreetMap is the primary map data source. OSMnx is available as an alternative Python interface to OSM data. No district-level pedestrian counts were verified. The pilot will label any proxy as an estimate. [National open data portal](https://egov.uz/en/projects/open-data), [Tashkent open data portal](https://opendata.tashkent.uz/eng/), [Tashkent transport authority](https://toshkent.mintrans.uz/en/openfiles)
- Opened the legacy Uzum Market review file. Its 1,172 rows have 930 positive and 242 negative labels. It has 168 exact duplicate occurrences beyond the first. The sentiment labels correspond exactly to ratings in this file. The upstream train and test splits share 26 normalized review texts and need replacement for any permitted experiment. [Legacy data inspection and chart](reports/legacy_review_inspection.md)
- No Tashkent café review corpus with verified storage and ML usage rights has been acquired. The fallback is original, consented survey responses from one district, with manual sentiment annotation and private raw text. The pilot form and CSV schema are ready for instrument review. [Review research and collection plan](docs/review_collection.md), [Draft survey](docs/coffee_shop_review_form.md)
- Rebuilt the geographic exports from the saved capture and the legacy metrics from the pinned upstream CSVs. Both matched the saved files byte for byte. The raw geographic capture remains in a local Git-ignored cache. The included extracts can regenerate the geographic report and figures offline.

## Phase 2 | Submission draft | 6 December 2026

The proposal draft contains the eight official sections, five real geographic records, a measured sentiment distribution chart from the legacy corpus, an annotated app wireframe, milestones for Weeks 9–15 and two concrete fallback plans. It was rendered and checked as three A4 pages. The submission PDF still needs the verified GitHub root of CoffeeSpot AI. [Local PDF draft](output/pdf/proposal_raxmankulova.pdf)

## Phase 3 | Sentiment model and external benchmark | 6 December 2026

- Built text-only preprocessing, duplicate group assignment, venue holdout when feasible, and the three shared-split benchmarks. The English restaurant pilot used 1,000 real, manually labeled UCI sentences in a 700/150/150 split. It contains no venue IDs or Tashkent reviews. [Benchmark provenance](docs/sentiment_benchmark_data.md)
- Validation selected E5 plus logistic regression. On 150 held-out sentences, E5 achieved 0.9400 macro F1 and 94.00% accuracy. TF-IDF plus logistic regression achieved 0.8267 macro F1 and 82.67% accuracy. The majority baseline achieved 0.3333 macro F1 and 50.00% accuracy. [Model evaluation and confusion matrices](reports/model_evaluation.md)
- Saved all three classifiers locally. Verified the reloaded E5 classifier on the held-out texts and added a café aggregation command that preserves missing sentiment and rejects external-pilot predictions when joined to OSM. The integrated suite passed 26 tests. [Aggregation interface](docs/cafe_sentiment.md)

## Phases 4 and 5 | Geographic features and ranking | 7 December 2026

- Built the offline geographic pipeline with projected distances, candidate screening and an exclusion layer for mapped water and restricted areas. In Yakkasaray it retained 278 out of 352 in-district points. [Candidate feature metadata](data/processed/candidate_features.json)
- Scored the candidates and shortlisted eight areas by geography. The leading area scored 75.34/100 at a 500 m competition radius. The export contains part-scores, coordinate links, explanatory evidence and counts for sensitivity across radii, weights and grid spacing. [Location shortlist](data/processed/location_recommendations.csv), [Ranking report](reports/location_ranking.md)
- Checked all scored points against the district and mapped exclusions. Recomputed café and street distances for the eight areas. Completed a desk spot check of 11 mapped places against primary sources. The analysis has no measured local sentiment or business outcomes. [Distance verification](reports/metrics/location_validation.json), [Source spot check](reports/geographic_validation.md)
- Reproduced the ranking CSVs, map and verification JSON byte for byte. The project suite passed 49 tests.

## Phase 6 | Local Streamlit dashboard | 7 December 2026

- Implemented the location explorer with an interactive OpenStreetMap snapshot, candidate selection, alternative map layers, adjustable competition radius and weights, per-area evidence and CSV download. The default view matches the verified 500 m shortlist. [Dashboard screenshot](reports/screenshots/explore-locations.png)
- Added dedicated model evaluation and methodology pages. The app reads the evaluation from the saved pilot metrics. The live ranking defaults to geography only while local reviews are pending. It can consume approved café aggregates once coverage is sufficient. [Model evaluation screenshot](reports/screenshots/model-evaluation.png)
- Packaged offline candidate features for 300 m, 500 m and 1 km. Rebuilding the feature bundle produced identical bytes. App dependencies are pinned separately from training dependencies. The project suite passed 61 tests. [Launch instructions](README.md#run-the-dashboard)
- Verified in Chrome with desktop and 390 px mobile viewports. Browser checks covered a map-marker click, shortlist selection, radius changes, layer controls, CSV download, model selection and methodology navigation. The tested workflow loaded resources from the local app server.

## Local review collection | 10 December 2026

- Verified seven Yakkasaray branches against the existing OpenStreetMap snapshot and first-party venue material. The private intake form uses those branch IDs and supports Russian, Uzbek and English prompts. [Pilot branch evidence](reports/review_pilot_roster.md)
- Added a consent check, visit eligibility, private response codes, withdrawal and a 90-day response expiry. The annotation export contains only active responses and leaves sentiment labels blank pending review. [Participant form and operator workflow](docs/review_collection.md)
- Started the form on the local operator computer. Chrome displayed all seven branches. The full suite passed 81 tests, with test responses confined to temporary databases. The live survey had zero responses at launch. [Local participant form](http://127.0.0.1:8502)
- Imported 16 unique reviews from three Tashkent café brands from the permission-documented Sharh academic release. Verified the deposited file, omitted ratings and aspect labels, and saved the academic queue privately. These records have brand and city linkage. Exact branch links and manual overall sentiment labels are pending. [Sharh provenance and counts](docs/review_source_update.md)
- Added an optional multilingual phrase check to sentiment prediction exports. It flags explicit negative, positive, and conflicting cues for annotation review and preserves the trained model's output. A bare negation provides no cue. The local pilot still needs independently annotated negative examples. [Prediction command](README.md#train-and-evaluate-the-sentiment-models)

## District expansion | 11 December 2026

- Added offline OpenStreetMap data and precomputed rankings for the eleven other districts on Tashkent's municipal list. The dashboard updates the map, shortlist and CSV when a new district is applied. The default 500 m settings score 7,449 candidate points across the twelve districts. [District coverage and sources](reports/tashkent_district_coverage.md)

## Interface refresh | 12 December 2026

The main controls are now on the page, and district, radius and result-count changes apply automatically. Area cards use nearby mapped landmarks, with score explanations and customer-review status in the detail view. Browser checks covered desktop and mobile layouts, map selection, district changes and CSV export. [Current dashboard](reports/screenshots/explore-locations-redesign.jpg)

## Public web release | 12 December 2026

The public geographic explorer has access for anyone holding its URL. Browser ranking uses the exported geographic factors and matches the Python implementation. Production checks covered anonymous access, initial map loading and switching to Yunusobod. [Public CoffeeSpot AI](https://coffeespot-tashkent.curioushotel64.chatgpt.site)

## Reviewed local inference and ranking connection | 12 December 2026

- Audited 52 records across eight café-like names in the pinned Sharh archive. Approved two records for the single operator-listed Arrows & Sparrows Uzbekistan venue in Tashkent City Park; 50 remain excluded. Single-location corroboration and missing review dates are explicitly recorded. [Linkage decisions and limitations](reports/review_location_integration.md)
- Added text-hash and branch-manifest checks for local inference and aggregation. The frozen model's `external_pilot` training scope is retained separately from the verified `tashkent_cafe` inference scope. Both real texts were predicted positive and were absent from the reconstructed 239-row training sample. Raw texts and per-review provenance stay private.
- The local app now automatically loads the approved aggregate and shows the collected sample and limited coverage. With two independent groups, the branch does not meet the unchanged five-group threshold. Comparing all 7,449 candidates at 500 m found zero changes in scores, ordering or shortlists. No observed review-supported ranking is claimed. [Measured impact](reports/metrics/review_location_impact.json)
- Sufficient real branch-linked feedback is still required to close the data acceptance criterion. Public hosting changes remain postponed.
- Verification completed with 144 tests passed and one optional collection-dependency test skipped. Actual frozen-model inference, aggregate generation and the all-district before/after comparison were executed.

## Additional linked review collection | 13 December 2026

- Added a real Podushechnaya review with operator menu, branch catalogue and founder-interview corroboration for the existing mapped café. The frozen E5 classifier predicted negative. The current aggregate has three independent reviews across two café branches: two positive predictions and one negative. The model artifact is unchanged and none of the three texts or their brands occurs in the reconstructed training sample.
- The focused source audit now covers 59 records across ten names. Five additional `У бабушки` texts remain in a separate private pending queue; one promotional text is excluded. Unverified menu-to-branch evidence does not enter the approved linkage manifest. The older author's raw CSV adds no new unique texts; duplicate rows were not counted as independent reviews.
- Repeated the all-district comparison: zero changes across 7,449 candidates at 500 m because each linked branch remains below five independent groups. Updated the default local aggregate and preserved the initial run. [Current evidence and source checks](reports/review_collection_expansion.md), [actual impact](reports/metrics/review_location_impact_20261213.json)
- Executed the full suite with the existing optional collection dependency: 147 tests passed. Public hosting changes remain postponed.

## Eligible review-supported analysis | 13 December 2026

- Resolved five U Babushki texts using primary branch identity and explicit secondary coffee-service evidence, preserving the actual OSM restaurant tag in a separate derived qualification layer. Added nine Tandiriy records through owner-linked location/menu proof and the publisher's March–June 2025 posting window; the later Khiva expansion is disclosed. The current focused audit covers 68 source records, with 17 independent groups admitted across four branches. One promotional and fifty unresolved records remain excluded. [Latest run](reports/review_supported_run.md), [historical Tandiriy evidence](reports/tandiriy_review_linkage.md)
- Retained the frozen E5 artifact and original training scope. No approved text or brand occurs in the reconstructed training sample, whose source/exclusion hashes match the artifact. Inference produced 15 positive and two negative predictions. One assistant-identified questionable prediction is retained unchanged and flagged privately; this is not a new accuracy measurement.
- The two samples of five and nine groups meet the unchanged threshold. At 500 m, four districts including neighboring catchments use review-supported scoring. All 7,449 candidates were compared; direct review contribution is zero and ranking/shortlists remain unchanged. Numeric score changes are attributed separately to the common denominator. [Measured impact](reports/metrics/review_location_impact_qualified.json)
- Rebuilt only Mirzo Ulugbek and Yashnobod bundles for the single explicitly qualified venue, preserving prior bundles privately. Independent expected-delta checks passed for 5,436 candidate/radius comparisons. The local UI distinguishes the restaurant classification and shows historical review dates from an aggregate-hash-bound sidecar. Public hosting changes remain postponed.
- Final verification: 178 tests passed, including actual default review-supported UI data and historical date display. The full comparison and frozen-model inference were executed; no new accuracy or ranking-quality improvement is claimed.

## Public review-supported release | 14 December 2026

- Updated the existing public academic demonstration with the current geographic bundles and derived results from 17 review groups across four venues. The static release includes a review priority control, area-level coverage, a map-only score comparison and source attribution.
- Compared the browser scoring code with Python across 108 district, radius and priority combinations. All 67,041 candidate scores and each shortlist matched. In Mirzo Ulugbek, the deployed page switched between the two scoring modes and displayed the March–June 2025 review window. Map zoom worked and the browser reported no errors. [Public CoffeeSpot AI](https://coffeespot-tashkent.curioushotel64.chatgpt.site)

## GitHub submission | 14 December 2026

The public repository contains the Streamlit app, standalone web frontend, district snapshots, café aggregates, technical reports and tests. Reviewers can browse or clone it without signing in. [CoffeeSpot AI repository](https://github.com/sonix86/CoffeeSpot-AI)

## Public survey and academic report | 15 December 2026

- The public survey accepts original feedback for seven branches in Russian, Uzbek and English. An anonymous submission and withdrawal check passed. [Public survey](https://coffeespot-survey.curioushotel64.chatgpt.site)
- Exported the one active hosted response to private storage. It awaits screening and manual annotation. The local form had zero active responses. [Aggregate intake snapshot](reports/metrics/survey_intake_20261215.json)
- Compiled and verified an academic report on the model, geographic scoring and deployment. [Project report](reports/final_project_report.md)

## GitHub Pages release | 15 December 2026

Published the standalone location explorer from the `gh-pages` branch. The public site includes the district maps, configurable ranking, shortlist export and model results. [CoffeeSpot AI on GitHub Pages](https://sonix86.github.io/CoffeeSpot-AI/)

## Remaining acceptance work

| Phase | Acceptance evidence |
| --- | --- |
| 2. Proposal submission | Submit the three-page proposal with the verified repository link. |
| 3. Local sentiment validation | Collect rights-cleared, manually labeled Tashkent café reviews, then repeat the shared-split comparison and assess language and venue generalization where supported. |
| 5. Ranking validation | Verify site access in the field and gather independent feedback on selected areas when feasible. |
| 7. Verification and deployment | Passed tests, reproducible results, README with real screenshots, authorized and verified deployment, and a live demo. |

The design and intended evaluation are recorded in [the architecture document](docs/architecture.md).
