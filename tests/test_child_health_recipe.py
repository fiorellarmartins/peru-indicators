"""Invented ENDES cells test source semantics and displayed precision offline."""

from io import BytesIO
import json
from pathlib import Path

import openpyxl
import pytest

from peru_indicators import load_dataset
from peru_indicators.exports import export_datacommons
from recipes import inei_child_health_2025 as recipe


@pytest.fixture
def workbook():
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "10.18.1"
    for cell, value in recipe.HEADER_CELLS.items():
        sheet[cell] = value
    denominator = book.create_sheet("10.18")
    denominator["A53"] = recipe.DENOMINATOR_NOTE
    sheet["AB9"] = 18.349
    sheet["AB5"] = 2021
    sheet["AB6"] = "Valor estimado"
    sheet["AB9"].number_format = '#,##0.0_ ;\\-#,##0.0\\ '
    for index, column in enumerate((30, 42, 54, 66)):
        year = 2022 + index
        sheet.cell(5, column, year)
        labels = {
            0: "Valor estimado", 1: "Desviación Estándar", 2: "Intervalo de confianza al 95%",
            4: "Coeficiente de variación",
            5: "Número de niñas y niños ponderado" if year <= 2023 else "Número de niños ponderado",
            6: "Número de niñas y niños\nsin ponderar" if year <= 2023 else "Número de niños\nsin ponderar",
        }
        for offset, label in labels.items():
            sheet.cell(6, column + offset, label)
        sheet.cell(7, column + 2, "Inferior")
        sheet.cell(7, column + 3, "Superior")
        # Invented hidden precision deliberately differs from the displayed values.
        # Weighted and unweighted counts differ; only the latter is sample size.
        values = [20.351 + index, 0.349, 19.349 + index, 21.351 + index, 1.649, 4321, 1234 + index]
        for offset, value in enumerate(values):
            cell = sheet.cell(9, column + offset, value)
            cell.number_format = '0.0' if offset < 5 else ('#,##0' if index == 0 else '#\\ ##0')
    yield book
    book.close()


@pytest.fixture
def save_source(tmp_path, monkeypatch):
    def save(book):
        path = tmp_path / "invented-health.xlsx"
        book.save(path)
        monkeypatch.setattr(recipe, "SOURCE_SHA256", recipe.support.sha256(path.read_bytes()))
        return path
    return save


def test_verified_snapshot_preserves_displayed_precision_and_native_counts(workbook, save_source, monkeypatch):
    path = save_source(workbook)
    original = openpyxl.load_workbook

    def read(snapshot, **kwargs):
        assert isinstance(snapshot, BytesIO)
        assert kwargs == {"read_only": True, "data_only": False}
        path.write_bytes(b"Original path changed after hash validation")
        return original(snapshot, **kwargs)

    monkeypatch.setattr(openpyxl, "load_workbook", read)
    rows = recipe.read_rows(path)
    assert [row["year"] for row in rows] == list(range(2021, 2026))
    assert [row["value"] for row in rows] == [18.3, 20.4, 21.4, 22.4, 23.4]
    assert not {"ci_lower", "ci_upper", "confidence_level", "cv_percent", "sample_size_unweighted",
                "source_standard_deviation", "standard_error"} & rows[0].keys()
    for index, row in enumerate(rows[1:]):
        assert (row["ci_lower"], row["ci_upper"], row["confidence_level"], row["cv_percent"]) == (
            19.3 + index, 21.4 + index, 0.95, 1.6)
        assert row["sample_size_unweighted"] == 1234 + index
        assert type(row["sample_size_unweighted"]) is int
        assert row["source_standard_deviation"]["value"] == 0.3
        assert "Desviación" in row["source_standard_deviation"]["source_label"]
        assert row["source_standard_deviation"]["source_cell"] == ("AE9", "AQ9", "BC9", "BO9")[index]
        assert "standard_error" not in row


def test_wrong_source_hash_fails_before_workbook_open(tmp_path, monkeypatch):
    source = tmp_path / "wrong.xlsx"
    source.write_bytes(b"Not the pinned workbook")
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: pytest.fail("Unverified workbook opened"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        recipe.read_rows(source)


@pytest.mark.parametrize("cell,value", [
    ("AD9", True), ("AD9", "20.4"), ("AD9", "=20+0.4"), ("AD9", None),
    ("AD9", 101), ("AD9", "(20.4)"), ("AD9", "¬"),
    ("AF9", -1), ("AG9", 19), ("AH9", -1), ("AH9", 15.04),
    ("AJ9", 1234.5), ("AJ9", 0), ("AJ9", "=1234"),
])
def test_invalid_types_formulas_bounds_and_sample_counts_rejected(workbook, save_source, cell, value):
    workbook["10.18.1"][cell] = value
    with pytest.raises(ValueError):
        recipe.read_rows(save_source(workbook))


@pytest.mark.parametrize("change", ["title", "age", "standard", "eligibility", "column_header",
                                    "quality_note", "format", "row", "ci_header", "sample_header", "duplicate_total"])
def test_source_semantic_or_layout_drift_rejected(workbook, save_source, change):
    sheet = workbook["10.18.1"]
    if change in ("age", "standard", "eligibility"):
        old, new = {"age": ("0-59", "6-59"), "standard": ("OMS", "NCHS"),
                    "eligibility": ("fechas completas de nacimiento", "fechas estimadas de nacimiento")}[change]
        workbook["10.18"]["A53"] = recipe.DENOMINATOR_NOTE.replace(old, new)
    elif change == "format": sheet["AD9"].number_format = "0.00"
    elif change == "ci_header": sheet["AF7"] = "Superior"
    elif change == "sample_header": sheet["AJ6"] = sheet["AI6"].value
    elif change == "duplicate_total": sheet["A10"] = "Total"
    else:
        cell = {"title": "A2", "column_header": "AD5", "quality_note": "A19", "row": "A9"}[change]
        sheet[cell] = "Unreviewed source change"
    with pytest.raises(ValueError):
        recipe.read_rows(save_source(workbook))


def test_document_query_and_bundle_preserve_scope_and_unknown_precision(workbook, save_source, tmp_path):
    document = recipe.make_document(recipe.read_rows(save_source(workbook)))
    assert len(document["observations"]) == 5
    assert document["indicators"][0]["unit"] == "percent"
    assert document["indicators"][0]["population"] == "persons"
    assert document["series"][0]["kind"] == "published"
    assert all(row["place_id"] == "pe" and row["status"] == "observed"
               and "standard_error" not in row for row in document["observations"])
    assert document["sources"][0]["license_id"] is None
    first, second = tmp_path / "first", tmp_path / "second"
    recipe.write_outputs(document, first)
    recipe.write_outputs(document, second)
    content = {path.name: path.read_bytes() for path in first.iterdir()}
    assert content == {path.name: path.read_bytes() for path in second.iterdir()}
    entry = json.loads(content["catalog-entry.json"])
    assert entry["years"] == list(range(2021, 2026)) and entry["places"] == ["pe"]
    dataset = load_dataset(first / f"{recipe.DATASET_ID}.json")
    assert dataset.coverage(recipe.INDICATOR_ID)["places"] == [
        {"place_id": "pe", "years_with_values": list(range(2021, 2026)), "years_without_values": []}]
    assert "source_standard_deviation" not in dataset.get(recipe.INDICATOR_ID, years=[2021]).rows()[0]
    result = dataset.get(recipe.INDICATOR_ID, years=[2025])
    result.rows()[0]["source_standard_deviation"]["value"] = 999
    assert result.rows()[0]["source_standard_deviation"]["value"] == 0.3
    with pytest.raises(FileExistsError):
        recipe.write_outputs(document, first)
    assert content == {path.name: path.read_bytes() for path in first.iterdir()}
    target = tmp_path / "unsupported"
    with pytest.raises(ValueError, match="reviewed.*profiles"):
        export_datacommons(dataset, target, indicator_id=recipe.INDICATOR_ID,
                           series=recipe.SERIES_ID, referential="include")
    assert not target.exists()


@pytest.mark.parametrize("dependency", ["definition", "support"])
def test_changed_pinned_dependency_fails(workbook, save_source, tmp_path, monkeypatch, dependency):
    rows = recipe.read_rows(save_source(workbook))
    original = recipe.DEFINITION if dependency == "definition" else Path(recipe.support.__file__)
    changed = tmp_path / "changed-resource"
    changed.write_bytes(original.read_bytes() + b"\n")
    if dependency == "definition": monkeypatch.setattr(recipe, "DEFINITION", changed)
    else: monkeypatch.setattr(recipe.support, "__file__", str(changed))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        recipe.make_document(rows)


@pytest.mark.parametrize("change", ["missing_year", "invented_old_precision", "invented_standard_error",
                                    "zero_sample", "precision_locator", "dispersion_locator"])
def test_invalid_scope_or_precision_never_writes_output(workbook, save_source, tmp_path, change):
    document = recipe.make_document(recipe.read_rows(save_source(workbook)))
    if change == "missing_year": document["observations"].pop()
    elif change == "invented_old_precision": document["observations"][0]["cv_percent"] = 1
    elif change == "invented_standard_error": document["observations"][-1]["standard_error"] = 0.3
    elif change == "zero_sample": document["observations"][-1]["sample_size_unweighted"] = 0
    elif change == "precision_locator": document["observations"][-1]["source_cells"]["sample_size_unweighted"] = "BS9"
    else: document["observations"][-1]["source_standard_deviation"]["source_cell"] = "AE9"
    target = tmp_path / "must-not-exist"
    with pytest.raises(ValueError):
        recipe.write_outputs(document, target)
    assert not target.exists()
