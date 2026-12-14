from scripts.train_sharh_uzbek import exclusions, training_rows


def review(text, business_name, rating, *polarities):
    return {
        "text": text,
        "business_name": business_name,
        "business_category": "Food service",
        "user_rating": rating,
        "aspects": [{"polarity": polarity} for polarity in polarities],
    }


def test_training_excludes_heldout_brand_variants_and_punctuated_duplicates(tmp_path):
    holdout = tmp_path / "holdout.csv"
    holdout.write_text("review_id,review_text\nheldout,Xizmat juda yomon!\n", encoding="utf-8")
    records = {
        "heldout": review("Xizmat juda yomon!", "Held Out", 1, "negative"),
        "branch": review("Ovqat yaxshi emas", "Held Out (Branch)", 1, "negative"),
        "duplicate": review("XIZMAT JUDA YOMON.", "Other", 1, "negative"),
        "inconsistent": review("Ovqat juda mazali", "Other", 1, "positive"),
        "mixed": review("Ovqat yaxshi lekin xizmat yomon", "Other", 2, "positive", "negative"),
        "negative": review("Xizmat juda sekin", "Other", 2, "negative"),
        "positive": review("Ovqat juda yaxshi", "Other", 5, "positive"),
    }

    assert training_rows(records, *exclusions(records, [holdout])) == [
        ("Xizmat juda sekin", "negative", "other"),
        ("Ovqat juda yaxshi", "positive", "other"),
    ]
