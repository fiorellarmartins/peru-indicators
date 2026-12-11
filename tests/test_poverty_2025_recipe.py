"""Synthetic tables only: real source observations stay outside the repository."""

import json
import subprocess

import pytest

from peru_indicators import load_dataset
from recipes import inei_poverty_2025 as recipe


def header(table):
    title = "INCIDENCIA DE LA POBREZA EXTREMA" if table == "III.4" else "INCIDENCIA DE LA POBREZA,"
    return (f"CUADRO Nº {table}\n{title}\n2025 Diferencia porcentual\n"
            "2016 2017 2018 2019 2020 2021 2022 2023 2024\n"
            "Interv. Conf. 95% 2025/2024 2025/2019\n"
            "Estima-             Inferior            Superior            C.V.\n")


def row(label, value=10, cv=5, tail="-1,0 0,50 ** -2,0 0,10"):
    values = [value] * 10 + [value - 1, value + 1, cv]
    return label + "  " + " ".join(f"{v:.1f}".replace(".", ",") for v in values) + " " + tail + "\n"


def notes():
    return ("* Diferencia significativa\n"
            "Nota: coeficiente de v ariación (C.V.) may or al 15%, deben ser considerados referenciales\n"
            "1/ Incluy e los 43 distritos de la prov incia de Lima.\n"
            "2/ Incluy e las Prov incias: Barranca, Cajatambo, Canta, Cañete, Huaral, Huarochirí, Huaura, Oy ón, Yauy os.\n")


def pages(*, extreme=2, cv=5):
    return {
        231: header("III.1") + row("Nacional"),
        232: header("III.1") + "Departamentos\n" + "".join(
            row(recipe.EXTRACTED_LABELS.get(p["source_row_label"], p["source_row_label"]), cv=cv)
            for p in recipe.places()[1:]) + notes(),
        235: header("III.4") + row("Nacional", value=extreme, cv=cv) + notes(),
    }


def test_ten_years_and_column_positions():
    values = recipe.parse_page(pages()[231], ["Nacional"], table="III.1")["Nacional"]
    assert values == [10] * 10 + [9, 11, 5, -1, .5, -2, .1]


@pytest.mark.parametrize("mutation", [
    lambda s: s.replace("III.1", "III.2"),
    lambda s: s.replace("2016 2017", "2017 2016"),
    lambda s: s.replace("2025 Diferencia", "2026 Diferencia"),
    lambda s: s.replace("2025/2019", "2025/2020"),
    lambda s: s.replace("95%", "90%"),
    lambda s: s.replace("Inferior            Superior", "Superior            Inferior"),
    lambda s: s.replace("Superior            C.V.", "C.V.                Superior"),
    lambda s: s.replace("Nacional", "Other"),
    lambda s: s + row("Nacional"),
    lambda s: s.replace("Nacional  ", "Nacional  1,0 "),
    lambda s: s.replace("10,0", "10,01", 1),
    lambda s: s.replace("10,0", "101,0", 1),
    lambda s: s.replace("10,0", "* 10,0", 1),
    lambda s: s.replace("9,0 11,0", "11,0 9,0"),
    lambda s: s.replace("0,50", "1,50"),
    lambda s: s.replace("0,50", "0,5"),
    lambda s: s.replace("10,0", "- 10,0", 1),
])
def test_changed_headers_and_malformed_cells_fail(mutation):
    with pytest.raises(ValueError):
        recipe.parse_page(mutation(pages()[231]), ["Nacional"], table="III.1")


@pytest.mark.parametrize("mutation", [
    lambda s: s.replace("may or al 15%", "may or al 20%"),
    lambda s: s.replace("43 distritos", "44 distritos"),
    lambda s: s.replace("Barranca,", "Unknown,"),
    lambda s: s.replace("Ay acucho", "Ayacucho"),
    lambda s: s.replace("* Diferencia", row("Unknown") + "* Diferencia"),
    lambda s: s.replace(row("Amazonas"), ""),
])
def test_department_counts_labels_quality_and_boundaries_fail_closed(mutation):
    labels = [p["source_row_label"] for p in recipe.places()[1:]]
    with pytest.raises(ValueError):
        recipe.parse_page(mutation(pages()[232]), labels, table="III.1", departments=True)


def test_separated_minus_is_only_a_comparison_cell():
    text = header("III.1") + row("Nacional", tail="- 1,0 0,50 ** - 2,0 0,10")
    assert recipe.parse_page(text, ["Nacional"], table="III.1")["Nacional"][-4:] == [-1, .5, -2, .1]


@pytest.mark.parametrize(("cv", "status"), [(15, "observed"), (15.1, "referential")])
def test_precision_only_2025_and_strict_referential_threshold(cv, status):
    document = recipe.make_document(pages(cv=cv))
    older = [r for r in document["observations"] if r["year"] != 2025]
    assert len(older) == 252
    assert all(r["status"] == "observed" and "unknown" in r["note"] and "cv_percent" not in r
               and "ci_lower" not in r for r in older)
    latest = [r for r in document["observations"] if r["year"] == 2025 and r["indicator_id"] == "extreme_poverty_rate"]
    assert len(latest) == 1 and latest[0]["status"] == status
    assert (latest[0]["ci_lower"], latest[0]["ci_upper"], latest[0]["cv_percent"], latest[0]["confidence_level"]) == (1, 3, cv, .95)


def test_extreme_never_exceeds_total():
    with pytest.raises(ValueError, match="cannot exceed"):
        recipe.make_document(pages(extreme=20))


def test_frozen_crosswalk_reused_with_new_edition_locators():
    old = json.loads(recipe.MAPPING.read_bytes())
    current = recipe.places()
    assert recipe.support.sha256(recipe.MAPPING.read_bytes()) == recipe.MAPPING_SHA256
    for before, after in zip(old, current):
        assert {k: v for k, v in after.items() if k not in {"pdf_page", "printed_page", "source_boundary_url", "version"}} == {
            k: v for k, v in before.items() if k not in {"pdf_page", "printed_page", "source_boundary_url"}}
        assert after["version"] == recipe.PLACE_VERSION
        assert after["pdf_page"] == after["printed_page"] == (231 if after["id"] == "pe" else 232)
    assert "15" not in {p["id"] for p in current}
    assert {p["id"] for p in current if p["kind"] == "reporting_area"} == {"inei:lima-metropolitana", "inei:lima-provincias"}


@pytest.mark.parametrize("target", ["mapping", "definition", "support"])
def test_changed_inputs_fail_before_build(target, tmp_path, monkeypatch):
    inputs = pages()
    changed = tmp_path / "changed.json"
    changed.write_bytes(b"[]")
    if target == "mapping":
        monkeypatch.setattr(recipe, "MAPPING", changed)
    elif target == "definition":
        monkeypatch.setattr(recipe, "DEFINITION_DIR", tmp_path)
        (tmp_path / "indicators.json").write_bytes(b"[]")
    else:
        monkeypatch.setattr(recipe, "SUPPORT_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="SHA-256"):
        recipe.make_document(inputs)


def test_direct_write_rejects_changed_support(tmp_path, monkeypatch):
    document = recipe.make_document(pages())
    monkeypatch.setattr(recipe, "SUPPORT_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="SHA-256"):
        recipe.write_outputs(document, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_mixed_coverage_and_deterministic_bundle(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    document = recipe.make_document(pages())
    summary = recipe.write_outputs(document, one)
    recipe.write_outputs(recipe.make_document(pages()), two)
    assert {p.name: p.read_bytes() for p in one.iterdir()} == {p.name: p.read_bytes() for p in two.iterdir()}
    dataset = load_dataset(one / f"{recipe.DATASET_ID}.json")
    assert len(dataset.get("poverty_rate").rows()) == 270
    assert len(dataset.get("extreme_poverty_rate").rows()) == 10
    assert {r["place_id"] for r in dataset.get("extreme_poverty_rate").rows()} == {"pe"}
    assert {r["series_id"] for r in dataset.get("poverty_rate").rows()} == {"inei-published"}
    with pytest.raises(ValueError, match="no coverage"):
        dataset.get("extreme_poverty_rate", places=["01"])
    assert summary["observations"] == 280 and summary["years"] == list(recipe.YEARS)
    assert json.loads((one / "catalog-entry.json").read_bytes())["indicators"] == ["extreme_poverty_rate", "poverty_rate"]
    with pytest.raises(FileExistsError):
        recipe.write_outputs(document, one)


@pytest.mark.parametrize("change", [
    lambda d: d["observations"].pop(),
    lambda d: d["observations"][-1].update(place_id="01"),
    lambda d: d["observations"][-1].update(year=2015),
])
def test_changed_coverage_cannot_write(change, tmp_path):
    document = recipe.make_document(pages())
    change(document)
    with pytest.raises(ValueError):
        recipe.write_outputs(document, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_bad_source_fails_before_poppler(tmp_path, monkeypatch):
    pdf = tmp_path / "wrong.pdf"
    pdf.write_bytes(b"synthetic wrong bytes")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("must check checksum first"))
    with pytest.raises(ValueError, match="SHA-256"):
        recipe.extract_pages(pdf)


def test_uses_shared_explicit_page_extraction(monkeypatch):
    def extract(path, digest, requested):
        assert path == "explicit.pdf" and digest == recipe.SOURCE_SHA256 and requested == (231, 232, 235)
        return pages()
    monkeypatch.setattr(recipe.support, "extract_pdf_pages", extract)
    assert recipe.extract_pages("explicit.pdf") == pages()
