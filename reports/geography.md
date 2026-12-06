# Geographic data inspection

## Pilot scope and provenance

The pilot covers Yakkasaroy district in Tashkent. Candidate generation can use the district polygon as its allowable area. The data also includes observations within 1,000 m of the polygon to support future distance calculations near district edges. Places in that context have an empty district field because their district was not assigned by this extract.

The project inspected the current administrative tagging for [OpenStreetMap relation 2443769](https://www.openstreetmap.org/relation/2443769) and saved its polygon from one [Nominatim relation lookup](https://nominatim.openstreetmap.org/lookup?osm_ids=R2443769&format=jsonv2&polygon_geojson=1). The observed relation was version 61, tagged as `admin_level=6`, with last relation edit `2026-04-17T20:19:09Z`. The polygon lookup finished on `2026-12-06T22:32:59+05:00`. Shapely validated the polygon, and its computed area in WGS 84 / UTM zone 42N was 14.10 km². Treat the polygon as an OpenStreetMap mapping of the district suitable for an exploratory pilot. The [Tashkent city administration's place-name publication](https://api.tashkent.uz/upload/storage/2026/01/%D0%96%D0%BE%D0%B9_%D0%BD%D0%BE%D0%BC%D0%BB%D0%B0%D1%80%D0%B8_%D0%9B%D0%BE%D1%82%D0%B8%D0%BD.pdf#page=47) also identifies Yakkasaroy as a district in Tashkent. The source report uses the city's `Yakkasaroy` spelling and the proposal may use `Yakkasaray` in English.

One [Overpass API](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) query downloaded 21,450 OpenStreetMap objects in a box enclosing the district and its buffer. The API's base timestamp was `2026-12-06T17:34:19Z` and the completed retrieval was `2026-12-06T22:36:11+05:00`. The [query](../config/yakkasaroy.overpassql), [provenance metadata](../data/raw/osm_yakkasaroy/metadata.json) and processed copy preserve the extract. The first transfer stopped before the full response arrived. A subsequent compressed transfer completed, parsed as JSON and contained no Overpass error remark. [Geofabrik's dated Uzbekistan extracts](https://download.geofabrik.de/asia/uzbekistan.html) are an available alternative for future collection if the public instance is unavailable. OSMnx was reviewed as a possible later routing tool. The project found the [national portal's dataset instructions](https://data.egov.uz/user.pdf) and [Tashkent's Open Data Portal](https://opendata.tashkent.uz/). A licensed, district-level pedestrian-count series was not obtained for this pilot.

© OpenStreetMap contributors. The geographic extract is available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Include [OpenStreetMap attribution](https://www.openstreetmap.org/copyright) on publications and maps made from the data and observe the [OSMF guidelines](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) for sharing a derivative database. The project chart and map use no third-party base tiles.

## Inspected files

| File | Purpose and fields |
| --- | --- |
| [district.geojson](../data/raw/osm_yakkasaroy/district.geojson) | One WGS84 polygon. Properties contain `district`, `osm_id`, `osm_relation_version`, `osm_relation_version_at`, `admin_level`, `source`, `geometry_source` and `retrieved_at`. |
| [pois.geojson](../data/raw/osm_yakkasaroy/pois.geojson) | WGS84 point features. Properties contain `osm_id`, `name`, `source`, selected OSM `tags`, a list of `categories`, `district` and `position_method`. |
| [streets.geojson](../data/raw/osm_yakkasaroy/streets.geojson) | WGS84 LineString features for selected `highway` tags. Properties contain `osm_id`, `name`, `source`, selected OSM `tags` and `length_in_district_m`. The full way is kept when any segment intersects the 1 km buffer. Meter lengths inside the district use the projected intersection with the polygon. |
| [cafes.csv](../data/raw/osm_yakkasaroy/cafes.csv) | One row per selected café or coffee retailer. `cafe_id` matches the POI `osm_id`. Fields also include `name`, `latitude`, `longitude`, `district`, `category`, `coffee_shop_tag`, `position_method`, `source` and `retrieval_date`. The boolean flag reports whether the literal `coffee_shop` value occurs in the semicolon-separated `cuisine` tag. |
| [metadata.json](../data/raw/osm_yakkasaroy/metadata.json) | Attribution, license, Overpass endpoint, source database timestamp, retrieval timestamp, query digest, CRS, buffer distance, record counts and quality checks. |

OSM data is stored in longitude, latitude order in GeoJSON. CSV stores the two coordinates in explicitly named columns. `mapped_node` uses the mapped node position. `bbox_center` uses the center returned by Overpass for a mapped way or relation, which can differ from the site's entrance or even fall outside a non-convex feature. IDs are stable within their OSM object type and include the type to avoid node, way and relation ID collisions.

## Actual sample records

| OSM object | Mapped name | Selected category | Latitude | Longitude |
| --- | --- | --- | ---: | ---: |
| [node/3661835110](https://www.openstreetmap.org/node/3661835110) | Black Bear Kofi | Café | 41.2900070 | 69.2592871 |
| [node/4141391289](https://www.openstreetmap.org/node/4141391289) | Bon! | Café | 41.2794873 | 69.2475345 |
| [node/10586761375](https://www.openstreetmap.org/node/10586761375) | Impact.T | Coworking office | 41.2718034 | 69.2318836 |
| [node/1775892797](https://www.openstreetmap.org/node/1775892797) | Kosmonavtlar | Metro station | 41.3051618 | 69.2647207 |
| [way/264256564](https://www.openstreetmap.org/way/264256564) | Vega centre | Mall | 41.2599880 | 69.2237066 |

The [official Tashkent metro map](https://uzmetro.uz/en/metro-xaritasi) lists Kosmonavtlar on the Oʻzbekiston line. This confirms the station name and type from an independent source. The map extract's other venues and coordinates still need sample validation before the ranking is evaluated.

## Measured coverage and quality

The output contains 1,965 point objects and 10,499 street ways in the study area and its buffer. The district itself contains 745 point objects and 3,614 street ways with a positive mapped length inside. There were 384 node positions and 361 bounding-box centers among the district points. The principal category counts are shown in the chart. Some objects carry several categories. A mapped organization, building and transit platform describe different units, so add their counts only with a defined feature calculation.

![Counts of selected mapped features in Yakkasaroy](figures/geography_counts.png)

![Map of selected mapped features and roads in Yakkasaroy](figures/geography_coverage.png)

- Of the 91 café-tagged objects in the district, 14 carry `coffee_shop` in `cuisine` and 52 have no cuisine tag. Thirteen café objects and 295 of all district point objects have an empty name after checking mapped fallback names. Some unnamed entries are ordinary unnamed building footprints. The [café](https://wiki.openstreetmap.org/wiki/Tag:amenity=cafe) and [coffee retailer](https://wiki.openstreetmap.org/wiki/Tag:shop=coffee) tags have separate meanings. Two objects met the coffee retail rule in the district. General café-tagged objects are a broad competitor proxy whose precision needs checking.
- The point export contains zero repeated OSM IDs and zero same-name café pairs within 30 m in the district. The same screening flagged 18 same-name bus mapping pairs within 30 m. For example, [node/13297153505](https://www.openstreetmap.org/node/13297153505) and [node/3709141358](https://www.openstreetmap.org/node/3709141358) both use the name Bobur maydoni and their mapped positions are 15.5 m apart. Bus stop positions, platforms and both roadside directions can legitimately carry the same name. Review these pairs before using the count as a distinct-stop feature. Name matching misses unnamed duplicates and businesses mapped with different names.
- `office_site` can describe a company, public office or other organization. `office_building` captures the explicit building tag separately. Universities and primary/secondary schools are recorded independently of higher education building footprints. These counts show mapped supply of amenities and infrastructure. They provide indirect proxies for activity. Employment, pedestrian volume, opening status and spend are unmeasured.
- District geography is an initial one-district snapshot. The buffer reduces edge effects for radii up to 1 km when the relevant features are correctly mapped. A nearest competitor or metro station outside that context can be missed. The observed road and path segmentation depends on mapping choices and does not encode a calibrated pedestrian model.

The complete measured values, missing-name counts, duplicate-screening results and context category counts are in [geography.json](metrics/geography.json).

## Reproduction

From the repository root, generate the report figures and metrics entirely offline from the included geographic snapshot.

```text
python -m src.inspect_geography
```

Regenerate the snapshot files from an existing local capture with `python -m src.collect_geography`. This reads `data/.cache/overpass_yakkasaroy.json.gz` by default. `--cache` accepts another path with the same capture format. `--refresh` explicitly makes a single fresh Overpass request, updates the cache and rewrites the exported files using the existing boundary. A new request may yield different rows as the map changes. The refresh is a collection-time action, independent of the future app. Follow the [Overpass usage guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) and keep the app on cached data. The [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) requires app identification and limits public instance use to at most one request per second. The saved boundary keeps inspection and future application runs off that service.
