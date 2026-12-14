# Sharh academic café review source

On 10 December 2026, CoffeeSpot AI collected 16 existing reviews from a noncommercial academic release for a separate Tashkent café text study. This is a private, unlabeled candidate queue for human review. The seven-branch Yakkasaray survey and the location ranking continue to use their own evidence.

## Provenance and permission

Sanatbek Matlatipov published version 4.0 of *An Annotated Corpus of Uzbek Business Reviews for Aspect-Based Sentiment Analysis* on Zenodo on 8 November 2026. The release README attributes its reviews to Sharh, states that platform owner Commeta granted permission for academic research, and specifies CC BY-NC 4.0. It reports that reviewer names, posting dates and links were removed. The original texts and the selected queue are stored locally in the Git-ignored `data/private/sharh` folder. Use of this pilot is limited to the noncommercial academic scope. [Zenodo release](https://doi.org/10.5281/zenodo.24057870), [Publisher README](https://zenodo.org/records/24057870/files/01_README.md?download=1), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)

The official `uzbek_multi_domain_absa.jsonl` asset contains **3,608** parsed records. Its 1,740,851-byte payload matches the Zenodo API's MD5 `066dc4fb3c50e9535de20b091ab9d474`. Its SHA-256 is `b563cad44b554e5ff8f7f1372e6ca5bf818c58dc7e60440881a51a6f93111090`. The README describes 5,038 records for the larger corpus and calls the JSONL equivalent, so the measured 3,608 denominator is specific to this pinned asset. [Official file metadata](https://zenodo.org/api/records/24057870)

## Accepted names and counts

The importer matches three café names exactly after Unicode normalization, case folding and collapsing whitespace. Independent venue references substantiate the names and their Tashkent presence. The dataset provides a business name and no per-review branch address, so `cafe_id` stays blank. Pie Republic has multiple locations in Tashkent.

| Deposited business name | Reviews retained | Venue evidence |
| --- | ---: | --- |
| FreshCa.fe | 1 | The dated local business catalogue identifies the distinctive name, café category and 15 Shastri Street in Mirzo Ulugbek. The Afisha venue entry corroborates the name and address. [Golden Pages](https://www.goldenpages.uz/uz/company/?Id=91523), [Afisha](https://www.afisha.uz/uz/places/freshcafe) |
| Pie Republic | 13 | Its investor's case study identifies a Tashkent café and a second location. The airport operator independently confirms another café under the same brand in Tashkent. [Investor case study](https://www.investinvisions.com/wp-content/uploads/2025/02/IIV_Broschuere_Follow-the-Impact_DE_2025.pdf#page=14), [Uzbekistan Airports](https://t.me/s/uzbairportsuz?after=3794) |
| Arrows & Sparrows Uzbekistan | 2 | The operator lists this café by its full local name and places it in Tashkent City Park. [Memories Group](https://www.memoriesgroup.uz/our-projects) |

All 16 records have distinct source identifiers and normalized text. FreshCa.fe and Arrows & Sparrows Uzbekistan contribute few examples, while Pie Republic accounts for 13 of 16. Socials Cafe and other ambiguous matches are outside this queue. For example, the operator lists Socials branches in both Tashkent and Namangan. [Socials operator branch list](https://www.memoriesgroup.uz/our-projects)

The queue carries the text, source, license, source release and a brand/city linkage with unverified branch status. Review-level labels, ratings, exact visit timing and language are blank. The aspect labels in the deposit provide a separate annotation task and were omitted. Read the selected texts privately to check applicability, remove identifying details and assign overall sentiment manually before measuring model performance. The small, brand-skewed queue can support an exploratory error check. A diverse held-out set is still needed for a robust conclusion about Tashkent cafés.

## Initial annotations and class coverage

The student supplied 11 definite positive labels and three tentative positive labels. Two responses had no definite label. No response received a negative ground-truth label. The frozen English-trained E5 classifier agreed with nine of the 11 definite positive labels and with all three tentative labels. This check describes recall on the small annotated positive subset. Negative-class recall and macro F1 need independently labeled examples from both classes.

The full `uzbek_multi_domain_absa_full.json` archive was checked separately. Its 4,024,826 bytes matched the published MD5 `952930ef853e69f2cb385d8ea3b8ce3a`, and it contained 5,038 records. The same three confirmed brands matched the same 16 source IDs and texts. This full-file comparison added no examples for those brands. Star ratings were used as a search aid and kept outside the annotation and classifier input. [Full archive metadata](https://zenodo.org/api/records/24057870)

## Branch-linked follow-up | 13 December 2026

The current branch-linked follow-up admits 17 independent groups across four branches after a focused audit of 68 records. It resolves the five U Babushki texts with explicit venue-classification evidence and adds nine historically linked Tandiriy records. One promotional record and fifty unresolved records remain excluded. The publisher states that these reviews were posted between 7 March and 20 June 2025; individual dates were removed. This bounds historical linkage and does not make the corpus current customer feedback. The follow-up preserves the original 16-row annotation queue and does not increase the source corpus size. [Latest reviewed run](../reports/review_supported_run.md), [earlier three-review snapshot](../reports/review_collection_expansion.md)

## Reproduce the private queue

```powershell
.venv/Scripts/python.exe -m scripts.prepare_sharh_cafes
```

The script downloads the pinned file when the local source is absent, checks the official checksum and keeps output in `data/private/sharh/tashkent_cafe_review_queue.csv` by default. Provide a new `--output` path to reproduce the queue without overwriting a previous file. The code preserves selected review text with surrounding whitespace trimmed and adds documented source and linkage fields.
