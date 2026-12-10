# Export to the Data Commons preprocessor

The first exporter supports the reviewed INEI 2015–2024 monetary-poverty dataset,
with observations for 2022–2024. It writes local files; it does not publish data,
contact Data Commons, or start a website.

`poverty_rate` supports the reviewed national and departmental/reporting areas.
`extreme_poverty_rate` supports national observations only and defines a separate
project-specific variable for INEI's food-basket expenditure threshold.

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
```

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

The total-poverty geographic crosswalk maps Peru and reviewed department reporting
areas to existing graph IDs. Lima Metropolitana maps to Lima Province
`wikidataId/Q579240` (43 districts, excluding Callao). It does not infer membership
from the graph's incomplete district list. Lima's other nine provinces have a
separate project-defined entity with explicit province membership; neither area
maps to the complete Lima Department. Unknown place IDs, changed place versions,
different indicator definitions and unreviewed years fail explicitly.
Extreme-poverty exports reject regional observations until their mapping and
source coverage have been reviewed separately. Each indicator is checked against
its own dictionary definition; total and extreme poverty are never combined in
one export.

## Importer compatibility and validation

This exporter targets the official Python preprocessor at revision
[`6d320109242e1537d7736f444f0cea11ad195237`](https://github.com/datacommonsorg/import/tree/6d320109242e1537d7736f444f0cea11ad195237/simple).
That revision uses an `inputFiles` list and emits JSON-LD. It differs from the
older map-shaped configuration and SQLite workflow described in some Custom Data
Commons documentation. No importer dependencies are added to this package.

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

Relevant upstream specifications:

- [Current input configuration](https://github.com/datacommonsorg/import/blob/6d320109242e1537d7736f444f0cea11ad195237/simple/stats/config/config.md)
- [Observation properties](https://github.com/datacommonsorg/import/blob/6d320109242e1537d7736f444f0cea11ad195237/simple/stats/constants.py)
- [Percent unit](https://datacommons.org/browser/Percent)
- [Defining statistical variables](https://docs.datacommons.org/custom_dc/custom_data.html#step-1-define-statistical-variables-in-mcf)
- [Custom properties and enumerations](https://docs.datacommons.org/custom_dc/custom_entities.html#step-1a-define-properties-of-the-entity-type-if-needed)
- [Existing proportion structure](https://datacommons.org/browser/Count_Person_18OrMoreYears_FoodInsecurity_AsAFractionOf_Count_Person_18OrMoreYears)
- [US Census poverty-status range](https://datacommons.org/browser/povertyStatus)
