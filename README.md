# CoffeeSpot AI

**AI-Powered Coffee Shop Location Recommendation System for Tashkent**

[Academic project report](reports/final_project_report.md) · [Report PDF](output/pdf/coffeespot_final_report.pdf)

CoffeeSpot AI helps an entrepreneur shortlist areas to visit when looking for a site for a new coffee shop in Tashkent.

The app uses mapped competition, demand and accessibility data. It shows an interactive map, five to ten ranked areas, the evidence behind each score and the available-data indicator. Local sentiment can inform the score when eligible café review evidence is available. Each result is a search area that needs on-site and property checks.

## Run the dashboard

The public web version covers all twelve districts and includes interactive map controls, adjustable scoring priorities, CSV export, and historical café review coverage. Its browser ranking matched Python across 108 district, radius and weight combinations, including the switch to map-only scoring. The public build uses derived area-level review estimates and aggregate model evaluation results. [CoffeeSpot AI on GitHub Pages](https://sonix86.github.io/CoffeeSpot-AI/)

Use Python 3.11 from the repository root. The app reads a saved geographic snapshot and starts with the verified 500 m ranking. The first screen includes an interactive map, adjustable ranking settings, and a downloadable shortlist. The other pages show the evaluation and methodology.

```powershell
git clone https://github.com/sonix86/CoffeeSpot-AI.git
cd CoffeeSpot-AI
py -3.11 -m venv .venv
.venv/Scripts/python.exe -X utf8 -m pip install -r requirements.txt
.venv/Scripts/python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open [localhost:8501](http://127.0.0.1:8501). Choose a **District**, **Café search radius** and number of **Areas to show**. Results update automatically. Select a numbered map point or an area card to see its score and nearby places below the map. **Save this shortlist** downloads the results as CSV. Advanced weights are under **Adjust scoring priorities**. [District coverage and data sources](reports/tashkent_district_coverage.md)

![CoffeeSpot AI location dashboard](reports/screenshots/explore-locations-redesign.jpg)

The app serves the selected district's map and geographic features from disk. Rebuild a feature bundle after updating its snapshot with `.venv/Scripts/python.exe -m src.dashboard_data --rebuild --district mirobod`. Omit `--district` to rebuild the original Yakkasaroy bundle. The current app runs locally. For a future Streamlit Community Cloud deployment, the entry point is `app.py`, with Python 3.11 and the root `requirements.txt`. [Streamlit Community Cloud app dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)

The local app automatically loads approved aggregates from `data/processed/cafe_sentiment.csv`. The linked pilot has **17 independent review groups across four branches**. Tandiriy has nine and U Babushki has five. Both meet the evidence threshold. Coverage for Arrows & Sparrows and Podushechnaya is limited. Review-supported scoring runs in four districts at the default 500 m radius, including neighboring catchments. The direct market-gap contribution is zero in this run, and the recommendation order stays the same. Both dashboards show the historical review period and distinguish the separately qualified restaurant serving coffee. Set `COFFEESPOT_CAFE_SENTIMENT` to another approved file in the local app or to an empty string to disable loading. [Latest reviewed run and limitations](reports/review_supported_run.md), [café sentiment interface](docs/cafe_sentiment.md)

## Build the standalone web version

With the dashboard dependencies installed, build and serve the frontend locally. The export uses the checked-in geographic snapshots and café aggregates.

```powershell
.venv/Scripts/python.exe -m scripts.export_public_dashboard
.venv/Scripts/python.exe -m http.server 8000 --bind 127.0.0.1 --directory output/public-dashboard
```

Open [localhost:8000](http://127.0.0.1:8000). The browser assets are in [`web`](web). The build writes map data and attribution notices to `output/public-dashboard/data`.

GitHub Pages publishes the generated files from the root of the `gh-pages` branch. To update the site, build the dashboard and commit the generated files, including `.nojekyll`, to that branch.

## Collect local café reviews

The public participant form accepts original feedback for seven verified branches. Respondents can choose Russian, Uzbek or English and get a private withdrawal code after submission. [Open the public survey](https://coffeespot-survey.curioushotel64.chatgpt.site)

To run the separate local form, use the following command on the operator's computer.

```powershell
.venv/Scripts/python.exe -m streamlit run review_survey.py --server.address 127.0.0.1 --server.port 8502
```

[Open the local survey](http://127.0.0.1:8502). The [collection guide](docs/review_collection.md) covers the consent, response count and private annotation export. [Verified pilot branches](reports/review_pilot_roster.md)

The initial private Sharh annotation queue contains 16 café reviews. The focused linkage audit now covers 68 records across eleven café-like names: 17 approved, one promotional record and fifty unresolved records. Only approved records enter geographic aggregation. The five previously pending U Babushki texts have been resolved through documented venue classification; a historical source window supports nine Tandiriy records before its later Khiva expansion. [Sharh provenance](docs/review_source_update.md), [current linkage decisions and limits](reports/review_supported_run.md)

## Current status

The workspace contains a local Streamlit dashboard, a sentiment training and inference pipeline, and offline location rankings by district. Follow [project status](PROJECT_STATUS.md) for completed work and outstanding requirements.

- [Architecture and evaluation design](docs/architecture.md)
- [Yakkasaray geographic inspection and map](reports/geography.md)
- [Location shortlist, map, verification and sensitivity results](reports/location_ranking.md)
- [Legacy product review inspection](reports/legacy_review_inspection.md)
- [External restaurant sentiment benchmark data](docs/sentiment_benchmark_data.md)
- [Model comparison, confusion matrices and error analysis](reports/model_evaluation.md)
- [Café sentiment aggregation inputs and outputs](docs/cafe_sentiment.md)
- [Café review source and permission checks](docs/review_collection.md)
- [Original review survey draft](docs/coffee_shop_review_form.md)

The external restaurant benchmark has 1,000 manually labeled English sentences. On its 150-row test split, E5 + logistic regression obtained **0.9400 macro F1**, compared with **0.8267** for TF-IDF + logistic regression and **0.3333** for the majority baseline. A separate small Uzbek food-service holdout obtained **0.743 macro F1**. The public geographic explorer is available, and the local review-supported pipeline now has sufficient sample size for two branches. A larger independently labeled local evaluation and field verification remain open. The 17 linked inference records are not a new accuracy test. [Uzbek evaluation](reports/uzbek_sentiment_evaluation.md), [current integration evidence](reports/review_supported_run.md)

## How the AI components connect

The pretrained multilingual E5 model encodes review text as vectors. A trained logistic regression classifier uses those vectors to predict sentiment. The evaluation compares majority class, TF-IDF plus logistic regression, and E5 plus logistic regression on identical duplicate-group-aware splits. Macro F1 is the primary metric. Reviewed local inference records carry a text-specific branch manifest and their own review scope while retaining the model's training scope. Café-level predictions and review coverage feed the geographic scorer; two current branch samples meet the five-group gate. The unchanged classifier predicted 15 positive and two negative records, with one separately flagged for review rather than manually overriding its prediction.

## Train and evaluate the sentiment models

Use Python 3.11. On the first run the encoder downloads the pinned E5 ONNX graph and tokenizer, verifies them against SHA-256 hashes, and caches them locally. The graph and tokenizer total about 487 MB. E5 runs on CPU.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -X utf8 -m pip install -r requirements-model.txt
.venv/Scripts/python.exe scripts/prepare_uci_yelp.py
.venv/Scripts/python.exe -m src.train data/private/uci_yelp_reviews.csv --dataset "UCI Yelp restaurant sentences (English)" --scope external_pilot
.venv/Scripts/python.exe -m src.sentiment data/private/sentiment_models/e5.joblib data/private/uci_yelp_reviews.csv data/private/sentiment_models/e5_predictions.csv
```

The prediction example scores every input review. Use the held-out scores from the training report for evaluation. The fitted classifiers are `majority.joblib`, `tfidf.joblib` and `e5.joblib`. The same private directory holds the split manifest and test errors. A prediction CSV lists label probabilities and the training scope without copying review text. With the OSM café allowlist, the aggregator rejects predictions from the external pilot.

Add `--keyword-check` to the prediction command for two optional columns. `keyword_signal` reports a negative cue, positive cue, mixed cues, or no cue. `keyword_matches` lists the matched short expressions. The rules check phrases in Russian, English and Uzbek, including positive uses of negation such as `not bad`. The original model label and probabilities are preserved. Use these cues to prioritize manual review. Evaluation still uses independently labeled review text.

For Uzbek reviews, select the locally fitted `e5_uzbek.joblib` artifact with the same prediction command. Its academic evaluation covers the original complaints, a separate venue holdout, and the earlier café praise samples. [Uzbek complaint evaluation and commands](reports/uzbek_sentiment_evaluation.md)

```powershell
.venv/Scripts/python.exe -X utf8 -m pip install pytest==8.4.2
.venv/Scripts/python.exe -m pytest -q tests/test_review_data.py tests/test_sentiment.py tests/test_cafe_sentiment.py
```

## Reproduce the original Yakkasaray ranking

The offline pilot scored 278 Yakkasaray candidates and shortlisted eight search areas. It uses mapped geography while local review evidence is pending. Add the geographic packages to the model environment, then run the snapshot, ranking and verification commands from the repository root.

```powershell
.venv/Scripts/python.exe -X utf8 -m pip install pyproj==3.7.2 shapely==2.1.2
.venv/Scripts/python.exe -m src.geo_features
.venv/Scripts/python.exe -m src.rank_locations
.venv/Scripts/python.exe -m scripts.verify_location_ranking
```

The [recommendation CSV](data/processed/location_recommendations.csv) includes part-scores, nearest café distance, coordinates, explanations and OpenStreetMap links. Pass `--radius 300` or `--radius 1000` to change the competition distance. `--sentiment` accepts approved local café aggregates produced by `src.cafe_sentiment`. The default ranking command writes the CSVs, a map and sensitivity metrics. [Ranking methodology and results](reports/location_ranking.md)

## Reproduce the inspections and proposal draft

Use Python 3.11 in an isolated environment. The commands below use the Windows launcher and PowerShell. The geographic inspection reads the stored snapshot without an API call. The legacy inspection reads pinned upstream CSVs, validates the binary CSV's checksum, and saves aggregate results without storing raw review text. The proposal builder uses Arial on Windows or DejaVu Sans on Linux.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-data.txt
.venv/Scripts/python.exe -m src.inspect_geography
.venv/Scripts/python.exe scripts/inspect_legacy_reviews.py --json reports/metrics/legacy_reviews.json --figure reports/figures/legacy_review_inspection.png
.venv/Scripts/python.exe reports/build_proposal.py --repository https://github.com/sonix86/CoffeeSpot-AI
```

The pinned CSV contains 1,172 product reviews, 930 positive labels, 242 negative labels, and 168 exact duplicate occurrences beyond the first. Stars reconstruct the labels. Raw reviews from this source require separate rights verification for training or redistribution. [Original product-review repository](https://github.com/sssplash6/uzbek-sentiment-analysis)

The three-page proposal includes the current project repository link. [Proposal PDF](output/pdf/proposal_raxmankulova.pdf)

## Data and interpretation

Geographic work uses OpenStreetMap and credits OpenStreetMap contributors under the ODbL. The pilot snapshot contains 745 points of interest inside Yakkasaray, including 91 café-tagged objects. Fourteen of these explicitly carry a coffee-shop cuisine tag. Coverage depends on mapping activity and the currency of tags. A café tag indicates a mapped venue for screening. A pedestrian proxy estimates relative activity from mapped factors. A location score supports a site visit and requires separate checks of premises, zoning, rent and permits. [OpenStreetMap copyright and license](https://www.openstreetmap.org/copyright)

The [review collection plan](docs/review_collection.md) describes the evidence standard for review rights, the fallback survey, data access and manual annotation. Keep private inputs and consent records out of the repository.

## AI use

I used Codex to help put CoffeeSpot AI together and train its sentiment classifiers.

## 2 AI areas that I use:

I chose two AI areas for my project : Language Models and Classical Machine Learning.
For the first AI area I chose pretrained multilingual E5-small language model which will be used to generate embeddings (numerical representation) of the customer reviews. So each review will be represented by 384 numerical values.
The second AI area I chose was Logistic Regression which is a classical machine learning algorithm. It will be trained on positive and negative reviews and will be able to predict the sentiment of the text. The E5 embeddings will be used as input for Logistic Regression.

For collecting geographic information of the existing cafes, universities, office buildings, residential buildings, pedestrian infrastructure and public transport, I used OpenStreetMap. Candidate locations are generated by the system, which consists of 200 metres grid. 7,449 possible candidate locations are analyzed in 12 districts of Tashkent.
Current cafes have a variable competition score based on the quantity and distance. The closer they are to the candidate, the more influence they have. For example, a coffee shop that is 100 m further away will have a higher impact on competition than one that is 400 m away.
Universities/offices, residential and commercial buildings represent higher estimates of demand as students and employees could be potential customers and nearby activity respectively, whereas public transport and pedestrian path improve accessibility and help in estimating convenience of walking respectively.
Scoring Algorithm:
Pedestrian infrastructure - 30%
Competition - 25%
Customer sentiment - 20%
Transport accessibility - 15%
Nearby demand facilities - 10%
Customer sentiment can be used to infer potential market opportunities. Customer’s negative feedback about other cafes close by may indicate their unsatisfied needs. The system needs to have at least 5 independent reviews groups for each cafe before it can be used in sentiment evidence in a recommendation. In this pilot, the contribution from the direct sentiment evidence is zero and the recommendations are based on the geographic factor.
The system sums the scores of all these factors and lowers the overall score in the case of low customer demand estimates. The locations are then ranked with the highest to lowest scores keeping at least 450 metres between them.
As an illustration, the best rated area (Yakkasaray) scored 75.34 out of 100. This area has 17 offices mapped in the area and has one café located within 500 metres and the nearest metro station is at 208 metres distance. The value of 75.34 is obtained from OpenStreetMap data through a weighted scoring system which takes into account various factors such as pedestrian facilities, competition of cafes, accessibilities and demand etc.
