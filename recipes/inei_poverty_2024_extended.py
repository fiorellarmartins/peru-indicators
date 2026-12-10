"""Extend the frozen poverty release with national extreme poverty, 2022–2024."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import tempfile

from peru_indicators import load_dataset
from recipes import inei_poverty_2024 as base


RELEASE = "2026.12.10.3"
INDICATOR_ID = "extreme_poverty_rate"
SERIES_ID = "inei-published-extreme-poverty"
SOURCE_ID = "inei-extreme-poverty-2015-2024"
DEFINITION = base.DEFINITIONS.with_name("extreme_poverty.json")
DEFINITION_SHA256 = "708afdcabe684ac14819268d71e5d01e1fa2431e8a442260cdca7a4ae3db2b37"
BASE_INPUT_HASHES = {
    "recipe_sha256": "d0cb15c0ffc94491b5f508e511833541b670cb835654f4a962cc0ea6d5e37e26",
    "mapping_sha256": "8524465f8634edab50b5ad1c76e714507bbcbe83de04ef79152c3fabe23bb6ed",
    "indicator_definitions_sha256": "ed99cbc15776f38be676ac0fc66d8d96e7d7a3aaf2c20363f8f0703e20e09413",
}


def extract_extreme_page(pdf: Path) -> str:
    """Extract one page from a snapshot of the checksum-verified local PDF."""
    payload = pdf.read_bytes()
    base._require(base._sha256(payload) == base.SOURCE_SHA256,
                  "Source SHA-256 differs from the pinned INEI report; refusing to parse it.")
    with tempfile.TemporaryDirectory(prefix="peru-extreme-poverty-source-") as folder:
        snapshot = Path(folder) / "source.pdf"
        snapshot.write_bytes(payload)
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", "-f", "225", "-l", "225", str(snapshot), "-"],
                check=True, capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
        except FileNotFoundError as error:
            raise RuntimeError("Poppler pdftotext is required; install it separately.") from error
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise RuntimeError("Poppler could not extract the extreme-poverty source page.") from error
    pages = result.stdout.split("\f")
    base._require(len(pages) == 2 and not pages[1].strip(), "Expected exactly one extracted PDF page.")
    return pages[0]


def parse_extreme_page(text: str) -> list[float]:
    """Read only the national row of the fixed, reviewed Cuadro III.4 layout."""
    base._require("CUADRO Nº III.4" in text and "INCIDENCIA DE LA POBREZA EXTREMA" in text
                  and "Interv. Conf. 95%" in text and "C.V." in text and "mayor al 15%" in text,
                  "Extreme-poverty table or precision headers changed.")
    base._require(re.search(r"\b2015\s+2016\s+2017\s+2018\s+2019\s+2020\s+2021\s+2022\s+2023\b", text)
                  is not None and re.search(r"\b2024\s+Diferencia porcentual", text) is not None,
                  "Extreme-poverty year columns changed.")
    matches = re.findall(r"^\s*Nacional\s{2,}(.+)$", text, re.M)
    base._require(len(matches) == 1, "Expected exactly one extreme-poverty Nacional row.")
    tokens = matches[0].split()
    base._require(all(re.fullmatch(r"-?\d+,\d+|\*{1,3}", token) for token in tokens),
                  "Unexpected extreme-poverty cell content.")
    values = [float(token.replace(",", ".")) for token in tokens if not token.startswith("*")]
    base._require(len(values) == 17, "Expected 17 extreme-poverty numeric columns.")
    base._require(all(0 <= value <= 100 for value in values[:12]) and values[12] >= 0
                  and values[10] <= values[9] <= values[11]
                  and all(0 <= values[index] <= 1 for index in (14, 16)),
                  "Invalid extreme-poverty estimate or precision values.")
    return values


def make_document(pages: dict[int, str], extreme_page: str) -> dict:
    """Use the frozen builder unchanged, then append one distinct national series."""
    document = base.make_document(pages)
    base_generation = document["generation"]
    base._require(all(base_generation.get(key) == value for key, value in BASE_INPUT_HASHES.items()),
                  "Frozen base recipe, mapping or indicator definition changed; review before rebuilding.")
    values = parse_extreme_page(extreme_page)
    definition_bytes = DEFINITION.read_bytes()
    base._require(base._sha256(definition_bytes) == DEFINITION_SHA256,
                  "Reviewed extreme-poverty definition changed; review before rebuilding.")
    definitions = json.loads(definition_bytes)
    base._require(isinstance(definitions, list) and len(definitions) == 1
                  and definitions[0].get("id") == INDICATOR_ID,
                  "Expected one extreme monetary poverty definition.")
    original_rows = document["observations"]
    national = {row["year"]: row["value"] for row in original_rows if row["place_id"] == "pe"}
    base._require(all(values[year - 2015] <= national[year] for year in base.YEARS),
                  "Extreme poverty cannot exceed total poverty for the same population/year.")
    additions = []
    for year in base.YEARS:
        observation = {
            "indicator_id": INDICATOR_ID, "series_id": SERIES_ID,
            "place_id": "pe", "place_version": base.PLACE_VERSION,
            "year": year, "value": values[year - 2015], "unit": "percent",
            "status": "observed", "source_id": SOURCE_ID, "source_row_label": "Nacional",
            "source_pdf_page": 225, "source_printed_page": 223,
        }
        if year == 2024:
            observation.update(ci_lower=values[10], ci_upper=values[11],
                               confidence_level=0.95, cv_percent=values[12])
            if values[12] > 15:
                observation.update(status="referential", note="INEI marks estimates with CV greater than 15% as referential because sample cases are insufficient at this disaggregation.")
        else:
            observation["note"] = "Precision and referential classification are unknown in this source table for this year; observed does not establish adequate precision."
        additions.append(observation)
    document["release"] = RELEASE
    document["indicators"].extend(definitions)
    source = deepcopy(document["sources"][0])
    source.update(id=SOURCE_ID, locator="Cuadro III.4, Nacional row; printed page 223, PDF page 225")
    document["sources"].append(source)
    document["series"].append({
        "id": SERIES_ID, "indicator_id": INDICATOR_ID, "source_ids": [SOURCE_ID],
        "kind": "published", "comparability_group": "inei-2015-2024-extreme-published",
        "method": "INEI extreme monetary poverty incidence (FGT P0), estimated from ENAHO: monthly per-capita household expenditure below the basic food basket line. Excludes non-extreme poverty; not an international poverty line.",
    })
    document["observations"] = original_rows + additions
    document["generation"] = {
        "recipe": "inei_poverty_2024_extended", "recipe_version": "1",
        "recipe_sha256": base._sha256(Path(__file__).read_bytes()),
        "source_sha256": base.SOURCE_SHA256,
        "extreme_indicator_definition_sha256": base._sha256(definition_bytes),
        "base_generation": base_generation,
        "extraction": "Frozen base recipe for PDF pages 221–222; Poppler pdftotext -layout for Cuadro III.4 Nacional row on PDF page 225.",
    }
    document["notes"] = [
        "Preview subset for 2022–2024: total monetary poverty covers national and 26 departmental/reporting areas; extreme monetary poverty covers national only. Not complete source coverage or a claim to the latest series.",
        "2024 confidence intervals and CV come from Cuadro III.1 for total poverty and Cuadro III.4 for national extreme poverty. Earlier precision is unknown; CV greater than 15% is referential.",
        *document["notes"][2:],
        "The source's departmental extreme-poverty robust-group intervals are not individual departmental observations or confidence intervals and are not included.",
    ]
    return document


def write_outputs(document: dict, output: Path) -> dict:
    """Validate the mixed coverage before reserving a new output directory."""
    payload = base._encode(document)
    with tempfile.TemporaryDirectory(prefix="peru-extreme-poverty-validation-") as folder:
        temporary = Path(folder) / "dataset.json"
        temporary.write_bytes(payload)
        dataset = load_dataset(temporary)
        total = dataset.get("poverty_rate", years=list(base.YEARS), series="inei-published")
        extreme = dataset.get(INDICATOR_ID, years=list(base.YEARS), series=SERIES_ID)
        base._require(len(total.rows()) == 81 and not total.missing and len(extreme.rows()) == 3
                      and not extreme.missing and {r["place_id"] for r in extreme.rows()} == {"pe"},
                      "Expected 81 total-poverty observations and three national extreme-poverty observations.")
    rows = document["observations"]
    base._require(document["id"] == base.DATASET_ID and document["release"] == RELEASE
                  and len(document["places"]) == 27 and len(rows) == 84,
                  "Unexpected extended dataset identity, release or coverage.")
    summary = {
        "status": "passed", "dataset_id": base.DATASET_ID, "release": RELEASE,
        "source_sha256": base.SOURCE_SHA256, "sha256": base._sha256(payload), "size_bytes": len(payload),
        "places": 27, "observations": 84, "years": list(base.YEARS),
        "observations_by_indicator": {"poverty_rate": 81, INDICATOR_ID: 3},
        "referential": [{"indicator_id": r["indicator_id"], "place_id": r["place_id"], "year": r["year"]}
                        for r in rows if r["status"] == "referential"],
        "observations_without_precision": sum("cv_percent" not in r for r in rows),
    }
    entry = {
        "id": base.DATASET_ID, "release": RELEASE,
        "title": "Peru poverty preview: total poverty in 27 areas; extreme poverty national only (2022–2024)",
        "description": "Total monetary poverty: national and 26 INEI departmental/reporting areas, unchanged from release 2026.12.10.2. Extreme monetary poverty: national only. Both cover 2022–2024 with published 2024 precision. A subset of the 2015–2024 report, not complete coverage or the latest series.",
        "source_edition": base.SOURCE_EDITION, "indicators": ["poverty_rate", INDICATOR_ID],
        "places": [p["id"] for p in document["places"]], "years": list(base.YEARS),
        "format": "peru-indicators-json-v1",
        "url": f"https://github.com/fiorellarmartins/peru-indicators/releases/download/data%2F{RELEASE}/{base.DATASET_ID}.json",
        "sha256": summary["sha256"], "size_bytes": len(payload),
    }
    outputs = {f"{base.DATASET_ID}.json": payload, "catalog-entry.json": base._encode(entry),
               "validation-summary.json": base._encode(summary)}
    output.mkdir(parents=True, exist_ok=False)
    written = []
    try:
        for name, contents in outputs.items():
            path = output / name
            with path.open("xb") as stream:
                written.append(path)
                stream.write(contents)
    except BaseException:
        for path in reversed(written):
            path.unlink(missing_ok=True)
        output.rmdir()
        raise
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True, type=Path, help="Explicit local checksum-pinned INEI report")
    parser.add_argument("--output", required=True, type=Path, help="New dataset output directory; never overwritten")
    arguments = parser.parse_args()
    try:
        document = make_document(base.extract_pages(arguments.pdf), extract_extreme_page(arguments.pdf))
        summary = write_outputs(document, arguments.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Recipe failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
