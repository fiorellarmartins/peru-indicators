"""Build national annual basic-service estimates from the July 2026 ENAPRES report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from recipes import _support_v1 as support

RECIPE_VERSION = "1"
DATASET_ID = "inei-basic-services-2025"
RELEASE = "2026.12.11.2"
YEARS = tuple(range(2015, 2026))
PLACE_VERSION = "inei-enapres-2025-national"
SOURCE_ID = "inei-enapres-2025-annual"
SOURCE_SHA256 = "c4f3a4f81cc25c10242ba76807ebd64078d907230ec5fb0bffb4d1f784688147"
SOURCE_URL = "https://cdn.www.gob.pe/uploads/document/file/10301941/8370672-encuesta-nacional-de-programas-presupuestales-2025.pdf?v=1783961979"
SOURCE_EDITION = "ENAPRES 2025 (July 2026 annual publication)"
SUPPORT_SHA256 = "47d331d687bf2f1e0ef55e68efc22cfcb4ab276252a63ec9f405d4c60fa541df"
DEFINITION = Path(__file__).resolve().parents[1] / "src/peru_indicators/definitions/basic_services_2025.json"
DEFINITION_SHA256 = "7aad8015e4710260e6406abf34d41c5cfacd2065d721c8a495eeab9bfcaa65ed"
MEASURES = (
    {"id": "public_water_network_household_rate", "series_id": "inei-enapres-published-household-water-network",
     "page": 18, "table": "1.2", "population": "households",
     "title": "Perú: Hogares que tienen acceso al servicio de agua por red pública, según región natural, 2015 - 2025",
     "required": ("sean tratadas o no", "red pública dentro de la vivienda", "red pública fuera de la vivienda pero dentro de la edificación", "pilones de uso público")},
    {"id": "sanitary_excreta_disposal_household_rate", "series_id": "inei-enapres-published-household-sanitary-disposal",
     "page": 21, "table": "1.5", "population": "households",
     "title": "Perú: Hogares que tienen servicio de alcantarillado u otras formas de disposición sanitaria de excretas, según región natural, 2015 - 2025",
     "required": ("red pública de desagüe dentro de la vivienda o fuera de la vivienda pero dentro de la edificación", "observación directa del encuestador", "caseta", "losa que cubre el hoyo", "aparato sanitario", "con o sin arrastre hidráulico", "abril a agosto en el año 2020", "en el mes de febrero del año 2021")},
    {"id": "public_electricity_network_dwelling_rate", "series_id": "inei-enapres-published-dwelling-electricity-network",
     "page": 22, "table": "1.6", "population": "dwellings",
     "title": "Perú: Viviendas con acceso al servicio de energía eléctrica mediante red pública, según región natural, 2015 - 2025",
     "required": ("Acceso a la energía eléctrica es cuando la vivienda tiene la instalación de este servicio",)},
)
PRECISION_NOTE = "The source table supplies no numeric confidence interval, standard error, CV or unweighted sample count for this observation; precision is unknown. An observed status or absent referential flag does not establish adequate precision. Significance stars concern the 2025-minus-2024 difference, not estimate precision."
COLLECTION_BREAK_NOTE = "For household sanitary excreta disposal, telephone interviews and a shortened questionnaire prevented follow-up of relevant questions in April-August 2020, and in February 2021 in Áncash, Apurímac, Ayacucho, Callao, Cusco, Huancavelica, Huánuco, Ica, Junín, Lima, Loreto, Madre de Dios, Pasco and Puno. The published annual estimate is retained with this collection limitation."


def _normalized(text: str) -> str:
    return " ".join(text.split())


def _verify_support() -> None:
    support.read_verified(Path(support.__file__), SUPPORT_SHA256)


def extract_pages(pdf: Path) -> dict[int, str]:
    _verify_support()
    return support.extract_pdf_pages(pdf, SOURCE_SHA256, [measure["page"] for measure in MEASURES])


def parse_annual_row(text: str, measure: dict) -> list[float]:
    """Parse the same reviewed annual table layout for each explicit measure."""
    normalized = _normalized(text)
    support.require(measure["title"] in normalized and "(Porcentaje)" in normalized
                    and all(phrase in normalized for phrase in measure["required"]),
                    "Annual table title, denominator or source definition changed.")
    start = f"Cuadro N° {measure['table']}"
    end = f"Gráfico N° {measure['table']}"
    support.require(text.count(start) == text.count(end) == 1,
                    "Expected one matching table and graph boundary.")
    table = text.split(start, 1)[1].split(end, 1)[0]
    rows = re.findall(r"^\s*Total\s{2,}(.+)$", table, re.M)
    support.require(len(rows) == 1, "Expected exactly one national Total row.")
    header = table.split(rows[0], 1)[0]
    support.require(all(label in _normalized(header) for label in
                        ("Variación en", "puntos", "porcentuales", "(2025 - 2024)")),
                    "Expected the 2025-minus-2024 percentage-point change header.")
    year_lines = [line for line in header.splitlines() if re.search(r"\b2015\s+2016\b", line)]
    support.require(len(year_lines) == 1
                    and re.findall(r"\b20\d{2}\b", year_lines[0]) == [str(year) for year in YEARS],
                    "Expected exactly the ordered 2015-2025 annual columns.")
    tokens = rows[0].split()
    # The final column is a difference, never a twelfth observation. Stars in
    # this column test the difference, not referential status of either year.
    support.require(len(tokens) in (12, 13)
                    and all(re.fullmatch(r"\d+,\d", token) for token in tokens[:11])
                    and re.fullmatch(r"-?\d+,\d", tokens[11]) is not None
                    and (len(tokens) == 12 or tokens[12] in ("*", "**", "***")),
                    "Unexpected annual value, change column or quality flag.")
    values = [float(token.replace(",", ".")) for token in tokens[:11]]
    support.require(all(0 <= value <= 100 for value in values), "Annual percentages must be within 0-100.")
    return values


def parse_pages(pages: dict[int, str]) -> dict[str, list[float]]:
    support.require(set(pages) == {measure["page"] for measure in MEASURES}, "Expected only the three reviewed source pages.")
    return {measure["id"]: parse_annual_row(pages[measure["page"]], measure) for measure in MEASURES}


def make_document(pages: dict[int, str]) -> dict:
    _verify_support()
    values = parse_pages(pages)
    definition_bytes = support.read_verified(DEFINITION, DEFINITION_SHA256)
    definitions = json.loads(definition_bytes)
    support.require([item["id"] for item in definitions] == [item["id"] for item in MEASURES]
                    and all(item["population"] == measure["population"] for item, measure in zip(definitions, MEASURES)),
                    "Unexpected service indicator definitions or denominators.")
    observations, series = [], []
    for measure, definition in zip(MEASURES, definitions):
        series.append({"id": measure["series_id"], "indicator_id": measure["id"], "source_ids": [SOURCE_ID],
                       "kind": "published", "comparability_group": f"inei-enapres-2025-{measure['id']}-published",
                       "method": definition["definition"]["en"] + " " + definition["notes"]["en"]})
        for year, value in zip(YEARS, values[measure["id"]]):
            row = {"indicator_id": measure["id"], "series_id": measure["series_id"], "place_id": "pe",
                   "place_version": PLACE_VERSION, "year": year, "value": value, "unit": "percent",
                   "status": "observed", "source_id": SOURCE_ID, "source_table": measure["table"],
                   "source_pdf_page": measure["page"], "source_printed_page": measure["page"],
                   "source_row_label": "Total", "note": PRECISION_NOTE}
            if measure["id"] == "sanitary_excreta_disposal_household_rate" and year in (2020, 2021):
                row["collection_break_note"] = COLLECTION_BREAK_NOTE
            observations.append(row)
    return {
        "schema_version": 1, "id": DATASET_ID, "release": RELEASE, "status": "preview",
        "source_edition": SOURCE_EDITION,
        "generation": {"recipe": "inei_services_2025", "recipe_version": RECIPE_VERSION,
                       "recipe_sha256": support.sha256(Path(__file__).read_bytes()), "source_sha256": SOURCE_SHA256,
                       "support_sha256": SUPPORT_SHA256, "indicator_definition_sha256": DEFINITION_SHA256,
                       "measure_manifest_sha256": support.sha256(support.encode(MEASURES)),
                       "extraction": "Poppler pdftotext -layout; one shared annual-row parser, explicit per-measure manifests; national Total only."},
        "indicators": definitions,
        "places": [{"id": "pe", "label": "Perú", "version": PLACE_VERSION, "kind": "country", "iso_alpha2": "PE",
                    "definition": {"es": "Ámbito nacional urbano y rural de la ENAPRES 2025; viviendas particulares y hogares.",
                                   "en": "National urban and rural ENAPRES 2025 coverage; private dwellings and households."}}],
        "sources": [{"id": SOURCE_ID, "publisher": "Instituto Nacional de Estadística e Informática",
                     "title": "Encuesta Nacional de Programas Presupuestales 2025", "url": SOURCE_URL,
                     "sha256": SOURCE_SHA256, "locator": "National Total rows: table 1.2 page 18; table 1.5 page 21; table 1.6 page 22. Printed/PDF pages coincide. Survey coverage page 119; attribution permission page 2.",
                     "attribution": "Fuente: Instituto Nacional de Estadística e Informática - Encuesta Nacional de Programas Presupuestales 2015-2025.",
                     "publication_month": "2026-07", "release_status": "Annual publication; selected tables are not marked provisional.",
                     "license_id": None, "reproduction_terms": "Page 2 permits total or partial reproduction when the source Instituto Nacional de Estadística e Informática is acknowledged. No standard license identifier is asserted."}],
        "series": series,
        "notes": ["National annual 2015-2025 estimates published together in the July 2026 ENAPRES 2025 edition. Water and sanitation use households; electricity uses dwellings. These are separate from the existing population water indicator.",
                  PRECISION_NOTE, COLLECTION_BREAK_NOTE,
                  "Published historical values are retained as this edition reports them; they are not evidence that collection conditions or questionnaires were identical in every year. No interpolation or recalculation is performed.",
                  "Public-network water includes treated or untreated water. Electricity access means installation. Sanitary disposal includes qualifying latrines, not only sewer connections. None of these measures implies continuous or safely managed service.",
                  "Natural-region rows and departmental electricity maps are outside this national subset. Annual observations are not combined with rolling-year bulletins."],
        "observations": observations,
    }


def write_outputs(document: dict, output: Path) -> dict:
    _verify_support()
    dataset = support.validate_document(document)
    support.require(dataset.id == DATASET_ID and dataset.release == RELEASE
                    and len(dataset.places) == len(dataset.sources) == 1
                    and len(dataset.series) == len(dataset.indicators) == 3
                    and len(document["observations"]) == 33,
                    "Expected exactly three measures and 33 national annual observations.")
    for measure in MEASURES:
        result = dataset.get(measure["id"], places=["pe"], years=list(YEARS), series=measure["series_id"])
        support.require(not result.missing and len(result.rows()) == 11
                        and all(row["place_version"] == PLACE_VERSION and row["value"] is not None for row in result.rows()),
                        "Unexpected national service coverage or missing annual value.")
    return support.write_bundle(document, output, dataset_id=DATASET_ID, release=RELEASE,
                                title="Peru basic services: household water and sanitation, dwelling electricity (2015-2025)",
                                description="33 national annual published ENAPRES estimates with explicit household/dwelling denominators. Numeric precision is unavailable; sanitation collection interruptions are preserved.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        summary = write_outputs(make_document(extract_pages(arguments.pdf)), arguments.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Services recipe failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
