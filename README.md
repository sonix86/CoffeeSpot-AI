# CoffeeSpot AI

**AI-Powered Coffee Shop Location Recommendation System for Tashkent**

CoffeeSpot AI is a CSAI-3210 university project by Sofiya Raxmankulova at Webster University in Tashkent. It will help an entrepreneur shortlist areas to visit when looking for a site for a new coffee shop. The first pilot covers Yakkasaray district.

The intended app uses mapped competitor, demand and accessibility data alongside sentiment evidence where reviews are available. It will show an interactive map, five to ten ranked areas, the evidence behind each score, and coverage and uncertainty information. Each result is a search area that needs on-site and property checks.

## Current status

The workspace contains the data feasibility work and the design for the application. Follow [project status](PROJECT_STATUS.md) for completed work and outstanding requirements.

- [Architecture and evaluation design](docs/architecture.md)
- [Yakkasaray geographic inspection and map](reports/geography.md)
- [Legacy product review inspection](reports/legacy_review_inspection.md)
- [Café review source and permission checks](docs/review_collection.md)
- [Original review survey draft](docs/coffee_shop_review_form.md)

There is no confirmed Tashkent café review training set. No machine-learning or ranking metrics, deployed application or screenshots are available at this stage.

## How the AI components will connect

The pretrained multilingual E5 model encodes review text as vectors. A trained logistic regression classifier uses those vectors to predict sentiment. Café-level sentiment and review coverage then contribute to the site-ranking calculation. Evaluation will compare the majority, TF-IDF and E5 approaches on identical duplicate-group-aware splits. Macro F1 is the primary metric. The geographic scoring component combines measured distances and derived proxies with clearly documented weights.

## Reproduce the inspections and proposal draft

Use Python 3.11 in an isolated environment. The commands below use the Windows launcher and PowerShell. The geographic inspection reads the stored snapshot without an API call. The legacy inspection reads pinned upstream CSVs, validates the binary CSV's checksum, and saves aggregate results without storing raw review text. The proposal builder uses Arial on Windows or DejaVu Sans on Linux.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-data.txt
.venv/Scripts/python.exe -m src.inspect_geography
.venv/Scripts/python.exe scripts/inspect_legacy_reviews.py --json reports/metrics/legacy_reviews.json --figure reports/figures/legacy_review_inspection.png
.venv/Scripts/python.exe reports/build_proposal.py
```

The pinned CSV contains 1,172 product reviews, 930 positive labels, 242 negative labels, and 168 exact duplicate occurrences beyond the first. Stars reconstruct the labels. Raw reviews from this source require separate rights verification for training or redistribution. [Original product-review repository](https://github.com/sssplash6/uzbek-sentiment-analysis)

The proposal draft is saved in [`output/pdf`](output/pdf/proposal_raxmankulova.pdf). Pass `--repository` with the verified CoffeeSpot AI GitHub root when that repository is established.

## Data and interpretation

Geographic work uses OpenStreetMap and credits OpenStreetMap contributors under the ODbL. The pilot snapshot contains 745 points of interest inside Yakkasaray, including 91 café-tagged objects. Fourteen of these explicitly carry a coffee-shop cuisine tag. Coverage depends on mapping activity and the currency of tags. A café tag indicates a mapped venue for screening. A pedestrian proxy estimates relative activity from mapped factors. A location score supports a site visit and requires separate checks of premises, zoning, rent and permits. [OpenStreetMap copyright and license](https://www.openstreetmap.org/copyright)

The [review collection plan](docs/review_collection.md) describes the evidence standard for review rights, the fallback survey, data access and manual annotation. Keep private inputs and consent records out of the repository.

## AI use

ChatGPT and Codex assisted with planning, source research, Python inspection scripts, data checks, documentation and proposal drafting. The repository records the evidence and methods for review and reproduction. The student will verify the code and results, conduct the training and evaluation, and present the work.
