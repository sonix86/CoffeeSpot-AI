# Data for the restaurant sentiment benchmark

The first sentiment experiment uses 1,000 manually labeled English sentences from restaurant reviews in the UCI Sentiment Labelled Sentences dataset. This external benchmark exercises the training and evaluation pipeline while collection of Tashkent café reviews is pending. Its scores measure this benchmark's selected clear-polarity sentences. The source supplies no café or branch IDs, so it cannot contribute sentiment to Tashkent location scores or support a branch-held-out test.

## Source and use

The UCI Machine Learning Repository provides the authors' Sentiment Labelled Sentences deposit under CC BY 4.0. The reference paper describes the separate manual sentence labels, based on a sample of restaurant reviews from the Yelp Dataset Challenge. The source's label `1` means positive and `0` means negative. The input has no star-rating field. [UCI dataset and license](https://doi.org/10.24432/C57604), [Kotzias et al. paper, Section 5.1](https://datalab.ics.uci.edu/papers/kdd2015_dimitris.pdf#page=5)

This experiment uses the official UCI deposit as a local noncommercial academic benchmark. Yelp's current bulk dataset is distributed under a separate academic agreement with restrictions, and additional upstream permissions for public redistribution and deployment were not verified for this review text. Keep the raw subset, input CSV and trained artifacts local. [Yelp Dataset Terms of Use](https://s3-media0.fl.yelpcdn.com/assets/srv0/engineering_pages/f64cb2d3efcc/assets/vendor/Dataset_User_Agreement.pdf)

## Reproduce the input

Run from the repository root with Python 3.11 or later. The adapter uses the standard library.

```powershell
python scripts/prepare_uci_yelp.py
```

The adapter fetches the [official UCI archive](https://archive.ics.uci.edu/static/public/331/sentiment%2Blabelled%2Bsentences.zip), checks the Yelp member's SHA-256 hash, stores that member in `data/private/uci_sentiment_labelled_sentences_yelp.tsv`, and creates `data/private/uci_yelp_reviews.csv`. The private directory is Git-ignored. Subsequent runs reuse and revalidate the local member. The archive downloaded on 6 December 2026 had SHA-256 `afc26626d710899948693e1a61405dce197f57ffa719fa1130d346b4cc095343`. The source member hash is `c76468b7b5c6e56a0804d728345c5f84aa2142ddb214420f61cc9cfd4c00d2ea`.

Each exported `review_id` identifies a sentence by its source line number. The adapter strips outer whitespace, assigns `en` to `language`, maps the existing labels to `positive` and `negative`, sets the source fields, and leaves `cafe_id` blank. Duplicate sentences are preserved for group assignment by the training pipeline.

| Observed in exported CSV | Count |
| --- | ---: |
| Labeled English review sentences | 1,000 |
| Positive labels | 500 |
| Negative labels | 500 |
| Repeated text occurrences after the first identical sentence | 4 |
| Repeated occurrences after NFKC, case folding, and whitespace normalization | 4 |
| Text groups with conflicting labels under that normalization | 0 |
| Missing café IDs | 1,000 |

The balanced labels and selection of clearly positive or negative text are properties of the benchmark. The balance and ease of classification may differ from feedback submitted by Tashkent coffee shop customers. The benchmark also supplies no Russian or Uzbek examples.
