import pytest

import peru_indicators as pe


@pytest.mark.parametrize("query", ["desnutrición crónica", "child stunting", "talla para la edad", "WHO 2006 stunting", "under5_stunting_who_rate"])
def test_child_stunting_discovery_preserves_age_standard_and_eligibility(query):
    assert [item["id"] for item in pe.search(query)] == ["under5_stunting_who_rate"]
    definition = pe.describe("under5_stunting_who_rate")
    assert definition["unit"] == "percent"
    assert definition["frequency"] == "annual"
    assert definition["population"] == "persons"
    assert "0–59 months" in definition["definition"]["en"]
    assert "WHO 2006" in definition["definition"]["en"]
    assert "below minus two standard deviations" in definition["definition"]["en"]
    assert "complete birth dates and both height and weight" in definition["definition"]["en"]
    assert "previous night" in definition["notes"]["en"]
    assert "no a todos los habitantes" in definition["notes"]["es"]
    assert definition["sources"][0]["document_url"].endswith("#page=239")
    assert not {"values", "years", "places"} & definition.keys()


@pytest.mark.parametrize("query", ["wasting", "anemia", "underweight", "severe stunting", "NCHS stunting"])
def test_stunting_discovery_does_not_claim_other_nutritional_measures(query):
    assert pe.search(query) == []


@pytest.mark.parametrize("query", ["población proyectada", "projected population", "population projection", "midyear population", "projected_population_count"])
def test_projected_population_has_an_explicit_count_and_reference_date(query):
    assert [item["id"] for item in pe.search(query)] == ["projected_population_count"]
    definition = pe.describe("projected_population_count")
    assert definition["unit"] == "count"
    assert definition["population"] == "persons"
    assert definition["frequency"] == "annual"
    assert "June 30" in definition["definition"]["en"]
    assert "30 de junio" in definition["definition"]["es"]
    assert "both sexes and all ages" in definition["definition"]["en"]
    assert "preliminary and referential" in definition["notes"]["en"]
    assert "not a coefficient-of-variation rule" in definition["notes"]["en"]
    assert not {"values", "years", "places"} & definition.keys()


@pytest.mark.parametrize("query", ["census population", "población censada", "annual average population"])
def test_population_discovery_does_not_claim_census_or_average_counts(query):
    assert pe.search(query) == []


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


@pytest.mark.parametrize("query", [
    "ENAPRES 594", "public_water_network_population_rate",
])
def test_water_search_distinguishes_population_network_access(query):
    assert [item["id"] for item in pe.search(query)] == ["public_water_network_population_rate"]


@pytest.mark.parametrize("query", ["agua por red pública", "AGUA RED PÚBLICA", "public water network", "public standpipe"])
def test_water_topic_search_preserves_distinct_denominators(query):
    assert [item["id"] for item in pe.search(query)] == [
        "public_water_network_household_rate", "public_water_network_population_rate"]


@pytest.mark.parametrize("query,indicator", [
    ("household water", "public_water_network_household_rate"),
    ("sanitation", "sanitary_excreta_disposal_household_rate"),
    ("saneamiento", "sanitary_excreta_disposal_household_rate"),
    ("household sanitation", "sanitary_excreta_disposal_household_rate"),
    ("public electricity", "public_electricity_network_dwelling_rate"),
])
def test_new_service_topics_resolve_to_exact_definitions(query, indicator):
    assert [item["id"] for item in pe.search(query)] == [indicator]


@pytest.mark.parametrize("indicator,population,page", [
    ("public_water_network_household_rate", "households", 18),
    ("sanitary_excreta_disposal_household_rate", "households", 21),
    ("public_electricity_network_dwelling_rate", "dwellings", 22),
])
def test_new_services_have_explicit_bilingual_native_denominators(indicator, population, page):
    definition = pe.describe(indicator)
    assert definition["population"] == population
    assert definition["unit"] == "percent"
    assert definition["frequency"] == "annual"
    assert all(definition[field][language] for field in ("label", "definition", "notes") for language in ("en", "es"))
    assert population in definition["definition"]["en"]
    assert definition["sources"][0]["document_url"].endswith(f"#page={page}")
    assert not {"values", "years", "places"} & definition.keys()


def test_new_services_do_not_overclaim_network_and_sanitation_quality():
    water = pe.describe("public_water_network_household_rate")
    sanitation = pe.describe("sanitary_excreta_disposal_household_rate")
    electricity = pe.describe("public_electricity_network_dwelling_rate")
    assert "treated or untreated" in water["notes"]["en"]
    assert "public standpipe" in water["definition"]["en"]
    assert "qualifying latrine" in sanitation["definition"]["en"]
    assert "direct interviewer observation" in sanitation["definition"]["en"]
    assert "sanitary fixture" in sanitation["notes"]["en"]
    assert "installed connection" in electricity["definition"]["en"]
    assert "continuous availability" in electricity["notes"]["en"]


def test_water_definition_preserves_denominator_modes_and_limitations():
    definition = pe.describe("public_water_network_population_rate")
    assert definition["unit"] == "percent"
    assert definition["population"] == "persons"
    assert definition["frequency"] == "annual"
    assert "usual household residents" in definition["definition"]["en"]
    assert "main water source" in definition["definition"]["en"]
    assert "outside the dwelling but inside the building" in definition["definition"]["en"]
    assert "public standpipe" in definition["definition"]["en"]
    assert "residentes habituales" in definition["definition"]["es"]
    assert "pilón o pileta" in definition["definition"]["es"]
    assert "treated or untreated" in definition["notes"]["en"]
    assert "not households or dwellings" in definition["notes"]["en"]
    assert "does not imply safe drinking water" in definition["notes"]["en"]
    assert "continuous availability" in definition["notes"]["en"]
    assert "April 2025" in definition["notes"]["en"]
    assert definition["sources"][0]["document_url"].endswith("#page=267")
    assert not {"values", "years", "places"} & definition.keys()


@pytest.mark.parametrize("query", ["agua potable", "safe drinking water", "continuous water", "safely managed sanitation", "WHO sanitation"])
def test_water_aliases_do_not_claim_a_different_measure(query):
    assert pe.search(query) == []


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
    assert pe.describe("public_water_network_population_rate")
