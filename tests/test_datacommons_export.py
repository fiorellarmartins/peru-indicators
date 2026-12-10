"""Invented observations exercise the reviewed mapping/export contract."""

from copy import deepcopy
import csv
import json
from pathlib import Path
import socket

import pytest

from peru_indicators import describe, load_dataset
from peru_indicators.exports import export_datacommons


@pytest.fixture
def document():
    return {
        "schema_version": 1, "id": "inei-monetary-poverty-2015-2024", "release": "synthetic-only",
        "indicators": [describe("poverty_rate")],
        "places": [{"id": "pe", "label": "Perú", "version": "inei-2015-2024-national", "iso_alpha2": "PE"}],
        "sources": [{"id": "synthetic", "publisher": "Invented test publisher", "title": "Invented values",
                     "url": "https://example.invalid", "locator": "Synthetic fixture", "sha256": "0" * 64,
                     "attribution": "Not real statistics"}],
        "series": [{"id": "published", "indicator_id": "poverty_rate", "source_ids": ["synthetic"],
                    "kind": "published", "method": "Invented fixture", "comparability_group": "synthetic"}],
        "observations": [
            {"indicator_id": "poverty_rate", "series_id": "published", "place_id": "pe",
             "place_version": "inei-2015-2024-national", "year": year, "unit": "percent", "source_id": "synthetic",
             **values} for year, values in [
                 (2022, {"value": 0, "status": "observed", "note": "Precision unknown"}),
                 (2023, {"value": None, "status": "suppressed", "note": "Invented suppression"}),
                 (2024, {"value": 5, "status": "referential", "ci_lower": 1, "ci_upper": 9,
                         "confidence_level": 0.95, "cv_percent": 20}),
             ]
        ],
        "notes": ["Synthetic fixture, not official statistics"],
    }


def load(tmp_path, document):
    source = tmp_path / "synthetic.json"
    source.write_text(json.dumps(document), encoding="utf-8")
    return load_dataset(source)


def export(tmp_path, document, **kwargs):
    return export_datacommons(load(tmp_path, document), tmp_path / "export", indicator_id="poverty_rate",
                             series="published", **kwargs)


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_offline_export_preserves_values_and_all_quality_metadata(tmp_path, document, monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("network request"))
    output = export(tmp_path, document, referential="include")
    rows = csv_rows(output / "observations-1.csv")
    assert [r["value"] for r in rows] == ["0", "5"]
    assert {r["entity"] for r in rows} == {"dcid:country/PER"}
    assert {r["variable"] for r in rows} == {"dcid:sdg/SI_POV_NAHC"}
    assert {r["unit"] for r in rows} == {"dcid:Percent"}
    quality = json.loads((output / "quality.json").read_text())
    assert quality["observations"] == document["observations"]
    assert quality["provenance"]["notes"] == document["notes"]
    assert quality["counts"] == {"selected": 3, "exported": 2, "omitted": 1, "omitted_by_reason": {"suppressed": 1}}
    assert quality["provenance"]["sha256"] == load(tmp_path, document).sha256
    config = json.loads((output / "config.json").read_text())
    assert isinstance(config["inputFiles"], list)
    assert {f["pattern"] for f in config["inputFiles"]} == {"observations-1.csv", "metadata.mcf"}
    assert config["inputFiles"][0]["provenance"].startswith("dcid:peru_indicators/provenance/")
    assert "quality.json" not in str(config)


def test_policy_is_explicit_and_exclusions_are_auditable(tmp_path, document):
    with pytest.raises(TypeError, match="referential"):
        export(tmp_path, document)
    with pytest.raises(ValueError, match="Choose referential"):
        export(tmp_path, document, referential="automatic")
    output = export(tmp_path, document, referential="exclude")
    quality = json.loads((output / "quality.json").read_text())
    assert quality["counts"]["exported"] == 1
    assert quality["counts"]["omitted_by_reason"] == {"suppressed": 1, "referential_excluded": 1}
    assert quality["omissions"][1]["observation"]["cv_percent"] == 20


def test_series_and_sources_are_kept_separate(tmp_path, document):
    document["sources"].append({**document["sources"][0], "id": "other", "title": "Other invented source"})
    document["series"][0]["source_ids"].append("other")
    document["observations"][2]["source_id"] = "other"
    document["series"].append({**deepcopy(document["series"][0]), "id": "calculated", "kind": "calculated"})
    document["observations"].append({**document["observations"][0], "series_id": "calculated", "value": 99})
    output = export(tmp_path, document, referential="include")
    config = json.loads((output / "config.json").read_text())
    csvs = [f for f in config["inputFiles"] if f["pattern"].endswith(".csv")]
    assert len(csvs) == 2
    assert len({f["provenance"] for f in csvs}) == 2
    assert sorted(r["value"] for f in csvs for r in csv_rows(output / f["pattern"])) == ["0", "5"]
    calculated = export_datacommons(load(tmp_path, document), tmp_path / "calculated", indicator_id="poverty_rate",
                                    series="calculated", referential="include")
    assert json.loads((calculated / "quality.json").read_text())["method_id"] != json.loads((output / "quality.json").read_text())["method_id"]


def add_place(document, place):
    document["places"].append(place)
    document["observations"].append({**document["observations"][0], "place_id": place["id"],
                                     "place_version": place["version"]})


def test_lima_and_callao_have_distinct_exact_mappings(tmp_path, document):
    version = "inei-poverty-2015-2024-reporting-areas"
    add_place(document, {"id": "07", "label": "Callao", "version": version, "ubigeo_department": "07"})
    add_place(document, {"id": "inei:lima-metropolitana", "label": "Lima Metropolitana", "version": version,
                         "equivalent_ubigeo_province": "1501"})
    add_place(document, {"id": "inei:lima-provincias", "label": "Lima provincias", "version": version,
                         "component_provinces": [{"ubigeo": f"15{i:02}"} for i in range(2, 11)]})
    output = export(tmp_path, document, referential="include")
    mapping = json.loads((output / "quality.json").read_text())["place_mapping"]
    assert mapping["07"] == "wikidataId/Q2071352"
    assert mapping["inei:lima-metropolitana"] == "wikidataId/Q579240"
    assert mapping["inei:lima-provincias"] == "peru_indicators/place/LimaProvincias_2015_2024"
    mcf = (output / "metadata.mcf").read_text()
    assert "wikidataId/Q211795" not in mcf
    assert "Excludes Lima province and Callao" in mcf
    assert "dcid:wikidataId/Q1422596" in mcf  # Barranca
    assert "dcid:wikidataId/Q1422601" in mcf  # Yauyos


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(id="other"), "reviewed"),
    (lambda d: d["indicators"][0].update(population="households"), "semantics"),
    (lambda d: d["indicators"][0]["definition"].update(en="Income poverty"), "semantics"),
    (lambda d: d["observations"][0].update(year=2021), "years"),
    (lambda d: d["places"][0].update(iso_alpha2="US"), "national"),
    (lambda d: add_place(d, {"id": "15", "label": "Lima", "version": "inei-poverty-2015-2024-reporting-areas"}), "No reviewed"),
    (lambda d: add_place(d, {"id": "inei:lima-provincias", "label": "Lima", "version": "inei-poverty-2015-2024-reporting-areas", "component_provinces": []}), "exactly provinces"),
])
def test_unreviewed_semantics_fail_before_output(tmp_path, document, change, message):
    change(document)
    with pytest.raises(ValueError, match=message):
        export(tmp_path, document, referential="include")
    assert not (tmp_path / "export").exists()


def test_existing_directory_is_never_modified(tmp_path, document):
    output = tmp_path / "export"
    output.mkdir()
    (output / "user.txt").write_text("keep")
    with pytest.raises(FileExistsError):
        export(tmp_path, document, referential="include")
    assert list(output.iterdir()) == [output / "user.txt"]


def test_failed_write_cleans_its_new_files(tmp_path, document, monkeypatch):
    original = Path.open

    def fail_config(path, *args, **kwargs):
        if path.name == "config.json":
            raise OSError("Disk write failed")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_config)
    with pytest.raises(OSError, match="Disk write failed"):
        export(tmp_path, document, referential="include")
    assert not (tmp_path / "export").exists()


def test_export_is_deterministic_and_mcf_text_is_quoted(tmp_path, document):
    document["sources"][0]["publisher"] = 'Test "publisher"\nNode: dcid:Injected'
    first = export(tmp_path, document, referential="include")
    second = export_datacommons(load(tmp_path, document), tmp_path / "again", indicator_id="poverty_rate",
                                series="published", referential="include")
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {p.name: p.read_bytes() for p in second.iterdir()}
    assert '\nNode: dcid:Injected' not in (first / "metadata.mcf").read_text()
