"""Synthetic inputs and deliberately corrupted preprocessor output; no real data."""

from copy import deepcopy
import json
from pathlib import Path
import socket
import subprocess
import sys

import pytest

from peru_indicators import describe, load_dataset
from peru_indicators.exports import export_datacommons
from scripts.validate_datacommons import CONTEXT, _id, parse_mcf, validate_export


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def fixture(tmp_path, policy="include", custom=False, method="Invented method"):
    indicator = "extreme_poverty_rate" if custom else "poverty_rate"
    document = {
        "schema_version": 1, "id": "inei-monetary-poverty-2015-2024", "release": "synthetic",
        "indicators": [describe(indicator)],
        "places": [{"id": "pe", "label": "Perú", "version": "inei-2015-2024-national", "iso_alpha2": "PE"}],
        "sources": [{"id": "invented", "publisher": "Synthetic publisher", "title": "Invented",
                     "url": "https://example.invalid/source", "locator": "Synthetic only", "sha256": "a" * 64,
                     "attribution": "Not real statistics"}],
        "series": [{"id": "synthetic", "indicator_id": indicator, "source_ids": ["invented"],
                    "kind": "published", "method": method, "comparability_group": "synthetic"}],
        "observations": [
            {"indicator_id": indicator, "series_id": "synthetic", "place_id": "pe",
             "place_version": "inei-2015-2024-national", "year": year, "value": value,
             "unit": "percent", "status": status, "source_id": "invented", "note": "Invented test observation"}
            for year, value, status in [(2022, 0, "observed"), (2023, None, "suppressed"), (2024, 7.25, "referential")]
        ],
    }
    path = tmp_path / "synthetic.json"
    write(path, document)
    export = export_datacommons(load_dataset(path), tmp_path / "input/synthetic", indicator_id=indicator,
                               series="synthetic", referential=policy)
    quality = json.loads((export / "quality.json").read_text())
    # A synthetic rendition of the pinned importer's format. Real roundtrips
    # remain a separate explicit integration check documented for users.
    nodes = list(parse_mcf((export / "metadata.mcf").read_text()).values())
    for node in nodes:
        if node["@type"] == "dcid:Source":
            node["dcid:domain"] = "example.invalid"
    nodes += [
        {"@id": "dcid:c/g/Root", "@type": "dcid:StatVarGroup", "dcid:name": "Custom Variables",
         "dcid:specializationOf": {"@id": "dcid:dc/g/Root"}},
        {"@id": "dcid:dc/g/Root", "@type": "dcid:StatVarGroup", "dcid:name": "Data Commons Variables"},
    ]
    selected = [(2022, "0")] + ([(2024, "7.25")] if policy == "include" else [])
    for year, value in selected:
        nodes.append({
            "@id": f"dcid:synthetic-obs-{year}", "@type": "dcid:StatVarObservation",
            "dcid:observationAbout": {"@id": "dcid:country/PER"}, "dcid:observationDate": str(year),
            "dcid:value": value, "dcid:unit": {"@id": "dcid:Percent"},
            "dcid:variableMeasured": {"@id": "dcid:" + quality["statistical_variable"],
                                      "dcid:observationProperties": ["dcid:observationAbout"]},
            "dcid:measurementMethod": {"@id": "dcid:" + quality["method_id"]},
            "dcid:provenance": {"@id": "dcid:" + quality["source_provenance_mapping"]["invented"]},
        })
    output = tmp_path / "output"
    write(output / "jsonld/synthetic_run/provenance/graph.jsonld", {"@context": CONTEXT, "@graph": nodes})
    write(output / "preprocessor_reports/ingestion_report.json", {
        "run": {"status": "SUCCESS", "folderNames": ["synthetic"]}, "errors": [],
        "folders": [{"folderName": "synthetic", "summary": {"observations": len(selected)},
                     "provenances": [{"errors": [], "id": quality["source_provenance_mapping"]["invented"],
                                      "sourceId": _id("source", quality["provenance"]["sources"][0]),
                                      "observations": len(selected)}]}],
    })
    return export, output


def change_json(path, change):
    value = json.loads(path.read_text())
    change(value)
    write(path, value)


def shard(output):
    return next((output / "jsonld").rglob("*.jsonld"))


@pytest.mark.parametrize("policy,count", [("include", 2), ("exclude", 1)])
@pytest.mark.parametrize("custom", [False, True])
def test_valid_roundtrip_is_offline_and_preserves_inputs(tmp_path, monkeypatch, policy, count, custom):
    export, output = fixture(tmp_path, policy, custom)
    before = {p: p.read_bytes() for root in (export, output) for p in root.rglob("*") if p.is_file()}
    monkeypatch.setattr(socket, "socket", lambda *args, **kwargs: pytest.fail("network access"))
    result = validate_export(export, output)
    assert result["verified_observations"] == count
    assert all(path.read_bytes() == value for path, value in before.items())


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029"])
def test_interior_unicode_separators_remain_literal_text(tmp_path, separator):
    text = f"Invented{separator}method"
    parsed = parse_mcf(f'Node: dcid:synthetic\ntypeOf: schema:Thing\nname: "{text}"\n')
    assert parsed["dcid:synthetic"]["dcid:name"] == text
    export, output = fixture(tmp_path, method=text)
    assert validate_export(export, output)["verified_observations"] == 2


@pytest.mark.parametrize("field,value", [
    ("dcid:value", "1"), ("dcid:value", "NaN"), ("dcid:value", "Infinity"),
    ("dcid:observationDate", "1999"), ("dcid:observationAbout", {"@id": "dcid:country/OTHER"}),
    ("dcid:unit", {"@id": "dcid:Count"}), ("dcid:variableMeasured", {"@id": "dcid:wrong"}),
    ("dcid:measurementMethod", {"@id": "dcid:wrong"}), ("dcid:provenance", {"@id": "dcid:wrong"}),
])
def test_corrupt_observation_rejected(tmp_path, field, value):
    export, output = fixture(tmp_path)
    change_json(shard(output), lambda data: data["@graph"][-1].update({field: value}))
    with pytest.raises(ValueError):
        validate_export(export, output)


@pytest.mark.parametrize("mutation", ["duplicate_id", "duplicate_key", "missing", "extra", "extra_node", "missing_node", "stale_run"])
def test_missing_extra_and_duplicate_output_rejected(tmp_path, mutation):
    export, output = fixture(tmp_path)
    path = shard(output)
    data = json.loads(path.read_text())
    if mutation == "stale_run":
        write(output / "jsonld/old_run/provenance/graph.jsonld", data)
    else:
        if mutation in ("duplicate_id", "duplicate_key", "extra"):
            node = deepcopy(data["@graph"][-1])
            if mutation != "duplicate_id":
                node["@id"] = "dcid:new-observation"
            if mutation == "extra":
                node["dcid:observationDate"] = "2000"
            data["@graph"].append(node)
        elif mutation == "missing":
            data["@graph"].pop()
        elif mutation == "missing_node":
            data["@graph"].pop(0)
        else:
            data["@graph"].append({"@id": "dcid:unexpected", "@type": "dcid:Place"})
        write(path, data)
    with pytest.raises(ValueError):
        validate_export(export, output)


@pytest.mark.parametrize("mutation", ["failure", "errors", "provenance_errors", "wrong_export", "count",
                                      "provenance_id", "source_id", "provenance_count", "missing_provenance", "duplicate_provenance"])
def test_report_must_match_successful_single_import(tmp_path, mutation):
    export, output = fixture(tmp_path)
    def alter(data):
        if mutation == "failure": data["run"]["status"] = "FAILED"
        elif mutation == "errors": data["errors"] = ["bad"]
        elif mutation == "provenance_errors": data["folders"][0]["provenances"][0]["errors"] = ["bad"]
        elif mutation == "wrong_export": data["run"]["folderNames"] = ["other"]
        elif mutation == "provenance_id": data["folders"][0]["provenances"][0]["id"] = "stale/provenance"
        elif mutation == "source_id": data["folders"][0]["provenances"][0]["sourceId"] = "stale/source"
        elif mutation == "provenance_count": data["folders"][0]["provenances"][0]["observations"] = 99
        elif mutation == "missing_provenance": data["folders"][0]["provenances"] = []
        elif mutation == "duplicate_provenance": data["folders"][0]["provenances"] *= 2
        else: data["folders"][0]["summary"]["observations"] = 99
    change_json(output / "preprocessor_reports/ingestion_report.json", alter)
    with pytest.raises(ValueError): validate_export(export, output)


@pytest.mark.parametrize("mutation", ["source_hash", "dataset_hash", "method", "omissions", "custom", "counts", "release"])
def test_quality_mutations_are_bound_to_export_metadata(tmp_path, mutation):
    export, output = fixture(tmp_path, custom=True)
    def alter(data):
        if mutation == "source_hash": data["provenance"]["sources"][0]["sha256"] = "b" * 64
        elif mutation == "dataset_hash": data["provenance"]["sha256"] = "b" * 64
        elif mutation == "method": data["provenance"]["series"][0]["method"] = "Wrong method"
        elif mutation == "omissions": data["omissions"] = []
        elif mutation == "counts": data["counts"]["exported"] = 99
        elif mutation == "release": data["provenance"]["release"] = "other-release"
        else: data["custom_statistical_variable"]["schema_mcf"] = data["custom_statistical_variable"]["schema_mcf"].replace("schema:Person", "schema:Household")
    change_json(export / "quality.json", alter)
    with pytest.raises(ValueError): validate_export(export, output)


def test_custom_schema_properties_and_source_metadata_must_survive(tmp_path):
    export, output = fixture(tmp_path, custom=True)
    change_json(shard(output), lambda data: next(n for n in data["@graph"] if n["@type"] == "dcid:StatisticalVariable").update({"dcid:measurementDenominator": {"@id": "dcid:Count_Household"}}))
    with pytest.raises(ValueError, match="properties differ"):
        validate_export(export, output)


def test_reference_membership_requires_exact_members_but_not_order(tmp_path):
    export, output = fixture(tmp_path)
    path = export / "metadata.mcf"
    node_id = list(parse_mcf(path.read_text()))[-1]
    path.write_text(path.read_text().rstrip() + "\ncomponentProvince: dcid:synthetic/a, dcid:synthetic/b\n")
    def add_members(data):
        node = next(node for node in data["@graph"] if node["@id"] == node_id)
        node["dcid:componentProvince"] = [{"@id": "dcid:synthetic/b"}, {"@id": "dcid:synthetic/a"}]
    change_json(shard(output), add_members)
    assert validate_export(export, output)["status"] == "passed"
    def wrong_member(data):
        node = next(node for node in data["@graph"] if node["@id"] == node_id)
        node["dcid:componentProvince"][0] = {"@id": "dcid:synthetic/c"}
    change_json(shard(output), wrong_member)
    with pytest.raises(ValueError, match="properties differ"):
        validate_export(export, output)


def test_csv_mismatch_and_unsafe_config_rejected(tmp_path):
    export, output = fixture(tmp_path)
    csv_path = export / "observations-1.csv"
    csv_path.write_text(csv_path.read_text().replace("7.25", "8.25"))
    with pytest.raises(ValueError, match="CSV observation"):
        validate_export(export, output)
    change_json(export / "config.json", lambda data: data["inputFiles"][0].update(pattern="../outside.csv"))
    with pytest.raises(ValueError, match="pattern"):
        validate_export(export, output)


@pytest.mark.parametrize("root", [False, True])
def test_unknown_config_options_rejected(tmp_path, root):
    export, output = fixture(tmp_path)
    def alter(data):
        target = data if root else data["inputFiles"][0]
        target["importType"] = "entities"
    change_json(export / "config.json", alter)
    with pytest.raises(ValueError, match="config|options"):
        validate_export(export, output)


@pytest.mark.parametrize("field,value", [
    ("indicator_id", "unknown"), ("series_id", "unknown"), ("unit", "count"),
    ("status", "suppressed"), ("status", "unknown"), ("place_version", "wrong"),
    ("source_id", "unknown"), ("year", True), ("year", "2022"), ("value", None),
])
def test_selected_rows_must_match_provenance(tmp_path, field, value):
    export, output = fixture(tmp_path)
    change_json(export / "quality.json", lambda data: data["observations"][0].update({field: value}))
    with pytest.raises(ValueError): validate_export(export, output)


def test_nonfinite_json_in_unused_report_field_rejected(tmp_path):
    export, output = fixture(tmp_path)
    path = output / "preprocessor_reports/ingestion_report.json"
    path.write_text(path.read_text().replace('"errors": []', '"ignored": 1e400, "errors": []', 1))
    with pytest.raises(ValueError, match="exponent overflow"):
        validate_export(export, output)


def test_mcf_parser_checks_exact_reference_members_and_escaped_literals():
    nodes = parse_mcf('Node: dcid:example\ntypeOf: schema:Place\nname: "Quoted \\"name\\""\nmember: dcid:a, dcid:b\n')
    assert nodes == {"dcid:example": {"@id": "dcid:example", "@type": "dcid:Place", "dcid:name": 'Quoted "name"',
                                       "dcid:member": [{"@id": "dcid:a"}, {"@id": "dcid:b"}]}}
    with pytest.raises(ValueError, match="Duplicate MCF"):
        parse_mcf("Node: dcid:a\ntypeOf: schema:Place\nNode: dcid:a\n")


def test_json_duplicate_keys_and_missing_shards_rejected(tmp_path):
    export, output = fixture(tmp_path)
    path = shard(output)
    path.write_text('{"@graph": [], "@graph": []}')
    with pytest.raises(ValueError, match="Duplicate JSON"):
        validate_export(export, output)
    path.unlink()
    with pytest.raises(ValueError, match="No JSON-LD"):
        validate_export(export, output)


def test_cli_validation_remains_active_with_python_optimized(tmp_path):
    export, output = fixture(tmp_path)
    change_json(shard(output), lambda data: data["@graph"][-1].update({"dcid:value": "123"}))
    script = Path(__file__).resolve().parents[1] / "scripts/validate_datacommons.py"
    result = subprocess.run([sys.executable, "-O", str(script), "--export-dir", str(export), "--output-dir", str(output)],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert "Data Commons validation failed" in result.stderr
