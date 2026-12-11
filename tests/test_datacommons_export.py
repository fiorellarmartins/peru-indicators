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
    document["sources"][0]["publisher"] = "Perú, l'eau — publicador 💧"
    first = export(tmp_path, document, referential="include")
    second = export_datacommons(load(tmp_path, document), tmp_path / "again", indicator_id="poverty_rate",
                                series="published", referential="include")
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {p.name: p.read_bytes() for p in second.iterdir()}
    assert 'name: "Perú, l\'eau — publicador 💧"' in (first / "metadata.mcf").read_text()


@pytest.mark.parametrize("text", [
    *(f"Invented {chr(code)} method" for code in range(32)),
    'Invented "quoted" method', "Invented \\ method", " method", "method ",
    "\u00a0method", "method\u2028", "dcid:Person", "dcs:count", "schema:Person", "l:Person",
])
@pytest.mark.parametrize("field", ["method", "publisher"])
def test_lossy_mcf_metadata_fails_before_output(tmp_path, document, text, field):
    record = document["series"][0] if field == "method" else document["sources"][0]
    record[field] = text
    with pytest.raises(ValueError, match="pinned Data Commons importer"):
        export(tmp_path, document, referential="include")
    assert not (tmp_path / "export").exists()


@pytest.mark.parametrize("text", [
    "Perú, l'eau — método 💧", "a\u007fb", "a\u0085b", "a\u00a0b",
    "a\u2028b", "a\u2029b", "\u200bmethod", "http://example.invalid",
])
def test_preservable_mcf_metadata_remains_supported(tmp_path, document, text):
    document["series"][0]["method"] = text
    output = export(tmp_path, document, referential="include")
    assert f"description: {json.dumps(text, ensure_ascii=False)}\n" in (output / "metadata.mcf").read_text()


def test_quality_only_notes_do_not_have_mcf_literal_restrictions(tmp_path, document):
    document["notes"] = ['A "quoted" note\nwith a backslash \\ and newline']
    output = export(tmp_path, document, referential="include")
    assert json.loads((output / "quality.json").read_text())["provenance"]["notes"] == document["notes"]


EXTREME_VARIABLE = "peru_indicators/Count_Person_BelowINEIExtremeMonetaryPovertyLine_AsAFractionOf_Count_Person"


@pytest.fixture
def extreme_document(document):
    document["indicators"] = [describe("extreme_poverty_rate")]
    document["series"][0]["indicator_id"] = "extreme_poverty_rate"
    for row in document["observations"]:
        row["indicator_id"] = "extreme_poverty_rate"
    return document


def export_extreme(tmp_path, document, *, policy="include", name="export"):
    return export_datacommons(load(tmp_path, document), tmp_path / name,
                             indicator_id="extreme_poverty_rate", series="published",
                             referential=policy)


def test_mixed_dataset_exports_distinct_variables_and_provenance(tmp_path, extreme_document):
    mixed = deepcopy(extreme_document)
    mixed["indicators"].append(describe("poverty_rate"))
    mixed["sources"].append({**mixed["sources"][0], "id": "total-source", "locator": "Other table"})
    mixed["series"].append({**mixed["series"][0], "id": "total", "indicator_id": "poverty_rate",
                            "source_ids": ["total-source"]})
    mixed["observations"].extend({**row, "indicator_id": "poverty_rate", "series_id": "total",
                                  "source_id": "total-source"} for row in list(mixed["observations"]))
    extreme = export_extreme(tmp_path, mixed)
    total = export_datacommons(load(tmp_path, mixed), tmp_path / "total", indicator_id="poverty_rate",
                              series="total", referential="include")
    eq = json.loads((extreme / "quality.json").read_text())
    tq = json.loads((total / "quality.json").read_text())
    assert eq["statistical_variable"] == EXTREME_VARIABLE
    assert tq["statistical_variable"] == "sdg/SI_POV_NAHC"
    assert {r["variable"] for r in csv_rows(extreme / "observations-1.csv")} == {f"dcid:{EXTREME_VARIABLE}"}
    assert {r["variable"] for r in csv_rows(total / "observations-1.csv")} == {"dcid:sdg/SI_POV_NAHC"}
    assert {r["indicator_id"] for r in eq["observations"]} == {"extreme_poverty_rate"}
    assert {s["id"] for s in eq["provenance"]["sources"]} == {"synthetic"}
    assert {s["id"] for s in tq["provenance"]["sources"]} == {"total-source"}
    assert eq["method_id"] != tq["method_id"]
    assert set(eq["source_provenance_mapping"].values()).isdisjoint(tq["source_provenance_mapping"].values())
    definition = eq["custom_statistical_variable"]
    assert definition["dcid"] == EXTREME_VARIABLE
    assert definition["indicator_definition"] == describe("extreme_poverty_rate")
    assert "custom_statistical_variable" not in tq
    schema = definition["schema_mcf"]
    assert schema.count("Node: ") == 4
    assert "typeOf: schema:Class\nsubClassOf: schema:Enumeration" in schema
    assert "populationType: schema:Person" in schema
    assert "measuredProperty: dcs:count" in schema
    assert "statType: dcs:measuredValue" in schema
    assert "measurementDenominator: dcid:Count_Person" in schema
    assert "constraintProperties: dcid:peru_indicators/ineiMonetaryPovertyStatus" in schema
    assert "peru_indicators/ineiMonetaryPovertyStatus: dcid:peru_indicators/BelowINEIExtremeMonetaryPovertyLine" in schema
    assert "basic food basket" in schema
    assert "USC_PovertyStatusEnum" not in schema
    assert (extreme / "metadata.mcf").read_text().endswith(schema)
    assert EXTREME_VARIABLE not in (total / "metadata.mcf").read_text()


@pytest.mark.parametrize("policy, values, omissions", [
    ("include", ["0", "5"], {"suppressed": 1}),
    ("exclude", ["0"], {"suppressed": 1, "referential_excluded": 1}),
])
def test_extreme_quality_policy_and_determinism(tmp_path, extreme_document, monkeypatch, policy, values, omissions):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("network request"))
    output = export_extreme(tmp_path, extreme_document, policy=policy)
    rows = csv_rows(output / "observations-1.csv")
    assert [r["value"] for r in rows] == values
    assert {r["unit"] for r in rows} == {"dcid:Percent"}
    assert {r["entity"] for r in rows} == {"dcid:country/PER"}
    quality = json.loads((output / "quality.json").read_text())
    assert quality["observations"] == extreme_document["observations"]
    assert quality["counts"]["omitted_by_reason"] == omissions
    assert quality["provenance"]["sha256"] == load(tmp_path, extreme_document).sha256
    again = export_extreme(tmp_path, extreme_document, policy=policy, name="again")
    assert {p.name: p.read_bytes() for p in output.iterdir()} == {p.name: p.read_bytes() for p in again.iterdir()}


@pytest.mark.parametrize("change, message", [
    (lambda d: d["indicators"][0]["definition"].update(en="Income poverty"), "semantics"),
    (lambda d: d["indicators"][0]["definition"].update(en="International PPP poverty line"), "semantics"),
    (lambda d: d["indicators"].__setitem__(0, {**describe("poverty_rate"), "id": "extreme_poverty_rate"}), "semantics"),
    (lambda d: d["indicators"][0].update(population="households"), "semantics"),
    (lambda d: d["observations"][0].update(year=2021), "years"),
    (lambda d: d["places"][0].update(iso_alpha2="US"), "national"),
    (lambda d: add_place(d, {"id": "07", "label": "Callao", "version": "inei-poverty-2015-2024-reporting-areas",
                            "ubigeo_department": "07"}), "national extreme"),
])
def test_unreviewed_extreme_semantics_fail_before_output(tmp_path, extreme_document, change, message):
    change(extreme_document)
    with pytest.raises(ValueError, match=message):
        export_extreme(tmp_path, extreme_document)
    assert not (tmp_path / "export").exists()


def test_extreme_without_numeric_values_fails_before_output(tmp_path, extreme_document):
    extreme_document["observations"][0].update(value=None, status="missing", note="No estimate")
    with pytest.raises(ValueError, match="No numeric"):
        export_extreme(tmp_path, extreme_document, policy="exclude")
    assert not (tmp_path / "export").exists()


WATER_VARIABLE = (
    "peru_indicators/Count_ENAPRESUsualHouseholdResident_PublicWaterNetwork"
    "_AsAFractionOf_Count_ENAPRESUsualHouseholdResident"
)


@pytest.fixture
def water_document(document):
    document["id"] = "inei-basic-services-2024"
    document["indicators"] = [describe("public_water_network_population_rate")]
    document["series"][0]["indicator_id"] = "public_water_network_population_rate"
    document["places"][0]["version"] = "inei-enapres-2024-national"
    for row in document["observations"]:
        row["indicator_id"] = "public_water_network_population_rate"
        row["place_version"] = "inei-enapres-2024-national"
    document["observations"][-1].update(standard_error=2, standard_error_unit="percentage_points",
                                        sample_size_unweighted=1234)
    return document


def export_water(tmp_path, document, *, policy="include", name="export", series="published"):
    return export_datacommons(load(tmp_path, document), tmp_path / name,
                             indicator_id="public_water_network_population_rate", series=series,
                             referential=policy)


@pytest.mark.parametrize("policy, values, omissions", [
    ("include", ["0", "5"], {"suppressed": 1}),
    ("exclude", ["0"], {"suppressed": 1, "referential_excluded": 1}),
])
def test_water_export_preserves_quality_and_defines_exact_denominator(tmp_path, water_document, monkeypatch,
                                                                    policy, values, omissions):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("network request"))
    output = export_water(tmp_path, water_document, policy=policy)
    rows = csv_rows(output / "observations-1.csv")
    assert [r["value"] for r in rows] == values
    assert {r["variable"] for r in rows} == {f"dcid:{WATER_VARIABLE}"}  # No invented denominator counts.
    assert {r["unit"] for r in rows} == {"dcid:Percent"}
    assert {r["entity"] for r in rows} == {"dcid:country/PER"}
    quality = json.loads((output / "quality.json").read_text())
    assert quality["observations"] == water_document["observations"]
    assert quality["counts"]["omitted_by_reason"] == omissions
    assert quality["provenance"]["sha256"] == load(tmp_path, water_document).sha256
    custom = quality["custom_statistical_variable"]
    assert custom["dcid"] == quality["statistical_variable"] == WATER_VARIABLE
    assert custom["indicator_definition"] == describe("public_water_network_population_rate")
    schema = custom["schema_mcf"]
    nodes = {block.splitlines()[0][len("Node: dcid:"):]: block for block in schema.strip().split("\n\n")}
    assert len(nodes) == 6
    population = nodes["peru_indicators/ENAPRESUsualHouseholdResident"]
    denominator = nodes["peru_indicators/Count_ENAPRESUsualHouseholdResident"]
    assert "subClassOf: schema:Person" in population
    assert "six months or more" in population and "not a household member" in population
    assert "typeOf: dcs:StatisticalVariable" in denominator
    for block in (denominator, nodes[WATER_VARIABLE]):
        assert "populationType: dcid:peru_indicators/ENAPRESUsualHouseholdResident" in block
        assert "measuredProperty: dcs:count" in block and "statType: dcs:measuredValue" in block
    assert "measurementDenominator: dcid:peru_indicators/Count_ENAPRESUsualHouseholdResident" in nodes[WATER_VARIABLE]
    assert "measurementDenominator: dcid:Count_Person" not in schema
    assert "peru_indicators/enapresMainWaterSource: dcid:peru_indicators/PublicWaterNetwork" in nodes[WATER_VARIABLE]
    source = nodes["peru_indicators/PublicWaterNetwork"]
    assert "codes 1, 2 or 3" in source and "treated or untreated" in source and "public standpipe" in source
    assert "does not establish water safety" in nodes[WATER_VARIABLE]
    assert (output / "metadata.mcf").read_text().endswith(schema)
    again = export_water(tmp_path, water_document, policy=policy, name="again")
    assert {p.name: p.read_bytes() for p in output.iterdir()} == {p.name: p.read_bytes() for p in again.iterdir()}


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(id="inei-monetary-poverty-2015-2024"), "Only the reviewed"),
    (lambda d: d["indicators"][0].update(population="households"), "semantics"),
    (lambda d: d["indicators"][0]["definition"].update(en="Safely managed drinking water"), "semantics"),
    (lambda d: d["indicators"][0]["definition"].update(en="Improved drinking water source within 30 minutes"), "semantics"),
    (lambda d: d["indicators"][0]["definition"].update(es="Porcentaje de hogares con agua potable"), "semantics"),
    (lambda d: d["observations"][0].update(year=2021), "years"),
    (lambda d: d["places"][0].update(iso_alpha2="US"), "national"),
    (lambda d: add_place(d, {"id": "07", "label": "Callao", "version": "inei-enapres-2024-national",
                            "ubigeo_department": "07"}), "national public-water-network"),
])
def test_unreviewed_water_semantics_fail_before_output(tmp_path, water_document, change, message):
    change(water_document)
    with pytest.raises(ValueError, match=message):
        export_water(tmp_path, water_document)
    assert not (tmp_path / "export").exists()


def test_water_rejects_poverty_place_version_before_output(tmp_path, water_document):
    water_document["places"][0]["version"] = "inei-2015-2024-national"
    for row in water_document["observations"]:
        row["place_version"] = "inei-2015-2024-national"
    with pytest.raises(ValueError, match="national place"):
        export_water(tmp_path, water_document)
    assert not (tmp_path / "export").exists()


def test_water_requires_one_series_and_keeps_calculations_separate(tmp_path, water_document):
    water_document["series"].append({**water_document["series"][0], "id": "calculated", "kind": "calculated",
                                     "method": "A different synthetic estimation method"})
    water_document["observations"].append({**water_document["observations"][0], "series_id": "calculated", "value": 99})
    published = export_water(tmp_path, water_document)
    calculated = export_water(tmp_path, water_document, series="calculated", name="calculated")
    assert [r["value"] for r in csv_rows(published / "observations-1.csv")] == ["0", "5"]
    assert [r["value"] for r in csv_rows(calculated / "observations-1.csv")] == ["99"]
    pub = json.loads((published / "quality.json").read_text())
    calc = json.loads((calculated / "quality.json").read_text())
    assert pub["method_id"] != calc["method_id"]
    assert pub["source_provenance_mapping"] != calc["source_provenance_mapping"]
    assert {r["series_id"] for r in pub["observations"]} == {"published"}
    with pytest.raises(ValueError, match="explicit series"):
        export_water(tmp_path, water_document, series="", name="invalid")
    assert not (tmp_path / "invalid").exists()


@pytest.fixture
def edition_2025(document):
    document["id"] = "inei-monetary-poverty-2016-2025"
    version = "inei-poverty-2016-2025-reporting-areas"
    document["places"][0]["version"] = version
    original = document["observations"]
    document["observations"] = [
        {**original[2 if year == 2025 else 1 if year == 2020 else 0],
         "year": year, "place_version": version}
        for year in range(2016, 2026)
    ]
    return document


@pytest.mark.parametrize("indicator", ["poverty_rate", "extreme_poverty_rate"])
@pytest.mark.parametrize("policy,count", [("include", 9), ("exclude", 8)])
def test_reviewed_2025_edition_preserves_decade_and_precision(tmp_path, edition_2025, indicator, policy, count):
    edition_2025["indicators"] = [describe(indicator)]
    edition_2025["series"][0]["indicator_id"] = indicator
    for row in edition_2025["observations"]:
        row["indicator_id"] = indicator
    output = export_datacommons(load(tmp_path, edition_2025), tmp_path / "export",
                                indicator_id=indicator, series="published", referential=policy)
    rows = csv_rows(output / "observations-1.csv")
    assert len(rows) == count and rows[0]["date"] == "2016" and rows[0]["value"] == "0"
    assert rows[-1]["date"] == ("2025" if policy == "include" else "2024")
    quality = json.loads((output / "quality.json").read_text())
    assert quality["observations"] == edition_2025["observations"]
    assert quality["observations"][-1]["cv_percent"] == 20
    assert quality["counts"]["omitted_by_reason"] == (
        {"suppressed": 1} if policy == "include" else {"suppressed": 1, "referential_excluded": 1})
    assert quality["provenance"]["dataset_id"] == "inei-monetary-poverty-2016-2025"


def test_2025_lima_identity_retains_exact_members_without_old_vintage(tmp_path, edition_2025):
    version = "inei-poverty-2016-2025-reporting-areas"
    add_place(edition_2025, {"id": "07", "label": "Callao", "version": version, "ubigeo_department": "07"})
    add_place(edition_2025, {"id": "inei:lima-metropolitana", "label": "Lima Metropolitana", "version": version,
                           "equivalent_ubigeo_province": "1501"})
    add_place(edition_2025, {"id": "inei:lima-provincias", "label": "Lima provincias", "version": version,
                           "component_provinces": [{"ubigeo": f"15{i:02}"} for i in range(2, 11)]})
    output = export(tmp_path, edition_2025, referential="include")
    quality = json.loads((output / "quality.json").read_text())
    assert quality["place_mapping"] == {
        "07": "wikidataId/Q2071352", "inei:lima-metropolitana": "wikidataId/Q579240",
        "inei:lima-provincias": "peru_indicators/place/LimaProvincias_2016_2025", "pe": "country/PER"}
    mcf = (output / "metadata.mcf").read_text()
    assert "Lima (nueve provincias, INEI 2016–2025)" in mcf and "2015_2024" not in mcf
    members = next(line for line in mcf.splitlines() if line.startswith("peru_indicators/componentProvince:"))
    assert members.count("dcid:wikidataId/") == 9
    assert "Q1422596" in members and "Q1422601" in members


@pytest.mark.parametrize("change,message", [
    (lambda d: d["observations"][0].update(year=2015), "years"),
    (lambda d: d["observations"][-1].update(year=2026), "years"),
    (lambda d: d.update(id="inei-monetary-poverty-2017-2026"), "reviewed"),
    (lambda d: d.update(id="inei-basic-services-2024"), "reviewed"),
    (lambda d: add_place(d, {"id": "07", "label": "Callao", "version": "inei-poverty-2015-2024-reporting-areas",
                            "ubigeo_department": "07"}), "place version"),
    (lambda d: add_place(d, {"id": "07", "label": "Callao", "version": "unreviewed", "ubigeo_department": "07"}), "place version"),
    (lambda d: add_place(d, {"id": "15", "label": "Lima", "version": "inei-poverty-2016-2025-reporting-areas"}), "No reviewed"),
])
def test_2025_profile_rejects_unreviewed_editions_years_and_places(tmp_path, edition_2025, change, message):
    change(edition_2025)
    with pytest.raises(ValueError, match=message):
        export(tmp_path, edition_2025, referential="include")
    assert not (tmp_path / "export").exists()


@pytest.mark.parametrize("dataset_id,version", [
    ("inei-monetary-poverty-2016-2025", "inei-2015-2024-national"),
    ("inei-monetary-poverty-2016-2025", "inei-poverty-2015-2024-reporting-areas"),
    ("inei-monetary-poverty-2016-2025", "inei-enapres-2024-national"),
    ("inei-monetary-poverty-2015-2024", "inei-poverty-2016-2025-reporting-areas"),
])
def test_profiles_do_not_accept_another_editions_national_place(tmp_path, document, dataset_id, version):
    document["id"] = dataset_id
    document["places"][0]["version"] = version
    for row in document["observations"]:
        row["place_version"] = version
    with pytest.raises(ValueError, match="national place"):
        export(tmp_path, document, referential="include")
    assert not (tmp_path / "export").exists()


@pytest.mark.parametrize("indicator,policy,expected", [
    ("poverty_rate", "include", "67674f2446e9c166a9331999a4ceec52853a03c82b7cf41becb102cd907416dc"),
    ("poverty_rate", "exclude", "6bfb29f38d6f40f664b8f3ea6b4af5a0ec25e635a432485233bea478d9bbcda9"),
    ("extreme_poverty_rate", "include", "195881fd17d2587d9b6beba8aeb9ce8590f3e292719f772f1d9d7038e543a8a4"),
    ("extreme_poverty_rate", "exclude", "807a3d59e6e2dfc20f062247c1e4dcdc7c013c880038eecedcbe507ddd147613"),
    ("public_water_network_population_rate", "include", "a78d3f5bdbd57e57787807307708565125b4731bc0a726e1e38dd953e4332b56"),
    ("public_water_network_population_rate", "exclude", "f30fc0c785c2a2588f83e85f699ebf086056b61002b26c87be4b6cdf544c0e49"),
])
def test_existing_synthetic_exports_remain_byte_identical(tmp_path, request, indicator, policy, expected):
    # Digests captured from the pre-profile exporter, covering every output file.
    import hashlib
    fixture = {"poverty_rate": "document", "extreme_poverty_rate": "extreme_document",
               "public_water_network_population_rate": "water_document"}[indicator]
    document = request.getfixturevalue(fixture)
    if indicator == "poverty_rate":
        add_place(document, {"id": "inei:lima-provincias", "label": "Lima provincias",
                             "version": "inei-poverty-2015-2024-reporting-areas",
                             "component_provinces": [{"ubigeo": f"15{i:02}"} for i in range(2, 11)]})
    output = export_datacommons(load(tmp_path, document), tmp_path / "export", indicator_id=indicator,
                                series="published", referential=policy)
    payload = b"".join(path.name.encode() + b"\0" + path.read_bytes() + b"\0" for path in sorted(output.iterdir()))
    assert hashlib.sha256(payload).hexdigest() == expected
