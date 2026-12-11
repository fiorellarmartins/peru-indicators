"""Protect the reviewed department crosswalk's identity and scope, without data."""

import json
from pathlib import Path


RESOURCE = Path(__file__).resolve().parents[1] / "recipes/geographies/inei_department_areas_v1.json"


def resource():
    return json.loads(RESOURCE.read_bytes())


def test_exact_administrative_levels_and_native_text_codes():
    places = resource()["places"]
    assert [p["id"] for p in places] == ["pe", *[f"{n:02}" for n in range(1, 26)]]
    assert len({p["source_row"] for p in places}) == 26
    assert places[0]["kind"] == "country" and places[0]["iso_alpha2"] == "PE"
    for place in places:
        code = "000000" if place["id"] == "pe" else place["id"] + "0000"
        assert place["source_ubigeo"] == code
        assert isinstance(place["source_ubigeo"], str)
        assert place["source_code_cell"] == f"A{place['source_row']}"
        assert place["source_label_cell"] == f"B{place['source_row']}"
        assert set(place["definition"]) == {"es", "en"}
        if place["id"] not in {"pe", "07"}:
            assert place["kind"] == "department"
            assert place["ubigeo_department"] == place["id"]


def test_callao_and_full_lima_cannot_be_confused_with_province_or_poverty_subsets():
    places = {p["id"]: p for p in resource()["places"]}
    callao, lima = places["07"], places["15"]
    assert (callao["kind"], callao["source_ubigeo"], callao["source_row"]) == (
        "constitutional_province", "070000", 775)
    assert callao["ubigeo_department"] == "07"
    assert (lima["source_ubigeo"], lima["source_row"], lima["source_row_label"]) == (
        "150000", 1442, "LIMA ")
    members = lima["component_provinces"]
    assert len(members) == 10
    assert [p["ubigeo"] for p in members] == [f"15{n:02}" for n in range(1, 11)]
    assert all(p["source_ubigeo"] == p["ubigeo"] + "00" for p in members)
    assert members[0]["source_row"] == 1443 and members[0]["source_row_label"] == "LIMA METROPOLITANA"
    assert "Excludes Callao" in lima["definition"]["en"]
    assert "inei:lima-metropolitana" not in places and "inei:lima-provincias" not in places


def test_source_authority_and_future_boundary_review_are_explicit():
    data = resource()
    assert data["version"] == 1
    assert data["source_sha256"] == "9436df29b883fd4a9db3705040a6668ff4efe7047c2643249b6b6bedd90d5c8b"
    assert data["source_sheet"] == "POB. PROYECTADA 2018-2026"
    assert data["source_url"].startswith("https://cdn.www.gob.pe/uploads/document/file/8261096/")
    assert "Future recipes must verify their own source boundaries" in data["reuse_note"]
    assert "matching codes alone do not establish cross-vintage geographic equivalence" in data["reuse_note"]


def test_resource_is_metadata_only_and_does_not_assign_dataset_versions():
    # Whitelist metadata fields so observations, values or dataset-specific
    # aliases/versions cannot silently enter a reusable base resource.
    data = resource()
    assert set(data) == {"version", "source_url", "source_sha256", "source_sheet", "reuse_note", "places"}
    allowed = {"id", "label", "source_ubigeo", "source_row", "source_row_label",
               "source_code_cell", "source_label_cell", "kind", "iso_alpha2",
               "ubigeo_department", "definition", "component_provinces"}
    for place in data["places"]:
        assert set(place) <= allowed
        for component in place.get("component_provinces", []):
            assert set(component) == {"ubigeo", "label", "source_ubigeo", "source_row", "source_row_label"}
