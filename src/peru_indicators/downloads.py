"""Explicit downloads of immutable dataset releases, separate from the package."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from peru_indicators.datasets import load_dataset


DEFAULT_CATALOG_URL = (
    "https://raw.githubusercontent.com/fiorellarmartins/"
    "peru-indicators/main/datasets/index.json"
)
_CATALOG_LIMIT = 1024 * 1024
_DATASET_LIMIT = 100 * 1024 * 1024
_CHUNK_SIZE = 64 * 1024
_TIMEOUT = 30


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _segment(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value) is not None


def _https(url: object) -> None:
    _require(_text(url), "Download URLs must be nonempty HTTPS strings.")
    parsed = urlsplit(url)
    _require(parsed.scheme == "https" and bool(parsed.hostname)
             and parsed.username is None and parsed.password is None,
             "Download URLs must use HTTPS without embedded credentials.")


class _HTTPSRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        _https(new_url)
        return super().redirect_request(request, response, code, message, headers, new_url)


def _open(url: str):
    _https(url)
    response = build_opener(_HTTPSRedirects()).open(url, timeout=_TIMEOUT)
    try:
        _https(response.geturl())
    except Exception:
        response.close()
        raise
    return response


def _json(payload: bytes) -> object:
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            _require(key not in result, f"Duplicate JSON key: {key!r}.")
            result[key] = value
        return result

    def finite_constant(value):
        raise ValueError(f"Non-finite JSON constant: {value}.")

    def finite_float(value):
        number = float(value)
        _require(math.isfinite(number), "Non-finite JSON number.")
        return number

    return json.loads(payload, object_pairs_hook=unique_object,
                      parse_constant=finite_constant, parse_float=finite_float)


def _catalog(document: object) -> list[dict]:
    _require(isinstance(document, dict), "Dataset catalog must be an object.")
    _require(type(document.get("schema_version")) is int and document["schema_version"] == 1,
             "Dataset catalog requires schema_version 1.")
    entries = document.get("datasets")
    _require(isinstance(entries, list), "Dataset catalog.datasets must be a list.")
    identities = set()
    for entry in entries:
        _require(isinstance(entry, dict), "Dataset catalog entries must be objects.")
        for key in ("id", "release"):
            _require(_segment(entry.get(key)), f"Catalog {key} must be a safe path segment.")
        identity = (entry["id"], entry["release"])
        _require(identity not in identities, f"Duplicate dataset release in catalog: {identity}.")
        identities.add(identity)
        for key in ("title", "description", "source_edition"):
            _require(_text(entry.get(key)), f"Catalog {key} must be a nonempty string.")
        for key in ("indicators", "places", "years"):
            values = entry.get(key)
            _require(isinstance(values, list) and bool(values), f"Catalog {key} must be a nonempty list.")
            valid = all(type(value) is int for value in values) if key == "years" else all(_text(value) for value in values)
            _require(valid, f"Catalog {key} contains invalid values.")
            _require(len(values) == len(set(values)), f"Catalog {key} contains duplicates.")
        _https(entry.get("url"))
        _require(isinstance(entry.get("sha256"), str)
                 and re.fullmatch(r"[0-9a-fA-F]{64}", entry["sha256"]) is not None,
                 "Catalog sha256 must contain 64 hexadecimal characters.")
        _require(type(entry.get("size_bytes")) is int and 0 < entry["size_bytes"] <= _DATASET_LIMIT,
                 "Catalog size_bytes must be a positive integer no greater than 100 MiB.")
        _require(entry.get("format") == "peru-indicators-json-v1", "Unsupported dataset format in catalog.")
    return entries


def list_datasets(*, catalog_url: str = DEFAULT_CATALOG_URL) -> list[dict]:
    """Fetch a catalog of exact releases, without fetching any observation files.

    This explicit network operation requires HTTPS, uses a 30-second socket
    timeout, and accepts catalogs up to 1 MiB. Each call returns fresh records.
    """
    with _open(catalog_url) as response:
        payload = response.read(_CATALOG_LIMIT + 1)
    _require(len(payload) <= _CATALOG_LIMIT, "Dataset catalog exceeds the 1 MiB limit.")
    try:
        return _catalog(_json(payload))
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"Invalid dataset catalog: {error}") from error


def _verify(path: Path, entry: dict) -> None:
    _require(path.is_file(), "Dataset path is not a regular file.")
    digest = hashlib.sha256()
    length = 0
    with path.open("rb") as file:
        while chunk := file.read(_CHUNK_SIZE):
            length += len(chunk)
            _require(length <= entry["size_bytes"], "Dataset exceeds its declared size.")
            digest.update(chunk)
    _require(length == entry["size_bytes"], "Dataset byte length differs from its declared size.")
    _require(digest.hexdigest() == entry["sha256"].lower(), "Dataset SHA-256 differs from its catalog checksum.")
    dataset = load_dataset(path)
    _require(dataset.sha256 == entry["sha256"].lower(), "Dataset changed during validation.")
    _require(dataset.id == entry["id"] and dataset.release == entry["release"],
             "Dataset identity/release differs from its catalog entry.")
    # Coverage must describe the same snapshot whose schema and hash passed,
    # even if a concurrent writer changes the original path afterward.
    coverage = {key: set() for key in ("indicators", "places", "years")}
    for series in dataset.series:
        places = dataset.coverage(series["indicator_id"], series=series["id"])["places"]
        if places:
            coverage["indicators"].add(series["indicator_id"])
        for place in places:
            coverage["places"].add(place["place_id"])
            coverage["years"].update(place["years_with_values"])
            coverage["years"].update(place["years_without_values"])
    for key in coverage:
        _require(coverage[key] == set(entry[key]),
                 f"Dataset {key} coverage differs from its catalog entry.")


def _reuse(path: Path, entry: dict) -> Path:
    try:
        _verify(path, entry)
    except (OSError, ValueError) as error:
        raise FileExistsError(
            f"Existing dataset {path} does not match the selected release; "
            f"it was left untouched. {error}"
        ) from error
    return path


def download_dataset(
    dataset_id: str, *, release: str, dest: str | Path = "data",
    catalog_url: str = DEFAULT_CATALOG_URL,
) -> Path:
    """Download exactly one selected release, then return its local JSON path.

    A release is mandatory: nothing silently follows a newer release. Files
    are saved as ``dest/<id>/<release>.json`` and verified before installation.
    Matching existing files are reused; conflicting files are never replaced.
    JSON datasets are limited to 100 MiB. Source URLs inside them are not fetched.
    Call ``load_dataset(path)`` separately to query the downloaded snapshot.
    """
    _require(_segment(dataset_id), "dataset_id must be a safe path segment.")
    _require(_segment(release), "release must be a safe path segment.")
    entries = list_datasets(catalog_url=catalog_url)
    entry = next((e for e in entries if e["id"] == dataset_id and e["release"] == release), None)
    _require(entry is not None, f"Dataset release {dataset_id!r}/{release!r} is not in the catalog.")
    target = Path(dest) / dataset_id / f"{release}.json"
    if target.exists() or target.is_symlink():
        return _reuse(target, entry)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", prefix=f".{release}.", suffix=".tmp",
                                         dir=target.parent, delete=False) as file:
            temporary = Path(file.name)
            digest = hashlib.sha256()
            length = 0
            with _open(entry["url"]) as response:
                while chunk := response.read(min(_CHUNK_SIZE, entry["size_bytes"] - length + 1)):
                    length += len(chunk)
                    _require(length <= entry["size_bytes"], "Downloaded dataset exceeds its declared size.")
                    digest.update(chunk)
                    file.write(chunk)
            _require(length == entry["size_bytes"], "Downloaded dataset is shorter than its declared size.")
            _require(digest.hexdigest() == entry["sha256"].lower(),
                     "Downloaded dataset SHA-256 differs from its catalog checksum.")
        _verify(temporary, entry)
        try:
            # A hard link installs the complete file atomically, and fails
            # rather than replacing a file created by a concurrent download.
            os.link(temporary, target)
        except FileExistsError:
            return _reuse(target, entry)
        return target
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
