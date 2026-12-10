"""An offline dictionary of indicator definitions, without observation data."""

from __future__ import annotations

import json
import unicodedata
from importlib.resources import files


def _definitions() -> list[dict]:
    resource = files("peru_indicators").joinpath("definitions", "indicators.json")
    return json.loads(resource.read_text(encoding="utf-8"))


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def search(text: str) -> list[dict]:
    """Find definitions by ID, bilingual label, or alias, entirely offline.

    Matching ignores case and accents and requires every whitespace-separated
    search term. Empty text returns no matches. Each call returns fresh records.
    """
    if not isinstance(text, str):
        raise TypeError("Search text must be a string.")
    terms = _normalize(text).split()
    if not terms:
        return []
    matches = []
    for indicator in _definitions():
        searchable = " ".join(
            [indicator["id"], *indicator["label"].values(), *indicator["aliases"]]
        )
        normalized = _normalize(searchable)
        if all(term in normalized for term in terms):
            matches.append(indicator)
    return sorted(matches, key=lambda indicator: indicator["id"])


def describe(indicator_id: str) -> dict:
    """Return an indicator's definition and sources, not dataset availability.

    IDs are exact and case-sensitive. Unknown IDs raise ValueError; use search()
    to discover IDs from a label or phrase. The returned record is independent
    of records returned by previous calls.
    """
    if not isinstance(indicator_id, str):
        raise TypeError("Indicator ID must be a string.")
    definitions = _definitions()
    for indicator in definitions:
        if indicator["id"] == indicator_id:
            return indicator
    available = ", ".join(indicator["id"] for indicator in definitions)
    raise ValueError(
        f"Unknown indicator {indicator_id!r}. Available indicators: {available}. "
        "Use search() to find an indicator by name."
    )
