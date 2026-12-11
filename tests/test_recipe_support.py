"""Synthetic contract tests for shared recipe I/O; no source data or network."""

import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from recipes import _support_v1 as support


@pytest.fixture
def document():
    return {
        "schema_version": 1, "id": "synthetic", "release": "test.1", "source_edition": "Invented edition",
        "generation": {"helper_sha256": support.sha256(Path(support.__file__).read_bytes())},
        "indicators": [{"id": "rate", "label": {"es": "Inventado", "en": "Invented"},
                        "definition": {"es": "Datos inventados", "en": "Invented data"},
                        "unit": "percent", "population": "persons", "frequency": "annual"}],
        "places": [{"id": "pe", "label": "Invented place", "version": "synthetic"},
                   {"id": "unused", "label": "Unused place", "version": "synthetic"}],
        "sources": [{"id": "source", "publisher": "Invented", "title": "Synthetic only",
                     "url": "https://example.invalid/source", "locator": "Invented table",
                     "sha256": "a" * 64, "attribution": "Not real statistics"}],
        "series": [{"id": name, "indicator_id": "rate", "source_ids": ["source"],
                    "kind": "published", "method": "Invented", "comparability_group": "synthetic"}
                   for name in ("values", "empty")],
        "observations": [{"indicator_id": "rate", "series_id": "values", "place_id": "pe",
                          "place_version": "synthetic", "year": year, "value": value,
                          "unit": "percent", "status": status, "source_id": "source", "note": "Synthetic"}
                         for year, value, status in [(2022, 0, "observed"), (2024, None, "suppressed")]],
    }


def bundle(document, output):
    return support.write_bundle(document, output, dataset_id="synthetic", release="test.1",
                                title="Synthetic test", description="Invented observations only")


def test_verified_input_and_helper_drift_fail_before_extraction(tmp_path, monkeypatch):
    helper = tmp_path / "helper.py"
    original = Path(support.__file__).read_bytes()
    helper.write_bytes(original)
    digest = support.sha256(original)
    assert support.read_verified(helper, digest) == original
    helper.write_bytes(original + b"\n# changed dependency\n")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("must not extract unverified bytes"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        support.read_verified(helper, digest)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        support.extract_pdf_pages(helper, digest, [1])


def test_extraction_uses_one_verified_snapshot_and_preserves_layout(tmp_path, monkeypatch):
    source = tmp_path / "input.pdf"
    payload = b"synthetic PDF"
    source.write_bytes(payload)
    snapshots = []
    def run(command, **kwargs):
        snapshot = Path(command[-2])
        snapshots.append(snapshot)
        assert snapshot != source and snapshot.read_bytes() == payload
        assert command[:4] == ["pdftotext", "-layout", "-enc", "UTF-8"]
        assert kwargs["timeout"] == 60
        source.write_bytes(b"changed original")
        return SimpleNamespace(stdout=f"  Page {command[5]}  columns\n\f")
    monkeypatch.setattr(subprocess, "run", run)
    assert support.extract_pdf_pages(source, support.sha256(payload), [2, 4]) == {
        2: "  Page 2  columns\n", 4: "  Page 4  columns\n"}
    assert len(set(snapshots)) == 1 and not snapshots[0].exists()


@pytest.mark.parametrize("pages", [[], [True], [0], [1, 1], "1"])
def test_invalid_page_selection_rejected(tmp_path, pages):
    with pytest.raises(ValueError, match="distinct positive"):
        support.extract_pdf_pages(tmp_path / "absent.pdf", "a" * 64, pages)


@pytest.mark.parametrize("failure", ["missing", "timeout", "process", "extra_page"])
def test_extraction_failures_are_explicit(tmp_path, monkeypatch, failure):
    source = tmp_path / "input.pdf"
    source.write_bytes(b"synthetic")
    snapshots = []
    def run(command, **kwargs):
        snapshots.append(Path(command[-2]))
        if failure == "missing": raise FileNotFoundError()
        if failure == "timeout": raise subprocess.TimeoutExpired(command, 60)
        if failure == "process": raise subprocess.CalledProcessError(1, command)
        return SimpleNamespace(stdout="first\fsecond\f")
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises((RuntimeError, ValueError)):
        support.extract_pdf_pages(source, support.sha256(b"synthetic"), [1])
    assert not snapshots[0].exists()


def test_bundle_preserves_zero_null_notes_and_actual_coverage(tmp_path, document):
    first, second = tmp_path / "first", tmp_path / "second"
    summary = bundle(document, first)
    bundle(document, second)
    contents = {p.name: p.read_bytes() for p in first.iterdir()}
    assert contents == {p.name: p.read_bytes() for p in second.iterdir()}
    assert json.loads(contents["synthetic.json"]) == document
    entry = json.loads(contents["catalog-entry.json"])
    assert entry["indicators"] == ["rate"] and entry["places"] == ["pe"] and entry["years"] == [2022, 2024]
    assert entry["sha256"] == summary["sha256"] == support.sha256(contents["synthetic.json"])
    assert summary["observations"] == 2 and summary["observations_without_values"] == 1
    assert summary["size_bytes"] == len(contents["synthetic.json"])
    validated = support.validate_document(document)
    document["observations"][0]["value"] = 10
    assert validated.get("rate", series="values").rows()[0]["value"] == 0
    with pytest.raises(FileExistsError):
        bundle(document, first)
    assert contents == {p.name: p.read_bytes() for p in first.iterdir()}


@pytest.mark.parametrize("change", ["identity", "release", "edition", "schema", "empty", "nan"])
def test_invalid_bundle_fails_before_output(tmp_path, document, change):
    if change == "identity": document["id"] = "wrong"
    elif change == "release": document["release"] = "wrong"
    elif change == "edition": document.pop("source_edition")
    elif change == "schema": document["observations"][0]["value"] = 101
    elif change == "empty": document["observations"] = []
    else: document["extra"] = float("nan")
    output = tmp_path / "absent-parent" / "output"
    with pytest.raises(ValueError):
        bundle(document, output)
    assert not output.parent.exists()


def test_interrupted_bundle_rolls_back_only_new_files(tmp_path, document, monkeypatch):
    sentinel = tmp_path / "keep.txt"
    sentinel.write_text("untouched")
    output = tmp_path / "output"
    original = Path.open
    def fail(path, *args, **kwargs):
        if path == output / "catalog-entry.json":
            raise OSError("Synthetic interruption")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", fail)
    with pytest.raises(OSError, match="interruption"):
        bundle(document, output)
    assert not output.exists() and sentinel.read_text() == "untouched"
