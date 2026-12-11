"""Frozen shared I/O for source recipes; source interpretation stays in each recipe."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from peru_indicators import load_dataset
from peru_indicators.datasets import Dataset


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def encode(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def read_verified(path: str | Path, expected_sha256: str) -> bytes:
    """Read once and reject any difference from the reviewed input bytes."""
    require(isinstance(expected_sha256, str)
            and re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is not None,
            "Expected SHA-256 must be 64 lowercase hexadecimal characters.")
    payload = Path(path).read_bytes()
    require(sha256(payload) == expected_sha256,
            f"SHA-256 mismatch for {Path(path).name}; review the input before rebuilding.")
    return payload


def extract_pdf_pages(path: str | Path, expected_sha256: str, pages: list[int] | tuple[int, ...]) -> dict[int, str]:
    """Run Poppler on a private copy of verified bytes, one explicit page at a time."""
    require(isinstance(pages, (list, tuple)) and bool(pages)
            and all(type(page) is int and page > 0 for page in pages)
            and len(set(pages)) == len(pages),
            "PDF pages must be distinct positive integers.")
    payload = read_verified(path, expected_sha256)
    extracted = {}
    with tempfile.TemporaryDirectory(prefix="peru-recipe-source-") as folder:
        snapshot = Path(folder) / "source.pdf"
        snapshot.write_bytes(payload)
        for page in pages:
            try:
                result = subprocess.run(
                    ["pdftotext", "-layout", "-enc", "UTF-8", "-f", str(page), "-l", str(page), str(snapshot), "-"],
                    check=True, capture_output=True, text=True, encoding="utf-8", timeout=60,
                )
            except FileNotFoundError as error:
                raise RuntimeError("Poppler pdftotext is required; install it separately.") from error
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                raise RuntimeError(f"Poppler could not extract source page {page}.") from error
            parts = result.stdout.split("\f")
            require(len(parts) == 2 and not parts[1].strip(),
                    f"Expected exactly one extracted PDF page for page {page}.")
            extracted[page] = parts[0]
    return extracted


def _validated(payload: bytes) -> Dataset:
    with tempfile.TemporaryDirectory(prefix="peru-recipe-validation-") as folder:
        path = Path(folder) / "dataset.json"
        path.write_bytes(payload)
        return load_dataset(path)


def validate_document(document: dict) -> Dataset:
    """Validate a private encoded snapshot for recipe-specific coverage checks."""
    return _validated(encode(document))


def write_bundle(document: dict, output: str | Path, *, dataset_id: str, release: str,
                 title: str, description: str) -> dict:
    """Validate and write a new dataset, catalog entry and validation summary.

    The recipe must first enforce its source-specific expected coverage. This
    function derives actual coverage and never invents absent observations.
    """
    for name, value in (("dataset_id", dataset_id), ("release", release)):
        require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value) is not None,
                f"{name} must be a safe nonempty path segment.")
    for name, value in (("title", title), ("description", description)):
        require(isinstance(value, str) and bool(value.strip()), f"{name} must be nonempty text.")
    payload = encode(document)
    dataset = _validated(payload)
    require(dataset.id == dataset_id and dataset.release == release,
            "Dataset identity or release differs from the recipe's expected output.")
    source_edition = dataset.metadata.get("source_edition")
    require(isinstance(source_edition, str) and bool(source_edition.strip()),
            "Dataset source_edition must be nonempty text.")
    indicators, places, years = set(), set(), set()
    observations = without_values = 0
    for series in dataset.series:
        coverage = dataset.coverage(series["indicator_id"], series=series["id"])
        for place in coverage["places"]:
            indicators.add(series["indicator_id"])
            places.add(place["place_id"])
            numeric, null = place["years_with_values"], place["years_without_values"]
            years.update(numeric)
            years.update(null)
            observations += len(numeric) + len(null)
            without_values += len(null)
    require(bool(observations), "A release bundle must contain observations.")
    require(len(payload) <= 100 * 1024 * 1024, "JSON release bundles must not exceed 100 MiB.")
    digest = sha256(payload)
    summary = {
        "status": "passed", "dataset_id": dataset_id, "release": release,
        "sha256": digest, "size_bytes": len(payload), "observations": observations,
        "observations_without_values": without_values, "places": len(places),
        "indicators": sorted(indicators), "years": sorted(years),
    }
    entry = {
        "id": dataset_id, "release": release, "title": title, "description": description,
        "source_edition": source_edition, "indicators": sorted(indicators),
        "places": sorted(places), "years": sorted(years), "format": "peru-indicators-json-v1",
        "url": f"https://github.com/fiorellarmartins/peru-indicators/releases/download/data%2F{release}/{dataset_id}.json",
        "sha256": digest, "size_bytes": len(payload),
    }
    outputs = {f"{dataset_id}.json": payload, "catalog-entry.json": encode(entry),
               "validation-summary.json": encode(summary)}
    target = Path(output)
    target.mkdir(parents=True, exist_ok=False)
    written = []
    try:
        for name, contents in outputs.items():
            path = target / name
            with path.open("xb") as stream:
                written.append(path)
                stream.write(contents)
    except BaseException:
        for path in reversed(written):
            path.unlink(missing_ok=True)
        target.rmdir()
        raise
    return summary
