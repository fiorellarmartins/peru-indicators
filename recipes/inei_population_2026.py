"""Build published June 30 population projections from a pinned INEI workbook."""
from __future__ import annotations

import argparse
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import re

from recipes import _support_v1 as support

RECIPE_VERSION = "1"
BUILDER_VERSION = "3.1.5"
DATASET_ID = "inei-population-projections-2018-2026"
RELEASE = "2026.12.11.3"
INDICATOR_ID = "projected_population_count"
SERIES_ID = "inei-published-population-projections"
SOURCE_ID = "inei-population-projections-2018-2026-workbook"
YEARS = tuple(range(2018, 2027))
PLACE_VERSION = "inei-population-projections-2018-2026-areas"
SHEET_NAME = "POB. PROYECTADA 2018-2026"
SOURCE_SHA256 = "9436df29b883fd4a9db3705040a6668ff4efe7047c2643249b6b6bedd90d5c8b"
SOURCE_URL = "https://cdn.www.gob.pe/uploads/document/file/8261096/6894980-peru-poblacion-total-proyectada-al-30-de-junio-de-cada-ano-segun-departamento-provincia-y-distrito-2018-2026.xlsx?v=1768402069"
LANDING_URL = "https://www.gob.pe/es/institucion/inei/informes-publicaciones/6894980-peru-projected-total-population-as-of-june-30-of-each-year-according-department-province-and-district-2018-2026"
SOURCE_EDITION = "INEI population projections 2018-2026; publication dated 2025-12-31; workbook snapshot modified 2026-01-09"
SUPPORT_SHA256 = "47d331d687bf2f1e0ef55e68efc22cfcb4ab276252a63ec9f405d4c60fa541df"
DEFINITION = Path(__file__).resolve().parents[1] / "src/peru_indicators/definitions/projected_population.json"
DEFINITION_SHA256 = "966278b768a1376be978e037d9c3155098430ec270ab76119a19403cf1a967a1"
GEOGRAPHY = Path(__file__).resolve().parent / "geographies/inei_department_areas_v1.json"
GEOGRAPHY_SHA256 = "c66cc102a0ad19a4cba73aa56f1baad013cc6f72cf84ab7d1733fa9345fcb8ee"
TABLE_TITLE = "PERÚ: POBLACIÓN TOTAL PROYECTADA AL 30 DE JUNIO DE CADA AÑO, SEGÚN DEPARTAMENTO, PROVINCIA Y DISTRITO, 2018-2026"
REFERENTIAL_LABEL = "(Información de carácter referencial)"
SOURCE_QUALIFICATION = "Nota Técnica: Las proyecciones de población 2018-2026 constituyen información preliminar y de carácter referencial, hasta que se disponga de los resultados definitivos del Censo 2025."
QUALITY_NOTE = "The source edition labels every projection preliminary and referential pending definitive 2025 census results. This preserves its historical publication qualification, not a claim about current census availability. Referential status here is not the survey CV-greater-than-15-percent rule. The source supplies no confidence interval, standard error or CV; statistical precision is unknown."


def _verify_support() -> None:
    support.read_verified(Path(support.__file__), SUPPORT_SHA256)


def load_geography() -> dict:
    _verify_support()
    geography = json.loads(support.read_verified(GEOGRAPHY, GEOGRAPHY_SHA256))
    support.require(geography["source_sha256"] == SOURCE_SHA256 and geography["source_sheet"] == SHEET_NAME
                    and [place["id"] for place in geography["places"]] == ["pe", *(f"{code:02}" for code in range(1, 26))],
                    "Unexpected projection geography source or national/department scope.")
    return geography


def _openpyxl():
    try:
        import openpyxl
    except ImportError as error:
        raise RuntimeError("Population recipe requires openpyxl==3.1.5; install the optional builder with python -m pip install '.[recipes]'.") from error
    if openpyxl.__version__ != BUILDER_VERSION:
        raise RuntimeError("Population recipe requires openpyxl==3.1.5; install the pinned optional recipes dependency.")
    return openpyxl


def _values(sheet, place: dict) -> list[int]:
    row = next(sheet.iter_rows(min_row=place["source_row"], max_row=place["source_row"], max_col=11))
    support.require(row[0].data_type != "f" and type(row[0].value) is str
                    and row[0].value == place["source_ubigeo"]
                    and row[1].data_type != "f" and row[1].value == place["source_row_label"],
                    "Native text UBIGEO, source row or exact geographic label changed.")
    support.require(all(cell.data_type != "f" and type(cell.value) is int and cell.value >= 0 for cell in row[2:]),
                    "Population cells must be direct nonnegative integers, not formulas, blanks or other types.")
    return [cell.value for cell in row[2:]]


def read_rows(xlsx: Path) -> list[dict]:
    """Verify source bytes once, then read typed direct cells from that snapshot."""
    geography = load_geography()
    payload = support.read_verified(xlsx, SOURCE_SHA256)
    reader = _openpyxl()
    workbook = reader.load_workbook(BytesIO(payload), read_only=True, data_only=False)
    try:
        support.require(workbook.sheetnames == [SHEET_NAME], "Unexpected workbook sheet layout.")
        sheet = workbook[SHEET_NAME]
        headers = {"A1": "CUADRO Nº 01", "A2": TABLE_TITLE, "A3": REFERENTIAL_LABEL,
                   "A4": "UBIGEO", "B4": "Departamento, provincia y distrito", "C4": "Población proyectada  1/",
                   "A2122": SOURCE_QUALIFICATION}
        support.require(all(sheet[cell].data_type != "f" and sheet[cell].value == value for cell, value in headers.items()),
                        "Population title, reference date, denominator or source qualification changed.")
        support.require([sheet.cell(5, column).value for column in range(3, 12)] == list(YEARS)
                        and all(type(sheet.cell(5, column).value) is int for column in range(3, 12)),
                        "Expected ordered integer year columns 2018-2026.")
        expected = [(place["source_row"], place["source_ubigeo"]) for place in geography["places"]]
        actual = [(row[0].row, row[0].value) for row in sheet.iter_rows(min_col=1, max_col=1)
                  if type(row[0].value) is str and re.fullmatch(r"\d{2}0000", row[0].value)]
        support.require(actual == expected, "Unexpected or duplicate national/department UBIGEO rows.")
        rows = [{"place_id": place["id"], "source_ubigeo": place["source_ubigeo"], "source_row": place["source_row"],
                 "values": _values(sheet, place)} for place in geography["places"]]
        support.require(all(rows[0]["values"][index] == sum(row["values"][index] for row in rows[1:]) for index in range(9)),
                        "Published national count differs from the 25 department-level totals.")
        lima = next(place for place in geography["places"] if place["id"] == "15")
        children = [_values(sheet, child) for child in lima["component_provinces"]]
        support.require(all(rows[15]["values"][index] == sum(child[index] for child in children) for index in range(9)),
                        "Published full Lima count differs from its ten province totals.")
        return rows
    finally:
        workbook.close()


def make_document(rows: list[dict]) -> dict:
    geography = load_geography()
    definitions = json.loads(support.read_verified(DEFINITION, DEFINITION_SHA256))
    support.require(len(definitions) == 1 and definitions[0]["id"] == INDICATOR_ID
                    and definitions[0]["unit"] == "count" and definitions[0]["population"] == "persons",
                    "Unexpected projected population definition.")
    support.require(type(rows) is list and len(rows) == 26, "Expected exactly 26 population source rows.")
    for row, place in zip(rows, geography["places"]):
        support.require(row.get("place_id") == place["id"] and row.get("source_ubigeo") == place["source_ubigeo"]
                        and row.get("source_row") == place["source_row"]
                        and isinstance(row.get("values"), list) and len(row["values"]) == 9
                        and all(type(value) is int and value >= 0 for value in row["values"]),
                        "Unexpected population row identity, annual columns or count type.")
    support.require(all(rows[0]["values"][index] == sum(row["values"][index] for row in rows[1:]) for index in range(9)),
                    "Published population totals do not reconcile.")
    observations = []
    for row in rows:
        for index, year in enumerate(YEARS):
            observations.append({"indicator_id": INDICATOR_ID, "series_id": SERIES_ID, "place_id": row["place_id"],
                                 "place_version": PLACE_VERSION, "year": year, "reference_date": f"{year}-06-30",
                                 "value": row["values"][index], "unit": "count", "status": "referential",
                                 "source_id": SOURCE_ID, "source_sheet": SHEET_NAME,
                                 "source_cell": f"{chr(ord('C') + index)}{row['source_row']}",
                                 "source_ubigeo": row["source_ubigeo"], "note": QUALITY_NOTE})
    return {
        "schema_version": 1, "id": DATASET_ID, "release": RELEASE, "status": "preview",
        "source_status": "preliminary", "source_edition": SOURCE_EDITION,
        "generation": {"recipe": "inei_population_2026", "recipe_version": RECIPE_VERSION,
                       "recipe_sha256": support.sha256(Path(__file__).read_bytes()), "source_sha256": SOURCE_SHA256,
                       "support_sha256": SUPPORT_SHA256, "indicator_definition_sha256": DEFINITION_SHA256,
                       "geography_sha256": GEOGRAPHY_SHA256, "builder": "openpyxl", "builder_version": BUILDER_VERSION,
                       "extraction": "Verified in-memory XLSX snapshot; typed direct integer cells; no formulas or recalculated observations. National and full-Lima sums are validation only."},
        "indicators": definitions,
        "places": [{**deepcopy(place), "version": PLACE_VERSION,
                    "mapping_source_url": geography["source_url"]} for place in geography["places"]],
        "sources": [{"id": SOURCE_ID, "publisher": "Instituto Nacional de Estadística e Informática",
                     "title": "Perú: Población Total Proyectada al 30 de Junio de cada año, según Departamento, Provincia y Distrito, 2018-2026",
                     "url": SOURCE_URL, "landing_url": LANDING_URL, "sha256": SOURCE_SHA256,
                     "locator": "Worksheet POB. PROYECTADA 2018-2026; years C5:K5; country and department-equivalent rows selected by native UBIGEO. Qualification A3 and A2122. Each observation preserves its exact source cell.",
                     "attribution": "Fuente: Instituto Nacional de Estadística e Informática.", "publication_date": "2025-12-31",
                     "publication_date_basis": "Date on the official publication landing page, distinct from workbook file metadata.",
                     "workbook_modified_metadata": "2026-01-09T17:28:39", "source_status": "preliminary",
                     "source_qualification": SOURCE_QUALIFICATION, "license_id": None,
                     "reproduction_terms": "No explicit standard license or reproduction grant was identified in the reviewed workbook. Preserve INEI attribution; the package software license does not relicense these data."}],
        "series": [{"id": SERIES_ID, "indicator_id": INDICATOR_ID, "source_ids": [SOURCE_ID], "kind": "published",
                    "comparability_group": "inei-population-projections-2018-2026-pinned-edition",
                    "method": "INEI published total population projection for June 30 of each year, both sexes and all ages. Direct integer counts from one pinned source edition; national and department values are copied, not recomputed. Not an enumerated census count, census omission-adjusted total, annual average or survey denominator."}],
        "notes": [QUALITY_NOTE, SOURCE_QUALIFICATION,
                  "The projection source vintage is preserved without asserting it is the latest or revised using definitive 2025 census results. Publication date, workbook modified metadata and annual June 30 reference dates are distinct.",
                  "National plus 24 departments and the Constitutional Province of Callao only. Lima is the complete department including all ten provinces and excluding Callao. Poverty-specific Lima reporting areas are not interchangeable with this full-Lima row.",
                  "Native UBIGEO codes are retained as text. Geography is versioned to this source edition; equal codes across editions do not by themselves establish unchanged boundaries.",
                  "All 234 values are directly published integer counts. National/department and Lima/province sums are checked without replacing source totals. No numeric confidence interval or CV is supplied."],
        "observations": observations,
    }


def build_document(xlsx: Path) -> dict:
    return make_document(read_rows(xlsx))


def write_outputs(document: dict, output: Path) -> dict:
    geography = load_geography()
    dataset = support.validate_document(document)
    expected_places = [place["id"] for place in geography["places"]]
    support.require(dataset.id == DATASET_ID and dataset.release == RELEASE
                    and document.get("source_status") == "preliminary"
                    and len(dataset.indicators) == len(dataset.series) == len(dataset.sources) == 1
                    and [place["id"] for place in dataset.places] == expected_places
                    and len(document["observations"]) == 234,
                    "Expected one preliminary projection series and 234 national/department observations.")
    rows = dataset.get(INDICATOR_ID, series=SERIES_ID, places=expected_places, years=list(YEARS))
    support.require(not rows.missing and len(rows.rows()) == 234
                    and all(type(row["value"]) is int and row["value"] >= 0 and row["unit"] == "count"
                            and row["status"] == "referential" and row["place_version"] == PLACE_VERSION
                            and row.get("reference_date") == f"{row['year']}-06-30" and row.get("note") == QUALITY_NOTE
                            and not ({"ci_lower", "ci_upper", "confidence_level", "standard_error", "standard_error_unit",
                                      "cv_percent", "sample_size_unweighted"} & row.keys())
                            for row in rows.rows()),
                    "Unexpected projection counts, reference dates, status, precision or geographic coverage.")
    return support.write_bundle(document, output, dataset_id=DATASET_ID, release=RELEASE,
                                title="Peru projected population at June 30: country and departments, 2018-2026",
                                description="234 direct published integer projections for Peru, 24 departments and Callao. Full Lima is separate from Callao. The pinned source edition is preliminary and referential; no confidence intervals or CVs are supplied.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xlsx", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        summary = write_outputs(build_document(arguments.xlsx), arguments.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Population recipe failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
