# Sentiment model evaluation

**Benchmark.** The experiment uses 1,000 English restaurant-review sentences from the UCI Sentiment Labelled Sentences deposit, with 500 positive and 500 negative labels. This is an external benchmark of clearly labeled restaurant text. It contains zero local Tashkent café reviews and no café identifiers. [Data provenance, license, and reproduction](../docs/sentiment_benchmark_data.md)

## Method

Seed 42 assigned 996 normalized duplicate groups to a shared 700-row training split, a 150-row validation split and a 150-row test split. The class counts were 350/350, 75/75 and 75/75. All rows of a duplicate group stayed in the same split. The source supplies no venue IDs, so venue-held-out evaluation remains pending. Model input is review text only.

- The majority baseline uses scikit-learn's `most_frequent` strategy. The training split tied at 350 examples per class, so the baseline predicted the first sorted class, negative.
- TF-IDF evaluated word unigrams and bigrams and character 3–5 grams with the same logistic regression choices. The selected model used character n-grams within word boundaries and `C=10`. Its vectorizer was fitted on training text.
- Multilingual E5-small provided frozen 384-dimensional embeddings. The CPU ONNX pipeline prepended `query: `, masked padding in mean pooling and L2-normalized each vector. The selected logistic regression used `C=3`. Both logistic regressions used balanced class weights. [Pinned E5 implementation](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3)

Macro F1 on validation determined each model's settings and the selected model. Test results were computed after those choices.

## Held-out results

| Model | Validation macro F1 | Test macro F1 | Test accuracy | Correct of 150 |
| --- | ---: | ---: | ---: | ---: |
| Majority class | 0.3333 | 0.3333 | 0.5000 | 75 |
| TF-IDF + logistic regression | 0.7528 | 0.8267 | 0.8267 | 124 |
| **Multilingual E5 + logistic regression** | **0.9400** | **0.9400** | **0.9400** | **141** |

On this split, E5 scored 0.1133 higher on macro F1 than TF-IDF and correctly classified 17 more examples. The dataset has a single recorded language, English. [Machine-readable metrics and tuning runs](metrics/model_evaluation.json)

![Model scores, class counts and confusion matrices](figures/model_evaluation.png)

| E5 class | Precision | Recall | F1 | Support |
| --- | ---: | ---: | ---: | ---: |
| Negative | 0.9342 | 0.9467 | 0.9404 | 75 |
| Positive | 0.9459 | 0.9333 | 0.9396 | 75 |

E5 mislabeled four negative and five positive sentences. The reviewed errors included an approving idiom read as negative (`uci-yelp-0273`), a food contamination report that contains little explicit sentiment language and was read as positive (`uci-yelp-0881`), and a complaint conveyed through a decision never to return that was read as positive (`uci-yelp-0207`). These examples show how literal wording and implicit sentiment can diverge. The full error list stays in `data/private/sentiment_models/test_errors.csv`.

## Reproduction and local use

The [README](../README.md#train-and-evaluate-the-sentiment-models) gives the training and prediction commands. A second training run reproduced the metrics JSON and split manifest byte for byte in the same environment. The trained artifacts carry `model_scope=external_pilot`. Reopening `e5.joblib` and scoring the 150 held-out rows reproduced the recorded confusion matrix. Each row's two probabilities summed to one. The raw dataset, split manifest, prediction rows and fitted classifiers remain local.

The external results support the model choice for this pilot. The balanced benchmark excluded ambiguous sentiment and provides no evidence about Uzbek or Russian performance, venue-held-out generalization or the quality of site recommendations. The next training input is a permission-cleared, manually labeled Tashkent café dataset with café IDs. The local OSM aggregation rejects predictions scoped to the external pilot.
