"""Synthetic table values only; real observations remain in separate releases."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess

import pytest

from peru_indicators import load_dataset
from recipes import inei_poverty_2024_extended as recipe


def numbers(value=2, cv=5):
    return [value] * 10 + [value - 1, value + 1, cv, -1, 0.5, -2, 0.1]


def row(label="Nacional", *, value=2, cv=5):
    return label + "  " + " ".join(str(float(n)).replace(".", ",") for n in numbers(value, cv)) + "\n"


def header(table):
    return (f"CUADRO Nº {table}\n2024 Diferencia porcentual\nInterv. Conf. 95% C.V.\n"
            "2015 2016 2017 2018 2019 2020 2021 2022 2023\n")


def extreme_page(*, value=2, cv=5):
    return (header("III.4") + "INCIDENCIA DE LA POBREZA EXTREMA\n" + row(value=value, cv=cv)
            + "Nota: C.V. mayor al 15%\n")


def base_pages():
    places = json.loads(recipe.base.MAPPING.read_text())
    return {page: header("III.1") + ("Departamentos\n" if page == 222 else "")
            + "".join(row(place["source_row_label"], value=10) for place in places if place["pdf_page"] == page)
            + "* Diferencia significativa\nNota: C.V. mayor al 15%\n" for page in (221, 222)}


def test_parse_national_columns():
    assert recipe.parse_extreme_page(extreme_page()) == numbers()


@pytest.mark.parametrize("change", [
    lambda text: text.replace("III.4", "III.3"),
    lambda text: text.replace("POBREZA EXTREMA", "POBREZA TOTAL"),
    lambda text: text.replace("2022 2023", "2023 2022"),
    lambda text: text.replace("2024 Diferencia", "2025 Diferencia"),
    lambda text: text.replace("Interv. Conf. 95%", "Interv. Conf. 90%"),
    lambda text: text.replace("mayor al 15%", "mayor al 20%"),
    lambda text: text.replace("Nacional", "Unknown"),
    lambda text: text + row(),
    lambda text: text.replace("Nacional  ", "Nacional  unknown "),
    lambda text: text.replace("Nacional  ", "Nacional  1,0 "),
    lambda text: text.replace("2,0", "101,0", 1),
    lambda text: text.replace("1,0 3,0", "3,0 1,0"),
    lambda text: text.replace("0,5", "1,5"),
])
def test_reject_changed_or_malformed_table(change):
    with pytest.raises(ValueError):
        recipe.parse_extreme_page(change(extreme_page()))


def test_frozen_base_inputs_and_rows_are_preserved():
    original = recipe.base.make_document(base_pages())
    document = recipe.make_document(base_pages(), extreme_page())
    for key, digest in recipe.BASE_INPUT_HASHES.items():
        assert original["generation"][key] == digest
    assert document["observations"][:81] == original["observations"]
    assert document["places"] == original["places"]
    assert document["sources"][0] == original["sources"][0]
    assert document["indicators"][0] == original["indicators"][0]
    assert document["series"][0] == original["series"][0]
    assert document["generation"]["base_generation"] == original["generation"]
    assert document["generation"]["extreme_indicator_definition_sha256"] == recipe.DEFINITION_SHA256


@pytest.mark.parametrize("key", list(recipe.BASE_INPUT_HASHES))
def test_frozen_base_drift_fails(key, monkeypatch):
    original = recipe.base.make_document(base_pages())
    changed = deepcopy(original)
    changed["generation"][key] = "0" * 64
    monkeypatch.setattr(recipe.base, "make_document", lambda pages: changed)
    with pytest.raises(ValueError, match="Frozen base"):
        recipe.make_document({}, extreme_page())


def test_extreme_definition_drift_fails(tmp_path, monkeypatch):
    definition = tmp_path / "changed.json"
    definition.write_bytes(recipe.DEFINITION.read_bytes().replace(b"persons", b"households"))
    monkeypatch.setattr(recipe, "DEFINITION", definition)
    with pytest.raises(ValueError, match="definition changed"):
        recipe.make_document(base_pages(), extreme_page())


def test_extreme_cannot_exceed_total_for_same_year():
    with pytest.raises(ValueError, match="cannot exceed total"):
        recipe.make_document(base_pages(), extreme_page(value=20))


@pytest.mark.parametrize(("cv", "status"), [(15, "observed"), (15.1, "referential")])
def test_precision_and_referential_threshold(cv, status):
    rows = recipe.make_document(base_pages(), extreme_page(cv=cv))["observations"][-3:]
    assert [r["year"] for r in rows] == [2022, 2023, 2024]
    assert all(r["place_id"] == "pe" and r["source_pdf_page"] == 225 for r in rows)
    assert all("unknown" in r["note"] and "cv_percent" not in r and "ci_lower" not in r for r in rows[:2])
    assert rows[-1]["status"] == status
    assert (rows[-1]["ci_lower"], rows[-1]["ci_upper"], rows[-1]["confidence_level"]) == (1, 3, 0.95)
    assert rows[-1]["cv_percent"] == cv


def test_mixed_coverage_queries_remain_separate(tmp_path):
    document = recipe.make_document(base_pages(), extreme_page())
    output = tmp_path / "new-release"
    summary = recipe.write_outputs(document, output)
    dataset = load_dataset(output / f"{recipe.base.DATASET_ID}.json")
    total = dataset.get("poverty_rate").rows()
    extreme = dataset.get("extreme_poverty_rate").rows()
    assert len(total) == 81 and len(extreme) == 3
    assert {r["series_id"] for r in total} == {"inei-published"}
    assert {r["series_id"] for r in extreme} == {recipe.SERIES_ID}
    assert {r["place_id"] for r in extreme} == {"pe"}
    with pytest.raises(ValueError, match="no coverage"):
        dataset.get("extreme_poverty_rate", places=["01"])
    with pytest.raises(ValueError, match="Unknown series"):
        dataset.get("extreme_poverty_rate", series="inei-published")
    assert summary["observations_by_indicator"] == {"poverty_rate": 81, "extreme_poverty_rate": 3}
    assert summary["observations_without_precision"] == 56
    catalog = json.loads((output / "catalog-entry.json").read_text())
    assert "national only" in catalog["title"]
    assert catalog["indicators"] == ["poverty_rate", "extreme_poverty_rate"]
    assert len(catalog["places"]) == 27


def test_outputs_deterministic_and_never_overwritten(tmp_path):
    document = recipe.make_document(base_pages(), extreme_page())
    first, second = tmp_path / "one", tmp_path / "two"
    recipe.write_outputs(document, first)
    recipe.write_outputs(recipe.make_document(base_pages(), extreme_page()), second)
    before = {p.name: p.read_bytes() for p in first.iterdir()}
    assert before == {p.name: p.read_bytes() for p in second.iterdir()}
    with pytest.raises(FileExistsError):
        recipe.write_outputs(document, first)
    assert before == {p.name: p.read_bytes() for p in first.iterdir()}


def test_invalid_coverage_does_not_create_output(tmp_path):
    document = recipe.make_document(base_pages(), extreme_page())
    document["observations"][-1]["place_id"] = "01"
    output = tmp_path / "invalid"
    with pytest.raises(ValueError, match="three national"):
        recipe.write_outputs(document, output)
    assert not output.exists()


def test_source_checksum_checked_before_poppler(tmp_path, monkeypatch):
    pdf = tmp_path / "wrong.pdf"
    pdf.write_bytes(b"wrong source")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("must not run Poppler"))
    with pytest.raises(ValueError, match="SHA-256"):
        recipe.extract_extreme_page(pdf)


def test_extraction_uses_hashed_snapshot_and_exact_page(tmp_path, monkeypatch):
    pdf = tmp_path / "synthetic.pdf"
    payload = b"synthetic source"
    pdf.write_bytes(payload)
    monkeypatch.setattr(recipe.base, "SOURCE_SHA256", recipe.base._sha256(payload))

    def extract(command, **kwargs):
        assert command[command.index("-f") + 1] == command[command.index("-l") + 1] == "225"
        snapshot = Path(command[-2])
        assert snapshot != pdf and snapshot.read_bytes() == payload
        pdf.write_bytes(b"changed original")
        return subprocess.CompletedProcess(command, 0, extreme_page() + "\f")

    monkeypatch.setattr(subprocess, "run", extract)
    assert recipe.extract_extreme_page(pdf) == extreme_page()


def test_missing_poppler_explained(tmp_path, monkeypatch):
    pdf = tmp_path / "synthetic.pdf"
    pdf.write_bytes(b"synthetic source")
    monkeypatch.setattr(recipe.base, "SOURCE_SHA256", recipe.base._sha256(pdf.read_bytes()))

    def missing(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(RuntimeError, match="Poppler pdftotext is required"):
        recipe.extract_extreme_page(pdf)
