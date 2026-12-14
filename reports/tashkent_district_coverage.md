# Tashkent district location rankings

The district list follows the 12 areas published by the Tashkent City Administration. Each available district has its own OpenStreetMap snapshot and saved feature bundles for competition radii of 300 m, 500 m and 1 km. In the dashboard, changing **District** automatically updates the map, ranking, area details and shortlist CSV. [Tashkent City Administration district list](https://tashkent.uz/uz/districts)

## Geographic sources

The eleven new snapshots use Geofabrik's Uzbekistan extract with an OpenStreetMap replication timestamp of `2026-12-10T21:21:06Z`. The district boundaries use administrative relations. Each snapshot retains relevant points and streets in a 1 km buffer so objects across district borders contribute to distance and competition measures. The collector includes mapped water and restricted polygons for candidate screening. Each snapshot lists its boundary relation, extract checksum, date and license in `metadata.json`. [Geofabrik Uzbekistan downloads](https://download.geofabrik.de/asia/uzbekistan.html), [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

The original Yakkasaroy snapshot and featured ranking come from 6 December 2026. Each district uses the same geographic scoring rules. Scores support a site visit and depend on map coverage. The district results in this release use mapped geography because linked, eligible branch review evidence is still unavailable. [Yakkasaroy pilot methodology](location_ranking.md), [Café review requirements](../docs/cafe_sentiment.md)

## Candidate coverage at 500 m

| District | Candidate points | Shortlisted areas |
| --- | ---: | ---: |
| Bektemir | 434 | 8 |
| Chilonzor | 572 | 8 |
| Mirobod | 357 | 8 |
| Mirzo Ulugbek | 636 | 8 |
| Olmazor | 665 | 8 |
| Sergeli | 760 | 8 |
| Shayxontohur | 603 | 8 |
| Uchtepa | 581 | 8 |
| Yakkasaroy | 278 | 8 |
| Yangihayot | 518 | 8 |
| Yashnobod | 1,176 | 8 |
| Yunusobod | 869 | 8 |
| **Total** | **7,449** | **96** |

The default shortlist uses at least 450 m between points in the same district. Changing the radius can change individual scores and shortlisted areas.

## Verification

Checks covered all 36 district and radius scenarios, including candidate coordinates inside each boundary, district-specific identifiers, finite scores and eight shortlisted areas with at least 450 m separation. The full suite passed 114 tests with the optional collector dependency available. A separate audit checked the source layers and coordinate transformations. The browser check selected Mirobod, applied its settings and displayed its 357 candidates and eight recommended areas.

![Mirobod district map in the local dashboard](screenshots/district-mirobod.jpg)

## Rebuild the offline data

Use Python 3.11 and install the optional `osmium==4.3.2` dependency for PBF collection. The dashboard reads the packaged district data and does not require Osmium or a network connection. The full country PBF can remain in a local cache. Use a fresh output root for a new collection so the existing snapshots remain available during validation.

```powershell
.venv/Scripts/python.exe -m pip install osmium==4.3.2
.venv/Scripts/python.exe -m src.collect_tashkent --pbf data/.cache/uzbekistan-261210.osm.pbf --source https://download.geofabrik.de/asia/uzbekistan/uzbekistan-261210.osm.pbf --retrieved-at $retrievedAt --output-root tmp/tashkent-rebuild
.venv/Scripts/python.exe -m src.dashboard_data --rebuild --district mirobod --snapshot tmp/tashkent-rebuild/osm_mirobod --output tmp/tashkent-rebuild/dashboard_features_mirobod.json.gz
```

Set `$retrievedAt` to the extract download time as an ISO 8601 timestamp with a UTC offset. The collector defaults to the eleven districts added after the original pilot. Pass `--district` to select individual districts for collection or bundle generation.
