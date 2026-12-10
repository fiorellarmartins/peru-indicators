# Export to the Data Commons preprocessor

The first exporter supports the reviewed INEI 2015–2024 monetary-poverty dataset,
with observations for 2022–2024. It writes local files; it does not publish data,
contact Data Commons, or start a website.

Only `poverty_rate` has a reviewed statistical-variable mapping. A dataset may
also contain `extreme_poverty_rate`, but exporting that indicator is rejected;
the national food-basket threshold must not be mapped to total poverty or an
international-dollar extreme-poverty threshold.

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

The statistical variable is
[`sdg/SI_POV_NAHC`](https://datacommons.org/browser/sdg/SI_POV_NAHC), the national
poverty-line proportion. It is a broad national-line concept; INEI's
expenditure-based ENAHO method remains explicit in provenance and method metadata.
An export is not approval to treat differing national definitions as equivalent
or confirmation that Data Commons will accept a contribution.

The bounded geographic crosswalk maps Peru and reviewed department reporting
areas to existing graph IDs. Lima Metropolitana maps to Lima Province
`wikidataId/Q579240` (43 districts, excluding Callao). It does not infer membership
from the graph's incomplete district list. Lima's other nine provinces have a
separate project-defined entity with explicit province membership; neither area
maps to the complete Lima Department. Unknown place IDs, changed place versions,
different indicator definitions and unreviewed years fail explicitly.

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

Relevant upstream specifications:

- [Current input configuration](https://github.com/datacommonsorg/import/blob/6d320109242e1537d7736f444f0cea11ad195237/simple/stats/config/config.md)
- [Observation properties](https://github.com/datacommonsorg/import/blob/6d320109242e1537d7736f444f0cea11ad195237/simple/stats/constants.py)
- [Percent unit](https://datacommons.org/browser/Percent)
