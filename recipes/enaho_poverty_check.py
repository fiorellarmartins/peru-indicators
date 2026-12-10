"""Local-only ENAHO 2024 national poverty diagnostic; never emits microdata."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import hashlib
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from peru_indicators import load_dataset


ARCHIVE_SHA256 = "500d0dee38263c44afc58b6835b5baeb5e9f211ea67ac9893ebd89ec4826a691"
MEMBER = "966-Modulo34/Sumaria-2024-12g.csv"
MEMBER_SHA256 = "f628718886a304718324701f1810e1d6a49029113ab75733325d56d7ac3c4086"
SOURCE_URL = "https://proyectos.inei.gob.pe/iinei/srienaho/descarga/CSV/966-Modulo34.zip"
METHOD_URL = "https://ods.inei.gob.pe/ods/assets/download/metodologia.pdf#page=14"
REQUIRED = ("AÑO", "CONGLOME", "VIVIENDA", "HOGAR", "POBREZA", "MIEPERHO", "FACTOR07")
METHOD = "100 * sum(FACTOR07 * MIEPERHO * I(POBREZA in {1,2})) / sum(FACTOR07 * MIEPERHO)"


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def checked_member(path: Path) -> bytes:
    """Hash and parse the same snapshot; source revisions require explicit review."""
    payload = path.read_bytes()
    if sha256(payload) != ARCHIVE_SHA256:
        raise ValueError("ENAHO archive SHA-256 changed; review the source revision before use.")
    try:
        with ZipFile(BytesIO(payload)) as archive:
            if archive.namelist().count(MEMBER) != 1:
                raise ValueError("Expected exactly one pinned Sumaria CSV member.")
            member = archive.read(MEMBER)
    except BadZipFile:
        raise ValueError("Invalid ENAHO ZIP archive.") from None
    if sha256(member) != MEMBER_SHA256:
        raise ValueError("Sumaria member SHA-256 changed; review the source revision before use.")
    return member


def numeric(value: str, field: str) -> Decimal:
    """Errors contain field names only, never record values or household keys."""
    try:
        number = Decimal(value.strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"Missing or invalid {field}.") from None
    if not number.is_finite():
        raise ValueError(f"Nonfinite {field}.")
    return number


def point_estimate(payload: bytes) -> tuple[Decimal, dict]:
    """Validate every household and compute a person-weighted rate, without exclusions."""
    reader = csv.reader(TextIOWrapper(BytesIO(payload), encoding="latin1"), delimiter=";", strict=True)
    header = next(reader, [])
    if len(header) != len(set(header)) or not set(REQUIRED) <= set(header):
        raise ValueError("Missing or duplicate required CSV headers.")
    keys: set[tuple[str, ...]] = set()
    codes: Counter = Counter()
    with localcontext() as context:
        context.prec = 40
        total = poor = Decimal(0)
        for cells in reader:
            if len(cells) != len(header):
                raise ValueError("CSV row width differs from header.")
            row = dict(zip(header, cells))
            if row["AÑO"].strip() != "2024":
                raise ValueError("All households must have year 2024.")
            key = tuple(row[field].strip() for field in ("CONGLOME", "VIVIENDA", "HOGAR"))
            if not all(key):
                raise ValueError("Missing household key.")
            if key in keys:
                raise ValueError("Duplicate household key.")
            keys.add(key)
            poverty = numeric(row["POBREZA"], "POBREZA")
            members = numeric(row["MIEPERHO"], "MIEPERHO")
            weight = numeric(row["FACTOR07"], "FACTOR07")
            if poverty not in (1, 2, 3):
                raise ValueError("POBREZA must be 1, 2 or 3.")
            if members <= 0 or members != members.to_integral_value():
                raise ValueError("MIEPERHO must be a positive integer.")
            if weight <= 0:
                raise ValueError("FACTOR07 must be positive.")
            # TOTMIEHO is deliberately not substituted for household membership.
            person_weight = weight * members
            total += person_weight
            if poverty in (1, 2):
                poor += person_weight
            codes[str(int(poverty))] += 1
        if not keys:
            raise ValueError("Sumaria must contain households.")
        estimate = Decimal(100) * poor / total
    return estimate, {
        "households": len(keys), "eligible_households": len(keys), "excluded_households": 0,
        "duplicate_household_keys": 0, "missing_or_invalid_required_inputs": 0,
        "poverty_code_counts": {code: codes[code] for code in ("1", "2", "3")},
    }


def published_reference(path: Path) -> tuple[Decimal, dict]:
    """Select one published national observation; never choose a calculated series."""
    dataset = load_dataset(path)
    series = [item for item in dataset.series if item["id"] == "inei-published"]
    if len(series) != 1 or series[0]["kind"] != "published":
        raise ValueError("Reference requires published series inei-published.")
    result = dataset.get("poverty_rate", places=["pe"], years=[2024], series="inei-published")
    rows = result.rows()
    if len(rows) != 1 or rows[0]["status"] not in ("observed", "referential") or rows[0]["unit"] != "percent":
        raise ValueError("Reference requires one available national 2024 percent observation.")
    value = Decimal(str(rows[0]["value"]))
    if value != value.quantize(Decimal("0.1")):
        raise ValueError("Reference must be a published value at one-decimal precision.")
    return value, {
        "dataset_id": dataset.id, "release": dataset.release, "sha256": dataset.sha256,
        "indicator_id": "poverty_rate", "series_id": "inei-published", "place_id": "pe",
        "place_version": rows[0]["place_version"], "year": 2024,
        "source_id": rows[0]["source_id"], "value_percent": str(value),
    }


def check(archive_path: Path, published_path: Path) -> dict:
    reference, provenance = published_reference(published_path)
    estimate, validation = point_estimate(checked_member(archive_path))
    rounded = estimate.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    with localcontext() as context:
        context.prec = 40
        difference = estimate - reference
    return {
        "schema_version": 1, "kind": "diagnostic", "recipe": "enaho_poverty_check",
        "recipe_version": 1, "recipe_sha256": sha256(Path(__file__).read_bytes()),
        "input": {"url": SOURCE_URL, "archive_sha256": ARCHIVE_SHA256,
                  "member": MEMBER, "member_sha256": MEMBER_SHA256,
                  "encoding": "latin1", "delimiter": ";"},
        "method": {"formula": METHOD, "source_url": METHOD_URL,
                   "population": "persons in processed ENAHO private households",
                   "year": 2024, "place_id": "pe", "unit": "percent"},
        "validation": validation,
        "point_estimate_percent": str(estimate),
        "confidence_interval": None, "cv_percent": None,
        "reference": provenance,
        "comparison": {
            "matches_published_rounding": rounded == reference,
            "rounded_point_estimate_percent": str(rounded),
            "difference_percentage_points": str(difference),
            "rounding_half_step_percentage_points": "0.05",
            "rounding_rule": "One decimal, ROUND_HALF_UP; lower boundary inclusive, upper exclusive.",
        },
        "notes": [
            "Decimal quantities are JSON strings to preserve computation precision.",
            "Diagnostic only: no calculated series or observation is created.",
            "Uses INEI's precomputed POBREZA and MIEPERHO; does not reconstruct poverty classification.",
            "No survey-design uncertainty estimated; published uncertainty is not copied.",
            "Does not reproduce or report official population counts.",
            "Pinned archive contents identify this input; ZIP timestamps are not verified revision dates.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True, help="Explicit local 966-Modulo34.zip")
    parser.add_argument("--published", type=Path, required=True, help="Explicit local published dataset JSON")
    parser.add_argument("--output", type=Path, required=True, help="New aggregate diagnostic JSON; never overwritten")
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            raise FileExistsError("Output already exists; choose a new file.")
        report = check(args.zip, args.published)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"Crosscheck failed: {error}\n")
    matches = report["comparison"]["matches_published_rounding"]
    print("Crosscheck matches published rounding." if matches else "Crosscheck differs from published rounding.")
    return 0 if matches else 1


if __name__ == "__main__":
    raise SystemExit(main())
