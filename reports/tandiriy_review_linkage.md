# Tandiriy review linkage verification

Checked on 13 December 2026. Nine existing Sharh version 4 records are eligible for historical single-location corroboration to the existing Tashkent café object `node/11397485150`. This conclusion applies to the publisher's review posting window, 7 March–20 June 2025; it does not claim that Tandiriy currently has only one venue.

All nine records use the source business name `Tandiriy` and describe venue or food experiences. The records supply no branch address. The verification establishes location and café eligibility. An independent sentiment annotation would be needed to assess prediction accuracy.

## Source and time boundary

The [publisher's version 4 README](https://zenodo.org/records/24057870/files/01_README.md?download=1) says the reviews were posted between 7 March and 20 June 2025. It also says posting dates, reviewer names, and source links were removed, and that 20 exact duplicates were dropped. The captured README is `data/private/sharh/source_readme_v4.md`, SHA-256 `7fe8702ae081a0e42ec19b1130782d0e903df8b4ca895421d2b379fee644913d`. The [source release](https://doi.org/10.5281/zenodo.24057870) uses CC BY-NC 4.0 and records platform-owner permission for academic research.

The source's global posting window is used as an upper bound for these records. Individual visit dates and identities remain unavailable. Nine source records do not by themselves establish nine independent customers.

## Exact venue and operator evidence

The pinned Uzbekistan OSM extract, `uzbekistan-261210.osm.pbf`, contains [Tandiriy node/11397485150](https://www.openstreetmap.org/node/11397485150) at latitude `41.3161143`, longitude `69.2451684`. Its original tags include `amenity=cafe` and `contact:instagram=https://instagram.com/tandiriy_uz`, plus contact phone and email fields. This is an existing named café point, with no nearest-place substitution or restaurant relabeling.

The [operator's contact hub](https://taplink.cc/tandiriy_uz) lists the same reservation phone and Instagram identity. It directly links its menu and one Tashkent location. Its [location link](https://yandex.uz/maps/-/CDa7v0jW) resolves to the [Tandiriy business location](https://yandex.uz/maps/org/tandiriy/78486620562/), whose public location metadata gives Tashkent, Oʻqchi Street, 5. The address is independently corroborated by the [Afisha venue entry](https://www.afisha.uz/ru/places/tandiriy). Map reviews and ratings were not used as review evidence.

The operator's hub links the [public menu folder](https://drive.google.com/drive/folders/1xy4kOjF2wQpW9gGU56Aof3qRZsjIRs0N), which contains the [Russian menu folder](https://drive.google.com/drive/folders/1IKGQutTnoabVuW61_RnmxHyvtm6mq7yc). Its [“Бар - 3.pdf” coffee page](https://drive.google.com/file/d/1pIzGSrtzBFJFpNKaK6_LqsmwxwFuJZ3C/view) explicitly offers Americano, espresso, cappuccino, latte, iced cappuccino, and coffee tonic. The public folder owner email matches the original OSM contact email. The checked one-page PDF is 1,223,199 bytes, SHA-256 `d3c9dcb76847989a7c79e4b64247f7fc927d994335225aef75bb18ff893ecc3e`.

The public Drive metadata reports that this coffee file was created on 9 January 2024 at 09:47:50.087 UTC and modified at 09:51:03.711 UTC. These are currently reported file metadata, not an independently archived historical copy. Prices are not used in the map or inference.

## Historical single-location assessment

[Afisha's 10 November 2023 opening coverage](https://www.afisha.uz/ru/restaurants/2023/11/10/tandiriy) identifies Tandiriy as Sanjar Maksudov's new Smart Group project in Tashkent City. [MyDay's 14 January 2024 venue roundup](https://myday.uz/news/eda/30-novih-zavedeniy-tashkenta) also describes the Tashkent opening. The available operator contact identity, dated venue history, exact mapped point, and the source posting cutoff support that historical location together; map-name uniqueness alone is insufficient.

Later expansion was explicitly checked. Employer recruitment material dated [31 July 2025](https://ish-bor.uz/ru/ishlar/id/25673) describes Smart Group opening a new Tandiriy branch in Khiva. A [second 31 July advertisement](https://ish-bor.uz/ru/ishlar/id/25675) and [5 August 2025 cashier advertisement](https://ish-bor.uz/ru/ishlar/id/25692) describe the same new Khiva opening. These advertisements postdate the corpus cutoff. Searches found no substantiated same-operator branch operating before 20 June 2025 besides the Tashkent City venue.

The review linkage therefore uses `verified_single_location` with an explicit historical time boundary. The recruitment advertisements describe an opening in progress; they do not establish its exact first trading day. The conclusion depends on the publisher's posting-window statement and the absence of contrary pre-cutoff branch evidence found during this check. New evidence of a pre-cutoff branch would require reopening these links. The current multibranch brand cannot be assigned to one location from its name alone for later reviews.

## Other candidates remain outside approval

| Candidate | Finding | Disposition |
| --- | --- | --- |
| FreshCa.fe | The PBF contains exact named bare POI `node/4686672776` at `41.3144712, 69.2903828`, tagged only `name=FreshCafe`. [Published address evidence](https://www.afisha.uz/ru/places/freshcafe) gives Shastri Street, 15. | Queue for separate café eligibility and operator identity work. It is absent from the café snapshots because it lacks an amenity tag; do not substitute a nearby café or broaden eligibility silently. |
| Broccoli | Existing café `node/5004373023` is real, but [the brand's sponsored branch announcement](https://sp.gazeta.uz/broccoli) describes Fidokor 7 and Broccoli Park on Shahrisabz 31B. | Branch remains ambiguous. |
| Gracia cafe | No matching named Gracia/Граци venue was found in the pinned PBF name scan. Published material describes more than one address or venue identity. | No approved exact geographic object; no substitution. |
| Fresco | Exact `Fresco`/`Фреско` café nodes `4552436096` and `4439438690` are in Samarkand near `39.67342, 66.92626`. Tashkent `Affresco` is a differently named restaurant. | No Tashkent linkage; do not merge the names. |
| Beanberry | The source record expresses a desire to visit after reading reviews. | Exclude from observed customer-experience evidence. |
| Twice Spice | Exact existing café `node/11883353169` and [operator hub](https://taplink.cc/twicespice) match the phone/social identity. The hub links an image menu; primary coffee content was not verified in this check. Search results also expose another same-name Tashkent venue. | Keep pending café and historical branch verification. |
| Giotto, Chaykof, Cake Lab, Socials, Yalpiz | Existing exclusions retain unresolved branch identity. | Remain outside approval; no arbitrary chain-branch assignment. |

The venue checks used the pinned PBF and the public sources cited above. Reproducing the row-level branch audit requires the original permission-documented Sharh archive and the private reviewed decision file. [Branch linkage method](../docs/review_linkage.md)
