"""Lightweight offline English singularisation and word-form helpers.

Zero external dependencies; avoids naive rstrip('s') mangling of words
such as address, status, categories, boxes, companies, and classes.
"""

from typing import Set

_INVARIANT = {
    "address", "access", "alias", "analysis", "basis", "bias", "bonus", "boss",
    "bus", "business", "campus", "canvas", "chaos", "class", "crisis", "cross",
    "data", "diagnosis", "focus", "gas", "glass", "goods", "grass", "guess",
    "loss", "mass", "minus", "news", "pass", "plus", "process", "progress",
    "series", "species", "status", "stress", "success", "thesis", "virus",
    "this", "yes", "has", "was", "is", "as", "us",
}

_IRREGULAR = {
    "people": "person",
    "children": "child",
    "men": "man",
    "women": "woman",
    "feet": "foot",
    "teeth": "tooth",
    "geese": "goose",
    "mice": "mouse",
    "indices": "index",
    "matrices": "matrix",
    "vertices": "vertex",
    "analyses": "analysis",
    "diagnoses": "diagnosis",
    "theses": "thesis",
    "crises": "crisis",
    "bases": "basis",
    "statuses": "status",
    "addresses": "address",
    "classes": "class",
    "businesses": "business",
    "processes": "process",
    "aliases": "alias",
    "campuses": "campus",
    "bonuses": "bonus",
    "buses": "bus",
    "taxes": "tax",
    "boxes": "box",
    "quizzes": "quiz",
    "leaves": "leaf",
    "lives": "life",
    "knives": "knife",
    "wives": "wife",
    "wolves": "wolf",
    "shelves": "shelf",
    "halves": "half",
    "loaves": "loaf",
    "thieves": "thief",
    "calves": "calf",
}

_IE_PLURALS = {
    "movies": "movie",
    "cookies": "cookie",
    "calories": "calorie",
    "series": "series",
    "species": "species",
    "ties": "tie",
    "pies": "pie",
    "lies": "lie",
    "dies": "die",
}

_OE_S_ONLY = {"shoes", "toes", "foes", "canoes", "hoes"}


def singularize(word: str) -> str:
    """Return a clean lowercase singular form of an English noun or identifier."""
    w = word.lower().strip()
    if not w or len(w) <= 2:
        return w
    if w in _INVARIANT:
        return w
    if w in _IRREGULAR:
        return _IRREGULAR[w]
    if w in _IE_PLURALS:
        return _IE_PLURALS[w]
    if w in _OE_S_ONLY:
        return w[:-1]
    if w.endswith("ies") and len(w) >= 4 and w[-4] not in "aeiou":
        return w[:-3] + "y"
    if w.endswith(("sses", "shes", "ches", "xes", "zes")) and len(w) >= 5:
        return w[:-2]
    if w.endswith("oes") and len(w) >= 5:
        return w[:-2]
    if w.endswith(("ss", "us", "is", "os")):
        return w
    if w.endswith("s"):
        return w[:-1]
    return w


def pluralize_simple(word: str) -> str:
    """Return a simple regular plural form for matching table/column names."""
    w = word.lower().strip()
    if not w:
        return w
    if w.endswith(("s", "sh", "ch", "x", "z")):
        return w + "es"
    if w.endswith("y") and len(w) >= 2 and w[-2] not in "aeiou":
        return w[:-1] + "ies"
    return w + "s"


def word_forms(word: str) -> Set[str]:
    """Return lowercase singular/plural variants for whole-word schema matching."""
    w = word.lower().strip()
    if not w:
        return set()
    sing = singularize(w)
    forms = {w, sing, pluralize_simple(sing)}
    if not sing.endswith("s"):
        forms.add(sing + "s")
    return forms
