# Coffee shop location ranking in Yakkasaroy

The 6 December 2026 OpenStreetMap pilot produced 278 scored locations and eight shortlisted search areas. The published run uses the `geography_only` mode. The sentiment pipeline can add a market-gap component once there is sufficient linked evidence from Tashkent cafés. [Geographic source and license](geography.md), [Café sentiment interface](../docs/cafe_sentiment.md)

## Candidate generation and geographic evidence

The pipeline laid a 200 m square grid over the Yakkasaroy district boundary in WGS84 / UTM zone 42N (`EPSG:32642`). Of the 352 grid points strictly inside, three intersected mapped water or restricted areas and 71 other points were more than 60 m from a qualifying mapped street or path. The retained points are exported in WGS84. The rule screens proximity and mapped access tags. Actual crossings, pavement quality and premises require a site check.

The main snapshot includes 1 km of context around the district so a place just outside the boundary can contribute to radius-based measurements. A supplementary OpenStreetMap query saved 30 valid water and restricted-use polygons intersecting the district. It returned 97 objects before clipping and geometry screening, with one unusable polygon. Its database timestamp was `2026-12-06T18:15:49Z` and retrieval finished at `23:18:03` local time. The saved polygon layer is included for offline reruns. [Saved exclusion layer](../data/raw/osm_yakkasaroy/exclusions.geojson), [Overpass query](../config/yakkasaroy-exclusions.overpassql), [OpenStreetMap contributor attribution](https://www.openstreetmap.org/copyright)

| Feature | How it is calculated |
| --- | --- |
| Competition | Counts of café groups at 300, 500 and 1,000 m, nearest mapped café and weighted intensity at the selected radius. Each café group contributes `max(0, 1 − distance / radius)`. |
| Café grouping | Merges close, same-name café records within 30 m. The snapshot has 235 café-tagged objects, reduced to 233 groups in the district and its context. Coffee retailers are excluded. Matching is conservative and status needs verification. |
| Demand facilities | Counts mapped offices, universities, residential buildings and commercial facility objects within 500 m. Offices and building footprints use separate categories. |
| Transit | Counts grouped mapped bus access points within 500 m and records nearest mapped metro station distance. Nearby entrance counts are separate. Nearest distances use the available snapshot and may omit objects beyond it. |
| Pedestrian activity | Estimated through qualifying pedestrian infrastructure length clipped to the 500 m circle. The estimate represents mapped path density. Actual foot traffic remains unmeasured. |

The source spot check examined 11 deliberately selected places. Six matched a primary published address or shared landmark, two matched published transit names, and three had street-level, historical or unresolved evidence. This desk check supports tag interpretation and flags issues for field verification. [Source spot check](geographic_validation.md)

## Suitability score

The components use fixed 0–100 curves. For a positive indicator `v`, the curve is `100 × v / (v + h)`. For competition intensity and distance to a metro station, the curve is `100 × h / (v + h)`. The half-score threshold `h` is a design assumption.

| Component | Full model weight | Geography-only weight | Normalization |
| --- | ---: | ---: | --- |
| Pedestrian infrastructure | 30% | 37.50% | Length density in km/km², half-score at 5. |
| Competition opportunity | 25% | 31.25% | Half-score at weighted intensity 3. |
| Accessibility | 15% | 18.75% | 65% bus access count and 35% metro proximity. Half-scores at three bus groups and 400 m to metro. |
| Demand facilities | 10% | 12.50% | Offices, universities, residential buildings and commercial objects contribute 35%, 25%, 20% and 20%. Half-scores at 10, 1, 12 and 5 objects, respectively. |
| Review-supported gap | 20% | Omitted | Weighted negative sentiment above 50%, moderated by the fraction of nearby cafés with sufficient evidence. |

The final score multiplies the weighted sum by `min(1, demand / 55)`. Demand is `0.55 × pedestrian score + 0.45 × facilities score`. This gate also limits scores where competition is sparse. Missing geographic components contribute zero and lower the indicator for available mapped fields. A fully populated feature row can still contain incomplete OpenStreetMap observations.

One analysis uses a single score mode for all candidates. When review evidence is available, each contributing café needs at least five independent review groups. The local aggregator shrinks sparse café probabilities toward a pooled estimate. The score caps each café's review-volume weight at 20 and counts at most one summary for grouped OSM aliases. The 50% ramp, evidence minimum and weights are exploratory design choices. Geography-only and review-supported scores use different denominators.

## Ranked areas

The shortlist selects the highest eligible score first and skips any subsequent grid point within 450 m of a selected point. The score reflects the surroundings of the coordinates. A site visit should verify available premises, pedestrian access, rent, zoning and permits before any investment decision.

| Rank | Coordinates | Score / 100 | Mapped cafés within 500 m | Nearest mapped café | Alternative shortlists within 250 m |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | 41.30636, 69.26281 | 75.34 | 1 | 497 m | 4 / 5 |
| 2 | 41.28838, 69.24602 | 72.25 | 0 | 504 m | 2 / 5 |
| 3 | 41.28479, 69.24123 | 70.83 | 2 | 252 m | 5 / 5 |
| 4 | 41.29376, 69.25559 | 70.62 | 9 | 332 m | 2 / 5 |
| 5 | 41.26320, 69.22682 | 69.91 | 2 | 288 m | 4 / 5 |
| 6 | 41.27219, 69.23640 | 69.41 | 1 | 374 m | 1 / 5 |
| 7 | 41.28836, 69.25318 | 69.36 | 7 | 108 m | 3 / 5 |
| 8 | 41.26856, 69.24594 | 69.22 | 1 | 499 m | 4 / 5 |

The first area is 208 m from the nearest mapped metro station and has 17 mapped office objects and three mapped bus access groups within 500 m. The displayed nearby café is tagged as a general café, so it needs a direct competition check. The third area stayed within 250 m of at least one shortlisted point in every alternative scenario. CSV records preserve part-scores, geographic feature availability, evidence-based explanations, coordinates, nearby café IDs and a direct map link. [Shortlist CSV](../data/processed/location_recommendations.csv), [All candidate scores](../data/processed/candidate_scores.csv)

![Scores across the district and eight shortlisted areas](figures/location_recommendations.png)

## Baseline and sensitivity

The simpler baseline equally weights a saturating count of nearby office and university objects and a capped nearest café distance. It uses the same candidates and spacing filter. Variations of the full score change competition radius, factor weights or grid spacing, one setting at a time. The tests compare rank correlation where the same coordinates exist, exact overlap and nearby alternatives. [Parameters and per-scenario results](metrics/location_ranking.json)

| Setting | Spearman rank correlation | Exact shortlist overlap | Reference areas within 250 m of the alternative |
| --- | ---: | ---: | ---: |
| Simple demand and competitor-distance baseline | 0.607 | 2 / 8 | 4 / 8 |
| 300 m competition radius | 0.912 | 0 / 8 | 3 / 8 |
| 1,000 m competition radius | 0.871 | 1 / 8 | 4 / 8 |
| Higher weight for low competition | 0.907 | 5 / 8 | 6 / 8 |
| Higher weight for transit | 0.927 | 4 / 8 | 5 / 8 |
| 250 m candidate grid | 1.000 across 11 shared points | 1 / 8 | 7 / 8 |

Changing the competition radius reordered the top sharply even when the district-wide ordering was broadly similar. The 250 m grid samples different points, making spatial proximity more informative than exact overlap. These checks describe stability. Independent assessments of business feasibility are still needed.

## Verification and reproduction

All 278 scored coordinates were inside the district boundary. The minimum geodesic separation among the shortlist was 565.91 m. Rechecking the eight nearest-café distances against the cited mapped coordinates with a WGS84 ellipsoid yielded a maximum difference of 0.198 m from the projected values. A separate exhaustive distance scan of qualifying street geometries agreed within 0.004 m across the eight areas. [Machine-readable checks](metrics/location_validation.json)

```powershell
.venv/Scripts/python.exe -m src.geo_features
.venv/Scripts/python.exe -m src.rank_locations
.venv/Scripts/python.exe -m scripts.verify_location_ranking
```

These commands read the stored snapshot offline. The ranked output is an exploratory shortlist of areas for a site visit. The project has no observed business outcome data or district pedestrian counts for calibration.
