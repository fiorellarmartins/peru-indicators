"""Invented table rows test native service denominators and bounded annual parsing."""

import json
from pathlib import Path
import socket
import subprocess

import pytest

from peru_indicators import describe, load_dataset
from peru_indicators.exports import export_datacommons
from recipes import inei_services_2025 as recipe


POPULATIONS = {
    "public_water_network_household_rate": "households",
    "sanitary_excreta_disposal_household_rate": "households",
    "public_electricity_network_dwelling_rate": "dwellings",
}
PRECISION = {"ci_lower", "ci_upper", "confidence_level", "cv_percent", "standard_error",
             "standard_error_unit", "sample_size_unweighted"}


@pytest.fixture
def pages():
    result = {}
    for index, measure in enumerate(recipe.MEASURES):
        # Distinct invented values reveal column shifts; final delta is not a year.
        annual = "  ".join(f"{index * 20 + offset},0" for offset in range(11))
        result[measure["page"]] = (
            "\n".join(measure["required"]) + f"\nCuadro N° {measure['table']}\n"
            + measure["title"] + "\n(Porcentaje)\nAño  "
            + "  ".join(str(year) for year in range(2015, 2026))
            + "\nVariación en puntos porcentuales (2025 - 2024)\nTotal  " + annual + "  -1,0 **\n"
            + f"Gráfico N° {measure['table']}\nTotal  99,0\n"
        )
    return result


def test_one_parser_keeps_annual_columns_separate_from_change_and_graph(pages):
    parsed = recipe.parse_pages(pages)
    for index, measure in enumerate(recipe.MEASURES):
        assert parsed[measure["id"]] == [float(index * 20 + offset) for offset in range(11)]
        for stars in ("", "*", "**", "***"):
            text = pages[measure["page"]].replace("-1,0 **", "-1,0 " + stars)
            assert recipe.parse_annual_row(text, measure) == parsed[measure["id"]]


@pytest.mark.parametrize("change", ["title", "definition", "years", "duplicate_total", "missing_total",
                                    "annual_flag", "extra_value", "out_of_range", "missing_graph", "duplicate_table", "change_header"])
def test_changed_or_ambiguous_annual_table_rejected(pages, change):
    measure = recipe.MEASURES[0]
    text = pages[measure["page"]]
    if change == "title": text = text.replace(measure["title"], "Wrong denominator title")
    elif change == "definition": text = text.replace(measure["required"][0], "Definition changed")
    elif change == "years": text = text.replace("2018  2019", "2019  2018")
    elif change == "duplicate_total": text = text.replace("\nGráfico", "\nTotal  1,0\nGráfico")
    elif change == "missing_total": text = text.replace("\nTotal  0,0", "\nRegional  0,0")
    elif change == "annual_flag": text = text.replace("Total  0,0", "Total  0,0 a/")
    elif change == "extra_value": text = text.replace("  -1,0 **", "  11,0  -1,0 **")
    elif change == "out_of_range": text = text.replace("Total  0,0", "Total  101,0")
    elif change == "missing_graph": text = text.replace(f"Gráfico N° {measure['table']}", "Unknown graph")
    elif change == "change_header": text = text.replace("(2025 - 2024)", "(2024 - 2023)")
    else: text += f"\nCuadro N° {measure['table']}\n"
    with pytest.raises(ValueError):
        recipe.parse_annual_row(text, measure)


@pytest.mark.parametrize("change", ["missing", "extra"])
def test_page_scope_is_explicit(pages, change):
    if change == "missing": pages.pop(18)
    else: pages[19] = "Unreviewed page"
    with pytest.raises(ValueError, match="three reviewed"):
        recipe.parse_pages(pages)


def test_document_preserves_native_units_unknown_precision_and_collection_breaks(pages, monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("No network in recipe"))
    document = recipe.make_document(pages)
    assert len(document["observations"]) == 33
    assert {item["id"]: item["population"] for item in document["indicators"]} == POPULATIONS
    assert all(row["status"] == "observed" and row["unit"] == "percent"
               and not (PRECISION & row.keys()) and "precision is unknown" in row["note"]
               for row in document["observations"])
    breaks = {(row["indicator_id"], row["year"]) for row in document["observations"] if "collection_break_note" in row}
    assert breaks == {("sanitary_excreta_disposal_household_rate", 2020),
                      ("sanitary_excreta_disposal_household_rate", 2021)}
    assert all(row["value"] is not None for row in document["observations"])
    assert document["generation"]["support_sha256"] == recipe.SUPPORT_SHA256
    assert document["generation"]["indicator_definition_sha256"] == recipe.DEFINITION_SHA256
    assert document["sources"][0]["license_id"] is None
    assert "acknowledged" in document["sources"][0]["reproduction_terms"]
    assert describe("public_water_network_population_rate")["population"] == "persons"
    assert "public_water_network_population_rate" not in POPULATIONS


@pytest.mark.parametrize("dependency", ["definition", "support"])
def test_pinned_dependency_drift_fails(pages, tmp_path, monkeypatch, dependency):
    path = tmp_path / "changed-input"
    if dependency == "definition":
        path.write_bytes(recipe.DEFINITION.read_bytes() + b" ")
        monkeypatch.setattr(recipe, "DEFINITION", path)
    else:
        path.write_bytes(Path(recipe.support.__file__).read_bytes() + b"\n# changed\n")
        monkeypatch.setattr(recipe.support, "__file__", str(path))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        recipe.make_document(pages)


def test_wrong_pdf_never_reaches_extractor(tmp_path, monkeypatch):
    source = tmp_path / "wrong.pdf"
    source.write_bytes(b"Invented source bytes")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("Checksum must precede extraction"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        recipe.extract_pages(source)


def test_outputs_are_deterministic_with_exact_coverage_and_explicit_dc_rejection(pages, tmp_path):
    document = recipe.make_document(pages)
    first, second = tmp_path / "first", tmp_path / "second"
    summary = recipe.write_outputs(document, first)
    recipe.write_outputs(recipe.make_document(pages), second)
    before = {p.name: p.read_bytes() for p in first.iterdir()}
    assert before == {p.name: p.read_bytes() for p in second.iterdir()}
    data = load_dataset(first / (recipe.DATASET_ID + ".json"))
    assert summary["observations"] == 33 and summary["years"] == list(range(2015, 2026))
    entry = json.loads((first / "catalog-entry.json").read_text())
    assert set(entry["indicators"]) == set(POPULATIONS) and entry["places"] == ["pe"]
    assert entry["sha256"] == data.sha256 == summary["sha256"]
    for measure in recipe.MEASURES:
        result = data.get(measure["id"], series=measure["series_id"])
        assert len(result.rows()) == 11 and result.missing == []
        assert data.coverage(measure["id"])["places"] == [
            {"place_id": "pe", "years_with_values": list(range(2015, 2026)), "years_without_values": []}]
        destination = tmp_path / ("unsupported-" + measure["id"])
        with pytest.raises(ValueError, match="reviewed"):
            export_datacommons(data, destination, indicator_id=measure["id"],
                               series=measure["series_id"], referential="exclude")
        assert not destination.exists()
    with pytest.raises(FileExistsError):
        recipe.write_outputs(document, first)
    assert before == {p.name: p.read_bytes() for p in first.iterdir()}


@pytest.mark.parametrize("change", ["missing_row", "extra_year", "null", "wrong_place_version", "wrong_release"])
def test_invalid_release_scope_fails_before_output(pages, tmp_path, change):
    document = recipe.make_document(pages)
    if change == "missing_row": document["observations"].pop()
    elif change == "extra_year": document["observations"][0]["year"] = 2014
    elif change == "null": document["observations"][0].update(value=None, status="missing", note="Invented absence")
    elif change == "wrong_release": document["release"] = "different"
    else:
        document["places"][0]["version"] = "different"
        for row in document["observations"]: row["place_version"] = "different"
    output = tmp_path / "invalid"
    with pytest.raises(ValueError):
        recipe.write_outputs(document, output)
    assert not output.exists()


def test_historical_recipe_and_population_definition_bytes_are_unchanged():
    root = Path(__file__).resolve().parents[1]
    pinned = {
        "recipes/inei_water_2024.py": "c0eae14a272488873ea19f232bc37da70ce32b6e3a7e20e6d871cd566346068d",
        "src/peru_indicators/definitions/public_water_network.json": "15f9cbda0346c08c0df1ace34ddb233211789b847beba19caf590a5ff71a0e43",
        "recipes/inei_poverty_2024.py": "d0cb15c0ffc94491b5f508e511833541b670cb835654f4a962cc0ea6d5e37e26",
        "recipes/inei_poverty_2024_extended.py": "546b82532b42d119fde36220a6acfa9fa3db16d91f8d67906f0637e89cc6d9a8",
    }
    for name, digest in pinned.items():
        assert recipe.support.sha256((root / name).read_bytes()) == digest
