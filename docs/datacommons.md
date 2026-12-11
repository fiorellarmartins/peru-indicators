# Export to the Data Commons preprocessor

The exporter supports the reviewed INEI monetary-poverty and ENAPRES
public-water-network datasets through explicit edition profiles. It writes local
files; it does not publish data, contact Data Commons, or start a website.

| Dataset edition | Reviewed years | Indicators |
|---|---|---|
| `inei-monetary-poverty-2015-2024` | 2022–2024 | Total poverty in national/reporting areas; extreme poverty national only |
| `inei-monetary-poverty-2016-2025` | 2016–2025 | Total poverty in the same reviewed national/reporting areas; extreme poverty national only |
| `inei-basic-services-2024` | 2022–2024 | Public-water-network coverage, national only |

Unknown dataset IDs, years or place versions fail. A similar dataset name or an
unchanged indicator label does not opt another edition into the exporter. Adding
a reviewed edition means adding an explicit profile, with its allowed indicators,
years, place versions and reporting-area identity. New service indicators need
their own semantic review and are not enabled by the poverty profile.
Population projections also remain unsupported: their count units, June 30
reference dates and full-Lima geography need a separate reviewed mapping.
Child-health estimates likewise require a separate review of their age eligibility,
anthropometric standard and survey denominator.

`poverty_rate` supports the reviewed national and departmental/reporting areas.
`extreme_poverty_rate` supports national observations only and defines a separate
project-specific variable for INEI's food-basket expenditure threshold.
`public_water_network_population_rate` also supports national observations only,
using a separate project-specific variable with an explicit usual-resident
denominator. Each call exports one indicator and one series.

```python
from peru_indicators import load_dataset
from peru_indicators.exports import export_datacommons

dataset = load_dataset("poverty.json")
export_dir = export_datacommons(
    dataset,
    "dc-input/inei_poverty",  # Must not already exist
    indicator_id="poverty_rate",
    series="inei-published",
    referential="exclude",  # Explicit choice; see below
)

extreme_dir = export_datacommons(
    dataset,
    "dc-input/inei_extreme_poverty",
    indicator_id="extreme_poverty_rate",
    series="inei-published-extreme-poverty",
    referential="exclude",
)

water = load_dataset("inei-basic-services-2024.json")
water_dir = export_datacommons(
    water,
    "dc-input/inei_water",
    indicator_id="public_water_network_population_rate",
    series="inei-enapres-published-water-network",
    referential="exclude",
)
```

To export the reviewed 2016–2025 poverty edition, load that edition's local
snapshot explicitly. Inspect its series IDs instead of assuming the ID of an
older edition:

```python
newer = load_dataset("inei-monetary-poverty-2016-2025.json")
print(newer.series)
# Pass the selected ID from newer.series as the required series= argument.
```

The two editions remain separate snapshots. Overlapping point estimates do not
transfer uncertainty from one publication to another: the new table supplies
2025 precision, while the older extract supplies 2024 precision. Each export
preserves the selected snapshot's rows and quality metadata.

Every call requires one exact series and a choice for referential estimates:

- `exclude`: omit referential numeric observations and record each exclusion.
- `include`: export their values and preserve their qualifiers in `quality.json`.

Missing and suppressed null observations are always omitted from numeric CSVs
and reported separately. They never become zero. An export with no remaining
numeric observations fails. A destination that already exists is left untouched.

## Files and quality information

The directory contains observation CSVs, `metadata.mcf`, `config.json`, and
`quality.json`. CSVs are separated by source, with distinct provenance IDs;
published and calculated series are never combined. A deterministic method ID
identifies the selected series definition. Values retain their 0–100 percentage
scale and use Data Commons unit `Percent`.

`quality.json` contains the original selected observations, confidence intervals,
CVs, notes, source attribution/checksums, dataset release/checksum, place definitions,
ID mappings, counts and omission reasons. It is deliberately outside the importer
file patterns. **Keep this file with the export:** default Data Commons interfaces
do not automatically display these quality fields. An `observed` status does not
establish adequate precision, and missing precision is unknown.

For total poverty, the statistical variable is
[`sdg/SI_POV_NAHC`](https://datacommons.org/browser/sdg/SI_POV_NAHC), the national
poverty-line proportion. It is a broad national-line concept; INEI's
expenditure-based ENAHO method remains explicit in provenance and method metadata.
An export is not approval to treat differing national definitions as equivalent
or confirmation that Data Commons will accept a contribution.

For extreme poverty, the exporter defines
`peru_indicators/Count_Person_BelowINEIExtremeMonetaryPovertyLine_AsAFractionOf_Count_Person`.
It measures persons in households with monthly per-capita expenditure below
INEI's basic food-basket cost, as a percentage of persons. The MCF defines the
StatisticalVariable, an INEI poverty-status property, its enumeration and the
food-basket threshold value. It uses `Person`, `count`, `measuredValue`, and a
`Count_Person` denominator; observation values still use `Percent`, not fractions.
The definition and exact custom MCF are retained in `quality.json`.

This project-defined variable has not been accepted into the base Data Commons
graph. It does not reuse total poverty, international PPP poverty lines,
food-insecurity measures, or the US Census-specific `povertyStatus` property.
Published and calculated series keep distinct measurement methods and provenance;
the mapping does not make them interchangeable.

For water, the project-defined variable is
`peru_indicators/Count_ENAPRESUsualHouseholdResident_PublicWaterNetwork_AsAFractionOf_Count_ENAPRESUsualHouseholdResident`.
It preserves INEI's **usual household resident** denominator and the household's
**main** source: a public network inside the dwelling, outside the dwelling but
inside the building, or a public standpipe. Both treated and untreated water count.

Its six schema nodes define a usual-resident class derived from `Person`, the
denominator count variable, a main-source enumeration and public-network value,
the main-source property, and the percentage variable. The scoped class and
denominator make the household-residency eligibility explicit rather than
equating it with generic total population. They do not add new data: **no
denominator-count observations are generated**. Values remain percentages, and
the exact schema and original indicator definition accompany `quality.json`.

This variable does not assert drinking-water safety, continuous availability or
collection time. It is not equivalent to the WHO/SDG basic drinking-water measure, which
includes other improved sources and a collection-time condition, or to safely
managed drinking water. The project definition has not been adopted by the base
Data Commons graph. See [basic-services scope](basic-services.md) for the source
choices and survey vintage.

The total-poverty geographic crosswalk maps Peru and reviewed department reporting
areas to existing graph IDs. Lima Metropolitana maps to Lima Province
`wikidataId/Q579240` (43 districts, excluding Callao). It does not infer membership
from the graph's incomplete district list. Lima's other nine provinces have a
separate project-defined entity with explicit province membership; neither area
maps to the complete Lima Department. The reviewed 2016–2025 publication keeps
the same nine-province membership (Cuadro III.1, page 232, footnote 2), but uses
`peru_indicators/place/LimaProvincias_2016_2025` and a matching edition label. The
older `LimaProvincias_2015_2024` identity and export bytes remain unchanged. These
edition-specific identities do not assert a change in the geographic boundary
or automatically merge the two snapshots. Their place versions cannot be swapped.
Unknown place IDs, changed place versions,
different indicator definitions and unreviewed years fail explicitly.
Extreme-poverty exports reject regional observations until their mapping and
source coverage have been reviewed separately. Each indicator is checked against
its own dictionary definition; indicators are never combined in one export.
Water exports require the national `inei-enapres-2024-national` place version and
also reject regional observations. Using a poverty place version for water fails.

## Importer compatibility and validation

This exporter targets the official Python preprocessor at revision
[`6d320109242e1537d7736f444f0cea11ad195237`](https://github.com/datacommonsorg/import/tree/6d320109242e1537d7736f444f0cea11ad195237/simple).
That revision uses an `inputFiles` list and emits JSON-LD. It differs from the
older map-shaped configuration and SQLite workflow described in some Custom Data
Commons documentation. No importer dependencies are added to this package.

The pinned importer cannot faithfully preserve every MCF text literal. Before
creating the destination, the exporter rejects emitted metadata containing double
quotes, backslashes or U+0000–U+001F control characters, leading/trailing
whitespace, or the initial prefixes `dcid:`, `dcs:`, `schema:` and `l:` (which the
importer interprets as references). It does not silently alter source text.
Commas, apostrophes and ordinary Unicode remain supported. These restrictions
apply to MCF metadata, not notes retained only in `quality.json`. The behavior
comes from the pinned [MCF parser](https://github.com/datacommonsorg/import/blob/6d320109242e1537d7736f444f0cea11ad195237/simple/kg_util/mcf_parser.py).

Follow the [reproducible validation guide](datacommons-validation.md) for the
complete setup and the repository's offline checker. It compares all selected
observations and emitted schema against the preprocessor's output, including
units, geography, metadata and provenance.

To validate an export, create a separate Python 3.11 environment for that pinned
importer and install its `simple/requirements.txt`. From its `simple` directory:

```bash
python -m stats.main \
  --input_dir=/absolute/path/to/dc-input \
  --imports=inei_poverty \
  --output_dir=/absolute/path/to/new-validation-output \
  --max_workers=1
```

Inspect `preprocessor_reports/ingestion_report.json` and the JSON-LD shards.
Verify the number of exported observations, values, entity IDs, years, percent
unit and source/method IDs against `quality.json`. A successful preprocessor run
checks this file-format integration; it does not validate the statistical method,
prove boundary equivalence, import into the hosted Data Commons graph, or test a
Custom Data Commons website.

The pinned preprocessor was exercised offline on all three published national
extreme-poverty observations and the existing 81-row/78-row total-poverty exports
(include/exclude referential estimates). Validation checks the custom definition
nodes as well as the observation values, IDs, units, methods and provenance.
The three national water observations and all six custom schema nodes were also
validated through that offline preprocessor; no denominator observations appear.

Relevant upstream specifications:

- [Current input configuration](https://github.com/datacommonsorg/import/blob/6d320109242e1537d7736f444f0cea11ad195237/simple/stats/config/config.md)
- [Observation properties](https://github.com/datacommonsorg/import/blob/6d320109242e1537d7736f444f0cea11ad195237/simple/stats/constants.py)
- [Percent unit](https://datacommons.org/browser/Percent)
- [Defining statistical variables](https://docs.datacommons.org/custom_dc/custom_data.html#step-1-define-statistical-variables-in-mcf)
- [Custom properties and enumerations](https://docs.datacommons.org/custom_dc/custom_entities.html#step-1a-define-properties-of-the-entity-type-if-needed)
- [Existing proportion structure](https://datacommons.org/browser/Count_Person_18OrMoreYears_FoodInsecurity_AsAFractionOf_Count_Person_18OrMoreYears)
- [US Census poverty-status range](https://datacommons.org/browser/povertyStatus)
- [WHO basic drinking-water definition](https://www.who.int/data/gho/data/indicators/indicator-details/GHO/population-using-at-least-basic-drinking-water-services-%28-%29)
- [WHO/UNICEF drinking-water service levels](https://washdata.org/topics/drinking-water)
