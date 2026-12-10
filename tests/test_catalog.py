import pytest

import peru_indicators as pe


@pytest.mark.parametrize(
    "query", ["pobreza", "poverty", "POBRÉZA MONETARIA", "poverty_rate", "  poverty   monetary  "]
)
def test_find_indicator_in_both_languages(query):
    assert [item["id"] for item in pe.search(query)] == ["extreme_poverty_rate", "poverty_rate"]


@pytest.mark.parametrize("query", ["pobreza extrema", "extreme poverty", "extreme_poverty_rate"])
def test_extreme_poverty_search_distinguishes_the_food_basket_measure(query):
    assert [item["id"] for item in pe.search(query)] == ["extreme_poverty_rate"]
    definition = pe.describe("extreme_poverty_rate")
    assert definition["unit"] == "percent"
    assert definition["population"] == "persons"
    assert definition["frequency"] == "annual"
    assert "food basket" in definition["definition"]["en"]
    assert definition["sources"][0]["document_url"].endswith("#page=74")


@pytest.mark.parametrize("query", ["", "   ", "employment", "poverty employment"])
def test_search_requires_nonempty_matching_terms(query):
    assert pe.search(query) == []


def test_description_explains_measure_and_source_without_implying_data_coverage():
    definition = pe.describe("poverty_rate")
    assert definition["unit"] == "percent"
    assert definition["population"] == "persons"
    assert definition["label"]["es"]
    assert definition["label"]["en"]
    assert definition["sources"][0]["url"].startswith("https://www.gob.pe/")
    assert "values" not in definition
    assert "years" not in definition
    assert "places" not in definition


def test_caller_edits_cannot_change_the_catalog():
    result = pe.search("pobreza")
    result[0]["label"]["es"] = "changed"
    description = pe.describe(result[0]["id"])
    assert description["label"]["es"] != "changed"
    description["sources"].clear()
    assert pe.describe(description["id"])["sources"]


def test_duplicate_ids_across_definition_resources_fail_clearly(tmp_path, monkeypatch):
    import json
    from peru_indicators import catalog

    directory = tmp_path / "definitions"
    directory.mkdir()
    for filename in ("first.json", "second.json"):
        (directory / filename).write_text(json.dumps([{"id": "duplicate"}]))
    monkeypatch.setattr(catalog, "files", lambda package: tmp_path)
    with pytest.raises(ValueError, match="Duplicate indicator ID"):
        pe.describe("duplicate")


def test_unknown_id_explains_how_to_discover_indicators():
    with pytest.raises(ValueError, match=r"Unknown indicator.*Use search\(\)"):
        pe.describe("pobreza")


@pytest.mark.parametrize("function", [pe.search, pe.describe])
@pytest.mark.parametrize("value", [None, 6, ["poverty_rate"]])
def test_text_inputs_are_explicit(function, value):
    with pytest.raises(TypeError, match="string"):
        function(value)


def test_catalog_never_needs_a_network_connection(monkeypatch):
    import socket

    def reject_connection(*args, **kwargs):
        raise AssertionError("The indicator dictionary must work offline")

    monkeypatch.setattr(socket, "socket", reject_connection)
    assert pe.search("pobreza")
    assert pe.describe("poverty_rate")
    assert pe.describe("extreme_poverty_rate")
