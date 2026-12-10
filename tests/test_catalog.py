import pytest

import peru_indicators as pe


@pytest.mark.parametrize(
    "query", ["pobreza", "poverty", "POBRÉZA MONETARIA", "poverty_rate", "  poverty   monetary  "]
)
def test_find_indicator_in_both_languages(query):
    assert [item["id"] for item in pe.search(query)] == ["poverty_rate"]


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
    description = pe.describe("poverty_rate")
    assert description["label"]["es"] != "changed"
    description["sources"].clear()
    assert pe.describe("poverty_rate")["sources"]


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
