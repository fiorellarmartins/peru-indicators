"""Invented table values test the water recipe; real observations stay external."""

from copy import deepcopy
import json
from pathlib import Path
import socket
import subprocess

import pytest

from peru_indicators import load_dataset
from peru_indicators.exports import export_datacommons
from recipes import inei_water_2024 as recipe


HEADER = (
    f"Indicador Nº 594\n{recipe.TABLE_TITLE}\n(Porcentaje)\n"
    "Intervalo de confianza al 95%\n"
    "2022   2023   2024   Error estándar   Inferior  Superior  Coeficiente variación  Número de casos sin ponderar\n"
)
ROW = "Total  20,0  21,0  22,0  0,5  21,0  23,0  2,0  1 234\n"
NOTES = (
    f"Indicador Nº 594\n{recipe.TABLE_TITLE}\n"
    "a/ Los resultados son considerados referenciales porque el número de casos en la muestra "
    "no es suficiente y presentan un coeficiente de variación mayor al 15%.\n"
)
METHOD = """Indicador Nº 594
Población residente habitual del hogar del ámbito urbano y rural.
Denominador: Total de la población (residentes habituales)
Pregunta 135: El agua que utilizan en el hogar, procede principalmente de:
código 1 (Red pública dentro de la vivienda) o 2 (Red pública fuera de la vivienda, pero dentro de la edificación) o 3 (Pilón o pileta de uso público)
Periodicidad de los datos Anual
Sistemas que proveen agua sean tratadas o no.
El indicador del año 2024 será comparable con los años 2013 al 2023.
"""


@pytest.fixture
def pages():
    return {51: HEADER + ROW, 52: NOTES, 267: METHOD}


def test_parse_population_row_and_rounded_published_precision(pages):
    assert recipe.parse_pages(pages) == {
        "values": [20.0, 21.0, 22.0], "standard_error": 0.5,
        "ci_lower": 21.0, "ci_upper": 23.0, "cv_percent": 2.0,
        "sample_size_unweighted": 1234,
    }


@pytest.mark.parametrize("page, old, new", [
    (51, "Indicador Nº 594", "Indicador Nº 593"),
    (51, "(POBLACIÓN)", "(HOGARES)"),
    (51, "2022   2023", "2023   2022"),
    (51, "Inferior  Superior", "Superior  Inferior"),
    (51, "Total  ", "Otro  "),
    (51, ROW, ROW + ROW),
    (51, "20,0", "20,0 a/"),
    (51, "1 234", "1 23"),
    (51, "1 234", "0"),
    (51, "23,0", "21,5"),
    (51, "2,0  1 234", "16,0  1 234"),
    (52, "mayor al 15%", "mayor al 20%"),
    (267, "Denominador: Total de la población", "Denominador: Total de hogares"),
    (267, "Anual", "Trimestral"),
    (267, "o 3 (Pilón o pileta de uso público)", ""),
    (267, "sean tratadas o no.", "solo agua tratada."),
])
def test_changed_or_ambiguous_source_fails(pages, page, old, new):
    pages[page] = pages[page].replace(old, new)
    with pytest.raises(ValueError):
        recipe.parse_pages(pages)


def test_document_is_offline_and_preserves_known_flags_unknown_older_precision(pages, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("Recipe must not fetch sources")

    monkeypatch.setattr(socket, "socket", no_network)
    document = recipe.make_document(pages)
    assert document["id"] == "inei-basic-services-2024"
    assert document["indicators"][0]["population"] == "persons"
    assert len(document["places"]) == 1 and document["places"][0]["id"] == "pe"
    assert [r["status"] for r in document["observations"]] == ["observed"] * 3
    for row in document["observations"][:2]:
        assert not {"ci_lower", "ci_upper", "confidence_level", "cv_percent", "standard_error", "sample_size_unweighted"} & row.keys()
        assert "does not flag" in row["note"] and "not provided" in row["note"]
    newest = document["observations"][2]
    assert (newest["ci_lower"], newest["ci_upper"], newest["confidence_level"]) == (21, 23, 0.95)
    assert newest["standard_error"] == 0.5 and newest["sample_size_unweighted"] == 1234
    assert document["sources"][0]["publication_month"] == "2025-04"
    assert document["sources"][0]["license_id"] is None


def test_changed_definition_fails_before_writing(pages, tmp_path, monkeypatch):
    changed = tmp_path / "definition.json"
    changed.write_bytes(recipe.DEFINITION.read_bytes() + b" ")
    monkeypatch.setattr(recipe, "DEFINITION", changed)
    with pytest.raises(ValueError, match="definition changed"):
        recipe.make_document(pages)


def test_source_checksum_precedes_poppler(tmp_path, monkeypatch):
    source = tmp_path / "wrong.pdf"
    source.write_bytes(b"invented input")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("must not invoke Poppler"))
    with pytest.raises(ValueError, match="SHA-256"):
        recipe.extract_pages(source)


def test_extracts_verified_snapshot_and_handles_missing_poppler(tmp_path, monkeypatch, pages):
    source = tmp_path / "synthetic.pdf"
    payload = b"invented PDF input"
    source.write_bytes(payload)
    monkeypatch.setattr(recipe, "SOURCE_SHA256", recipe._sha256(payload))
    seen = []

    def extract(command, **kwargs):
        snapshot = Path(command[-2])
        assert snapshot != source and snapshot.read_bytes() == payload
        source.write_bytes(b"changed original")
        number = int(command[command.index("-f") + 1])
        seen.append(number)
        return subprocess.CompletedProcess(command, 0, pages[number] + "\f")

    monkeypatch.setattr(subprocess, "run", extract)
    assert recipe.extract_pages(source) == pages
    assert seen == [51, 52, 267]
    source.write_bytes(payload)

    def unavailable(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", unavailable)
    with pytest.raises(RuntimeError, match="Poppler pdftotext"):
        recipe.extract_pages(source)


def test_outputs_deterministic_and_data_commons_preserves_water_scope(pages, tmp_path):
    document = recipe.make_document(pages)
    first, second = tmp_path / "first", tmp_path / "second"
    summary = recipe.write_outputs(document, first)
    recipe.write_outputs(recipe.make_document(pages), second)
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {p.name: p.read_bytes() for p in second.iterdir()}
    path = first / f"{recipe.DATASET_ID}.json"
    entry = json.loads((first / "catalog-entry.json").read_bytes())
    assert summary["sha256"] == entry["sha256"] == recipe._sha256(path.read_bytes())
    assert summary["observations_without_precision"] == 2
    dataset = load_dataset(path)
    assert dataset.coverage(recipe.INDICATOR_ID)["places"] == [
        {"place_id": "pe", "years_with_values": [2022, 2023, 2024], "years_without_values": []},
    ]
    target = export_datacommons(dataset, tmp_path / "water-export", indicator_id=recipe.INDICATOR_ID,
                               series=recipe.SERIES_ID, referential="exclude")
    quality = json.loads((target / "quality.json").read_text())
    assert quality["counts"]["exported"] == 3
    assert quality["observations"] == dataset.get(recipe.INDICATOR_ID).rows()
    assert "ENAPRESUsualHouseholdResident" in quality["statistical_variable"]
    before = {p.name: p.read_bytes() for p in first.iterdir()}
    with pytest.raises(FileExistsError):
        recipe.write_outputs(document, first)
    assert before == {p.name: p.read_bytes() for p in first.iterdir()}


def test_invalid_coverage_leaves_no_output(pages, tmp_path):
    document = recipe.make_document(pages)
    document["observations"].pop()
    output = tmp_path / "invalid"
    with pytest.raises(ValueError, match="exactly three"):
        recipe.write_outputs(document, output)
    assert not output.exists()


def test_interrupted_output_rolls_back_only_new_files(pages, tmp_path, monkeypatch):
    document = recipe.make_document(pages)
    output = tmp_path / "interrupted"
    sentinel = tmp_path / "existing.txt"
    sentinel.write_text("untouched")
    original_open = Path.open

    def interrupted(path, mode="r", *args, **kwargs):
        if path.name == "catalog-entry.json" and mode == "xb":
            raise OSError("Synthetic write interruption")
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", interrupted)
    with pytest.raises(OSError, match="Synthetic"):
        recipe.write_outputs(document, output)
    assert not output.exists() and sentinel.read_text() == "untouched"
