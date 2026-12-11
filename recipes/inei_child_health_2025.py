"""Build national WHO-2006 under-five stunting from the ENDES 2025 workbook."""
from __future__ import annotations

import argparse
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
import json
import math
from pathlib import Path

from recipes import _support_v1 as support

RECIPE_VERSION = "1"
BUILDER_VERSION = "3.1.5"
DATASET_ID = "inei-child-health-2025"
RELEASE = "2026.12.11.4"
INDICATOR_ID = "under5_stunting_who_rate"
SERIES_ID = "inei-endes-published-under5-stunting-who"
SOURCE_ID = "inei-endes-2025-main-child-nutrition-workbook"
PLACE_VERSION = "inei-endes-2025-national"
YEARS = tuple(range(2021, 2026))
SHEET_NAME = "10.18.1"
YEAR_COLUMNS = {2021: "AB", 2022: "AD", 2023: "AP", 2024: "BB", 2025: "BN"}
SOURCE_SHA256 = "bdc8d629c2fcbdd7215ad44e910153655f4a2dcd61e3ca0be8274b676b7890e8"
ARCHIVE_URL = "https://www.inei.gob.pe/media/MenuRecursivo/publicaciones_digitales/Est/Lib2089/informacion_complementaria.zip"
ARCHIVE_SHA256 = "0bd5763afe7a074505400419f936c82b81f6af904dc17c65cc8094e04a828dc5"
ARCHIVE_MEMBER = "Cuadros_Estadisticos/Cap. 10/Cap. 10_2025.XLSX"
LANDING_URL = "https://www.gob.pe/es/institucion/inei/informes-publicaciones/8284085-peru-demographic-and-family-health-survey-endes-2025"
SUPPORT_SHA256 = "47d331d687bf2f1e0ef55e68efc22cfcb4ab276252a63ec9f405d4c60fa541df"
DEFINITION = Path(__file__).resolve().parents[1] / "src/peru_indicators/definitions/under5_stunting.json"
DEFINITION_SHA256 = "619586a8a3c065ce1b99f8934d08636e36414fd54e2f69793b1b5a77d7380c48"
DENOMINATOR_SHEET = "10.18"
DENOMINATOR_CELL = "A53"
DENOMINATOR_NOTE = "Las estimaciones se refieren a los niños nacidos en el periodo 0-59 meses anteriores a la encuesta. Cada índice se expresa en términos del número de desviaciones estándar (DE) de la media del patrón internacional utilizado por la OMS. Los niños se clasifican como desnutridos si están por debajo de -2 desviaciones estándar (DE) por debajo de la media de la población de referencia. El cuadro se basa en niños con fechas completas de nacimiento y mediciones tanto de talla como de peso."
QUALITY_NOTE = "Los estimadores con coeficientes de variación mayor al 15,0% hasta el 49,9% se muestran entre paréntesis ( ) siendo considerados como referenciales y aquellos cuyo coeficiente es del 50,0% en adelante no se muestran (¬)."
ATTRIBUTION = "Fuente: Instituto Nacional de Estadística e Informática - Encuesta Demográfica y de Salud Familiar."
HEADER_CELLS = {
    "A1": "CUADRO Nº 10.18.1",
    "A2": "PERÚ: NIÑOS MENORES DE CINCO AÑOS DE EDAD CON DESNUTRICIÓN CRÓNICA, SEGÚN ÁREA DE RESIDENCIA, 2009 - 2025",
    "A3": "(Porcentaje)", "A5": "Área de residencia", "A9": "Total",
    "A19": QUALITY_NOTE, "A20": "Cuadro base: En Informe Principal de la ENDES 2009 - 2024.", "A21": ATTRIBUTION,
}
POINT_2021_FORMAT = "#,##0.0_ ;\\-#,##0.0\\ "
PRECISION_FIELDS = ("ci_lower", "ci_upper", "confidence_level", "cv_percent", "sample_size_unweighted", "source_standard_deviation")
UNKNOWN_NOTE = "The selected historical 2021 column supplies the point estimate only; numeric uncertainty and sample size are unknown. An unflagged value does not establish adequate precision."
DISPERSION_NOTE = "source_standard_deviation copies the column labeled Desviación Estándar on the table's displayed scale. It is not reinterpreted or renamed as standard_error. Weighted sample counts and change/significance columns are outside this selected subset."


def _definitions() -> list[dict]:
    support.read_verified(Path(support.__file__), SUPPORT_SHA256)
    definitions = json.loads(support.read_verified(DEFINITION, DEFINITION_SHA256))
    support.require(len(definitions) == 1 and definitions[0]["id"] == INDICATOR_ID
                    and definitions[0]["unit"] == "percent", "Unexpected child-health definition.")
    return definitions


def _openpyxl():
    try:
        import openpyxl
    except ImportError as error:
        raise RuntimeError("Child-health recipe requires openpyxl==3.1.5; install with python -m pip install '.[recipes]'.") from error
    if openpyxl.__version__ != BUILDER_VERSION:
        raise RuntimeError("Child-health recipe requires the pinned openpyxl==3.1.5 builder.")
    return openpyxl


def _expect(sheet, coordinate: str, expected) -> None:
    cell = sheet[coordinate]
    support.require(cell.data_type != "f" and type(cell.value) is type(expected) and cell.value == expected,
                    f"Child-health source header, denominator or qualification changed at {sheet.title}!{coordinate}.")


def _number(cell, number_format: str, *, integer: bool = False) -> int | float:
    value = cell.value
    support.require(cell.data_type != "f" and type(value) in (int, float) and math.isfinite(value)
                    and value >= 0 and cell.number_format == number_format,
                    "Expected direct nonnegative numeric cells in the reviewed display format, without formulas or flags.")
    if integer:
        support.require(type(value) is int and value > 0, "Unweighted sample size must be a direct positive integer.")
        return value
    support.require(value <= 100, "Published percentage or precision statistic is outside the reviewed 0-100 scale.")
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def read_rows(xlsx: Path) -> list[dict]:
    """Verify once, then copy five national rows at the source display precision."""
    _definitions()
    payload = support.read_verified(xlsx, SOURCE_SHA256)
    reader = _openpyxl()
    workbook = reader.load_workbook(BytesIO(payload), read_only=True, data_only=False)
    try:
        support.require(SHEET_NAME in workbook.sheetnames and DENOMINATOR_SHEET in workbook.sheetnames,
                        "Missing reviewed child-health or denominator worksheet.")
        sheet = workbook[SHEET_NAME]
        for coordinate, value in HEADER_CELLS.items():
            _expect(sheet, coordinate, value)
        _expect(workbook[DENOMINATOR_SHEET], DENOMINATOR_CELL, DENOMINATOR_NOTE)
        totals = [cell[0].row for cell in sheet.iter_rows(min_col=1, max_col=1) if cell[0].value == "Total"]
        support.require(totals == [9], "Unexpected or duplicate national Total row.")
        rows = []
        for year, column in YEAR_COLUMNS.items():
            _expect(sheet, f"{column}5", year)
            _expect(sheet, f"{column}6", "Valor estimado")
            first = reader.utils.column_index_from_string(column)
            row = {"year": year, "value": _number(sheet[f"{column}9"], POINT_2021_FORMAT if year == 2021 else "0.0"),
                   "source_cells": {"value": f"{column}9"}}
            if year != 2021:
                labels = {1: "Desviación Estándar", 2: "Intervalo de confianza al 95%", 4: "Coeficiente de variación",
                          5: "Número de niñas y niños ponderado" if year <= 2023 else "Número de niños ponderado",
                          6: "Número de niñas y niños\nsin ponderar" if year <= 2023 else "Número de niños\nsin ponderar"}
                for offset, label in labels.items():
                    _expect(sheet, f"{reader.utils.get_column_letter(first + offset)}6", label)
                for offset, label in ((2, "Inferior"), (3, "Superior")):
                    _expect(sheet, f"{reader.utils.get_column_letter(first + offset)}7", label)
                for field, offset in (("ci_lower", 2), ("ci_upper", 3), ("cv_percent", 4), ("sample_size_unweighted", 6)):
                    cell = sheet.cell(9, first + offset)
                    count = field == "sample_size_unweighted"
                    row[field] = _number(cell, ("#,##0" if year == 2022 else "#\\ ##0") if count else "0.0", integer=count)
                    if field == "cv_percent":
                        support.require(cell.value <= 15, "Unexpected referential national estimate before display rounding.")
                    row["source_cells"][field] = cell.coordinate
                dispersion = sheet.cell(9, first + 1)
                row["source_standard_deviation"] = {"value": _number(dispersion, "0.0"),
                    "source_label": "Desviación Estándar", "source_cell": dispersion.coordinate}
                row["confidence_level"] = 0.95
                support.require(row["ci_lower"] <= row["value"] <= row["ci_upper"] and row["cv_percent"] <= 15,
                                "Invalid confidence interval or unexpected referential national estimate.")
            rows.append(row)
        return rows
    finally:
        workbook.close()


def make_document(rows: list[dict]) -> dict:
    definitions = _definitions()
    support.require(type(rows) is list and [row.get("year") for row in rows] == list(YEARS),
                    "Expected five ordered national annual observations, 2021-2025.")
    observations = [{**deepcopy(row), "indicator_id": INDICATOR_ID, "series_id": SERIES_ID,
                     "place_id": "pe", "place_version": PLACE_VERSION, "unit": "percent", "status": "observed",
                     "source_id": SOURCE_ID, "source_sheet": SHEET_NAME,
                     "note": UNKNOWN_NOTE if row["year"] == 2021 else DISPERSION_NOTE} for row in rows]
    supporting = [{"id": "inei-endes-2025-main-report", **deepcopy(definitions[0]["sources"][0]),
                   "url": definitions[0]["sources"][0]["document_url"].split("#")[0],
                   "landing_url": LANDING_URL, "attribution": ATTRIBUTION,
                   "role": "WHO standard and publication context; values copied from complementary workbook"},
                  {"id": "inei-endes-2025-methodological-support", **deepcopy(definitions[0]["sources"][1]),
                   "attribution": ATTRIBUTION,
                   "role": "Methodological support only; no observations copied from preliminary PPR report"}]
    document = {
        "schema_version": 1, "id": DATASET_ID, "release": RELEASE, "status": "preview",
        "source_edition": "ENDES 2025 main report and complementary tables, June 2026",
        "generation": {"recipe": "inei_child_health_2025", "recipe_version": RECIPE_VERSION,
                       "recipe_sha256": support.sha256(Path(__file__).read_bytes()), "source_sha256": SOURCE_SHA256,
                       "support_sha256": SUPPORT_SHA256, "indicator_definition_sha256": DEFINITION_SHA256,
                       "supporting_document_sha256": {item["id"]: item["sha256"] for item in supporting},
                       "builder": "openpyxl", "builder_version": BUILDER_VERSION,
                       "extraction": "Verified XLSX bytes opened in memory with formulas visible; direct cells rounded to the source one-decimal display using decimal ROUND_HALF_UP; unweighted sample sizes retained as direct integers."},
        "indicators": definitions,
        "places": [{"id": "pe", "label": "Perú", "version": PLACE_VERSION, "iso_alpha2": "PE",
                    "definition": "National ENDES reporting area in the June 2026 main publication; no regional observations selected."}],
        "sources": [{"id": SOURCE_ID, "publisher": "Instituto Nacional de Estadística e Informática",
                     "title": "ENDES 2025 main report: complementary chapter 10 workbook",
                     "url": ARCHIVE_URL, "landing_url": LANDING_URL, "sha256": SOURCE_SHA256,
                     "checksum_scope": "Extracted aggregate workbook, not the archive", "archive_sha256": ARCHIVE_SHA256,
                     "archive_member": ARCHIVE_MEMBER, "publication_date": "2026-06-19",
                     "publication_date_basis": "Official main-report landing page; separate from the May preliminary PPR report.",
                     "locator": "Cap. 10_2025.XLSX; 10.18.1 Total row 9, selected year blocks 2021-2025; denominator 10.18 A53.",
                     "attribution": ATTRIBUTION, "license_id": None,
                     "reproduction_terms": "No explicit reproduction grant or standard data license identified in the reviewed sources. Retain INEI-ENDES attribution; software MIT licensing does not relicense source data."}, *supporting],
        "series": [{"id": SERIES_ID, "indicator_id": INDICATOR_ID,
                    "source_ids": [SOURCE_ID, *(item["id"] for item in supporting)], "kind": "published",
                    "comparability_group": "inei-endes-2025-main-who2006-national",
                    "method": "Published weighted ENDES percentage of eligible de-facto children aged 0-59 months with complete birth dates and height and weight measurements whose height-for-age is below minus two standard deviations of WHO 2006 age/sex standards. Values and available precision copied from one main-report workbook; no microdata estimator or denominator population count is calculated."}],
        "notes": [UNKNOWN_NOTE, DISPERSION_NOTE, QUALITY_NOTE,
                  "Five national annual estimates from the June 2026 main edition. The selected table is not marked preliminary; no explicit final status or latest-vintage claim is inferred. The May 2026 preliminary PPR report supplies methodological support only.",
                  "Percentages and numeric uncertainty preserve one-decimal workbook display, not hidden machine precision. Unweighted sample counts remain exact integers. No confidence interval or CV is borrowed across years.",
                  "No source values are recomputed from microdata. Weighted sample counts, differences, significance tests, regional and other nutritional measures are outside this bounded subset."],
        "observations": observations,
    }
    _validate_scope(document)
    return document


def _validate_scope(document: dict) -> None:
    dataset = support.validate_document(document)
    support.require(dataset.id == DATASET_ID and dataset.release == RELEASE and len(dataset.indicators) == 1
                    and len(dataset.series) == 1 and [p["id"] for p in dataset.places] == ["pe"],
                    "Unexpected child-health dataset, release, indicator, series or national scope.")
    result = dataset.get(INDICATOR_ID, series=SERIES_ID, places=["pe"], years=list(YEARS))
    support.require(not result.missing and len(document["observations"]) == len(result.rows()) == 5,
                    "Expected exactly five national observations, 2021-2025.")
    for row in result.rows():
        first = YEAR_COLUMNS[row["year"]]
        # Column letters are explicit source locators, not a geographical or statistical transform.
        offsets = {2022: ("AF9", "AG9", "AH9", "AJ9", "AE9"),
                   2023: ("AR9", "AS9", "AT9", "AV9", "AQ9"),
                   2024: ("BD9", "BE9", "BF9", "BH9", "BC9"),
                   2025: ("BP9", "BQ9", "BR9", "BT9", "BO9")}
        expected_cells = {"value": f"{first}9"}
        if row["year"] != 2021:
            expected_cells.update(zip(("ci_lower", "ci_upper", "cv_percent", "sample_size_unweighted"), offsets[row["year"]][:4]))
        support.require(row["place_version"] == PLACE_VERSION and row["status"] == "observed"
                        and row["source_id"] == SOURCE_ID and row.get("source_sheet") == SHEET_NAME
                        and row.get("source_cells") == expected_cells
                        and not ({"standard_error", "standard_error_unit", "sample_size_weighted"} & row.keys()),
                        "Unexpected child-health place, flag, source locator or inferred precision.")
        if row["year"] == 2021:
            support.require(not (set(PRECISION_FIELDS) & row.keys()), "2021 uncertainty and sample size must remain unknown.")
        else:
            dispersion = row.get("source_standard_deviation")
            support.require(all(field in row for field in PRECISION_FIELDS) and row["confidence_level"] == 0.95
                            and row["cv_percent"] <= 15 and type(row["sample_size_unweighted"]) is int
                            and row["sample_size_unweighted"] > 0 and isinstance(dispersion, dict)
                            and dispersion.get("source_label") == "Desviación Estándar"
                            and dispersion.get("source_cell") == offsets[row["year"]][4]
                            and type(dispersion.get("value")) in (int, float) and math.isfinite(dispersion["value"])
                            and dispersion["value"] >= 0,
                            "Expected published 2022-2025 precision and original dispersion label.")


def build_document(xlsx: Path) -> dict:
    return make_document(read_rows(xlsx))


def write_outputs(document: dict, output: Path) -> dict:
    _definitions()
    _validate_scope(document)
    return support.write_bundle(document, output, dataset_id=DATASET_ID, release=RELEASE,
        title="Peru: national under-five stunting, WHO 2006, 2021-2025",
        description="Five published national percentages from the ENDES 2025 main edition; eligible de-facto children aged 0-59 months, WHO 2006 height-for-age below minus two standard deviations. Published precision for 2022-2025; 2021 uncertainty unknown.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xlsx", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        summary = write_outputs(build_document(arguments.xlsx), arguments.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Child-health recipe failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
