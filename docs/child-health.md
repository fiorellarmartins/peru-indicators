# Child stunting: definition, edition and precision

`under5_stunting_who_rate` measures the percentage of eligible children aged
0–59 months whose length/height-for-age score is below −2 standard deviations
relative to the WHO 2006 Child Growth Standard. Age and sex determine the reference. The
measure is called desnutrición crónica in ENDES; it is distinct from weight-for-age
underweight, weight-for-height wasting and anemia.

The denominator consists of eligible children who slept in the interviewed
household the previous night, with complete dates of birth and recorded height
and weight measurements. It is a survey estimate, not a census count or a
percentage calculated using the separate population-projection dataset.

## Selected publication and coverage

Dataset `inei-child-health-2025`, release `2026.12.11.4`, contains five national
annual observations for 2021–2025. Values come from the statistical annex to the
[ENDES 2025 main publication](https://www.gob.pe/es/institucion/inei/informes-publicaciones/8284085-peru-demographic-and-family-health-survey-endes-2025),
published in June 2026: workbook chapter 10, sheet `10.18.1`, row `Total`.
Supporting methodology identifies the WHO standard and eligibility rules;
the earlier preliminary PPR report is not the source of these observation values.

This first snapshot selects national coverage only. The source's other years,
urban/rural rows and other indicators require their own reviewed additions.
Dataset release status `preview` describes the project's selected coverage;
it is separate from INEI's publication status.

## Published precision

The recipe follows the cells' displayed one-decimal precision for percentages
and quality statistics, rather than exposing hidden spreadsheet decimals.

| Years | Supplied quality information |
|---|---|
| 2021 | Point estimate only; numeric precision remains unknown. |
| 2022–2025 | 95% confidence bounds, CV and the direct unweighted sample count. |

The additional column labelled `Desviación Estándar` is preserved in
`source_standard_deviation`, with its source label and cell. It is not silently
renamed `standard_error`. Do not reconstruct confidence bounds or other precision
from rounded values. Weighted sample counts are not included in this selected
extract and must not be interpreted as population counts.

All five selected estimates are unflagged in the table and use `status="observed"`.
This does not assert adequate precision for the 2021 estimate. The source's
referential and suppression rules remain documented in provenance.

## Download once, inspect locally

```python
import peru_indicators as pe

path = pe.download_dataset("inei-child-health-2025", release="2026.12.11.4", dest="data")
health = pe.load_dataset(path)
result = health.get("under5_stunting_who_rate", places=["pe"])
print(result.rows())
print(result.provenance)
print(health.coverage("under5_stunting_who_rate"))
```

The [source recipe](../recipes/CHILD_HEALTH_2025.md) rebuilds the snapshot from
explicit local inputs using the existing optional spreadsheet tools. Queries
require no spreadsheet dependency and make no network requests.

INEI attribution and source-specific reuse information remain with the dataset.
The package's software license does not relicense source data. Data Commons
export is unsupported until this indicator receives its own semantic review.
