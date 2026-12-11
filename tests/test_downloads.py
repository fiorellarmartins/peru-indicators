"""Offline HTTP fakes and invented datasets exercise explicit release downloads."""

from copy import deepcopy
import hashlib
from io import BytesIO
import json
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request

import pytest

from peru_indicators import downloads


CATALOG_URL = "https://example.invalid/index.json"
ASSET_URL = "https://example.invalid/synthetic-v1.json"


@pytest.fixture
def document():
    return {
        "schema_version": 1, "id": "synthetic", "release": "v1",
        "notes": ["Invented values for tests, not official data."],
        "indicators": [{"id": "example", "label": {"es": "Ejemplo", "en": "Example"},
                        "definition": {"es": "Inventado", "en": "Invented"},
                        "unit": "percent", "population": "synthetic persons", "frequency": "annual"}],
        "places": [{"id": "A", "label": "Invented A", "version": "v1"}],
        "sources": [{"id": "fixture", "publisher": "Test suite", "title": "Invented data",
                     "url": "https://example.invalid/source-never-fetched", "locator": "Test fixture",
                     "sha256": "0" * 64, "attribution": "Invented test data"}],
        "series": [{"id": "published", "indicator_id": "example", "source_ids": ["fixture"],
                    "kind": "published", "method": "Invented", "comparability_group": "synthetic"}],
        "observations": [{"indicator_id": "example", "series_id": "published", "place_id": "A",
                          "place_version": "v1", "year": 2024, "value": 0, "unit": "percent",
                          "status": "observed", "source_id": "fixture"}],
    }


def encode(document):
    return json.dumps(document).encode("utf-8")


def catalog_for(payload):
    return {"schema_version": 1, "datasets": [{
        "id": "synthetic", "release": "v1", "title": "Synthetic data",
        "description": "Invented demonstration", "source_edition": "Test edition",
        "indicators": ["example"], "places": ["A"], "years": [2024],
        "url": ASSET_URL, "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload), "format": "peru-indicators-json-v1",
    }]}


class Response(BytesIO):
    def __init__(self, payload, url, *, fail_after_first_read=False):
        super().__init__(payload)
        self.url = url
        self.fail_after_first_read = fail_after_first_read

    def geturl(self):
        return self.url

    def read(self, size=-1):
        if self.fail_after_first_read and self.tell():
            raise OSError("Interrupted transfer")
        return super().read(size)


@pytest.fixture
def http(monkeypatch):
    routes, calls = {}, []

    class Opener:
        def open(self, url, *, timeout):
            calls.append((url, timeout))
            response = routes[url]
            if isinstance(response, Exception):
                raise response
            return response if isinstance(response, Response) else Response(response, url)

    monkeypatch.setattr(downloads, "build_opener", lambda *handlers: Opener())
    return routes, calls


def prepare(http, document):
    routes, _ = http
    payload = encode(document)
    catalog = catalog_for(payload)
    routes.update({CATALOG_URL: encode(catalog), ASSET_URL: payload})
    return payload, catalog


def download(tmp_path, **kwargs):
    return downloads.download_dataset("synthetic", release="v1", dest=tmp_path, catalog_url=CATALOG_URL, **kwargs)


def assert_no_files(tmp_path):
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_listing_and_selection_fetch_only_requested_release(tmp_path, document, http):
    payload, catalog = prepare(http, document)
    routes, calls = http
    catalog["datasets"].append({**catalog["datasets"][0], "release": "v2", "url": "https://example.invalid/unselected.json"})
    routes[CATALOG_URL] = encode(catalog)
    entries = downloads.list_datasets(catalog_url=CATALOG_URL)
    assert [entry["release"] for entry in entries] == ["v1", "v2"]
    assert calls == [(CATALOG_URL, 30)]
    entries[0]["years"].clear()
    assert downloads.list_datasets(catalog_url=CATALOG_URL)[0]["years"] == [2024]
    calls.clear()
    path = download(tmp_path)
    assert path == tmp_path / "synthetic" / "v1.json"
    assert path.read_bytes() == payload
    assert calls == [(CATALOG_URL, 30), (ASSET_URL, 30)]
    assert downloads.load_dataset(path).get("example").provenance["notes"] == document["notes"]
    assert list(path.parent.iterdir()) == [path]


def test_existing_valid_file_is_reused_without_asset_request(tmp_path, document, http):
    payload, _ = prepare(http, document)
    target = tmp_path / "synthetic" / "v1.json"
    target.parent.mkdir()
    target.write_bytes(payload)
    assert download(tmp_path) == target
    assert http[1] == [(CATALOG_URL, 30)]


def test_existing_conflict_is_preserved(tmp_path, document, http):
    prepare(http, document)
    target = tmp_path / "synthetic" / "v1.json"
    target.parent.mkdir()
    target.write_bytes(b"Existing user data")
    with pytest.raises(FileExistsError, match="left untouched"):
        download(tmp_path)
    assert target.read_bytes() == b"Existing user data"
    assert http[1] == [(CATALOG_URL, 30)]
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize("change, message", [
    ({"id": "../escape"}, "safe path segment"),
    ({"release": ".."}, "safe path segment"),
    ({"release": "v1/other"}, "safe path segment"),
    ({"description": ""}, "description"),
    ({"years": [True]}, "years contains invalid"),
    ({"years": [2024, 2024]}, "years contains duplicates"),
    ({"indicators": []}, "indicators"),
    ({"places": ["A", "A"]}, "places contains duplicates"),
    ({"url": "http://example.invalid/data"}, "HTTPS"),
    ({"url": "https://user:secret@example.invalid/data"}, "credentials"),
    ({"sha256": "bad"}, "sha256"),
    ({"size_bytes": True}, "size_bytes"),
    ({"size_bytes": 100 * 1024 * 1024 + 1}, "100 MiB"),
    ({"format": "other"}, "format"),
])
def test_invalid_catalog_entries(http, document, change, message):
    _, catalog = prepare(http, document)
    catalog["datasets"][0].update(change)
    http[0][CATALOG_URL] = encode(catalog)
    with pytest.raises(ValueError, match=message):
        downloads.list_datasets(catalog_url=CATALOG_URL)
    assert http[1] == [(CATALOG_URL, 30)]


@pytest.mark.parametrize("payload, message", [
    (b'{"schema_version": true, "datasets": []}', "schema_version"),
    (b'{"schema_version": 2, "datasets": []}', "schema_version"),
    (b'{"schema_version": 1, "datasets": [], "datasets": []}', "Duplicate JSON key"),
    (b'{"schema_version": 1, "datasets": [], "extra": NaN}', "Non-finite"),
    (b'{"schema_version": 1, "datasets": [], "extra": 1e999}', "Non-finite"),
    (b'not json', "Invalid dataset catalog"),
    (b' ' * (1024 * 1024 + 1), "1 MiB"),
])
def test_invalid_catalog_envelope(http, payload, message):
    http[0][CATALOG_URL] = payload
    with pytest.raises(ValueError, match=message):
        downloads.list_datasets(catalog_url=CATALOG_URL)


def test_empty_catalog_and_duplicate_releases(http, document):
    http[0][CATALOG_URL] = encode({"schema_version": 1, "datasets": []})
    assert downloads.list_datasets(catalog_url=CATALOG_URL) == []
    _, catalog = prepare(http, document)
    catalog["datasets"].append(deepcopy(catalog["datasets"][0]))
    http[0][CATALOG_URL] = encode(catalog)
    with pytest.raises(ValueError, match="Duplicate dataset release"):
        downloads.list_datasets(catalog_url=CATALOG_URL)


@pytest.mark.parametrize("size_delta, checksum, message", [
    (-1, None, "exceeds its declared size"),
    (1, None, "shorter than its declared size"),
    (0, "0" * 64, "SHA-256"),
])
def test_size_and_checksum_mismatches_leave_no_file(tmp_path, http, document, size_delta, checksum, message):
    _, catalog = prepare(http, document)
    entry = catalog["datasets"][0]
    entry["size_bytes"] += size_delta
    if checksum is not None:
        entry["sha256"] = checksum
    http[0][CATALOG_URL] = encode(catalog)
    with pytest.raises(ValueError, match=message):
        download(tmp_path)
    assert_no_files(tmp_path)


@pytest.mark.parametrize("change, message", [
    ({"schema_version": 2}, "schema_version"),
    ({"id": "another"}, "identity/release"),
    ({"release": "v2"}, "identity/release"),
])
def test_invalid_artifact_schema_and_identity(tmp_path, http, document, change, message):
    document.update(change)
    prepare(http, document)
    with pytest.raises(ValueError, match=message):
        download(tmp_path)
    assert_no_files(tmp_path)


@pytest.mark.parametrize("key, value", [("indicators", ["other"]), ("places", ["B"]), ("years", [2023])])
def test_actual_observation_coverage_must_match_catalog(tmp_path, http, document, key, value):
    _, catalog = prepare(http, document)
    catalog["datasets"][0][key] = value
    http[0][CATALOG_URL] = encode(catalog)
    with pytest.raises(ValueError, match=f"{key} coverage"):
        download(tmp_path)
    assert_no_files(tmp_path)


def test_network_interruption_cleans_partial_file(tmp_path, http, document):
    payload, _ = prepare(http, document)
    http[0][ASSET_URL] = Response(payload, ASSET_URL, fail_after_first_read=True)
    with pytest.raises(OSError, match="Interrupted transfer"):
        download(tmp_path)
    assert_no_files(tmp_path)
    http[0][ASSET_URL] = URLError("Connection failed")
    with pytest.raises(URLError, match="Connection failed"):
        download(tmp_path)
    assert_no_files(tmp_path)


def test_https_enforced_before_fetch_and_after_redirect(http):
    with pytest.raises(ValueError, match="HTTPS"):
        downloads.list_datasets(catalog_url="http://example.invalid/index.json")
    assert http[1] == []
    response = Response(b"{}", "http://example.invalid/index.json")
    http[0][CATALOG_URL] = response
    with pytest.raises(ValueError, match="HTTPS"):
        downloads.list_datasets(catalog_url=CATALOG_URL)
    assert response.closed
    handler = downloads._HTTPSRedirects()
    with pytest.raises(ValueError, match="HTTPS"):
        handler.redirect_request(Request(CATALOG_URL), None, 302, "Found", {}, "http://example.invalid/downgrade")


@pytest.mark.parametrize("other", [False, True])
def test_atomic_install_never_overwrites_concurrent_file(tmp_path, http, document, monkeypatch, other):
    payload, _ = prepare(http, document)

    def competing_link(source, target):
        Path(target).write_bytes(b"Concurrent different file" if other else payload)
        raise FileExistsError("Created concurrently")

    monkeypatch.setattr(downloads.os, "link", competing_link)
    target = tmp_path / "synthetic" / "v1.json"
    if other:
        with pytest.raises(FileExistsError, match="left untouched"):
            download(tmp_path)
        assert target.read_bytes() == b"Concurrent different file"
    else:
        assert download(tmp_path) == target
        assert target.read_bytes() == payload
    assert list(target.parent.iterdir()) == [target]


def test_release_is_explicit_and_unknown_release_does_not_fetch_asset(tmp_path, http, document):
    prepare(http, document)
    with pytest.raises(TypeError, match="release"):
        downloads.download_dataset("synthetic", dest=tmp_path)
    with pytest.raises(ValueError, match="safe path segment"):
        downloads.download_dataset("../escape", release="v1", dest=tmp_path)
    assert http[1] == []
    with pytest.raises(ValueError, match="not in the catalog"):
        downloads.download_dataset("synthetic", release="absent", dest=tmp_path, catalog_url=CATALOG_URL)
    assert http[1] == [(CATALOG_URL, 30)]
    assert_no_files(tmp_path)


def test_verification_uses_coverage_from_the_checksum_validated_snapshot(tmp_path, document, monkeypatch):
    payload = encode(document)
    path = tmp_path / "snapshot.json"
    path.write_bytes(payload)
    entry = catalog_for(payload)["datasets"][0]
    entry["years"] = [2023]  # Deliberately disagrees with the checksum-bound 2024 data.
    changed = deepcopy(document)
    changed["observations"][0]["year"] = 2023
    original_load = downloads.load_dataset

    def concurrent_change_after_loading(candidate):
        snapshot = original_load(candidate)
        candidate.write_bytes(encode(changed))
        return snapshot

    monkeypatch.setattr(downloads, "load_dataset", concurrent_change_after_loading)
    with pytest.raises(ValueError, match="years coverage differs"):
        downloads._verify(path, entry)


@pytest.mark.parametrize("status", ["missing", "suppressed"])
def test_verified_coverage_includes_null_years_and_ignores_empty_series(tmp_path, http, document, status):
    document["observations"].append({
        **document["observations"][0], "year": 2023, "value": None,
        "status": status, "note": "Invented unavailable observation",
    })
    document["indicators"].append({**deepcopy(document["indicators"][0]), "id": "unused-indicator"})
    document["series"].append({
        **document["series"][0], "id": "empty-series", "indicator_id": "unused-indicator",
    })
    document["places"].append({"id": "unused-place", "label": "Invented unused place", "version": "v1"})
    payload, catalog = prepare(http, document)
    catalog["datasets"][0]["years"] = [2023, 2024]
    http[0][CATALOG_URL] = encode(catalog)
    path = download(tmp_path)
    assert path.read_bytes() == payload
    assert downloads.load_dataset(path).coverage("example")["places"] == [
        {"place_id": "A", "years_with_values": [2024], "years_without_values": [2023]},
    ]
