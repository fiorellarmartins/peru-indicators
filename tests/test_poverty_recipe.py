"""Recipe checks use synthetic values only; real observations stay in data releases."""

import json
from pathlib import Path
import subprocess

import pytest

from recipes import inei_poverty_2024 as recipe


HEADER = "CUADRO Nº III.1\n2024 Diferencia porcentual\nInterv. Conf. 95% C.V.\n2015 2016 2017 2018 2019 2020 2021 2022 2023\n"
FOOTER = "* Diferencia significativa\nNota: C.V. mayor al 15%\n"


def row(label="Example", *, cv=15):
    values = [10] * 10 + [9, 11, cv, -1, 0.5, -2, 0.1]
    return label + "  " + " ".join(str(float(n)).replace(".", ",") for n in values) + "\n"


def page(lines, *, departments=True):
    return HEADER + ("Departamentos\n" if departments else "") + "".join(lines) + FOOTER


def synthetic_pages():
    places = json.loads(recipe.MAPPING.read_text())
    return {
        number: page([row(p["source_row_label"], cv=15.1 if p["id"] == "11" else 15)
                      for p in places if p["pdf_page"] == number], departments=number == 222)
        for number in (221, 222)
    }


def test_parse_fixed_columns():
    values = recipe.parse_page(page([row()]), ["Example"], departments=True)["Example"]
    assert values[7:13] == [10, 10, 10, 9, 11, 15]


@pytest.mark.parametrize("transform", [
    lambda text: text.replace("CUADRO Nº III.1", "CUADRO III.2"),
    lambda text: text.replace("2022 2023", "2023 2022"),
    lambda text: text.replace("mayor al 15%", "mayor al 20%"),
    lambda text: text.replace("Example", "Unknown"),
    lambda text: text.replace("Example", "Example  Missing"),
    lambda text: text + row(),
    lambda text: text.replace("* Diferencia", row("Unexpected") + "* Diferencia"),
    lambda text: text.replace("Example  ", "Example  1,0 "),
    lambda text: text.replace("9,0 11,0", "11,0 9,0"),
    lambda text: text.replace("10,0", "101,0", 1),
])
def test_reject_changed_or_incomplete_table(transform):
    with pytest.raises(ValueError):
        recipe.parse_page(transform(page([row()])), ["Example"], departments=True)


def test_source_checksum_checked_before_process(tmp_path, monkeypatch):
    source = tmp_path / "wrong.pdf"
    source.write_bytes(b"not the source")
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("must not invoke Poppler"))
    with pytest.raises(ValueError, match="SHA-256"):
        recipe.extract_pages(source)


def test_missing_poppler_explained(tmp_path, monkeypatch):
    source = tmp_path / "synthetic.pdf"
    source.write_bytes(b"synthetic PDF input")
    monkeypatch.setattr(recipe, "SOURCE_SHA256", recipe._sha256(source.read_bytes()))

    def missing(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(RuntimeError, match="Poppler pdftotext is required"):
        recipe.extract_pages(source)


def test_parse_hashed_snapshot_and_reject_extra_page(tmp_path, monkeypatch):
    source = tmp_path / "synthetic.pdf"
    payload = b"synthetic PDF input"
    source.write_bytes(payload)
    monkeypatch.setattr(recipe, "SOURCE_SHA256", recipe._sha256(payload))

    def extract(command, **kwargs):
        snapshot = Path(command[-2])
        assert snapshot != source and snapshot.read_bytes() == payload
        source.write_bytes(b"changed after checksum")
        return subprocess.CompletedProcess(command, 0, "first\fsecond\fextra\f")

    monkeypatch.setattr(subprocess, "run", extract)
    with pytest.raises(ValueError, match="exactly two"):
        recipe.extract_pages(source)


def test_build_preserves_quality_and_reporting_geography():
    document = recipe.make_document(synthetic_pages())
    assert len(document["places"]) == 27 and len(document["observations"]) == 81
    places = {p["id"]: p for p in document["places"]}
    assert "15" not in places and places["07"]["kind"] == "constitutional_province"
    assert places["inei:lima-metropolitana"]["equivalent_ubigeo_province"] == "1501"
    assert {p["ubigeo"] for p in places["inei:lima-provincias"]["component_provinces"]} == {
        "1502", "1503", "1504", "1505", "1506", "1507", "1508", "1509", "1510",
    }
    referential = [(r["place_id"], r["year"]) for r in document["observations"] if r["status"] == "referential"]
    assert referential == [("11", 2024)]  # Synthetic CV 15.1; CV exactly 15 remains observed.
    older = [r for r in document["observations"] if r["year"] < 2024]
    assert len(older) == 54
    assert all("cv_percent" not in r and "confidence_level" not in r and "unknown" in r["note"] for r in older)


def test_outputs_deterministic_verified_and_never_overwritten(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    doc = recipe.make_document(synthetic_pages())
    summary = recipe.write_outputs(doc, first)
    recipe.write_outputs(recipe.make_document(synthetic_pages()), second)
    assert {f.name: f.read_bytes() for f in first.iterdir()} == {f.name: f.read_bytes() for f in second.iterdir()}
    payload = (first / f"{recipe.DATASET_ID}.json").read_bytes()
    entry = json.loads((first / "catalog-entry.json").read_bytes())
    assert entry["sha256"] == summary["sha256"] == recipe._sha256(payload)
    assert entry["size_bytes"] == len(payload)
    before = {f.name: f.read_bytes() for f in first.iterdir()}
    with pytest.raises(FileExistsError):
        recipe.write_outputs(doc, first)
    assert before == {f.name: f.read_bytes() for f in first.iterdir()}


def test_invalid_dataset_does_not_create_output(tmp_path):
    document = recipe.make_document(synthetic_pages())
    document["observations"][0]["source_id"] = "unknown"
    output = tmp_path / "release"
    with pytest.raises(ValueError):
        recipe.write_outputs(document, output)
    assert not output.exists()
