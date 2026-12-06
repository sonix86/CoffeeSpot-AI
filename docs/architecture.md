# CoffeeSpot AI architecture

The design starts with one district in Tashkent. The app will rank areas in which an entrepreneur can search for a site. Each result represents a geographic search area, and a site visit is needed to confirm premises, rent, access and applicable rules.

```mermaid
flowchart LR
    reviews[Permitted café review text] --> e5[Pretrained multilingual E5 embeddings]
    e5 --> lr[Trained logistic regression]
    lr --> evidence[Café-level sentiment and coverage]
    osm[OpenStreetMap boundary, points and paths] --> candidates[Candidate generation and local features]
    candidates --> ranking[Location ranking with score contributions]
    evidence --> ranking
    ranking --> app[Streamlit map and shortlist]
```

## Sentiment and evaluation

Language Models is the pretrained embedding component. `intfloat/multilingual-e5-small` encodes minimally cleaned texts into 384-dimensional vectors. Apply the model card's `query: ` prefix for classification and use the same normalization at training and inference. The student trains a scikit-learn logistic regression model on the vectors. That model produces a binary prediction and class probabilities. Keep ratings, provider IDs, duplicate IDs and café IDs out of the model inputs. Use café IDs to join predictions to the map and to group evaluation examples. [Multilingual E5 model card](https://huggingface.co/intfloat/multilingual-e5-small)

Use an exact text hash and a normalized duplicate key for grouping. When testing unseen cafés, use groups that keep shared duplicate clusters and all reviews of any one café together. Hold out the final test set before tuning and fit learned preprocessing inside each training fold. Use the same group splits for the majority baseline, TF-IDF with logistic regression, and E5 with logistic regression. Select word or character TF-IDF and classifier settings on validation only. Report macro F1, accuracy, per-class precision and recall, F1, confusion matrices and representative errors. Report language subsets when sample sizes support interpretation. Evaluate on independently annotated café reviews when available, with product-domain results reported as separate transfer evidence if usage rights are established.

## Geography and ranking

Store source geometry in WGS84 and use a local metric CRS for distances. Start with a 200 m grid and test the spacing. Generate points strictly inside the verified district and use mapped water, paths and streets to filter obviously unsuitable points. Include context across the district boundary so edge candidates can still see nearby competitors and facilities. Allow 300 m, 500 m and 1 km competitor counts. Report the search limit when no competitor is mapped close enough to establish a distance.

Keep raw geographic measures alongside the normalized score components. Use pedestrian network evidence for the activity proxy, transit for accessibility, and offices, universities, housing and commerce for nearby demand. This limits overlap between components. Initial weights are 30% for pedestrian activity, 25% for competition opportunity, 20% for sentiment-supported market gap, 15% for accessibility and 10% for nearby demand facilities. All components use a 0–100 scale. Competition opportunity decreases as distance-weighted competition increases. Use a documented demand gate so low competition cannot carry weak-demand candidates.

Shrink café-level sentiment estimates toward a pooled baseline when only a few reviews are available. Publish the counts, café coverage and gate for stronger claims. An unsupported market-gap contribution is zero and its evidence field is missing. Display a clearly labeled geography-only score when all candidates in an analysis have missing sentiment. Keep score definitions comparable within each analysis and explain the scoring mode in the UI. Use facility counts, distances and review coverage to generate explanations directly from evidence.

Apply minimum spacing to the final shortlist. Check a sample of POIs, candidate accessibility and distances manually. Compare the shortlist with a demand-and-competitor-distance baseline, report top-k overlap across weights and radii, and document geographic uncertainty. Collect independent site assessments if available. The project estimates relative suitability and has no business outcome dataset for evaluating profitability.

## Runtime and deployment

Precompute geographic features and approved café-level aggregates. Load the resulting snapshots in Streamlit and recompute weights and rankings from those features. Keep review storage and model training outside the public app runtime. A public app will contain approved aggregates and OSM attribution on its map. Streamlit Community Cloud can deploy directly from a GitHub repository. Docker on Hugging Face Spaces is an alternative if the project needs a container. Verify access and performance with a separate browser session after authorized deployment. [Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud), [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker)
