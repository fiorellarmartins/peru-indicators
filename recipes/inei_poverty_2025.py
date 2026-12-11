"""Build published poverty estimates for 2016–2025 from one pinned local INEI PDF."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from recipes import _support_v1 as support


RELEASE = "2026.12.11.1"
DATASET_ID = "inei-monetary-poverty-2016-2025"
SOURCE_SHA256 = "475cc9c6b9c3539eef644a0b19551f0974cb78430777520b0a56f2869cadfe9c"
SOURCE_URL = (
    "https://cdn.www.gob.pe/uploads/document/file/9911812/"
    "8088591-peru-evolucion-de-la-pobreza-monetaria-2016-2025.pdf?v=1777997141"
)
SOURCE_EDITION = "Perú: Evolución de la Pobreza Monetaria, 2016–2025 (2026 publication)"
PLACE_VERSION = "inei-poverty-2016-2025-reporting-areas"
SUPPORT_SHA256 = "47d331d687bf2f1e0ef55e68efc22cfcb4ab276252a63ec9f405d4c60fa541df"
ROOT = Path(__file__).resolve().parents[1]
# The reviewed administrative crosswalk is unchanged. Reuse its frozen bytes;
# this recipe replaces only edition-specific page and boundary-source locators.
MAPPING = Path(__file__).with_name("inei_poverty_2024_places.json")
MAPPING_SHA256 = "8524465f8634edab50b5ad1c76e714507bbcbe83de04ef79152c3fabe23bb6ed"
DEFINITION_DIR = ROOT / "src/peru_indicators/definitions"
DEFINITIONS = {
    "poverty_rate": ("indicators.json", "ed99cbc15776f38be676ac0fc66d8d96e7d7a3aaf2c20363f8f0703e20e09413"),
    "extreme_poverty_rate": ("extreme_poverty.json", "708afdcabe684ac14819268d71e5d01e1fa2431e8a442260cdca7a4ae3db2b37"),
}
YEARS = tuple(range(2016, 2026))
PAGES = (231, 232, 235)
# Poppler separates some glyphs in the reviewed PDF; never normalize arbitrary
# labels or silently accept a changed source spelling.
EXTRACTED_LABELS = {
    "Ayacucho": "Ay acucho", "Huancavelica": "Huancav elica",
    "Lambayeque": "Lambay eque", "Prov. Const. del Callao": "Prov . Const. del Callao",
    "Ucayali": "Ucay ali",
}
SERIES = {
    "poverty_rate": ("inei-published", "inei-poverty-2016-2025", "III.1"),
    "extreme_poverty_rate": ("inei-published-extreme-poverty", "inei-extreme-poverty-2016-2025", "III.4"),
}
UNKNOWN_PRECISION = "Precision and referential classification are unknown in this source table for this year; observed does not establish adequate precision."
REFERENTIAL = "INEI marks estimates with CV greater than 15% as referential because sample cases are insufficient at this disaggregation."


def verify_support() -> None:
    support.read_verified(Path(support.__file__), SUPPORT_SHA256)


def extract_pages(pdf: Path) -> dict[int, str]:
    verify_support()
    return support.extract_pdf_pages(pdf, SOURCE_SHA256, PAGES)


def places() -> list[dict]:
    mapping = json.loads(support.read_verified(MAPPING, MAPPING_SHA256))
    for place in mapping:
        page = 231 if place["id"] == "pe" else 232
        place.update(pdf_page=page, printed_page=page, version=PLACE_VERSION)
        if "source_boundary_url" in place:
            place["source_boundary_url"] = SOURCE_URL + "#page=232"
    return mapping


def parse_page(text: str, labels: list[str], *, table: str, departments: bool = False) -> dict[str, list[float]]:
    """Read the fixed 17-column layout, preserving the PDF's one-decimal values."""
    compact = re.sub(r"\s+", "", text)
    title = "INCIDENCIADELAPOBREZAEXTREMA" if table == "III.4" else "INCIDENCIADELAPOBREZA,"
    support.require(f"CUADRONº{table}" in compact and title in compact
                    and "Interv.Conf.95%" in compact and "C.V." in compact,
                    "Source table or precision headers changed.")
    support.require(re.search(r"\b2016\s+2017\s+2018\s+2019\s+2020\s+2021\s+2022\s+2023\s+2024\b", text)
                    is not None and re.search(r"\b2025\s+Diferencia porcentual", text) is not None
                    and "2025/2024" in text and "2025/2019" in text,
                    "Source year or comparison columns changed.")
    header = re.split(r"^.*?\s{2,}\d+,\d.*$", text, maxsplit=1, flags=re.M)[0]
    columns = []
    for label in ("Estima-", "Inferior", "Superior", "C.V."):
        positions = [line.index(label) for line in header.splitlines() if label in line]
        support.require(len(positions) == 1, f"Expected one precision header {label!r}.")
        columns.append(positions[0])
    support.require(columns == sorted(set(columns)), "Estimate, lower, upper and CV column order changed.")
    if departments or table == "III.4":
        support.require("coeficientedevariación(C.V.)mayoral15%,debenserconsideradosreferenciales" in compact,
                        "Referential-quality rule changed.")
    if departments:
        support.require("1/Incluyelos43distritosdelaprovinciadeLima." in compact
                        and "2/IncluyelasProvincias:Barranca,Cajatambo,Canta,Cañete,Huaral,Huarochirí,Huaura,Oyón,Yauyos." in compact,
                        "Lima reporting boundaries changed.")
        sections = re.split(r"^[ \t]*Departamentos[ \t]*$", text, flags=re.M)
        support.require(len(sections) == 2, "Expected one departmental section.")
        section = sections[1].split("* Diferencia", 1)[0]
        numeric_lines = [line for line in section.splitlines() if re.search(r"\s{2,}\d+,\d", line)]
        support.require(len(numeric_lines) == len(labels), "Unexpected departmental row count.")
        text = section
    parsed = {}
    for label in labels:
        extracted = EXTRACTED_LABELS.get(label, label) if departments else label
        matches = re.findall(r"^[ \t]*" + re.escape(extracted) + r"[ \t]{2,}(.+)$", text, re.M)
        support.require(len(matches) == 1, f"Expected exactly one source row {label!r}.")
        # Ucayali's difference has a separated minus glyph. Only the two
        # differences permit this; observations and precision stay nonnegative.
        number = r"\d+,\d"
        difference = r"-?[ \t]*\d+,\d"
        pvalue = r"\d+,\d{2}"
        pattern = r"[ \t]+".join([number] * 13)
        pattern += (r"[ \t]+" + difference + r"[ \t]+" + pvalue + r"(?:[ \t]+\*{1,3})?") * 2
        support.require(re.fullmatch(pattern + r"[ \t]*", matches[0]) is not None,
                        f"Unexpected 17-column content or decimal precision in {label!r}.")
        normalized = re.sub(r"-[ \t]+(?=\d)", "-", matches[0])
        values = [float(token.replace(",", ".")) for token in normalized.split() if not token.startswith("*")]
        support.require(len(values) == 17 and all(0 <= value <= 100 for value in values[:12])
                        and values[12] >= 0 and values[10] <= values[9] <= values[11]
                        and all(0 <= values[index] <= 1 for index in (14, 16)),
                        f"Invalid estimate, confidence bounds or precision in {label!r}.")
        parsed[label] = values
    return parsed


def make_document(pages: dict[int, str]) -> dict:
    verify_support()
    support.require(set(pages) == set(PAGES), "Expected exactly PDF pages 231, 232 and 235.")
    mapping = places()
    total = parse_page(pages[231], ["Nacional"], table="III.1")
    total.update(parse_page(pages[232], [p["source_row_label"] for p in mapping[1:]], table="III.1", departments=True))
    extreme = parse_page(pages[235], ["Nacional"], table="III.4")
    support.require(all(a <= b for a, b in zip(extreme["Nacional"][:10], total["Nacional"][:10])),
                    "Extreme poverty cannot exceed total poverty in the same year.")
    indicators, definition_hashes = [], {}
    for indicator, (filename, digest) in DEFINITIONS.items():
        definitions = json.loads(support.read_verified(DEFINITION_DIR / filename, digest))
        selected = [entry for entry in definitions if entry["id"] == indicator]
        support.require(len(selected) == 1, f"Expected one definition for {indicator}.")
        indicators.extend(selected)
        definition_hashes[filename] = digest
    observations, sources, series = [], [], []
    for indicator, parsed, selected_places in (("poverty_rate", total, mapping),
                                               ("extreme_poverty_rate", extreme, mapping[:1])):
        series_id, source_id, table = SERIES[indicator]
        for place in selected_places:
            values = parsed[place["source_row_label"]]
            page = 235 if indicator == "extreme_poverty_rate" else place["pdf_page"]
            for index, year in enumerate(YEARS):
                row = {
                    "indicator_id": indicator, "series_id": series_id, "place_id": place["id"],
                    "place_version": PLACE_VERSION, "year": year, "value": values[index],
                    "unit": "percent", "status": "observed", "source_id": source_id,
                    "source_row_label": place["source_row_label"], "source_table": f"Cuadro {table}",
                    "source_pdf_page": page, "source_printed_page": page,
                }
                if year == 2025:
                    row.update(ci_lower=values[10], ci_upper=values[11], confidence_level=0.95, cv_percent=values[12])
                    if values[12] > 15:
                        row.update(status="referential", note=REFERENTIAL)
                else:
                    row["note"] = UNKNOWN_PRECISION
                observations.append(row)
        sources.append({
            "id": source_id, "publisher": "Instituto Nacional de Estadística e Informática",
            "title": "Perú: Evolución de la Pobreza Monetaria, 2016-2025", "url": SOURCE_URL,
            "landing_url": "https://www.gob.pe/institucion/inei/informes-publicaciones/8088591-peru-evolucion-de-la-pobreza-monetaria-2016-2025",
            "locator": ("Cuadro III.1, Nacional row and Departamentos section; printed/PDF pages 231–232"
                        if indicator == "poverty_rate" else "Cuadro III.4, Nacional row; printed/PDF page 235"),
            "definition_locator": "Section 4.1, printed/PDF page 67; extreme poverty also section 4.3, page 77",
            "sha256": SOURCE_SHA256, "publication_date": "2026-05-05",
            "publication_date_basis": "INEI publication landing page",
            "attribution": "Fuente: Instituto Nacional de Estadística e Informática (INEI) - Encuesta Nacional de Hogares, 2016-2025.",
            "reproduction_terms": "Credits on PDF page 2 permit total or partial reproduction with attribution to Instituto Nacional de Estadística e Informática. No standard license identifier is stated.",
            "license_id": None,
        })
        series.append({
            "id": series_id, "indicator_id": indicator, "source_ids": [source_id], "kind": "published",
            "comparability_group": f"inei-2016-2025-{indicator}-published",
            "method": ("INEI monetary poverty incidence (FGT P0), estimated from ENAHO: persons in households whose per-capita expenditure is below the basic food and non-food basket line. Includes extreme and non-extreme poverty; not income-based."
                       if indicator == "poverty_rate" else
                       "INEI extreme monetary poverty incidence (FGT P0), estimated from ENAHO: persons in households whose per-capita expenditure is below the basic food basket line. Excludes non-extreme poverty; not an international poverty line."),
        })
    return {
        "schema_version": 1, "id": DATASET_ID, "release": RELEASE, "status": "preview",
        "source_edition": SOURCE_EDITION, "indicators": indicators, "places": mapping,
        "sources": sources, "series": series, "observations": observations,
        "generation": {
            "recipe": "inei_poverty_2025", "recipe_version": "1",
            "recipe_sha256": support.sha256(Path(__file__).read_bytes()),
            "support": "_support_v1", "support_sha256": SUPPORT_SHA256,
            "source_sha256": SOURCE_SHA256, "mapping_sha256": MAPPING_SHA256,
            "indicator_definitions_sha256": definition_hashes,
            "extraction": "Poppler pdftotext -layout; exact rows of Cuadro III.1 (PDF pages 231–232) and III.4 (235); published one-decimal estimates, CI and CV, not unrounded spreadsheet cells.",
            "mapping_transform": "Reuse the frozen administrative crosswalk; replace the source-boundary URL, PDF/printed pages and place version for the 2016–2025 edition. Boundaries reviewed unchanged.",
        },
        "notes": [
            "Preview subset: total monetary poverty covers national and 26 departmental/reporting areas for 2016–2025; extreme monetary poverty covers national only for those years. Other source disaggregations are excluded; this is not complete source coverage or a claim to the latest series.",
            "2025 confidence intervals and CV are published in Cuadros III.1 and III.4. Precision and referential classification for 2016–2024 are unknown in these tables; no precision is borrowed from older editions. CV greater than 15% is referential.",
            "Lima Metropolitana comprises Lima province's 43 districts and excludes Callao; Lima provincias comprises Barranca, Cajatambo, Canta, Cañete, Huaral, Huarochirí, Huaura, Oyón and Yauyos. Neither is the whole Lima department. Combined Lima Metropolitana plus Callao rows elsewhere in the report are not used.",
            "Departmental extreme-poverty robust-group intervals are not individual departmental observations and are not included.",
            "Values preserve the PDF's published one-decimal precision. The companion Excel annex stores additional digits; those are not substituted for the published table values.",
        ],
    }


def write_outputs(document: dict, output: Path) -> dict:
    verify_support()
    dataset = support.validate_document(document)
    expected = {(indicator, place["id"], year)
                for indicator in SERIES for place in (document["places"] if indicator == "poverty_rate" else [{"id": "pe"}])
                for year in YEARS}
    actual = {(row["indicator_id"], row["place_id"], row["year"]) for row in document["observations"]}
    support.require(len(document["places"]) == 27 and len(document["observations"]) == 280 and actual == expected
                    and {p["id"] for p in document["places"]} == {p["id"] for p in places()}
                    and len(dataset.series) == 2 and {s["id"] for s in dataset.series} == {s[0] for s in SERIES.values()}
                    and len(document["indicators"]) == 2 and {i["id"] for i in document["indicators"]} == set(SERIES)
                    and len(document["sources"]) == 2 and {s["id"] for s in document["sources"]} == {s[1] for s in SERIES.values()},
                    "Expected 270 total-poverty observations and 10 national extreme-poverty observations for 2016–2025.")
    return support.write_bundle(
        document, output, dataset_id=DATASET_ID, release=RELEASE,
        title="Peru poverty preview: total poverty in 27 areas; extreme poverty national only (2016–2025)",
        description="Total monetary poverty: national and 26 INEI departmental/reporting areas. Extreme monetary poverty: national only. Both cover 2016–2025 with published 2025 precision and one-decimal table values. Other disaggregations are excluded; not complete source coverage or a claim to the latest series.",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True, type=Path, help="Explicit local checksum-pinned INEI report")
    parser.add_argument("--output", required=True, type=Path, help="New output directory; never overwritten")
    args = parser.parse_args()
    try:
        summary = write_outputs(make_document(extract_pages(args.pdf)), args.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Recipe failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
