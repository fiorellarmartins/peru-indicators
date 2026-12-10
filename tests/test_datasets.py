"""Synthetic local datasets exercise the contract; no real statistics are bundled."""

from copy import deepcopy
import hashlib
import json
import socket

import pytest

from peru_indicators.datasets import load_dataset


@pytest.fixture
def document():
    """Deliberately invented values and geography, never a statistical source."""
    base = {"indicator_id": "synthetic_rate", "series_id": "published",
            "place_version": "synthetic-v1", "unit": "percent", "source_id": "fixture"}
    return {
        "schema_version": 1, "id": "synthetic-only", "release": "test-v1",
        "notes": ["Synthetic demonstration, not official statistics."],
        "indicators": [{"id": "synthetic_rate", "label": {"es": "Ejemplo", "en": "Example"},
                        "definition": {"es": "Datos inventados", "en": "Invented values"},
                        "unit": "percent", "population": "synthetic persons", "frequency": "annual"}],
        "places": [{"id": p, "label": f"Invented place {p}", "version": "synthetic-v1"} for p in ("A", "B")],
        "sources": [{"id": "fixture", "publisher": "Test suite", "title": "Synthetic example",
                     "url": "https://example.invalid/not-a-real-source", "locator": "Generated fixture",
                     "sha256": "0" * 64, "attribution": "Invented test data", "extra": {"flag": True}}],
        "series": [{"id": "published", "indicator_id": "synthetic_rate", "source_ids": ["fixture"],
                    "kind": "published", "method": "Invented values", "comparability_group": "synthetic"}],
        "observations": [
            {**base, "place_id": "B", "year": 2023, "value": 20, "status": "referential",
             "ci_lower": 10, "ci_upper": 30, "confidence_level": 0.95, "cv_percent": 5},
            {**base, "place_id": "A", "year": 2024, "value": None, "status": "suppressed", "note": "Synthetic suppression"},
            {**base, "place_id": "A", "year": 2023, "value": 0, "status": "observed", "extra": {"flags": ["synthetic"]}},
        ],
    }


def write_dataset(tmp_path, document):
    path = tmp_path / "synthetic.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_load_and_query_offline_preserves_zero_null_and_absence(tmp_path, document, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("Local datasets must not access the network")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    path = write_dataset(tmp_path, document)
    dataset = load_dataset(path)
    assert dataset.id == "synthetic-only"
    assert dataset.release == "test-v1"
    assert dataset.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    result = dataset.get("synthetic_rate", places=["B", "A"], years=[2024, 2023])
    assert [(r["place_id"], r["year"], r["value"]) for r in result.rows()] == [
        ("A", 2023, 0), ("A", 2024, None), ("B", 2023, 20)]
    assert result.missing == [{"place_id": "B", "year": 2024}]
    assert result.release == dataset.release
    assert result.provenance["sha256"] == dataset.sha256
    assert result.provenance["sources"][0]["locator"] == "Generated fixture"
    assert result.provenance["notes"] == document["notes"]
    assert dataset.get("synthetic_rate", places=["A"], years=[2024]).missing == []
    partial = dataset.get("synthetic_rate", places=["A", "B"], years=[2024])
    assert partial.missing == [{"place_id": "B", "year": 2024}]
    assert partial.provenance["places"] == document["places"]


def test_records_and_provenance_are_independent(tmp_path, document):
    dataset = load_dataset(write_dataset(tmp_path, document))
    result = dataset.get("synthetic_rate")
    result.rows()[0]["extra"]["flags"].append("changed")
    result.missing.append({"place_id": "C", "year": 2023})
    result.provenance["sources"][0]["extra"]["flag"] = False
    result.provenance["notes"].clear()
    dataset.indicators[0]["label"]["es"] = "Changed"
    dataset.sources[0]["extra"]["flag"] = False
    dataset.series[0]["source_ids"].clear()
    dataset.places[0]["label"] = "Changed"
    assert result.rows()[0]["extra"]["flags"] == ["synthetic"]
    assert result.provenance["sources"][0]["extra"]["flag"] is True
    assert result.provenance["notes"] == document["notes"]
    assert dataset.indicators[0]["label"]["es"] == "Ejemplo"
    assert dataset.sources[0]["extra"]["flag"] is True
    assert dataset.series[0]["source_ids"] == ["fixture"]
    assert dataset.places[0]["label"] == "Invented place A"
    assert dataset.get("synthetic_rate").rows() == result.rows()


def test_metadata_and_query_preserve_reproduction_context_defensively(tmp_path, document):
    document.update(
        status="preview", source_edition="Synthetic edition",
        generation={"recipe": "invented/v1", "inputs": [{"sha256": "0" * 64}]},
        producer_extra={"annotations": ["Synthetic metadata"]},
    )
    dataset = load_dataset(write_dataset(tmp_path, document))
    metadata = dataset.metadata
    assert metadata["id"] == dataset.id
    assert metadata["release"] == dataset.release
    assert metadata["schema_version"] == 1
    assert not {"indicators", "places", "sources", "series", "observations"} & metadata.keys()
    metadata["generation"]["inputs"][0]["sha256"] = "changed"
    metadata["producer_extra"]["annotations"].clear()
    assert dataset.metadata["generation"] == document["generation"]
    assert dataset.metadata["producer_extra"] == document["producer_extra"]

    result = dataset.get("synthetic_rate", places=["A"])
    for key in ("status", "source_edition", "generation", "notes"):
        assert result.provenance[key] == document[key]
    assert result.provenance["metadata"] == dataset.metadata
    provenance = result.provenance
    provenance["generation"]["inputs"].clear()
    provenance["metadata"]["producer_extra"]["annotations"].append("Changed")
    assert result.provenance["generation"] == dataset.metadata["generation"] == document["generation"]
    assert result.provenance["metadata"]["producer_extra"] == document["producer_extra"]


@pytest.mark.parametrize("location", ["root", "source", "observation"])
def test_exponent_overflow_rejected_at_all_json_levels(tmp_path, document, location):
    target = document if location == "root" else document["sources" if location == "source" else "observations"][0]
    target["extra_numeric"] = "OVERFLOW_SENTINEL"
    payload = json.dumps(document).replace('"OVERFLOW_SENTINEL"', '1e999')
    path = tmp_path / "overflow.json"
    path.write_text(payload)
    with pytest.raises(ValueError, match="Non-finite JSON number"):
        load_dataset(path)


def test_published_and_calculated_series_require_explicit_selection(tmp_path, document):
    document["sources"].append({**deepcopy(document["sources"][0]), "id": "calculated-source"})
    document["series"].append({**document["series"][0], "id": "calculated", "kind": "calculated",
                               "source_ids": ["calculated-source"], "method": "Invented calculation"})
    document["observations"].append({**document["observations"][2], "series_id": "calculated",
                                     "source_id": "calculated-source", "value": 1})
    dataset = load_dataset(write_dataset(tmp_path, document))
    with pytest.raises(ValueError, match="choose series explicitly"):
        dataset.get("synthetic_rate")
    result = dataset.get("synthetic_rate", series="calculated")
    assert [r["value"] for r in result.rows()] == [1]
    assert [s["id"] for s in result.provenance["sources"]] == ["calculated-source"]
    with pytest.raises(TypeError, match="series"):
        dataset.get("synthetic_rate", series=["published", "calculated"])


@pytest.mark.parametrize("update, message", [
    ({"schema_version": True}, "schema_version"),
    ({"schema_version": 2}, "schema_version"),
    ({"release": " "}, "release"),
    ({"sources": {}}, "sources must be a list"),
    ({"notes": [""]}, "notes"),
])
def test_invalid_dataset_envelope(tmp_path, document, update, message):
    document.update(update)
    with pytest.raises(ValueError, match=message):
        load_dataset(write_dataset(tmp_path, document))


@pytest.mark.parametrize("collection, field, value, message", [
    ("indicators", "frequency", "monthly", "annual"),
    ("places", "version", True, "version"),
    ("sources", "sha256", "bad", "sha256"),
    ("series", "source_ids", ["unknown"], "unknown source"),
    ("observations", "source_id", "unknown", "source does not belong"),
    ("observations", "place_version", "unknown", "unknown place/version"),
    ("observations", "indicator_id", "unknown", "unknown indicator"),
    ("observations", "year", True, "year"),
    ("observations", "unit", "ratio", "unit differs"),
    ("observations", "value", True, "finite numbers"),
    ("observations", "value", 101, "Percent values"),
    ("observations", "value", None, "finite numbers"),
    ("observations", "ci_lower", 25, "Invalid confidence"),
    ("observations", "confidence_level", 95, "Invalid confidence"),
    ("observations", "cv_percent", -1, "CV"),
])
def test_invalid_definitions_and_observations(tmp_path, document, collection, field, value, message):
    document[collection][0][field] = value
    with pytest.raises(ValueError, match=message):
        load_dataset(write_dataset(tmp_path, document))


@pytest.mark.parametrize("collection", ["indicators", "places", "sources", "series", "observations"])
def test_duplicate_records_rejected(tmp_path, document, collection):
    document[collection].append(deepcopy(document[collection][0]))
    with pytest.raises(ValueError, match="Duplicate"):
        load_dataset(write_dataset(tmp_path, document))


def test_missing_notes_partial_intervals_and_nonfinite_values_rejected(tmp_path, document):
    invalid = deepcopy(document)
    del invalid["observations"][1]["note"]
    with pytest.raises(ValueError, match="note"):
        load_dataset(write_dataset(tmp_path, invalid))
    invalid = deepcopy(document)
    del invalid["observations"][0]["ci_upper"]
    with pytest.raises(ValueError, match="supplied together"):
        load_dataset(write_dataset(tmp_path, invalid))
    document["observations"][0]["value"] = float("nan")
    with pytest.raises(ValueError, match="Non-finite"):
        load_dataset(write_dataset(tmp_path, document))


@pytest.mark.parametrize("filters, error, message", [
    ({"places": "A"}, TypeError, "collection"),
    ({"years": [True]}, TypeError, "year"),
    ({"places": []}, ValueError, "empty"),
    ({"places": ["unknown"]}, ValueError, "Unknown place"),
    ({"years": [1900]}, ValueError, "No observations"),
    ({"series": "unknown"}, ValueError, "Unknown series"),
])
def test_query_filters_fail_clearly(tmp_path, document, filters, error, message):
    dataset = load_dataset(write_dataset(tmp_path, document))
    with pytest.raises(error, match=message):
        dataset.get("synthetic_rate", **filters)


def test_unknown_indicator_and_place_without_coverage(tmp_path, document):
    document["places"].append({"id": "C", "label": "Invented place C", "version": "synthetic-v1"})
    dataset = load_dataset(write_dataset(tmp_path, document))
    with pytest.raises(ValueError, match="Unknown indicator"):
        dataset.get("not_in_snapshot")
    with pytest.raises(ValueError, match="no coverage"):
        dataset.get("synthetic_rate", places=["A", "C"])


def test_duplicate_json_keys_rejected(tmp_path, document):
    path = write_dataset(tmp_path, document)
    payload = path.read_text().replace('"value": 20', '"value": 20, "value": 30')
    path.write_text(payload)
    with pytest.raises(ValueError, match="Duplicate JSON key: 'value'"):
        load_dataset(path)
