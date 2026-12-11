"""Check one local exporter directory against the pinned importer's JSON-LD output."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit


IMPORTER_REVISION = "6d320109242e1537d7736f444f0cea11ad195237"
CONTEXT = {"dcid": "https://datacommons.org/browser/"}
COLUMNS = {"dcid:observationAbout": "entity", "dcid:variableMeasured": "variable",
           "dcid:observationDate": "date", "dcid:value": "value",
           "dcid:unit": "unit", "dcid:measurementMethod": "measurementMethod"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _pairs(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key}.")
        result[key] = value
    return result


def read_json(path: Path) -> dict:
    def invalid(value: str) -> None:
        raise ValueError(f"Non-finite JSON number: {value}.")
    def finite_float(value: str) -> float:
        result = float(value)
        require(math.isfinite(result), "Non-finite JSON number from exponent overflow.")
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs,
                      parse_constant=invalid, parse_float=finite_float)


def _id(kind: str, value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    return f"peru_indicators/{kind}/" + hashlib.sha256(payload.encode()).hexdigest()


def number(value: object) -> Decimal:
    require(isinstance(value, (str, int, float)) and not isinstance(value, bool),
            "Observation value must be numeric.")
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Invalid observation number.") from error
    require(result.is_finite(), "Observation value must be finite.")
    return result


def reference(value: str) -> str:
    require(isinstance(value, str) and re.fullmatch(r"(?:dcid|dcs|schema):[A-Za-z0-9_./-]+", value) is not None,
            f"Unsupported MCF reference: {value!r}.")
    return "dcid:" + value.split(":", 1)[1]


def parse_mcf(text: str) -> dict:
    """Parse only the emitter's nodes, JSON string literals and reference lists."""
    nodes, current = {}, None
    # The emitter uses LF delimiters. Unicode separators inside quoted literals
    # are ordinary text, not additional MCF statements.
    for line in text.split("\n"):
        if not line.strip():
            continue
        require(": " in line, "Unsupported MCF line.")
        key, value = line.split(": ", 1)
        if key == "Node":
            node_id = reference(value)
            require(node_id not in nodes, f"Duplicate MCF node: {node_id}.")
            current = {"@id": node_id}
            nodes[node_id] = current
            continue
        require(current is not None and re.fullmatch(r"[A-Za-z0-9_./-]+", key) is not None,
                "Unsupported MCF property or property before Node.")
        field = "@type" if key == "typeOf" else "dcid:" + key
        require(field not in current, f"Duplicate MCF property: {key}.")
        if value.startswith('"'):
            parsed = json.loads(value)
            require(isinstance(parsed, str) and field != "@type", "Expected MCF string literal.")
        else:
            refs = [reference(item.strip()) for item in value.split(",")]
            require(len(refs) == len(set(refs)), "Duplicate MCF reference.")
            parsed = refs[0] if field == "@type" and len(refs) == 1 else [{"@id": ref} for ref in refs]
            if isinstance(parsed, list) and len(parsed) == 1:
                parsed = parsed[0]
        current[field] = parsed
    require(bool(nodes) and all("@type" in node for node in nodes.values()), "MCF nodes require types.")
    return nodes


def _canonical(value: object) -> object:
    if isinstance(value, dict):
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, list):
        items = [_canonical(item) for item in value]
        encoded = [json.dumps(item, sort_keys=True) for item in items]
        require(len(encoded) == len(set(encoded)), "Duplicate graph property value.")
        return sorted(items, key=lambda item: json.dumps(item, sort_keys=True))
    return value


def expected_observations(quality: dict) -> dict:
    require(quality["export_format"] == "datacommons-preprocessor-jsonld-v1"
            and quality["importer_revision"] == IMPORTER_REVISION and quality["unit"] == "Percent",
            "Unsupported export format, importer revision or unit.")
    require(quality["referential_policy"] in ("include", "exclude"), "Invalid referential policy.")
    provenance = quality["provenance"]
    require(len(provenance["indicators"]) == len(provenance["series"]) == 1,
            "Expected one selected indicator and series.")
    indicator, series = provenance["indicators"][0], provenance["series"][0]
    require(series["indicator_id"] == indicator["id"] and indicator["unit"] == "percent",
            "Selected indicator, series or percentage unit disagree.")
    places = {place["id"]: place["version"] for place in provenance["places"]}
    require(len(places) == len(provenance["places"]) and set(quality["place_mapping"]) == set(places)
            and len(set(quality["place_mapping"].values())) == len(places), "Place definitions or mappings disagree.")
    sources = {source["id"] for source in provenance["sources"]}
    require(sources == set(series["source_ids"]), "Selected series and provenance sources disagree.")
    expected, omissions, selected = {}, [], set()
    for row in quality["observations"]:
        require(row["indicator_id"] == indicator["id"] and row["series_id"] == series["id"]
                and row["unit"] == indicator["unit"] and row["source_id"] in sources
                and row["place_id"] in places and row["place_version"] == places[row["place_id"]]
                and type(row["year"]) is int, "Selected observation disagrees with indicator/series/place/source/unit/year.")
        require(row["status"] in ("observed", "referential", "missing", "suppressed"), "Invalid observation status.")
        if row["status"] in ("missing", "suppressed"):
            require(row["value"] is None and isinstance(row.get("note"), str) and bool(row["note"].strip()),
                    "Missing/suppressed observation requires null and a note.")
        else:
            require(isinstance(row["value"], (int, float)) and not isinstance(row["value"], bool)
                    and 0 <= number(row["value"]) <= 100, "Numeric observation requires a finite percentage.")
        identity = (row["place_id"], row["year"])
        require(identity not in selected, "Duplicate selected observation.")
        selected.add(identity)
        reason = row["status"] if row["value"] is None else (
            "referential_excluded" if row["status"] == "referential" and quality["referential_policy"] == "exclude" else None)
        if reason:
            omissions.append({"reason": reason, "observation": row})
            continue
        key = ("dcid:" + quality["place_mapping"][row["place_id"]], str(row["year"]))
        require(key not in expected, "Duplicate mapped observation.")
        expected[key] = {
            "@type": "dcid:StatVarObservation", "dcid:observationAbout": {"@id": key[0]},
            "dcid:observationDate": key[1], "dcid:value": number(row["value"]),
            "dcid:variableMeasured": {"@id": "dcid:" + quality["statistical_variable"],
                                      "dcid:observationProperties": ["dcid:observationAbout"]},
            "dcid:unit": {"@id": "dcid:Percent"},
            "dcid:measurementMethod": {"@id": "dcid:" + quality["method_id"]},
            "dcid:provenance": {"@id": "dcid:" + quality["source_provenance_mapping"][row["source_id"]]},
        }
    require(bool(expected), "No exported observations.")
    counts = {"selected": len(selected), "exported": len(expected), "omitted": len(omissions),
              "omitted_by_reason": dict(Counter(item["reason"] for item in omissions))}
    require(quality["counts"] == counts and quality["omissions"] == omissions,
            "Quality counts or omissions disagree with selected observations.")
    return expected


def check_metadata(quality: dict, nodes: dict) -> None:
    provenance = quality["provenance"]
    digest = provenance["sha256"]
    require(re.fullmatch(r"[a-f0-9]{64}", digest) is not None, "Invalid dataset SHA-256.")
    require(len(provenance["series"]) == 1, "Expected one selected series.")
    series = provenance["series"][0]
    require(quality["method_id"] == _id("method", series), "Method identity differs from its definition.")
    method = nodes["dcid:" + quality["method_id"]]
    require(method["@type"] == "dcid:MeasurementMethodEnum" and method["dcid:description"] == series["method"]
            and method["dcid:name"] == f"{series['kind']}: {series['id']}",
            "Method metadata differs from quality.json.")
    sources = provenance["sources"]
    require(len({s["id"] for s in sources}) == len(sources)
            and set(quality["source_provenance_mapping"]) == {s["id"] for s in sources},
            "Source identities differ from quality.json.")
    for source in sources:
        require(re.fullmatch(r"[a-f0-9]{64}", source["sha256"]) is not None, "Invalid source SHA-256.")
        source_id = "dcid:" + _id("source", source)
        provenance_id = _id("provenance", {"dataset_sha256": digest, "series": series, "source": source})
        require(quality["source_provenance_mapping"][source["id"]] == provenance_id,
                "Source hash/definition or provenance identity changed.")
        node, source_node = nodes["dcid:" + provenance_id], nodes[source_id]
        require(node["dcid:source"] == {"@id": source_id} and node["dcid:url"] == source["url"]
                and source_node["dcid:url"] == source["url"]
                and source_node["dcid:name"] == source["publisher"]
                and node["@type"] == "dcid:Provenance" and source_node["@type"] == "dcid:Source",
                "Source/provenance metadata differs from quality.json.")
        require(node["dcid:name"] == f"{source['title']} — {provenance['release']} — {series['id']}",
                "Source title, dataset release or series name differs in provenance.")
        require(node["dcid:description"] == f"{source['attribution']} {source['locator']} "
                f"Dataset SHA-256: {digest}. See quality.json for uncertainty, qualification and exclusions.",
                "Attribution, source locator or dataset SHA-256 differs in provenance.")
    custom = quality.get("custom_statistical_variable")
    if custom:
        require(custom["dcid"] == quality["statistical_variable"]
                and custom["indicator_definition"] in provenance["indicators"], "Custom variable definition differs.")
        schema = parse_mcf(custom["schema_mcf"])
        require(all(node_id in nodes and nodes[node_id] == node for node_id, node in schema.items()),
                "Custom schema differs between quality.json and metadata.mcf.")
        variable = schema["dcid:" + custom["dcid"]]
        require(variable["@type"] == "dcid:StatisticalVariable", "Missing custom StatisticalVariable.")


def check_csv(export_dir: Path, quality: dict, expected: dict) -> None:
    config = read_json(export_dir / "config.json")
    require(set(config) == {"inputFiles"}, "Unsupported config fields.")
    seen, patterns = set(), set()
    for entry in config["inputFiles"]:
        pattern = entry["pattern"]
        require(pattern not in patterns, "Duplicate input pattern.")
        patterns.add(pattern)
        require(entry["provenance"] in {"dcid:" + p for p in quality["source_provenance_mapping"].values()},
                "Config provenance differs.")
        if pattern == "metadata.mcf":
            require(set(entry) == {"pattern", "provenance"}, "Unexpected metadata config.")
            continue
        require(re.fullmatch(r"observations-[1-9][0-9]*\.csv", pattern) is not None
                and set(entry) == {"pattern", "provenance", "columnMappings"}
                and entry.get("columnMappings") == COLUMNS, "Unsupported CSV pattern, options or column mapping.")
        with (export_dir / pattern).open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            require(reader.fieldnames == ["entity", "variable", "date", "value", "unit", "measurementMethod"],
                    "Unexpected CSV columns.")
            for row in reader:
                key = (row["entity"], row["date"])
                require(key in expected and key not in seen, "Extra or duplicate CSV observation.")
                seen.add(key)
                node = expected[key]
                require(set(row) == set(COLUMNS.values()) and number(row["value"]) == node["dcid:value"]
                        and all(row[column] == node[field]["@id"] for field, column in COLUMNS.items()
                                if column not in ("value", "date"))
                        and entry["provenance"] == node["dcid:provenance"]["@id"], "CSV observation differs from quality.json.")
    require("metadata.mcf" in patterns and seen == set(expected), "Missing CSV observation or metadata input.")
    require({p.name for p in export_dir.glob("*.csv")} == patterns - {"metadata.mcf"}, "Unexpected CSV file.")


def validate_export(export_dir: Path, output_dir: Path) -> dict:
    """Validate one export/run, preserving all files and making no network calls."""
    export_dir, output_dir = Path(export_dir), Path(output_dir)
    try:
        quality = read_json(export_dir / "quality.json")
        expected = expected_observations(quality)
        metadata = parse_mcf((export_dir / "metadata.mcf").read_text(encoding="utf-8"))
        check_metadata(quality, metadata)
        check_csv(export_dir, quality, expected)
        report = read_json(output_dir / "preprocessor_reports/ingestion_report.json")
        require(report["run"]["status"] == "SUCCESS" and report["errors"] == [], "Importer run failed or reported errors.")
        require(report["run"]["folderNames"] == [export_dir.name]
                and len(report["folders"]) == 1 and report["folders"][0]["folderName"] == export_dir.name,
                "Report must describe this export alone; use a fresh output directory.")
        folder = report["folders"][0]
        require(folder["summary"]["observations"] == len(expected)
                and all(p["errors"] == [] for p in folder["provenances"]), "Report counts or provenance errors differ.")
        by_provenance = Counter(node["dcid:provenance"]["@id"][5:] for node in expected.values())
        reports = folder["provenances"]
        require(len(reports) == len(by_provenance) and {p["id"] for p in reports} == set(by_provenance),
                "Report provenance identities are missing, duplicated or stale.")
        source_ids = {quality["source_provenance_mapping"][source["id"]]: _id("source", source)
                      for source in quality["provenance"]["sources"]}
        require(all(p["observations"] == by_provenance[p["id"]] and p["sourceId"] == source_ids[p["id"]]
                    for p in reports), "Report per-provenance counts or source IDs differ.")
        shards = sorted((output_dir / "jsonld").rglob("*.jsonld"))
        require(bool(shards), "No JSON-LD shards found.")
        require(len({p.relative_to(output_dir / "jsonld").parts[0] for p in shards}) == 1,
                "Multiple importer runs found; use a fresh output directory.")
        actual, observations, ids = {}, {}, set()
        for path in shards:
            shard = read_json(path)
            require(shard["@context"] == CONTEXT and isinstance(shard["@graph"], list), "Unsupported JSON-LD context/graph.")
            for node in shard["@graph"]:
                node_id = node["@id"]
                require(isinstance(node_id, str) and node_id.startswith("dcid:") and node_id not in ids,
                        "Duplicate or invalid JSON-LD node ID.")
                ids.add(node_id)
                if node["@type"] == "dcid:StatVarObservation":
                    key = (node["dcid:observationAbout"]["@id"], node["dcid:observationDate"])
                    require(key in expected and key not in observations, "Extra or duplicate output observation.")
                    normalized = {k: v for k, v in node.items() if k != "@id"}
                    normalized["dcid:value"] = number(normalized["dcid:value"])
                    require(normalized == expected[key], "Output observation value, unit, identity, method or provenance differs.")
                    observations[key] = node_id
                else:
                    actual[node_id] = node
        require(set(observations) == set(expected), "Missing output observations.")
        # These two group nodes and Source.domain are added by the pinned importer.
        groups = {
            "dcid:c/g/Root": {"@id": "dcid:c/g/Root", "@type": "dcid:StatVarGroup", "dcid:name": "Custom Variables",
                              "dcid:specializationOf": {"@id": "dcid:dc/g/Root"}},
            "dcid:dc/g/Root": {"@id": "dcid:dc/g/Root", "@type": "dcid:StatVarGroup", "dcid:name": "Data Commons Variables"},
        }
        for node_id, node in metadata.items():
            if node["@type"] == "dcid:Source":
                node["dcid:domain"] = urlsplit(node["dcid:url"]).netloc
        metadata.update(groups)
        require(set(actual) == set(metadata), "Missing or extra output metadata/schema nodes.")
        require(_canonical(actual) == _canonical(metadata), "Output metadata/schema properties differ from emitted MCF.")
        return {"status": "passed", "importer_revision_expected": IMPORTER_REVISION,
                "export": export_dir.name, "verified_observations": len(expected),
                "verified_metadata_nodes": len(metadata), "referential_policy": quality["referential_policy"],
                "dataset_sha256": quality["provenance"]["sha256"],
                "quality_sha256": hashlib.sha256((export_dir / "quality.json").read_bytes()).hexdigest()}
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        raise ValueError(f"Malformed export or importer output: missing/invalid {error}.") from error


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        print(json.dumps(validate_export(arguments.export_dir, arguments.output_dir), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Data Commons validation failed: {error}\n")


if __name__ == "__main__":
    main()
