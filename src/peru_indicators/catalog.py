"""An offline dictionary of indicator definitions, without observation data."""

from __future__ import annotations

import json
import unicodedata
from importlib.resources import files


def _definitions() -> list[dict]:
    directory = files("peru_indicators").joinpath("definitions")
    definitions, ids = [], set()
    for resource in sorted(directory.iterdir(), key=lambda item: item.name):
        if not resource.is_file() or not resource.name.endswith(".json"):
            continue
        records = json.loads(resource.read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise ValueError(f"Definition resource {resource.name} must contain a list.")
        for indicator in records:
            indicator_id = indicator["id"]
            if indicator_id in ids:
                raise ValueError(f"Duplicate indicator ID: {indicator_id!r}.")
            ids.add(indicator_id)
            definitions.append(indicator)
    return definitions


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
