import pytest

from src.sentiment_keywords import keyword_signals


@pytest.mark.parametrize(
    ("text", "signal", "match"),
    [
        ("Мне НЕ ПОНРАВИЛОСЬ!", "negative_cue", "не понравилось"),
        ("Мне не нравится.", "negative_cue", "не нравится"),
        ("I don’t like the tea.", "negative_cue", "don't like"),
        ("I dont like the tea.", "negative_cue", "dont like"),
        ("I did not like the tea.", "negative_cue", "did not like"),
        ("Qahva yoqmadi.", "negative_cue", "yoqmadi"),
        ("Мазаси ёқмади.", "negative_cue", "ёқмади"),
        ("Неплохо!", "positive_cue", "неплохо"),
        ("Нет претензий.", "positive_cue", "нет претензий"),
        ("Not bad.", "positive_cue", "not bad"),
        ("No complaints!", "positive_cue", "no complaints"),
        ("Gap yo‘q!", "positive_cue", "gap yo'q"),
        ("Шикоятим йўқ.", "positive_cue", "шикоятим йўқ"),
    ],
)
def test_phrase_matches(text, signal, match):
    assert keyword_signals(text) == {"keyword_signal": signal, "keyword_matches": [match]}


@pytest.mark.parametrize(
    "text",
    [
        "Не.",
        "dont",
        "Yo‘q.",
        "Не знаю.",
        "Я не пил кофе.",
        "I don't have cash.",
        "Я не могу сказать, что не понравилось.",
        "Я не могу сказать,что мне это не понравилось.",
        "I can't say I didn't like it.",
        "Неплохо бы добавить десерт.",
        "The note says 'not badminton'.",
        "Нравится, но не. Понравилось ли остальное?",
    ],
)
def test_withholds_cues_without_a_supported_sentiment_phrase(text):
    assert keyword_signals(text) == {"keyword_signal": "no_cue", "keyword_matches": []}


def test_reports_mixed_cues_in_text_order_without_repetition():
    assert keyword_signals("Отличный сервис, но кофе не понравился. Серьёзно, не понравился.") == {
        "keyword_signal": "mixed_cues",
        "keyword_matches": ["отличный сервис", "не понравился"],
    }


def test_mixed_english_review_retains_both_cues():
    assert keyword_signals("I don't like the coffee, but the desserts were good.") == {
        "keyword_signal": "mixed_cues",
        "keyword_matches": ["don't like", "desserts were good"],
    }
