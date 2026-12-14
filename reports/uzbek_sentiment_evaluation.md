# Uzbek complaint detection

The local Uzbek pilot keeps the pretrained multilingual E5 encoder frozen and fits a logistic regression classifier on **239 Sharh v4 texts** from 123 brands. The training sample has 60 negative and 179 positive reviews across business categories. For weak training labels, ratings of 1–2 must agree with exclusively negative aspect annotations, and ratings of 4–5 must agree with exclusively positive aspect annotations. A language-marker filter selects likely Uzbek texts. Only review text enters the classifier. Venue groups and deduplicated text keep held-out records separate from training. Brand-grouped weak-label validation selected `C=10`. [Sharh license and provenance](../docs/review_source_update.md)

## Results from 11 December 2026

| Evaluation sample | Measure | English-trained E5 | Uzbek-adapted E5 |
| --- | --- | ---: | ---: |
| Original Uzbek complaint review | Negative reviews detected | 4 / 8 | **7 / 8** |
| New Uzbek food-service holdout | Negative reviews detected | 11 / 12 | 11 / 12 |
| New Uzbek food-service holdout | Positive reviews recognized | 7 / 12 | 7 / 12 |
| New Uzbek food-service holdout | Macro F1 | 0.743 | 0.743 |
| Earlier Tashkent café check | Definite positive reviews recognized | 9 / 11 | 9 / 11 |

The new holdout contains 24 manually labeled reviews from 13 food-service brands, with 19 Latin-script and five Cyrillic-script Uzbek texts. Reviewers froze whole-text labels before inference. The train command excluded the brands and normalized texts from all three evaluation samples. The original complaint sample contains seven mixed reviews, which are outside the model's two classes. The café check uses the student's 11 definite labels. The original complaints show a gain on a small known set. The new holdout shows equal aggregate performance, with five positive reviews classified as negative by each model. These selected samples support an error investigation. Estimating performance and complaint rates across Tashkent cafés requires more branch-linked reviews. [Aggregate results](metrics/uzbek_sentiment_evaluation.json)

## Reproduce locally

Use the project's private, noncommercial Sharh files. The holdout CSV has SHA-256 `7c56de3e4a761d8e40e084daa075534f91eb17aa55bfaac95ab703574bbd98d5`. Supply a fresh output name when rerunning training.

```powershell
.venv/Scripts/python.exe -m scripts.train_sharh_uzbek data/private/sharh/zenodo_v4_full.json --exclude data/private/sharh/uzbek_evaluation/uzbek_holdout.csv --exclude data/private/sharh/uzbek_evaluation/original_complaints.csv --exclude data/private/sharh/tashkent_cafe_review_queue.csv --output data/private/sentiment_models/e5_uzbek.joblib
.venv/Scripts/python.exe -m scripts.evaluate_sharh_sentiment data/private/sentiment_models/e5.joblib data/private/sentiment_models/e5_uzbek.joblib data/private/sharh/uzbek_evaluation/uzbek_holdout.csv data/private/sharh/uzbek_evaluation/original_complaints.csv data/private/sharh/sharh_annotation_check.csv --output reports/metrics/uzbek_sentiment_evaluation.json
.venv/Scripts/python.exe -m src.sentiment data/private/sentiment_models/e5_uzbek.joblib data/private/sharh/uzbek_evaluation/uzbek_holdout.csv data/private/sharh/uzbek_evaluation/uzbek_holdout_predictions.csv
```
