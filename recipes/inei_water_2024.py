"""Build three national annual water-network estimates from pinned ENAPRES inputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

from peru_indicators import load_dataset


RECIPE_VERSION = "1"
RELEASE = "2026.12.10.4"
DATASET_ID = "inei-basic-services-2024"
INDICATOR_ID = "public_water_network_population_rate"
SERIES_ID = "inei-enapres-published-water-network"
SOURCE_ID = "inei-enapres-results-2024"
SOURCE_SHA256 = "e801808a18cd6f3539d48f023cbe568ce1a56cc7a33ac593f9377de3a5b91a1e"
SOURCE_URL = (
    "https://proyectos.inei.gob.pe/iinei/srienaho/Descarga/"
    "DocumentosMetodologicos/2024-18/26_Resultados_Programas_Presupuestales_2024.pdf"
)
SOURCE_EDITION = "ENAPRES: Resultados de los Programas Presupuestales 2024 (April 2025 annual publication)"
DEFINITION = Path(__file__).resolve().parents[1] / "src/peru_indicators/definitions/public_water_network.json"
DEFINITION_SHA256 = "15f9cbda0346c08c0df1ace34ddb233211789b847beba19caf590a5ff71a0e43"
PLACE_VERSION = "inei-enapres-2024-national"
YEARS = (2022, 2023, 2024)
TABLE_TITLE = "PERÚ: COBERTURA DE AGUA POR RED PÚBLICA (POBLACIÓN), 2022 - 2024"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _encode(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _normalized(text: str) -> str:
    return " ".join(text.split())


def extract_pages(pdf: Path) -> dict[int, str]:
    """Verify the local source, then extract three pages from its private snapshot."""
    payload = pdf.read_bytes()
    _require(_sha256(payload) == SOURCE_SHA256,
             "Source SHA-256 differs from the pinned ENAPRES report; refusing to parse it.")
    pages = {}
    with tempfile.TemporaryDirectory(prefix="peru-water-source-") as folder:
        snapshot = Path(folder) / "source.pdf"
        snapshot.write_bytes(payload)
        for number in (51, 52, 267):
            try:
                result = subprocess.run(
                    ["pdftotext", "-layout", "-enc", "UTF-8", "-f", str(number), "-l", str(number), str(snapshot), "-"],
                    check=True, capture_output=True, text=True, encoding="utf-8", timeout=60,
                )
            except FileNotFoundError as error:
                raise RuntimeError("Poppler pdftotext is required; install it separately.") from error
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                raise RuntimeError(f"Poppler could not extract ENAPRES source page {number}.") from error
            extracted = result.stdout.split("\f")
            _require(len(extracted) == 2 and not extracted[1].strip(), "Expected exactly one extracted PDF page.")
            pages[number] = extracted[0]
    return pages


def parse_pages(pages: dict[int, str]) -> dict:
    """Accept the reviewed population measure and the unflagged national table row."""
    table, notes, method = (_normalized(pages[number]) for number in (51, 52, 267))
    _require(all("Indicador Nº 594" in text for text in (table, notes, method))
             and TABLE_TITLE in table and TABLE_TITLE in notes,
             "Water indicator number, population denominator or table title changed.")
    _require(re.search(r"\b2022\s+2023\s+2024\b", pages[51]) is not None
             and all(label in table for label in ("Intervalo de", "confianza al 95%", "Coeficiente", "variación", "Error", "estándar", "Número de", "casos sin", "ponderar", "Inferior", "Superior")),
             "Water year columns or precision headers changed.")
    _require("a/ Los resultados son considerados referenciales porque el número de casos en la muestra" in notes
             and "coeficiente de variación mayor al 15%" in notes,
             "Water referential-quality footnote changed.")
    _require(all(phrase in method for phrase in (
        "Población residente habitual del hogar del ámbito urbano y rural.",
        "Denominador: Total de la población (residentes habituales)",
        "Pregunta 135: El agua que utilizan en el hogar, procede principalmente de:",
        "código 1 (Red pública dentro de la vivienda) o 2 (Red pública fuera de la vivienda, pero dentro de la edificación) o 3 (Pilón o pileta de uso público)",
        "Periodicidad de los datos Anual",
        "sean tratadas o no.",
        "El indicador del año 2024 será comparable con los años 2013 al 2023.",
    )), "Water method, usual-resident denominator, main source categories or annual comparability changed.")
    matches = re.findall(r"^\s*Total\s{2,}(.+)$", pages[51], re.M)
    _require(len(matches) == 1, "Expected exactly one national Total row.")
    header = re.split(r"^\s*Total\s{2,}", pages[51], maxsplit=1, flags=re.M)[0]
    year_lines = [line for line in header.splitlines() if re.search(r"\b2022\s+2023\s+2024\b", line)]
    _require(len(year_lines) == 1, "Expected one ordered annual column header.")
    positions = [year_lines[0].index(str(year)) for year in YEARS]
    for label in ("Error", "Inferior", "Superior", "variación", "ponderar"):
        lines = [line for line in header.splitlines() if label in line]
        _require(len(lines) == 1, f"Expected one {label} precision header.")
        positions.append(lines[0].index(label))
    _require(all(left < right for left, right in zip(positions, positions[1:])),
             "Water estimate, precision or sample-count column order changed.")
    tokens = matches[0].split()
    _require(len(tokens) >= 8 and all(re.fullmatch(r"\d+,\d+", token) for token in tokens[:7]),
             "Unexpected national estimate, precision column or quality flag; review the source row.")
    count = " ".join(tokens[7:])
    _require(re.fullmatch(r"\d{1,3}(?: \d{3})+|\d+", count) is not None,
             "Unexpected national unweighted sample-count column.")
    values = [float(token.replace(",", ".")) for token in tokens[:7]]
    y2022, y2023, y2024, standard_error, lower, upper, cv = values
    _require(all(math.isfinite(value) for value in values)
             and all(0 <= value <= 100 for value in (y2022, y2023, y2024, lower, upper))
             and lower <= y2024 <= upper and standard_error >= 0 and 0 <= cv <= 15,
             "Invalid national estimate/precision or an unreviewed referential national result.")
    sample_size = int(count.replace(" ", ""))
    _require(sample_size > 0, "National unweighted sample count must be positive.")
    return {"values": values[:3], "standard_error": standard_error, "ci_lower": lower,
            "ci_upper": upper, "cv_percent": cv, "sample_size_unweighted": sample_size}


def make_document(pages: dict[int, str]) -> dict:
    parsed = parse_pages(pages)
    definition_bytes = DEFINITION.read_bytes()
    _require(_sha256(definition_bytes) == DEFINITION_SHA256,
             "Reviewed water definition changed; review before rebuilding.")
    definitions = json.loads(definition_bytes)
    _require(isinstance(definitions, list) and len(definitions) == 1
             and definitions[0].get("id") == INDICATOR_ID,
             "Expected one public-water-network population definition.")
    observations = []
    for year, value in zip(YEARS, parsed["values"]):
        observation = {
            "indicator_id": INDICATOR_ID, "series_id": SERIES_ID,
            "place_id": "pe", "place_version": PLACE_VERSION, "year": year,
            "value": value, "unit": "percent", "status": "observed", "source_id": SOURCE_ID,
            "source_row_label": "Total", "source_pdf_page": 51, "source_printed_page": 51,
        }
        if year == 2024:
            observation.update(ci_lower=parsed["ci_lower"], ci_upper=parsed["ci_upper"],
                               confidence_level=0.95, cv_percent=parsed["cv_percent"],
                               standard_error=parsed["standard_error"], standard_error_unit="percentage_points",
                               sample_size_unweighted=parsed["sample_size_unweighted"])
        else:
            observation["note"] = "The source table does not flag this national estimate as referential. Numeric precision (confidence interval, standard error and CV) is not provided for this year."
        observations.append(observation)
    return {
        "schema_version": 1, "id": DATASET_ID, "release": RELEASE, "status": "preview",
        "source_edition": SOURCE_EDITION,
        "generation": {
            "recipe": "inei_water_2024", "recipe_version": RECIPE_VERSION,
            "recipe_sha256": _sha256(Path(__file__).read_bytes()), "source_sha256": SOURCE_SHA256,
            "indicator_definition_sha256": _sha256(definition_bytes),
            "extraction": "Poppler pdftotext -layout; indicator 594 Total row on PDF page 51, quality notes on page 52 and methodology on page 267.",
        },
        "indicators": definitions,
        "places": [{"id": "pe", "label": "Perú", "version": PLACE_VERSION,
                    "kind": "country", "iso_alpha2": "PE",
                    "definition": {"es": "Ámbito nacional, urbano y rural, de la ENAPRES 2024.",
                                   "en": "National urban and rural coverage of ENAPRES 2024."}}],
        "sources": [{
            "id": SOURCE_ID, "publisher": "Instituto Nacional de Estadística e Informática",
            "title": "Encuesta Nacional de Programas Presupuestales: Resultados de los Programas Presupuestales, 2024",
            "url": SOURCE_URL, "sha256": SOURCE_SHA256,
            "locator": "Indicator 594: Total row, printed/PDF page 51; quality footnote, page 52; methodology, page 267",
            "attribution": "Fuente: Instituto Nacional de Estadística e Informática - Encuesta Nacional de Programas Presupuestales.",
            "publication_month": "2025-04", "publication_date_basis": "April 2025 on the publication cover; no day asserted.",
            "release_status": "Annual publication; selected table is not marked provisional.",
            "reproduction_terms": "No explicit license or reproduction grant was identified in the reviewed publication. Source attribution is preserved; the software MIT license does not relicense source data.",
            "license_id": None,
        }],
        "series": [{
            "id": SERIES_ID, "indicator_id": INDICATOR_ID, "source_ids": [SOURCE_ID],
            "kind": "published", "comparability_group": "inei-enapres-2024-water-network-published",
            "method": "INEI ENAPRES indicator 594: percent of usual household residents whose main household water source is a public network inside the dwelling, outside the dwelling but inside the building, or a public standpipe (question 135 codes 1, 2 or 3). Includes treated or untreated water. Denominator is persons, not households or dwellings.",
        }],
        "notes": [
            "Preview subset: three national annual estimates for 2022-2024 from the April 2025 ENAPRES 2024 publication. No regional observations or other basic-service indicators are included; not a claim to the latest series.",
            "Public-network access includes public standpipes and treated or untreated water. It does not establish safe drinking water, chlorination or continuous supply.",
            "The source provides referential flags for all three years; the national estimates are unflagged. Numeric confidence bounds, standard error, CV and unweighted sample count are supplied only for 2024. Earlier numeric precision is unknown.",
            "Published 2024 confidence bounds are preserved directly, not recalculated from rounded standard error. The source's a/ footnote denotes referential results with insufficient sample cases and CV greater than 15%.",
            "The source identifies annual results and does not mark the selected table provisional; this project does not label it final.",
        ],
        "observations": observations,
    }


def write_outputs(document: dict, output: Path) -> dict:
    """Validate the complete snapshot before writing new, non-overwriting outputs."""
    payload = _encode(document)
    _require(document["id"] == DATASET_ID and document["release"] == RELEASE,
             "Unexpected water dataset identity or release.")
    with tempfile.TemporaryDirectory(prefix="peru-water-validation-") as folder:
        temporary = Path(folder) / "dataset.json"
        temporary.write_bytes(payload)
        dataset = load_dataset(temporary)
        result = dataset.get(INDICATOR_ID, places=["pe"], years=list(YEARS), series=SERIES_ID)
        _require(len(result.rows()) == len(document["observations"]) == 3 and not result.missing
                 and len(dataset.places) == len(dataset.indicators) == len(dataset.series) == len(dataset.sources) == 1,
                 "Expected exactly three national water observations and one indicator/series/source/place.")
    summary = {
        "status": "passed", "dataset_id": DATASET_ID, "release": RELEASE,
        "source_sha256": SOURCE_SHA256, "sha256": _sha256(payload), "size_bytes": len(payload),
        "places": 1, "observations": 3, "years": list(YEARS),
        "observations_without_precision": sum("cv_percent" not in row for row in result.rows()),
    }
    entry = {
        "id": DATASET_ID, "release": RELEASE,
        "title": "Peru basic services preview: population with public water network access (2022-2024)",
        "description": "Three national annual ENAPRES estimates of usual resident persons with a public network or standpipe as the main household water source. Includes treated or untreated water; does not establish safe drinking water or continuous supply. Published 2024 precision is preserved; earlier numeric precision is unknown.",
        "source_edition": SOURCE_EDITION, "indicators": [INDICATOR_ID], "places": ["pe"], "years": list(YEARS),
        "format": "peru-indicators-json-v1",
        "url": f"https://github.com/fiorellarmartins/peru-indicators/releases/download/data%2F{RELEASE}/{DATASET_ID}.json",
        "sha256": summary["sha256"], "size_bytes": len(payload),
    }
    outputs = {f"{DATASET_ID}.json": payload, "catalog-entry.json": _encode(entry),
               "validation-summary.json": _encode(summary)}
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
    parser.add_argument("--pdf", required=True, type=Path, help="Explicit local checksum-pinned ENAPRES 2024 PDF")
    parser.add_argument("--output", required=True, type=Path, help="New output directory outside the code checkout")
    arguments = parser.parse_args()
    try:
        summary = write_outputs(make_document(extract_pages(arguments.pdf)), arguments.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Water recipe failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
