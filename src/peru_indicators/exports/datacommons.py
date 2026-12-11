"""Bounded INEI indicator export for the pinned Data Commons preprocessor.

This writes local files only. It neither imports nor publishes to Data Commons.
"""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

from peru_indicators.catalog import describe
from peru_indicators.datasets import Dataset


IMPORTER_REVISION = "6d320109242e1537d7736f444f0cea11ad195237"
STATISTICAL_VARIABLE = "sdg/SI_POV_NAHC"
_EXTREME_VARIABLE = (
    "peru_indicators/Count_Person_BelowINEIExtremeMonetaryPovertyLine_AsAFractionOf_Count_Person"
)
_EXTREME_STATUS = "peru_indicators/BelowINEIExtremeMonetaryPovertyLine"
_POVERTY_STATUS = "peru_indicators/ineiMonetaryPovertyStatus"
_POVERTY_ENUM = "peru_indicators/INEIMonetaryPovertyStatusEnum"
_WATER_POPULATION = "peru_indicators/ENAPRESUsualHouseholdResident"
_WATER_DENOMINATOR = "peru_indicators/Count_ENAPRESUsualHouseholdResident"
_WATER_ENUM = "peru_indicators/ENAPRESMainWaterSourceEnum"
_WATER_SOURCE = "peru_indicators/PublicWaterNetwork"
_WATER_PROPERTY = "peru_indicators/enapresMainWaterSource"
_WATER_VARIABLE = (
    "peru_indicators/Count_ENAPRESUsualHouseholdResident_PublicWaterNetwork"
    "_AsAFractionOf_Count_ENAPRESUsualHouseholdResident"
)
_AREA_VERSION = "inei-poverty-2015-2024-reporting-areas"
_NINE_PROVINCES = {
    "1502": "Q1422596", "1503": "Q1422587", "1504": "Q1422611",
    "1505": "Q1431156", "1506": "Q1422606", "1507": "Q1367991",
    "1508": "Q1433001", "1509": "Q1422624", "1510": "Q1422601",
}
_LIMA_PROVINCIAS = "peru_indicators/place/LimaProvincias_2015_2024"
# These profiles describe reviewed editions, not a naming convention to infer.
# Geography/version gates remain independent even when boundaries coincide.
_EDITION_PROFILES = {
    "inei-monetary-poverty-2015-2024": {
        "indicators": ("poverty_rate", "extreme_poverty_rate"), "years": range(2022, 2025),
        "national_versions": (_AREA_VERSION, "inei-2015-2024-national"),
        "regional_version": _AREA_VERSION, "lima_entity": _LIMA_PROVINCIAS,
        "lima_label": "Lima (nueve provincias, INEI 2015–2024)",
    },
    "inei-monetary-poverty-2016-2025": {
        "indicators": ("poverty_rate", "extreme_poverty_rate"), "years": range(2016, 2026),
        "national_versions": ("inei-poverty-2016-2025-reporting-areas",),
        "regional_version": "inei-poverty-2016-2025-reporting-areas",
        "lima_entity": "peru_indicators/place/LimaProvincias_2016_2025",
        "lima_label": "Lima (nueve provincias, INEI 2016–2025)",
    },
    "inei-basic-services-2024": {
        "indicators": ("public_water_network_population_rate",), "years": range(2022, 2025),
        "national_versions": ("inei-enapres-2024-national",),
        "regional_version": None, "lima_entity": None, "lima_label": None,
    },
}
# Reviewed against the public Data Commons graph on 2026-12-10. Deliberately
# omit 15: the report separates Lima Province and the other nine provinces.
_DEPARTMENTS = {
    "01": "Q201162", "02": "Q205089", "03": "Q208185", "04": "Q205068",
    "05": "Q205112", "06": "Q205078", "07": "Q2071352", "08": "Q205057",
    "09": "Q505220", "10": "Q215221", "11": "Q208186", "12": "Q207973",
    "13": "Q205126", "14": "Q210061", "16": "Q200938", "17": "Q210896",
    "18": "Q208182", "19": "Q211208", "20": "Q208183", "21": "Q205104",
    "22": "Q211793", "23": "Q207413", "24": "Q209597", "25": "Q207424",
}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def _id(kind: str, value: object) -> str:
    digest = hashlib.sha256(_json(value).encode("utf-8")).hexdigest()
    return f"peru_indicators/{kind}/{digest}"


def _node(dcid: str, fields: dict[str, str]) -> str:
    return "\n".join([f"Node: dcid:{dcid}", *(f"{k}: {v}" for k, v in fields.items())]) + "\n\n"


def _literal(value: object) -> str:
    text = str(value)
    # The pinned preprocessor reads CSV-style quotes, not JSON escapes, then
    # strips whitespace and interprets reference prefixes even inside quotes.
    # Reject lossy literals before any output is created; never rewrite metadata.
    _require(not any(ord(char) < 32 or char in '"\\' for char in text),
             "The pinned Data Commons importer cannot preserve MCF metadata "
             "containing double quotes, backslashes or U+0000–U+001F controls")
    _require(text == text.strip(),
             "The pinned Data Commons importer cannot preserve MCF metadata "
             "with leading or trailing whitespace")
    _require(not text.startswith(("dcid:", "dcs:", "schema:", "l:")),
             "The pinned Data Commons importer treats MCF metadata beginning "
             "dcid:, dcs:, schema: or l: as references instead of text")
    return json.dumps(text, ensure_ascii=False)


def _extreme_schema(indicator: dict) -> str:
    """Define the food-basket threshold without borrowing US/PPP poverty terms."""
    description = indicator["definition"]["en"] + (
        " Not an international PPP poverty line or a food-insecurity measure."
    )
    return "".join([
        _node(_POVERTY_ENUM, {
            "typeOf": "schema:Class", "subClassOf": "schema:Enumeration",
            "name": _literal("INEI monetary poverty status"),
        }),
        _node(_EXTREME_STATUS, {
            "typeOf": f"dcid:{_POVERTY_ENUM}",
            "name": _literal("Below INEI extreme monetary poverty line"),
            "description": _literal("Person in a household whose monthly per-capita expenditure "
                                    "is below the cost of INEI's basic food basket."),
        }),
        _node(_POVERTY_STATUS, {
            "typeOf": "schema:Property", "name": _literal("INEI monetary poverty status"),
            "domainIncludes": "schema:Person", "rangeIncludes": f"dcid:{_POVERTY_ENUM}",
        }),
        _node(_EXTREME_VARIABLE, {
            "typeOf": "dcs:StatisticalVariable",
            "name": _literal("INEI extreme monetary poverty rate (percent of persons)"),
            "description": _literal(description), "populationType": "schema:Person",
            "measuredProperty": "dcs:count", "statType": "dcs:measuredValue",
            "measurementDenominator": "dcid:Count_Person",
            "constraintProperties": f"dcid:{_POVERTY_STATUS}",
            _POVERTY_STATUS: f"dcid:{_EXTREME_STATUS}",
        }),
    ])


def _water_schema(indicator: dict) -> str:
    """Keep the survey's resident denominator distinct from generic population."""
    return "".join([
        _node(_WATER_POPULATION, {
            "typeOf": "schema:Class", "subClassOf": "schema:Person",
            "name": _literal("ENAPRES usual household resident"),
            "description": _literal("Person who is a household member and has not been absent "
                                    "for six months or more, or is not a household member but "
                                    "has been present for six months or more. ENAPRES 2024 "
                                    "indicator 594, methodology page 267."),
        }),
        _node(_WATER_DENOMINATOR, {
            "typeOf": "dcs:StatisticalVariable",
            "name": _literal("Number of ENAPRES usual household residents"),
            "description": _literal("Denominator population for ENAPRES indicator 594. "
                                    "Defined for the proportion's meaning; no denominator "
                                    "count observations are supplied by this export."),
            "populationType": f"dcid:{_WATER_POPULATION}",
            "measuredProperty": "dcs:count", "statType": "dcs:measuredValue",
        }),
        _node(_WATER_ENUM, {
            "typeOf": "schema:Class", "subClassOf": "schema:Enumeration",
            "name": _literal("ENAPRES main household water source"),
        }),
        _node(_WATER_SOURCE, {
            "typeOf": f"dcid:{_WATER_ENUM}", "name": _literal("Public water network"),
            "description": _literal("Main household water source is a public network inside "
                                    "the dwelling, outside the dwelling but inside the building, "
                                    "or a public standpipe (ENAPRES question 135 codes 1, 2 or 3). "
                                    "Includes treated or untreated water; implies neither safe "
                                    "drinking water nor continuous availability."),
        }),
        _node(_WATER_PROPERTY, {
            "typeOf": "schema:Property", "name": _literal("ENAPRES main household water source"),
            "description": _literal("Main water source of the usual resident's household."),
            "domainIncludes": f"dcid:{_WATER_POPULATION}", "rangeIncludes": f"dcid:{_WATER_ENUM}",
        }),
        _node(_WATER_VARIABLE, {
            "typeOf": "dcs:StatisticalVariable",
            "name": _literal("ENAPRES usual residents with public water network access (percent)"),
            "description": _literal(indicator["definition"]["en"] +
                                    " Includes treated or untreated water; does not establish "
                                    "water safety, collection time or continuous supply."),
            "populationType": f"dcid:{_WATER_POPULATION}",
            "measuredProperty": "dcs:count", "statType": "dcs:measuredValue",
            "measurementDenominator": f"dcid:{_WATER_DENOMINATOR}",
            "constraintProperties": f"dcid:{_WATER_PROPERTY}",
            _WATER_PROPERTY: f"dcid:{_WATER_SOURCE}",
        }),
    ])


def _place(place: dict, profile: dict) -> str:
    place_id, version = place["id"], place["version"]
    if place_id == "pe":
        _require(version in profile["national_versions"]
                 and place.get("iso_alpha2") == "PE", "Unsupported national place definition.")
        return "country/PER"
    _require(version == profile["regional_version"], f"Unsupported place version: {place_id}/{version}.")
    if place_id in _DEPARTMENTS:
        _require(place.get("ubigeo_department") == place_id,
                 f"Place {place_id} must identify its complete UBIGEO department.")
        return f"wikidataId/{_DEPARTMENTS[place_id]}"
    if place_id == "inei:lima-metropolitana":
        _require(place.get("equivalent_ubigeo_province") == "1501",
                 "Lima Metropolitana must be Lima province (1501), excluding Callao.")
        return "wikidataId/Q579240"
    if place_id == "inei:lima-provincias":
        members = place.get("component_provinces", [])
        _require(isinstance(members, list) and len(members) == 9
                 and all(isinstance(p, dict) and isinstance(p.get("ubigeo"), str) for p in members)
                 and {p["ubigeo"] for p in members} == set(_NINE_PROVINCES),
                 "Lima provincias requires exactly provinces 1502 through 1510.")
        return profile["lima_entity"]
    raise ValueError(f"No reviewed Data Commons mapping for place {place_id!r}.")


def _metadata(provenance: dict, mapping: dict, method_id: str, sources: dict, prov_ids: dict, profile: dict) -> str:
    series = provenance["series"][0]
    text = _node(method_id, {
        "typeOf": "dcs:MeasurementMethodEnum",
        "name": _literal(f"{series['kind']}: {series['id']}"),
        "description": _literal(series["method"]),
    })
    for source_id, source in sources.items():
        source_dcid = _id("source", source)
        text += _node(source_dcid, {
            "typeOf": "dcs:Source", "name": _literal(source["publisher"]),
            "url": _literal(source["url"]),
        })
        text += _node(prov_ids[source_id], {
            "typeOf": "dcs:Provenance", "source": f"dcid:{source_dcid}",
            "name": _literal(f"{source['title']} — {provenance['release']} — {series['id']}"),
            "url": _literal(source["url"]),
            "description": _literal(f"{source['attribution']} {source['locator']} "
                                    f"Dataset SHA-256: {provenance['sha256']}. "
                                    "See quality.json for uncertainty, qualification and exclusions."),
        })
    if profile["lima_entity"] in mapping.values():
        text += _node("peru_indicators/componentProvince", {
            "typeOf": "schema:Property", "name": _literal("Component province"),
            "domainIncludes": "schema:Place", "rangeIncludes": "schema:Place",
        })
        text += _node(profile["lima_entity"], {
            "typeOf": "schema:Place", "name": _literal(profile["lima_label"]),
            "containedInPlace": "dcid:country/PER",
            "description": _literal("INEI reporting area: Barranca, Cajatambo, Canta, Cañete, "
                                    "Huaral, Huarochirí, Huaura, Oyón and Yauyos. "
                                    "Excludes Lima province and Callao. Cuadro III.1 footnote 2."),
            "peru_indicators/componentProvince": ", ".join(
                f"dcid:wikidataId/{qid}" for qid in _NINE_PROVINCES.values()),
        })
    return text


def export_datacommons(
    dataset: Dataset, dest: str | Path, *, indicator_id: str,
    series: str, referential: str,
) -> Path:
    """Write one selected INEI series to a new local import directory.

    ``referential`` must explicitly be ``"exclude"`` or ``"include"``. Quality
    fields, original rows and omission reasons always remain in quality.json;
    Data Commons charts do not automatically display those fields. Null rows
    are omitted from numeric CSVs, never converted to zero. No network calls.

    Supports reviewed total poverty, national extreme poverty and national
    public-water-network access within explicit edition profiles. Refuses an existing
    destination. Returns the new
    directory, for the pinned official JSON-LD preprocessor, not legacy SQLite.
    """
    if not isinstance(dataset, Dataset):
        raise TypeError("dataset must be loaded with load_dataset().")
    _require(referential in ("exclude", "include"), "Choose referential='exclude' or 'include'.")
    _require(isinstance(series, str) and bool(series.strip()), "Choose one explicit series ID.")
    water = indicator_id == "public_water_network_population_rate"
    profile = _EDITION_PROFILES.get(dataset.id)
    _require(profile is not None and indicator_id in profile["indicators"],
             "Only the reviewed INEI dataset/indicator edition profiles are supported.")
    _require(isinstance(dataset.sha256, str) and re.fullmatch(r"[0-9a-f]{64}", dataset.sha256) is not None,
             "Dataset must have a valid original byte checksum.")
    result = dataset.get(indicator_id, series=series)
    provenance = result.provenance
    indicator = provenance["indicators"][0]
    expected = describe(indicator_id)
    _require(all(indicator.get(k) == expected[k] for k in ("definition", "unit", "population", "frequency")),
             "Indicator semantics differ from the reviewed INEI definition.")
    rows = result.rows()
    _require(all(row["year"] in profile["years"] for row in rows),
             f"Only reviewed years {profile['years'].start}–{profile['years'].stop - 1} are supported for this edition.")
    extreme = indicator_id == "extreme_poverty_rate"
    if extreme:
        _require(all(place["id"] == "pe" for place in provenance["places"]),
                 "Only national extreme-poverty observations have a reviewed mapping.")
    if water:
        _require(all(place["id"] == "pe" for place in provenance["places"]),
                 "Only national public-water-network observations have a reviewed mapping.")
    variable = _WATER_VARIABLE if water else (_EXTREME_VARIABLE if extreme else STATISTICAL_VARIABLE)
    mapping = {place["id"]: _place(place, profile) for place in provenance["places"]}
    _require(len(set(mapping.values())) == len(mapping), "Different places map to the same Data Commons entity.")
    method_id = _id("method", provenance["series"][0])
    sources = {s["id"]: s for s in provenance["sources"]}
    prov_ids = {source_id: _id("provenance", {
        "dataset_sha256": dataset.sha256, "series": provenance["series"][0], "source": source,
    }) for source_id, source in sources.items()}
    exported, omissions = [], []
    for row in rows:
        reason = row["status"] if row["value"] is None else (
            "referential_excluded" if row["status"] == "referential" and referential == "exclude" else None)
        if reason:
            omissions.append({"reason": reason, "observation": row})
        else:
            exported.append(row)
    _require(bool(exported), "No numeric observations remain under the selected export policy.")

    files = {}
    config = {"inputFiles": []}
    for index, source_id in enumerate(sorted({r["source_id"] for r in exported})):
        filename = f"observations-{index + 1}.csv"
        files[filename] = [r for r in exported if r["source_id"] == source_id]
        config["inputFiles"].append({
            "pattern": filename, "provenance": f"dcid:{prov_ids[source_id]}",
            "columnMappings": {
                "dcid:observationAbout": "entity", "dcid:variableMeasured": "variable",
                "dcid:observationDate": "date", "dcid:value": "value",
                "dcid:unit": "unit", "dcid:measurementMethod": "measurementMethod",
            },
        })
    config["inputFiles"].append({
        "pattern": "metadata.mcf", "provenance": f"dcid:{prov_ids[exported[0]['source_id']]}",
    })
    quality = {
        "export_format": "datacommons-preprocessor-jsonld-v1", "importer_revision": IMPORTER_REVISION,
        "statistical_variable": variable, "unit": "Percent", "method_id": method_id,
        "referential_policy": referential, "provenance": provenance,
        "place_mapping": mapping, "source_provenance_mapping": prov_ids,
        "counts": {"selected": len(rows), "exported": len(exported), "omitted": len(omissions),
                   "omitted_by_reason": dict(Counter(o["reason"] for o in omissions))},
        "observations": rows, "omissions": omissions,
        "notice": "Quality metadata is not automatically shown by Data Commons. Missing precision "
                  "is unknown; observed does not establish adequate precision. Preserve this file.",
    }
    metadata = _metadata(provenance, mapping, method_id, sources, prov_ids, profile)
    if extreme or water:
        schema = _water_schema(indicator) if water else _extreme_schema(indicator)
        metadata += schema
        quality["custom_statistical_variable"] = {
            "dcid": variable, "indicator_definition": indicator, "schema_mcf": schema,
            "notice": "Project-defined mapping; not an existing or approved base Data Commons variable.",
        }
    target = Path(dest)
    target.mkdir(parents=True, exist_ok=False)
    written = []
    try:
        for filename, observations in files.items():
            path = target / filename
            with path.open("x", encoding="utf-8", newline="") as stream:
                written.append(path)
                writer = csv.writer(stream)
                writer.writerow(("entity", "variable", "date", "value", "unit", "measurementMethod"))
                for row in observations:
                    writer.writerow((f"dcid:{mapping[row['place_id']]}", f"dcid:{variable}",
                                     row["year"], row["value"], "dcid:Percent", f"dcid:{method_id}"))
        for filename, content in (("metadata.mcf", metadata), ("config.json", _json(config) + "\n"),
                                  ("quality.json", _json(quality) + "\n")):
            path = target / filename
            with path.open("x", encoding="utf-8") as stream:
                written.append(path)
                stream.write(content)
    except BaseException:
        for path in reversed(written):
            path.unlink(missing_ok=True)
        target.rmdir()
        raise
    return target
