"""Load and query explicit, versioned local datasets without network access."""

from __future__ import annotations

from collections.abc import Collection
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _number(value: object) -> bool:
    if type(value) is int:
        return True
    return type(value) is float and math.isfinite(value)


def _records(document: dict, key: str) -> list[dict]:
    records = document.get(key)
    _require(isinstance(records, list), f"{key} must be a list.")
    _require(all(isinstance(record, dict) for record in records),
             f"{key} must contain objects.")
    return records


def _fields(record: dict, fields: tuple[str, ...], context: str) -> None:
    for field in fields:
        _require(_text(record.get(field)), f"{context}.{field} must be a nonempty string.")


def _index(records: list[dict], context: str) -> dict[str, dict]:
    result = {}
    for record in records:
        _fields(record, ("id",), context)
        _require(record["id"] not in result, f"Duplicate {context} ID: {record['id']}.")
        result[record["id"]] = record
    return result


def _validate(document: object) -> None:
    _require(isinstance(document, dict), "Dataset must be an object.")
    _require(type(document.get("schema_version")) is int
             and document["schema_version"] == 1, "Only schema_version 1 is supported.")
    _fields(document, ("id", "release"), "dataset")
    if "notes" in document:
        _require(isinstance(document["notes"], list) and all(_text(note) for note in document["notes"]),
                 "Dataset notes must be a list of nonempty strings.")
    indicators = _index(_records(document, "indicators"), "indicator")
    for indicator in indicators.values():
        _fields(indicator, ("unit", "population"), "indicator")
        _require(indicator.get("frequency") == "annual", "Only annual indicators are supported.")
        for field in ("label", "definition"):
            _require(isinstance(indicator.get(field), dict), f"indicator.{field} must be an object.")
            _fields(indicator[field], ("es", "en"), f"indicator.{field}")

    places = _index(_records(document, "places"), "place")
    for place in places.values():
        _fields(place, ("id", "label", "version"), "place")

    sources = _index(_records(document, "sources"), "source")
    for source in sources.values():
        _fields(source, ("publisher", "title", "url", "locator", "sha256", "attribution"), "source")
        _require(re.fullmatch(r"[0-9a-fA-F]{64}", source["sha256"]) is not None,
                 "source.sha256 must contain 64 hexadecimal characters.")

    series = _index(_records(document, "series"), "series")
    for item in series.values():
        _fields(item, ("indicator_id", "method", "comparability_group"), "series")
        _require(item["indicator_id"] in indicators, "Series references an unknown indicator.")
        _require(item.get("kind") in ("published", "calculated"), "Unknown series kind.")
        ids = item.get("source_ids")
        _require(isinstance(ids, list) and bool(ids) and all(_text(i) for i in ids),
                 "series.source_ids must be a nonempty list of source IDs.")
        _require(len(set(ids)) == len(ids), "Duplicate series source IDs.")
        _require(all(i in sources for i in ids), "Series references an unknown source.")

    keys = set()
    for observation in _records(document, "observations"):
        _fields(observation, ("indicator_id", "series_id", "place_id", "place_version", "unit", "source_id"),
                "observation")
        indicator_id, series_id = observation["indicator_id"], observation["series_id"]
        _require(indicator_id in indicators, "Observation references an unknown indicator.")
        _require(series_id in series and series[series_id]["indicator_id"] == indicator_id,
                 "Observation series does not belong to its indicator.")
        _require(observation["place_id"] in places
                 and places[observation["place_id"]]["version"] == observation["place_version"],
                 "Observation references an unknown place/version.")
        _require(observation["source_id"] in series[series_id]["source_ids"],
                 "Observation source does not belong to its series.")
        _require(type(observation.get("year")) is int, "Observation year must be an integer.")
        _require(observation["unit"] == indicators[indicator_id]["unit"], "Observation unit differs from indicator unit.")
        _require("value" in observation, "Observation value is required.")
        value, status = observation["value"], observation.get("status")
        _require(status in ("observed", "referential", "missing", "suppressed"), "Unknown observation status.")
        if status in ("missing", "suppressed"):
            _require(value is None and _text(observation.get("note")),
                     "Missing/suppressed observations require null value and a note.")
        else:
            _require(_number(value), "Observed/referential values must be finite numbers.")
        if value is not None and observation["unit"] == "percent":
            _require(0 <= value <= 100, "Percent values must be between 0 and 100.")
        if "note" in observation:
            _require(_text(observation["note"]), "Observation note must be a nonempty string.")
        confidence_fields = ("ci_lower", "ci_upper", "confidence_level")
        supplied = [field in observation for field in confidence_fields]
        _require(all(supplied) or not any(supplied), "Confidence bounds and level must be supplied together.")
        if all(supplied):
            _require(value is not None and all(_number(observation[f]) for f in confidence_fields),
                     "Confidence intervals require finite bounds, level and point value.")
            low, high, level = (observation[f] for f in confidence_fields)
            _require(low <= value <= high and 0 < level < 1, "Invalid confidence interval or level.")
            if observation["unit"] == "percent":
                _require(0 <= low <= high <= 100, "Percent confidence bounds must be between 0 and 100.")
        if "cv_percent" in observation:
            _require(value is not None and _number(observation["cv_percent"])
                     and observation["cv_percent"] >= 0, "CV must be a finite nonnegative number for a point value.")
        key = tuple(observation[f] for f in ("indicator_id", "series_id", "place_id", "place_version", "year"))
        _require(key not in keys, f"Duplicate observation: {key}.")
        keys.add(key)


def _filter(values: object, name: str, *, integer: bool = False) -> set | None:
    if values is None:
        return None
    if not isinstance(values, Collection) or isinstance(values, (str, bytes, dict)):
        raise TypeError(f"{name} must be a collection, not a scalar.")
    valid = lambda value: type(value) is int if integer else _text(value)
    if not all(valid(value) for value in values):
        raise TypeError(f"{name} contains an invalid {'year' if integer else 'ID'}.")
    if not values:
        raise ValueError(f"{name} must not be empty.")
    return set(values)


class ObservationResult:
    """A query result with independent records, provenance and absent combinations."""

    def __init__(self, rows: list[dict], release: str, provenance: dict, missing: list[dict]):
        self._rows = deepcopy(rows)
        self._release = release
        self._provenance = deepcopy(provenance)
        self._missing = deepcopy(missing)

    def rows(self) -> list[dict]:
        """Return independent observation records, preserving explicit nulls."""
        return deepcopy(self._rows)

    @property
    def release(self) -> str:
        return self._release

    @property
    def provenance(self) -> dict:
        return deepcopy(self._provenance)

    @property
    def missing(self) -> list[dict]:
        """Requested place/year pairs with no row; explicit null rows are present."""
        return deepcopy(self._missing)


class Dataset:
    """A validated snapshot loaded from an explicitly chosen local file."""

    def __init__(self, document: dict, sha256: str):
        _validate(document)
        self._document = deepcopy(document)
        self._sha256 = sha256

    @property
    def id(self) -> str:
        return self._document["id"]

    @property
    def release(self) -> str:
        return self._document["release"]

    @property
    def sha256(self) -> str:
        return self._sha256

    @property
    def metadata(self) -> dict:
        """Return all root metadata, excluding the five record collections.

        Includes identity, schema version, notes and any producer-supplied
        edition or generation information. Nested values are independent copies.
        """
        collections = {"indicators", "places", "sources", "series", "observations"}
        return deepcopy({key: value for key, value in self._document.items() if key not in collections})

    @property
    def indicators(self) -> list[dict]:
        return deepcopy(self._document["indicators"])

    @property
    def places(self) -> list[dict]:
        return deepcopy(self._document["places"])

    @property
    def sources(self) -> list[dict]:
        return deepcopy(self._document["sources"])

    @property
    def series(self) -> list[dict]:
        return deepcopy(self._document["series"])

    def _select_series(self, indicator_id: str, series: str | None) -> tuple[dict, dict]:
        if not isinstance(indicator_id, str):
            raise TypeError("Indicator ID must be a string.")
        indicators = [i for i in self._document["indicators"] if i["id"] == indicator_id]
        _require(bool(indicators), f"Unknown indicator: {indicator_id!r}.")
        if series is not None and not _text(series):
            raise TypeError("series must be a nonempty series ID string.")
        available = {s["id"]: s for s in self._document["series"] if s["indicator_id"] == indicator_id}
        if series is None:
            _require(len(available) <= 1, "Multiple series are available; choose series explicitly.")
            _require(bool(available), "No series are available for this indicator.")
            series = next(iter(available))
        _require(series in available, "Unknown series for this indicator.")
        return indicators[0], available[series]

    def coverage(self, indicator_id: str, *, series: str | None = None) -> dict:
        """Describe recorded years per place, separating values from explicit nulls.

        Zero and referential estimates have values. Missing/suppressed records
        do not. Absent place/year pairs appear in neither list. When several
        series exist, choose one explicitly, just as with get().
        """
        indicator, selected = self._select_series(indicator_id, series)
        places = {}
        for row in self._document["observations"]:
            if row["indicator_id"] != indicator_id or row["series_id"] != selected["id"]:
                continue
            place = places.setdefault(row["place_id"], {
                "place_id": row["place_id"], "years_with_values": [], "years_without_values": [],
            })
            key = "years_without_values" if row["value"] is None else "years_with_values"
            place[key].append(row["year"])
        for place in places.values():
            place["years_with_values"].sort()
            place["years_without_values"].sort()
        return {"indicator_id": indicator["id"], "series_id": selected["id"],
                "places": [places[place_id] for place_id in sorted(places)]}

    def get(self, indicator_id: str, *, places=None, years=None, series=None) -> ObservationResult:
        """Select annual observations without silently mixing series or boundaries.

        Places and years are collections of exact IDs or integer years. Series
        is one exact ID; when several exist, choose one explicitly.
        """
        indicator, selected = self._select_series(indicator_id, series)
        place_ids, year_ids = _filter(places, "places"), _filter(years, "years", integer=True)
        selected_series = [selected]
        candidates = [r for r in self._document["observations"] if r["indicator_id"] == indicator_id and r["series_id"] == selected["id"]]
        if place_ids is None:
            place_ids = {r["place_id"] for r in candidates}
        _require(place_ids <= {p["id"] for p in self._document["places"]}, "Unknown place ID.")
        _require(place_ids <= {r["place_id"] for r in candidates}, "A requested place has no coverage in the selected series.")
        if year_ids is None:
            year_ids = {r["year"] for r in candidates if r["place_id"] in place_ids}
        rows = [r for r in candidates if r["place_id"] in place_ids and r["year"] in year_ids]
        _require(bool(rows), "No observations match this query.")
        rows.sort(key=lambda r: (r["place_id"], r["year"], r["series_id"]))
        present = {(r["place_id"], r["year"]) for r in rows}
        missing = [{"place_id": p, "year": y} for p in sorted(place_ids) for y in sorted(year_ids) if (p, y) not in present]
        source_ids = {source for s in selected_series for source in s["source_ids"]}
        provenance = {"dataset_id": self.id, "release": self.release, "sha256": self.sha256,
                      "metadata": self.metadata,
                      "indicators": [indicator], "series": selected_series,
                      "sources": [s for s in self._document["sources"] if s["id"] in source_ids],
                      "places": [p for p in self._document["places"] if p["id"] in place_ids]}
        for key in ("notes", "source_edition", "status", "generation"):
            if key in self._document:
                provenance[key] = self._document[key]
        return ObservationResult(rows, self.release, provenance, missing)


def load_dataset(path: str | Path) -> Dataset:
    """Read a local UTF-8 JSON snapshot, validate it, and retain its byte checksum.

    Source URLs are metadata only; this function never fetches them.
    """
    payload = Path(path).read_bytes()

    def reject_constant(value: str) -> None:
        raise ValueError(f"Non-finite JSON constant: {value}.")

    def finite_float(value: str) -> float:
        number = float(value)
        _require(math.isfinite(number), "Non-finite JSON number.")
        return number

    def unique_object(pairs: list[tuple[str, object]]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key!r}.")
            result[key] = value
        return result

    document = json.loads(payload, parse_constant=reject_constant, parse_float=finite_float,
                          object_pairs_hook=unique_object)
    return Dataset(document, hashlib.sha256(payload).hexdigest())
