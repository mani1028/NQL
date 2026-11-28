"""Optional offline normalization for common Hindi, Telugu and Tenglish query phrases."""

import re
import unicodedata
from typing import Mapping, Optional


_COMMANDS = {
    "చూపించు": "show", "చూపించండి": "show",
    "ఎంత మంది": "count", "ఎంతమంది": "count", "సంఖ్య": "count", "ఉన్న": "with",
    "సగటు": "average", "మొత్తం": "total",
    "दिखाओ": "show", "दिखाइए": "show", "की संख्या": "count",
    "कितने": "count", "कितनी": "count", "वाले": "with",
    "औसत": "average", "कुल": "total",
    "chupinchu": "show", "choopinchu": "show", "entha mandi": "count",
    "unnaru": "", "sagatu": "average", "mottam": "total",
}

_COMPARATORS = {
    "కంటే ఎక్కువ": "over", "కంటే తక్కువ": "under",
    "से अधिक": "over", "से ज्यादा": "over", "से कम": "under",
    "kanna ekkuva": "over", "kanna takkuva": "under",
}


class QuestionNormalizer:
    """Map common query words and administrator-supplied terms to planner vocabulary.

    Keys in `terms` are business phrases and values are schema aliases. This
    adapter implements a fixed vocabulary and preserves double-quoted text.
    """

    def __init__(self, terms: Optional[Mapping[str, str]] = None):
        supplied = {
            unicodedata.normalize("NFC", term).casefold(): alias
            for term, alias in (terms or {}).items()
            if term.strip()
        }
        self.terms = {**_COMMANDS, **supplied}
        phrases = self._alternatives(self.terms)
        comparators = self._alternatives(_COMPARATORS)
        self.comparisons = re.compile(
            rf"(?<!\w)(\d+(?:\.\d+)?)\s+({comparators}){self._right_boundary}",
            re.IGNORECASE,
        )
        self.words = re.compile(
            rf"{self._left_boundary}({phrases}){self._right_boundary}", re.IGNORECASE
        )

    _left_boundary = r"(?<![\w\u0900-\u097f\u0c00-\u0c7f])"
    _right_boundary = r"(?![\w\u0900-\u097f\u0c00-\u0c7f])"

    @staticmethod
    def _alternatives(terms):
        return "|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True))

    def __call__(self, question: str) -> str:
        segments = re.split(r'("[^"]*")', unicodedata.normalize("NFC", question))
        for index in range(0, len(segments), 2):
            segment = self.comparisons.sub(
                lambda match: f"{_COMPARATORS[match[2].casefold()]} {match[1]}", segments[index]
            )
            segments[index] = self.words.sub(lambda match: self.terms[match[1].casefold()], segment)
        return "".join(segments).strip()
