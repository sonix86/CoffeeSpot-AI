# Coffee shop review data feasibility

## Open the local participant form

The digital survey accepts original feedback in Uzbek, Russian and English for the [verified Yakkasaray pilot branches](../data/templates/pilot_cafes.csv). The interface is available in Russian, Uzbek Latin and English. Review language labels also cover Uzbek Cyrillic and mixed-language feedback. The form requests adult, recent firsthand visits and explicit consent for private storage and academic use. It records the chosen branch, language, text and optional visit month. Each participant gets a private code for withdrawing their response through the same form.

```powershell
.venv/Scripts/python.exe -m streamlit run review_survey.py --server.address 127.0.0.1 --server.port 8502
.venv/Scripts/python.exe -m src.review_intake --status
```

Open [the local survey](http://127.0.0.1:8502) on the operator's computer. The first submission creates `data/private/review_intake.sqlite3`. The collection records the consent version and stores a digest of the withdrawal code. Responses expire after 90 days and the next intake, status, export or withdrawal operation removes expired rows. Recruitment takes place separately with real customers. The pilot target is 20–30 usable responses across the verified branches.

Create an operator-only queue for redaction and annotation after responses arrive.

```powershell
.venv/Scripts/python.exe -m src.review_intake --export
```

The default destination is `data/private/review_queue.csv`. Choose a new private filename for each fresh export to preserve any annotation work. Open original text in a text editor or import the text column as plain text. Remove any identifying information before annotating and keep labels blank until manually assessed. Export snapshots and derived files need separate cleanup after withdrawal or expiry. Refresh the authorized review IDs before reusing copies for training. The study reports aggregate results and keeps individual replies in private storage.

## Initial source check

The 6 December 2026 check found related corpora and no confirmed source with the necessary permission and branch linkage. On 10 December the release documentation confirmed academic reuse of the Sharh corpus, and the project imported 16 distinct Tashkent café reviews into a separate private queue for noncommercial academic work. These reviews have brand/city linkage and await overall sentiment annotation, with the branch field blank. The survey continues to collect consented, branch-linked responses. The approximate 500-review goal is a collection target. [Sharh source update](review_source_update.md)

## Sources checked

| Source | What the source provides | Project decision |
| --- | --- | --- |
| Google Maps and Places API | Supported review display within the Places API rules. Google Maps Platform terms §3.2.3 restrict saving user reviews and using Maps content to train, test, or validate models. | Exclude from the review corpus. [Google Maps Platform terms](https://cloud.google.com/maps-platform/terms), [Places API policies](https://developers.google.com/maps/documentation/places/web-service/policies) |
| Yandex Maps and Geosearch | The public service terms §5.7 restrict copying and processing. Geosearch terms §1.2 restrict server storage of search responses except under the stated storage arrangement for organization information. | The documentation did not establish permission to collect review text for this corpus. [Yandex Maps terms](https://yandex.com/legal/maps_termsofuse/en/), [Geosearch terms](https://yandex.com/dev/tariffs/doc/en/geosearch/terms/) |
| 2GIS Uzbekistan and Places API | Uzbekistan license §§6.1–6.2 restrict extraction and further use. Uzbekistan API terms §5.2 restrict retention and further processing under the directory API agreement. The current public Places documentation describes review availability filtering and says review text retrieval is unsupported. | Exclude from the review corpus. [Uzbekistan license](https://law.2gis.uz/licensing-agreement/ru), [Uzbekistan API terms](https://law.2gis.uz/api-rules/ru), [Places API review filtering](https://docs.2gis.com/en/api/search/places/examples/filtering#by-reviews-availability) |
| Matlatipov et al. Tashkent restaurant corpus and UzABSA | The 2022 paper reports 8,210 cleaned rating-labeled restaurant reviews crawled from Google Maps. The UzABSA release lists 6,175 sentences from 2,982 restaurant reviews and a CC BY-NC 4.0 label. The published UzABSA examples and schema concern aspect-level sentiment. | Use the papers as methodological references. The project did not verify permission for raw Google Maps reviews or a documented link from the text to individual coffee shop branches. The reported sizes come from the authors. [2022 paper](https://ceur-ws.org/Vol-3315/paper14.pdf), [UzABSA paper](https://aclanthology.org/2024.sigul-1.47/), [UzABSA dataset card](https://huggingface.co/datasets/Sanatbek/aspect-based-sentiment-analysis-uzbek) |
| Commeta Sharh business corpus, version 4.0 | The Zenodo record lists CC BY-NC 4.0, 5,038 reviews, 630 businesses and 23 domains. The pinned JSONL export has 3,608 records. The release README documents platform permission for academic research. | Imported 16 reviews across three identifiable Tashkent café brands for private noncommercial academic review. The rows need manual overall sentiment labels and carry no branch ID. [Sharh source update](review_source_update.md), [Publisher README](https://zenodo.org/records/24057870/files/01_README.md?download=1) |
| Tashkent Cafe Market Analysis | The repository lists rating, review count, and venue information manually collected from Google Maps. It provides no documented review text field. | Cannot support text sentiment training. [Repository](https://github.com/MuslimaAbdumavlonova/tashkent-cafe-analysis) |

For new third-party sources, keep a dated record of the source, version, reviewer permissions, allowed storage and processing, and any deployment or sharing conditions. Access to a file or permission to inspect an academic paper does not establish permission to reproduce its underlying reviews. A café can help invite customers to contribute their own text. A pre-existing café-provided export requires documentation of the café's authority and the scope of the contributors' permission.

## Plan B for the pilot district

1. Build the branch list from verified café records in the selected district. Check that each branch is operating and serves coffee. Assign or reuse a stable `cafe_id` for each branch. Record the location source separately from the review source.
2. Start with a pilot target of 20–30 usable responses spread over the verified branches where practical. Invite voluntary feedback from adult customers with firsthand visits within the last six months, using a neutral prompt and a mix of venues, weekdays, weekends, and times. Use the local survey in a language the participant understands. Ask for one original response per participant per branch. The student controls recruitment and can obtain the café's permission if soliciting on-site. For paper collection, complete the placeholders in the [participant form draft](coffee_shop_review_form.md).
3. Record the branch, language, and optional visit month. Give participants a random response code so they can request withdrawal without providing contact information. Review the returned text privately and redact identifying details before annotation. Store the source and a record of the consent version for each retained response. The digital survey provides a 90-day response window and self-service withdrawal.
4. Review the pilot for usable yield, venue coverage, language coverage, and counts by sentiment label. Extend recruitment toward 500 usable responses as time and participation allow. Seek a broader range of visits and venues if one class or language is sparse. Record the actual recruitment channels, class and branch counts, rejected responses, and resulting selection bias.
5. If there are too few usable examples for a meaningful independent test, report the sample and complete the geographic prototype with review coverage shown as unavailable. A separately documented, rights-cleared legacy product-review experiment may exercise the pipeline and assess transfer only when a local review set becomes usable.

## Data from collection to evaluation

Maintain private, access-restricted intake and working files. Keep only the fields required for the project. Avoid collecting contact details, account IDs, precise visit times, GPS, photos, or receipts. Keep the withdrawal code and consent version in a private intake log linked to `review_id`. Share only redacted text with designated annotators. Remove a withdrawn record from active data and rebuild affected artifacts when applicable. Publish aggregate results within the scope of the consent. Keep participant rows out of Git and deployment. Uzbekistan's personal data law sets out anonymization requirements for research involving personal data. [Uzbekistan Law on Personal Data, Articles 16–17](https://www.lex.uz/docs/4396428)

Copy the [header-only review CSV template](../data/templates/reviews_template.csv) into private storage to start a working dataset. Use UTF-8 and preserve the original language and script. The template has no review rows.

| Column | Meaning |
| --- | --- |
| `review_id` | Random unique identifier generated for each independent response. |
| `cafe_id` | Stable identifier for the verified branch. Leave blank if uncertain. Unmatched reviews can be considered for text work if otherwise eligible and are excluded from site-level aggregation. |
| `review_text` | Reviewer-authored text with personal identifiers redacted. This is the only classifier input. |
| `language` | `uz-Latn`, `uz-Cyrl`, `ru`, `en`, `mixed`, `other`, or `und` for undetermined. Confirm the language during intake as feasible. |
| `rating` | Optional 1–5 score when separately permitted. The pilot form omits it. Keep it hidden during labeling and outside model inputs. |
| `sentiment_label` | `positive`, `negative`, `mixed`, `neutral`, or blank when the label is pending. The initial binary task uses `positive` and `negative`. |
| `label_source` | `manual_single` or `manual_adjudicated` after review. Record rating-derived or model-generated labels explicitly if such a permitted source is used later. |
| `visit_month` | Optional `YYYY-MM` of the firsthand visit. Leave blank if unknown. |
| `source` | Use `consented_survey` for this pilot. Record other sources separately if later accepted. |
| `duplicate_group_id` | Assigned during duplicate detection. Exact and normalized duplicates share one ID. |

## Annotation and quality checks

- Label the overall customer experience conveyed by the text. Use `positive` when favorable feedback dominates and `negative` when an unfavorable experience dominates. Use `mixed` when clear praise and criticism coexist with no dominant judgment, and `neutral` for factual text with no clear sentiment. Flag unclear or unusable texts for review. Record why rows are excluded from the binary comparison.
- Have two annotators working independently label the held-out reviews where feasible. Give them the same rubric and review text while withholding ratings, each other's labels, branch identifiers, and model output. Resolve disagreements and record the final label and agreement before adjudication. Document whether any part of the holdout was labeled by just one person.
- Assign duplicate groups from the exact and normalized text before splitting and manually review near-duplicate candidates. Keep each group within one split. Where feasible, group by both branch and duplicate group by joining overlapping groups before partitioning, so a branch or duplicated response cannot appear in multiple splits.
- Freeze a holdout with both classes before comparing models. Tune with training and validation data. Report the actual numbers of reviews and branches per split, plus exclusions and coverage by language. If the data cannot support a branch-held-out comparison, report the split actually used and the remaining overlap.
- Aggregate predictions only for verified branches, with review counts and coverage. For sparse samples, suppress branch-specific themes where disclosure could identify respondents. Use review counts and uncertainty in the ranking, and leave the sentiment contribution unavailable where coverage is absent.
