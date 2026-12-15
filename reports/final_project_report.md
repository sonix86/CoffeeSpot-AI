# CoffeeSpot AI

**Academic project report | 15 December 2026**

## Abstract

My goal for CoffeeSpot AI was to give someone opening a café in Tashkent a shortlist of areas to visit. The application ranks 7,449 candidate areas across 12 districts at the default 500 m competition radius. It combines geographic indicators with café-level sentiment estimates where review coverage permits. Multilingual E5 embeddings with logistic regression achieved 0.940 macro F1 on an external English benchmark and 0.743 on a small Uzbek food-service holdout. Historical reviews supported scoring coverage around two mapped venues. At the default settings, their direct contribution was zero and the location order stayed the same.

## Data and scope

District boundaries, streets, transit and mapped places come from OpenStreetMap snapshots with a 1 km context buffer for features near district borders. The English benchmark uses the UCI Sentiment Labelled Sentences deposit under CC BY 4.0. The Uzbek pilot uses Sharh v4, released under CC BY-NC 4.0 with documented permission for noncommercial academic research. The repository carries attribution, source metadata and derived results. Individual reviews and fitted artifacts remain private. [District sources](tashkent_district_coverage.md) · [UCI provenance](../docs/sentiment_benchmark_data.md) · [Sharh provenance](../docs/review_source_update.md)

For the pilot, I wanted customers to be able to submit a review from their phones. The public survey covers seven verified branches and accepts original feedback in Russian, Uzbek and English with consent for academic use. The 15 December export contained **one active response and zero expired responses**. The local form had zero active responses. The new response awaited screening and manual labeling. The evaluation below uses the previously defined benchmark datasets. Participants can withdraw a response with their private code. [Public survey](https://coffeespot-survey.curioushotel64.chatgpt.site) · [Intake snapshot](metrics/survey_intake_20261215.json)

The stable `cafe_id` joins eligible reviews to mapped branches. `review_text` is the classifier input, `sentiment_label` records a human label when available, and `duplicate_group_id` keeps repeated text together during evaluation. At ranking time `independent_review_count` describes café evidence and `final_location_score` gives the area's suitability score out of 100. [Café data fields](../docs/cafe_sentiment.md) · [Review schema](../docs/review_collection.md)

![The public location explorer showing ranked areas in Yunusobod.](screenshots/public-site.jpg)

## AI pipeline and model evaluation

The Language Models component uses a frozen multilingual E5-small encoder to produce a 384-dimensional vector from each review. The Classical Machine Learning component fits logistic regression on these vectors to classify positive and negative sentiment. Its probabilities are aggregated by verified branch and passed to the geographic scorer. Ratings and branch identifiers are kept outside the classifier input. [Architecture and evaluation design](../docs/architecture.md)

The 1,000 manually labeled English restaurant sentences were split into 700 training, 150 validation and 150 test examples. All three models used the same split with normalized duplicates grouped together. Test results were computed after tuning on validation macro F1. The English source lacks branch identifiers, which limits conclusions about transfer to unseen venues. [English evaluation and confusion matrices](model_evaluation.md)

| English model | Test macro F1 | Test accuracy |
| --- | ---: | ---: |
| Majority class | 0.3333 | 50.00% |
| TF-IDF + logistic regression | 0.8267 | 82.67% |
| Multilingual E5 + logistic regression | 0.9400 | 94.00% |

The Uzbek-adapted classifier was fitted on embeddings of 239 Sharh reviews from 123 brands with weak training labels that required agreement between ratings and aspect annotations. The fitting procedure excluded the brands and normalized texts from the three evaluation samples. The independent 24-review food-service holdout had 12 positive and 12 negative examples from 13 brands. [Uzbek evaluation protocol and results](uzbek_sentiment_evaluation.md)

| Uzbek evaluation | English-trained E5 | Uzbek-adapted E5 |
| --- | ---: | ---: |
| Original complaints detected | 4 / 8 | 7 / 8 |
| New holdout complaints detected | 11 / 12 | 11 / 12 |
| New holdout positives recognized | 7 / 12 | 7 / 12 |
| New holdout macro F1 | 0.743 | 0.743 |

The adapted model recognized three more complaints in the original sample. Both versions reached the same macro F1 on the new holdout and each misclassified five positive reviews. I treat these figures as pilot evidence because the size and domain of the samples limit what I can conclude about Uzbek and Russian feedback from Tashkent cafés.

![English benchmark metrics, split counts and confusion matrices for the three models.](figures/model_evaluation.png)

## Location recommendations

The scorer evaluates pedestrian infrastructure, competition, transit access and nearby demand. The browser offers competition radii of 300, 500 and 1,000 m. In Yakkasaroy the default shortlist had two of eight areas in common with a simple demand and competition-distance baseline. Moving to 300 m kept zero of the exact eight coordinates, with three reference areas within 250 m of an alternative recommendation. These comparisons illustrate sensitivity to user settings. [Rank methodology and sensitivity](location_ranking.md)

Seventeen historical review groups were linked to four mapped venues, with two venues meeting the five-group threshold. The model predicted 15 positive and two negative labels. Independent sentiment labels remain unavailable for this run. The publisher's window is 7 March to 20 June 2025. [Linkage, coverage and impact](review_supported_run.md)

The same-geography comparison over 7,449 candidates at 500 m found 2,985 score changes from the weighting denominator when four districts entered review-supported mode. The direct review contribution was zero for every candidate, with unchanged ranks and shortlist membership. The result shows that the pipeline can use review evidence and that the current historical sample provides limited support for location differentiation.

## Verification, deployment and next evaluation

The full suite passed 178 tests. An independent check compared 5,436 candidate-radius cases for a qualification overlay, and browser scoring matched Python for 67,041 candidate cases across 108 configurations. An anonymous deployment check confirmed that the survey accepts a consented submission and removes it with the withdrawal code. [Progress and deployment checks](../PROJECT_STATUS.md)

The browser demo starts with a district and competition radius. Select a mapped area to inspect its score and nearby features, compare with geography-only scoring, and export the shortlist. The repository includes packaged geography, aggregate review data, evaluation reports and local reproduction instructions. [Location explorer](https://coffeespot-tashkent.curioushotel64.chatgpt.site) · [GitHub repository](https://github.com/sonix86/CoffeeSpot-AI)

For the next evaluation, I need more consented or rights-cleared reviews linked to specific branches, independent manual labels for both classes, and a common branch-aware test split for all three models. I use OpenStreetMap features as proxies for demand and accessibility and treat the scores as a shortlist for site visits. Foot traffic, rent, available premises and site feasibility require separate field checks before making an investment decision.

## My contribution and AI assistance

I set the project priorities, reviewed the map interface and checked whether I could open the survey from my phone. I manually reviewed the initial set of 16 Tashkent café reviews. I marked 11 as positive and three as probably positive, and left two unresolved. That first review helped me see why the evaluation needed more genuine complaints. [Initial annotation results](../docs/review_source_update.md#initial-annotations-and-class-coverage)

I used Codex to help build CoffeeSpot AI and train its sentiment classifiers. That support covered review-source checks and data processing, evaluation runs, deployment and drafting this report.
