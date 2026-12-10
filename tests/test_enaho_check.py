"""Synthetic-only tests; no ENAHO records or real observations are committed."""

import csv
from decimal import Decimal
from io import StringIO
import json
import socket
from zipfile import ZipFile

import pytest

from recipes import enaho_poverty_check as recipe


def row(key="synthetic-household", **changes):
    return {"AÑO": "2024", "CONGLOME": key, "VIVIENDA": "1", "HOGAR": "1",
            "POBREZA": "1", "MIEPERHO": "2", "FACTOR07": "1", **changes}


def csv_bytes(rows, header=recipe.REQUIRED):
    stream = StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(header)
    writer.writerows([[record[field] for field in header] for record in rows])
    return stream.getvalue().encode("latin1")


def reference(tmp_path, *, value=50, kind="published", status="observed", year=2024):
    document = {
        "schema_version": 1, "id": "synthetic-only", "release": "test-1",
        "indicators": [{"id": "poverty_rate", "label": {"en": "Test", "es": "Prueba"},
                        "definition": {"en": "Synthetic", "es": "Inventado"},
                        "unit": "percent", "population": "synthetic persons", "frequency": "annual"}],
        "places": [{"id": "pe", "label": "Synthetic place", "version": "test"}],
        "sources": [{"id": "test", "publisher": "Test", "title": "Invented values",
                     "url": "https://example.invalid", "locator": "Synthetic",
                     "sha256": "0" * 64, "attribution": "Test suite"}],
        "series": [{"id": "inei-published", "indicator_id": "poverty_rate", "kind": kind,
                    "source_ids": ["test"], "method": "Synthetic", "comparability_group": "test"}],
        "observations": [{"indicator_id": "poverty_rate", "series_id": "inei-published",
                          "place_id": "pe", "place_version": "test", "source_id": "test",
                          "year": year, "unit": "percent", "value": value, "status": status,
                          "note": "Synthetic observation"}],
    }
    path = tmp_path / "reference.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def archive(tmp_path, monkeypatch, rows=None):
    member = csv_bytes(rows if rows is not None else [row(), row("second", POBREZA="3")])
    path = tmp_path / "synthetic.zip"
    with ZipFile(path, "w") as zipped:
        zipped.writestr(recipe.MEMBER, member)
    monkeypatch.setattr(recipe, "ARCHIVE_SHA256", recipe.sha256(path.read_bytes()))
    monkeypatch.setattr(recipe, "MEMBER_SHA256", recipe.sha256(member))
    return path


def test_person_weights_include_both_poverty_codes_and_ignore_totmieho():
    rows = [row("one", POBREZA="1", MIEPERHO="2", FACTOR07="1", TOTMIEHO="20"),
            row("two", POBREZA="2", MIEPERHO="3", FACTOR07="2", TOTMIEHO="30"),
            row("three", POBREZA="3", MIEPERHO="4", FACTOR07="2", TOTMIEHO="4")]
    estimate, validation = recipe.point_estimate(csv_bytes(rows, (*recipe.REQUIRED, "TOTMIEHO")))
    assert estimate == Decimal(50)  # (2 + 6) / (2 + 6 + 8), not household-weighted 3/5.
    assert validation["households"] == validation["eligible_households"] == 3
    assert validation["excluded_households"] == 0
    assert validation["poverty_code_counts"] == {"1": 1, "2": 1, "3": 1}


@pytest.mark.parametrize("changes", [
    {"AÑO": "2023"}, {"CONGLOME": ""}, {"VIVIENDA": " "}, {"HOGAR": ""},
    {"POBREZA": ""}, {"POBREZA": "0"}, {"POBREZA": "4"}, {"POBREZA": "1.5"},
    {"POBREZA": "NaN"}, {"FACTOR07": ""}, {"FACTOR07": "0"}, {"FACTOR07": "-1"},
    {"FACTOR07": "Infinity"}, {"FACTOR07": "not-a-weight"}, {"MIEPERHO": ""},
    {"MIEPERHO": "0"}, {"MIEPERHO": "-1"}, {"MIEPERHO": "2.5"}, {"MIEPERHO": "NaN"},
])
def test_reject_invalid_inputs_without_exclusion_or_record_disclosure(changes):
    with pytest.raises(ValueError) as error:
        recipe.point_estimate(csv_bytes([row("PRIVATE-SYNTHETIC-KEY", **changes)]))
    assert "PRIVATE-SYNTHETIC-KEY" not in str(error.value)
    assert "not-a-weight" not in str(error.value)


def test_reject_duplicate_keys_even_if_values_differ():
    with pytest.raises(ValueError, match="Duplicate household key"):
        recipe.point_estimate(csv_bytes([row(), row(POBREZA="3")]))


@pytest.mark.parametrize("payload", [
    b"", csv_bytes([]), csv_bytes([row()], recipe.REQUIRED[:-1]),
    csv_bytes([row()], (*recipe.REQUIRED, "HOGAR")),
    csv_bytes([row()]) + b"too;few;cells\n",
    csv_bytes([row()]) + b"too;many;cells;1;2;3;4;5\n",
])
def test_reject_empty_or_malformed_csv(payload):
    with pytest.raises(ValueError):
        recipe.point_estimate(payload)


def test_changed_archive_and_member_require_review(tmp_path, monkeypatch):
    path = archive(tmp_path, monkeypatch)
    monkeypatch.setattr(recipe, "MEMBER_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="member SHA-256 changed"):
        recipe.checked_member(path)
    path.write_bytes(path.read_bytes() + b"source changed")
    with pytest.raises(ValueError, match="archive SHA-256 changed"):
        recipe.checked_member(path)


@pytest.mark.parametrize("settings", [
    {"kind": "calculated"}, {"value": 50.01}, {"value": None, "status": "missing"}, {"year": 2023},
])
def test_reject_unsuitable_published_reference(tmp_path, settings):
    with pytest.raises(ValueError):
        recipe.published_reference(reference(tmp_path, **settings))


@pytest.mark.parametrize(("estimate", "matches"), [
    ("49.95", True), ("50", True), ("50.049999", True), ("50.05", False), ("49.949999", False),
])
def test_rounding_rule_at_boundaries(tmp_path, monkeypatch, estimate, matches):
    path = archive(tmp_path, monkeypatch)
    monkeypatch.setattr(recipe, "point_estimate", lambda payload: (Decimal(estimate), {}))
    report = recipe.check(path, reference(tmp_path))
    assert report["comparison"]["matches_published_rounding"] is matches
    assert report["comparison"]["rounding_half_step_percentage_points"] == "0.05"


def test_local_report_has_provenance_no_records_or_invented_uncertainty(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("Diagnostic must not access network")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    path = archive(tmp_path, monkeypatch)
    published = reference(tmp_path)
    report = recipe.check(path, published)
    assert recipe.check(path, published) == report
    assert report["point_estimate_percent"] == "50"
    assert report["input"]["archive_sha256"] == recipe.sha256(path.read_bytes())
    assert report["reference"]["sha256"] == recipe.sha256(published.read_bytes())
    assert report["confidence_interval"] is report["cv_percent"] is None
    assert "synthetic-household" not in json.dumps(report)
    assert "observations" not in report and "series" not in report


@pytest.mark.parametrize(("published_value", "exit_code"), [(50, 0), (40, 1)])
def test_cli_match_and_mismatch_write_report_without_overwriting(tmp_path, monkeypatch, capsys,
                                                              published_value, exit_code):
    path = archive(tmp_path, monkeypatch)
    published = reference(tmp_path, value=published_value)
    output = tmp_path / "report.json"
    args = ["--zip", str(path), "--published", str(published), "--output", str(output)]
    assert recipe.main(args) == exit_code
    before = output.read_bytes()
    assert json.loads(before)["comparison"]["matches_published_rounding"] is (exit_code == 0)
    with pytest.raises(SystemExit) as error:
        recipe.main(args)
    assert error.value.code == 2 and output.read_bytes() == before
    assert "synthetic-household" not in capsys.readouterr().out


def test_cli_validation_failure_creates_no_report(tmp_path, monkeypatch):
    path = archive(tmp_path, monkeypatch, rows=[row(FACTOR07="0")])
    output = tmp_path / "report.json"
    with pytest.raises(SystemExit) as error:
        recipe.main(["--zip", str(path), "--published", str(reference(tmp_path)), "--output", str(output)])
    assert error.value.code == 2 and not output.exists()
