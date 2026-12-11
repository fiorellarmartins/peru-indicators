"""Invented counts exercise the generic package contract without population rules."""

from io import BytesIO
import json

from peru_indicators import downloads, load_dataset
from recipes import _support_v1 as support


def test_counts_survive_recipe_bundle_download_query_and_coverage(tmp_path, monkeypatch):
    document = {
        "schema_version": 1, "id": "synthetic-counts", "release": "v1",
        "source_edition": "Invented test edition",
        "indicators": [{"id": "count", "label": {"es": "Conteo", "en": "Count"},
                        "definition": {"es": "Inventado", "en": "Invented"},
                        "unit": "count", "population": "synthetic persons", "frequency": "annual"}],
        "places": [{"id": "A", "label": "Invented A", "version": "v1"}],
        "sources": [{"id": "fixture", "publisher": "Test suite", "title": "Invented counts",
                     "url": "https://example.invalid/source", "locator": "Synthetic fixture",
                     "sha256": "0" * 64, "attribution": "Invented test data"}],
        "series": [{"id": "published", "indicator_id": "count", "source_ids": ["fixture"],
                    "kind": "published", "method": "Invented", "comparability_group": "synthetic"}],
        "observations": [
            {"indicator_id": "count", "series_id": "published", "place_id": "A",
             "place_version": "v1", "year": 2020 + i, "value": value, "unit": "count",
             "status": "missing" if value is None else "referential", "source_id": "fixture",
             "note": "Invented missing count" if value is None else "Invented count"}
            for i, value in enumerate([100_001, 0, 123.5, None])
        ],
    }
    bundle = tmp_path / "bundle"
    support.write_bundle(document, bundle, dataset_id=document["id"], release="v1",
                         title="Synthetic counts", description="Invented generic counts")
    entry = json.loads((bundle / "catalog-entry.json").read_bytes())
    payload = (bundle / "synthetic-counts.json").read_bytes()
    assert entry["years"] == [2020, 2021, 2022, 2023]
    catalog_url = "https://example.invalid/index.json"
    routes = {catalog_url: support.encode({"schema_version": 1, "datasets": [entry]}),
              entry["url"]: payload}
    calls = []

    class Response(BytesIO):
        def geturl(self):
            return self.url

    class Opener:
        def open(self, url, *, timeout):
            calls.append(url)
            response = Response(routes[url])
            response.url = url
            assert timeout == 30
            return response

    monkeypatch.setattr(downloads, "build_opener", lambda *handlers: Opener())
    path = downloads.download_dataset(document["id"], release="v1", dest=tmp_path / "downloads",
                                      catalog_url=catalog_url)
    assert path.read_bytes() == payload
    assert calls == [catalog_url, entry["url"]]
    dataset = load_dataset(path)
    assert [row["value"] for row in dataset.get("count").rows()] == [100_001, 0, 123.5, None]
    assert dataset.coverage("count")["places"] == [
        {"place_id": "A", "years_with_values": [2020, 2021, 2022], "years_without_values": [2023]}
    ]
    result = dataset.get("count", years=[2021, 2023, 2024])
    assert [row["value"] for row in result.rows()] == [0, None]
    assert result.missing == [{"place_id": "A", "year": 2024}]
