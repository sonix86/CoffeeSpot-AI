"""Recognize a small set of review phrases for advisory sentiment cues."""

import re

from .review_data import normalized_duplicate_text


_RUSSIAN_DISLIKE = r"не\s+(?:понравил(?:ось|ся|ась|ись)|нрав(?:ится|ятся|илось|ился|илась|ились))"
_ENGLISH_DISLIKE = r"(?:do\s+not|does\s+not|did\s+not|don'?t|doesn'?t|didn'?t)\s+like"

# Match from left to right so a recognized outer negation consumes its entire
# expression before a nested cue can be counted.
_PATTERN_GROUPS = (
    ("ignore", (
        rf"не\s+(?:могу|можем|мог|могла)\s+сказать(?:\s*,\s*|\s+)что\s+(?:мне\s+)?(?:это\s+)?{_RUSSIAN_DISLIKE}",
        rf"(?:can\s+not|cannot|can'?t)\s+say\s+(?:that\s+)?i\s+{_ENGLISH_DISLIKE}",
        r"(?:неплохо|не\s+плохо)\s+бы",
    )),
    ("negative_cue", (
        _RUSSIAN_DISLIKE,
        r"не\s+рекомендую",
        r"(?:не\s+вкусн|невкусн)(?:о|ый|ая|ые|ое)",
        _ENGLISH_DISLIKE,
        r"(?:would\s+not|wouldn'?t)\s+recommend",
        r"yoqmadi|yoqtirmadim|yaxshi\s+emas|tavsiya\s+qilmayman",
        r"ёқмади|ёқтирмадим|яхши\s+эмас|тавсия\s+қилмайман",
    )),
    ("positive_cue", (
        r"неплохо|не\s+плохо|нет\s+претензий|без\s+нареканий",
        r"отличн(?:ый\s+сервис|ое\s+обслуживание)",
        r"not\s+bad|no\s+complaints?|can'?t\s+complain",
        r"(?:coffee|tea|desserts?|service|food)\s+(?:was|were|is|are)\s+(?:great|excellent|delicious|good)",
        r"gap\s+yo'?q|yomon\s+emas|shikoyatim\s+yo'?q",
        r"гап\s+йўқ|ёмон\s+эмас|шикоятим\s+йўқ",
    )),
)
_CUES = re.compile(
    r"(?<!\w)(?:"
    + "|".join(f"(?P<{name}>{'|'.join(patterns)})" for name, patterns in _PATTERN_GROUPS)
    + r")(?!\w)"
)


def keyword_signals(text: str) -> dict[str, str | list[str]]:
    """Return recognized cues and distinct normalized matches in text order."""
    normalized = normalized_duplicate_text(text)
    matches = {
        match.group(): match.lastgroup
        for match in _CUES.finditer(normalized)
        if match.lastgroup != "ignore"
    }
    signals = set(matches.values())
    signal = "mixed_cues" if len(signals) > 1 else next(iter(signals), "no_cue")
    return {"keyword_signal": signal, "keyword_matches": list(matches)}
