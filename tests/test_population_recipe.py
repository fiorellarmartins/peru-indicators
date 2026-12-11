"""Synthetic workbooks test the reviewed population layout; no official values stored."""

from copy import deepcopy
from io import BytesIO
from pathlib import Path
import json

import openpyxl
import pytest

from peru_indicators import load_dataset
from peru_indicators.exports import export_datacommons
from recipes import inei_population_2026 as recipe


@pytest.fixture
def geography():
    return recipe.load_geography()


@pytest.fixture
def source_rows(geography):
    rows = [{"place_id": place["id"], "source_ubigeo": place["source_ubigeo"],
             "source_row": place["source_row"], "values": [index * 1000 + offset for offset in range(9)]}
            for index, place in enumerate(geography["places"])]
    rows[0]["values"] = [sum(row["values"][index] for row in rows[1:]) for index in range(9)]
    return rows


@pytest.fixture
def workbook(geography, source_rows):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = recipe.SHEET_NAME
    headers = {"A1": "CUADRO Nº 01", "A2": recipe.TABLE_TITLE, "A3": recipe.REFERENTIAL_LABEL,
               "A4": "UBIGEO", "B4": "Departamento, provincia y distrito",
               "C4": "Población proyectada  1/", "A2122": recipe.SOURCE_QUALIFICATION}
    for cell, value in headers.items():
        sheet[cell] = value
    for column, year in enumerate(range(2018, 2027), 3):
        sheet.cell(5, column, year)
    for place, row in zip(geography["places"], source_rows):
        sheet.cell(place["source_row"], 1, place["source_ubigeo"])
        sheet.cell(place["source_row"], 2, place["source_row_label"])
        for column, value in enumerate(row["values"], 3):
            sheet.cell(place["source_row"], column, value)
    lima = next(place for place in geography["places"] if place["id"] == "15")
    for index, child in enumerate(lima["component_provinces"]):
        sheet.cell(child["source_row"], 1, child["source_ubigeo"])
        sheet.cell(child["source_row"], 2, child["source_row_label"])
        for offset in range(9):
            sheet.cell(child["source_row"], offset + 3, 1500 + (offset if index == 0 else 0))
    yield book
    book.close()


@pytest.fixture
def save_source(tmp_path, monkeypatch, geography):
    def save(book):
        source = tmp_path / "invented.xlsx"
        book.save(source)
        monkeypatch.setattr(recipe, "SOURCE_SHA256", recipe.support.sha256(source.read_bytes()))
        # Only synthetic source bytes differ; separate tests exercise real resource pins.
        monkeypatch.setattr(recipe, "load_geography", lambda: deepcopy(geography))
        return source
    return save


def test_reads_typed_snapshot_with_leading_zero_codes(workbook, save_source, source_rows, monkeypatch):
    source = save_source(workbook)
    original_load = openpyxl.load_workbook

    def load(snapshot, **kwargs):
        assert isinstance(snapshot, BytesIO)
        assert kwargs == {"read_only": True, "data_only": False}
        source.write_bytes(b"Path replaced after verification")
        return original_load(snapshot, **kwargs)

    monkeypatch.setattr(openpyxl, "load_workbook", load)
    assert recipe.read_rows(source) == source_rows
    assert source_rows[1]["source_ubigeo"] == "010000"


def test_wrong_source_hash_fails_before_workbook_reader(tmp_path, monkeypatch):
    source = tmp_path / "wrong.xlsx"
    source.write_bytes(b"Not a reviewed workbook")
    monkeypatch.setattr(recipe, "_openpyxl", lambda: pytest.fail("Source hash must precede reader"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        recipe.read_rows(source)


@pytest.mark.parametrize("value", [True, 1.5, -1, "123", None, "=SUM(1,2)"])
def test_non_native_counts_are_rejected(workbook, save_source, geography, value):
    workbook.active.cell(geography["places"][1]["source_row"], 3).value = value
    with pytest.raises(ValueError, match="direct nonnegative integers"):
        recipe.read_rows(save_source(workbook))


@pytest.mark.parametrize("change", ["numeric_code", "label", "header", "qualification", "years",
                                    "duplicate_code", "extra_sheet", "national_sum", "lima_sum"])
def test_layout_identity_and_reconciliation_drift_rejected(workbook, save_source, geography, change):
    sheet = workbook.active
    department_row = geography["places"][1]["source_row"]
    if change == "numeric_code": sheet.cell(department_row, 1).value = 10000
    elif change == "label": sheet.cell(department_row, 2).value = "Different place"
    elif change == "header": sheet["C4"] = "Households"
    elif change == "qualification": sheet["A2122"] = "Final census counts"
    elif change == "years": sheet["C5"] = 2019
    elif change == "duplicate_code": sheet["A2123"] = "010000"
    elif change == "extra_sheet": workbook.create_sheet("Unreviewed")
    elif change == "national_sum": sheet.cell(geography["places"][0]["source_row"], 3).value += 1
    else: sheet.cell(1443, 3).value += 1
    with pytest.raises(ValueError):
        recipe.read_rows(save_source(workbook))


def test_document_preserves_projection_meaning_scope_and_provenance(source_rows, tmp_path):
    document = recipe.make_document(source_rows)
    assert len(document["observations"]) == 234
    assert document["indicators"][0]["unit"] == "count"
    assert document["indicators"][0]["population"] == "persons"
    assert document["series"][0]["kind"] == "published"
    assert document["source_status"] == "preliminary"
    assert document["sources"][0]["source_qualification"] == recipe.SOURCE_QUALIFICATION
    assert document["generation"]["builder_version"] == "3.1.5"
    for name in ("support", "geography"):
        assert document["generation"][name + "_sha256"] == getattr(recipe, name.upper() + "_SHA256")
    assert document["generation"]["indicator_definition_sha256"] == recipe.DEFINITION_SHA256
    precision = {"ci_lower", "ci_upper", "confidence_level", "cv_percent", "standard_error", "sample_size_unweighted"}
    assert all(row["status"] == "referential" and row["reference_date"] == f"{row['year']}-06-30"
               and type(row["value"]) is int and not (precision & row.keys())
               and "not the survey CV" in row["note"] for row in document["observations"])
    output = tmp_path / "bundle"
    recipe.write_outputs(document, output)
    dataset = load_dataset(output / f"{recipe.DATASET_ID}.json")
    assert {place["id"] for place in dataset.places} == {"pe", *(f"{code:02}" for code in range(1, 26))}
    assert all(place["years_with_values"] == list(range(2018, 2027)) and not place["years_without_values"]
               for place in dataset.coverage(recipe.INDICATOR_ID)["places"])
    assert dataset.get(recipe.INDICATOR_ID, places=["15"], years=[2026]).rows()[0]["source_ubigeo"] == "150000"
    target = tmp_path / "unsupported-export"
    with pytest.raises(ValueError, match="reviewed.*profiles"):
        export_datacommons(dataset, target, indicator_id=recipe.INDICATOR_ID,
                           series=recipe.SERIES_ID, referential="include")
    assert not target.exists()


@pytest.mark.parametrize("dependency", ["support", "definition", "geography"])
def test_dependency_drift_rejected_before_output(source_rows, tmp_path, monkeypatch, dependency):
    path = tmp_path / "changed-resource"
    original = Path(recipe.support.__file__) if dependency == "support" else getattr(recipe, dependency.upper())
    path.write_bytes(original.read_bytes() + b"\n")
    if dependency == "support": monkeypatch.setattr(recipe.support, "__file__", str(path))
    else: monkeypatch.setattr(recipe, dependency.upper(), path)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        recipe.make_document(source_rows)


@pytest.mark.parametrize("change", ["missing", "fraction", "date", "status", "precision", "sample_size"])
def test_invalid_output_scope_or_semantics_never_creates_bundle(source_rows, tmp_path, change):
    document = recipe.make_document(source_rows)
    row = document["observations"][0]
    if change == "missing": document["observations"].pop()
    elif change == "fraction": row["value"] += 0.5
    elif change == "date": row["reference_date"] = "2018-12-31"
    elif change == "status": row["status"] = "observed"
    elif change == "precision": row["cv_percent"] = 1
    else: row["sample_size_unweighted"] = 100
    output = tmp_path / "must-not-exist"
    with pytest.raises(ValueError):
        recipe.write_outputs(document, output)
    assert not output.exists()


def test_output_determinism_and_no_overwrite(source_rows, tmp_path):
    document = recipe.make_document(source_rows)
    first, second = tmp_path / "first", tmp_path / "second"
    recipe.write_outputs(document, first)
    recipe.write_outputs(document, second)
    before = {path.name: path.read_bytes() for path in first.iterdir()}
    assert before == {path.name: path.read_bytes() for path in second.iterdir()}
    entry = json.loads(before["catalog-entry.json"])
    assert entry["years"] == list(range(2018, 2027)) and len(entry["places"]) == 26
    with pytest.raises(FileExistsError):
        recipe.write_outputs(document, first)
    assert before == {path.name: path.read_bytes() for path in first.iterdir()}


def test_builder_version_is_pinned(monkeypatch):
    monkeypatch.setattr(openpyxl, "__version__", "0.0.0")
    with pytest.raises(RuntimeError, match="openpyxl==3.1.5"):
        recipe._openpyxl()
