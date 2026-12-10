"""Build the 2022–2024 poverty subset from one pinned, local INEI report."""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from peru_indicators import load_dataset


RECIPE_VERSION = "1"
RELEASE = "2026.12.10.2"
DATASET_ID = "inei-monetary-poverty-2015-2024"
SOURCE_ID = "inei-poverty-2015-2024"
SOURCE_SHA256 = "ed964c41c963f0ac5ce11b1713680ec93519838b9db0cd8fa139e6bb922d6c73"
SOURCE_URL = (
    "https://cdn.www.gob.pe/uploads/document/file/8037677/"
    "6749463-evolucion-de-la-pobreza-monetaria-2015-2024.pdf?v=1748034232"
)
SOURCE_EDITION = "Perú: Evolución de la Pobreza Monetaria, 2015–2024 (2025 publication)"
PLACE_VERSION = "inei-poverty-2015-2024-reporting-areas"
ROOT = Path(__file__).resolve().parents[1]
MAPPING = Path(__file__).with_name("inei_poverty_2024_places.json")
DEFINITIONS = ROOT / "src/peru_indicators/definitions/indicators.json"
YEARS = (2022, 2023, 2024)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _encode(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def extract_pages(pdf: Path) -> dict[int, str]:
    """Check source bytes first; run Poppler without network access."""
    payload = pdf.read_bytes()
    _require(_sha256(payload) == SOURCE_SHA256,
             "Source SHA-256 differs from the pinned INEI report; refusing to parse it.")
    # Parse a private snapshot of the bytes we hashed, not a mutable input path.
    with tempfile.TemporaryDirectory(prefix="peru-poverty-source-") as folder:
        snapshot = Path(folder) / "source.pdf"
        snapshot.write_bytes(payload)
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", "-f", "221", "-l", "222", str(snapshot), "-"],
                check=True, capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
        except FileNotFoundError as error:
            raise RuntimeError("Poppler pdftotext is required. Install it separately; this recipe never downloads tools.") from error
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise RuntimeError("Poppler could not extract the two source pages.") from error
    pages = result.stdout.split("\f")
    _require(len(pages) == 3 and not pages[2].strip(),
             "Expected exactly two extracted PDF pages with page separators.")
    return {221: pages[0], 222: pages[1]}


def parse_page(text: str, labels: list[str], *, departments: bool) -> dict[str, list[float]]:
    """Parse a fixed table layout and reject unexpected or incomplete rows."""
    _require("CUADRO Nº III.1" in text and "Interv. Conf. 95%" in text and "C.V." in text,
             "Source table or precision headers changed.")
    _require(re.search(r"\b2015\s+2016\s+2017\s+2018\s+2019\s+2020\s+2021\s+2022\s+2023\b", text) is not None
             and re.search(r"\b2024\s+Diferencia porcentual", text) is not None,
             "Source year columns changed.")
    if departments:
        _require(text.count("Departamentos") == 1 and "mayor al 15%" in text,
                 "Department section or referential-quality note changed.")
        section = text.split("Departamentos", 1)[1].split("* Diferencia significativa", 1)[0]
        # No unknown numeric row may silently disappear during label matching.
        numeric_lines = [line for line in section.splitlines()
                         if re.search(r"\s{2,}-?\d+,\d+", line)]
        _require(len(numeric_lines) == len(labels), "Unexpected departmental row count.")
    result = {}
    for label in labels:
        matches = re.findall(r"^\s*" + re.escape(label) + r"\s{2,}(.+)$", text, re.M)
        _require(len(matches) == 1, f"Expected exactly one source row {label!r}.")
        tokens = matches[0].split()
        _require(all(re.fullmatch(r"-?\d+,\d+|\*{1,3}", token) for token in tokens),
                 f"Unexpected cell content in {label!r}.")
        numbers = [float(token.replace(",", ".")) for token in tokens if not token.startswith("*")]
        # Ten annual estimates, 2024 lower/upper/CV, two differences and two p-values.
        _require(len(numbers) == 17, f"Unexpected numeric-column count in {label!r}.")
        _require(all(0 <= value <= 100 for value in numbers[:12]) and numbers[12] >= 0,
                 f"Invalid estimate or precision value in {label!r}.")
        _require(numbers[10] <= numbers[9] <= numbers[11], f"Invalid confidence bounds in {label!r}.")
        result[label] = numbers
    return result


def make_document(pages: dict[int, str]) -> dict:
    mapping_bytes, definition_bytes = MAPPING.read_bytes(), DEFINITIONS.read_bytes()
    mapping = json.loads(mapping_bytes)
    _require(len(mapping) == 27 and len({p["id"] for p in mapping}) == 27,
             "Expected 27 unique mapped places.")
    _require([p["source_row_label"] for p in mapping if p["pdf_page"] == 221] == ["Nacional"]
             and sum(p["pdf_page"] == 222 for p in mapping) == 26,
             "Unexpected source-page mapping.")
    parsed = {}
    for page in (221, 222):
        parsed.update(parse_page(pages[page], [p["source_row_label"] for p in mapping if p["pdf_page"] == page],
                                 departments=page == 222))
    indicators = [i for i in json.loads(definition_bytes) if i["id"] == "poverty_rate"]
    _require(len(indicators) == 1, "Expected one poverty indicator definition.")
    places, observations = [], []
    for place in mapping:
        places.append({**deepcopy(place), "version": PLACE_VERSION})
        numbers = parsed[place["source_row_label"]]
        for year in YEARS:
            observation = {
                "indicator_id": "poverty_rate", "series_id": "inei-published",
                "place_id": place["id"], "place_version": PLACE_VERSION,
                "year": year, "value": numbers[year - 2015], "unit": "percent",
                "status": "observed", "source_id": SOURCE_ID,
                "source_row_label": place["source_row_label"],
                "source_pdf_page": place["pdf_page"], "source_printed_page": place["printed_page"],
            }
            if year == 2024:
                observation.update(ci_lower=numbers[10], ci_upper=numbers[11],
                                   confidence_level=0.95, cv_percent=numbers[12])
                if numbers[12] > 15:
                    observation.update(status="referential", note="INEI marks estimates with CV greater than 15% as referential because sample cases are insufficient at this disaggregation.")
            else:
                observation["note"] = "Precision and referential classification are unknown in this source table for this year; observed does not establish adequate precision."
            observations.append(observation)
    return {
        "schema_version": 1, "id": DATASET_ID, "release": RELEASE, "status": "preview",
        "source_edition": SOURCE_EDITION,
        "generation": {
            "recipe": "inei_poverty_2024", "recipe_version": RECIPE_VERSION,
            "recipe_sha256": _sha256(Path(__file__).read_bytes()),
            "source_sha256": SOURCE_SHA256, "mapping_sha256": _sha256(mapping_bytes),
            "indicator_definitions_sha256": _sha256(definition_bytes),
            "extraction": "Poppler pdftotext -layout; PDF pages 221–222; exact table rows and columns",
        },
        "indicators": indicators, "places": places,
        "sources": [{
            "id": SOURCE_ID, "publisher": "Instituto Nacional de Estadística e Informática",
            "title": "Perú: Evolución de la Pobreza Monetaria, 2015-2024",
            "url": SOURCE_URL,
            "landing_url": "https://www.gob.pe/institucion/inei/informes-publicaciones/6749463-cifras-de-pobreza-2024",
            "locator": "Cuadro III.1, Nacional row and Departamentos section; printed pages 219–220, PDF pages 221–222",
            "sha256": SOURCE_SHA256,
            "attribution": "Fuente: Instituto Nacional de Estadística e Informática (INEI) - Encuesta Nacional de Hogares.",
            "publication_date": "2025-05-08", "publication_date_basis": "Cifras de Pobreza 2024 landing page",
            "reproduction_terms": "Credits on PDF page 2 permit total or partial reproduction with attribution to Instituto Nacional de Estadística e Informática. No standard license identifier is stated.",
            "license_id": None,
        }],
        "series": [{
            "id": "inei-published", "indicator_id": "poverty_rate", "source_ids": [SOURCE_ID],
            "kind": "published", "comparability_group": "inei-2015-2024-published",
            "method": "INEI monetary poverty incidence (FGT P0), estimated from ENAHO. Includes extreme and non-extreme poverty; expenditure-based, not income-based.",
        }],
        "observations": observations,
        "notes": [
            "Preview subset: national and 26 departmental/reporting areas for 2022–2024, not complete temporal or geographic coverage of the source publication and not a claim to the latest series.",
            "2024 confidence intervals and CV are published in Cuadro III.1; absent precision fields for 2022 and 2023 are unknown. CV greater than 15% is referential.",
            "Lima Metropolitana comprises Lima province's 43 districts and excludes Callao; Lima provincias comprises the other nine provinces. Neither is the whole Lima department.",
        ],
    }


def write_outputs(document: dict, output: Path) -> dict:
    """Validate everything before reserving a new output directory; never overwrite."""
    payload = _encode(document)
    with tempfile.TemporaryDirectory(prefix="peru-poverty-validation-") as folder:
        temporary = Path(folder) / "dataset.json"
        temporary.write_bytes(payload)
        dataset = load_dataset(temporary)
        result = dataset.get("poverty_rate", years=list(YEARS))
        _require(len(result.rows()) == 81 and not result.missing, "Expected 81 observations without missing combinations.")
    rows = document["observations"]
    summary = {
        "status": "passed", "dataset_id": DATASET_ID, "release": RELEASE,
        "source_sha256": SOURCE_SHA256, "sha256": _sha256(payload), "size_bytes": len(payload),
        "places": len(document["places"]), "observations": len(rows), "years": list(YEARS),
        "referential": [{"place_id": r["place_id"], "year": r["year"]} for r in rows if r["status"] == "referential"],
        "observations_without_precision": sum("cv_percent" not in r for r in rows),
    }
    entry = {
        "id": DATASET_ID, "release": RELEASE,
        "title": "Peru monetary poverty — national and departmental/reporting-area preview (2022–2024)",
        "description": "National and 26 INEI departmental/reporting areas for 2022–2024, preserving Lima reporting boundaries and published 2024 precision. A subset of the 2015–2024 report, not complete coverage or the latest series.",
        "source_edition": SOURCE_EDITION, "indicators": ["poverty_rate"],
        "places": [p["id"] for p in document["places"]], "years": list(YEARS),
        "format": "peru-indicators-json-v1",
        "url": f"https://github.com/fiorellarmartins/peru-indicators/releases/download/data%2F{RELEASE}/{DATASET_ID}.json",
        "sha256": summary["sha256"], "size_bytes": len(payload),
    }
    outputs = {f"{DATASET_ID}.json": payload, "catalog-entry.json": _encode(entry), "validation-summary.json": _encode(summary)}
    output.mkdir(parents=True, exist_ok=False)
    for name, contents in outputs.items():
        with (output / name).open("xb") as file:
            file.write(contents)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True, type=Path, help="Explicit local copy of the checksum-pinned INEI report")
    parser.add_argument("--output", required=True, type=Path, help="New directory for dataset, catalog entry and validation summary")
    arguments = parser.parse_args()
    try:
        summary = write_outputs(make_document(extract_pages(arguments.pdf)), arguments.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Recipe failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
