# Population projections and geographic scope

`projected_population_count` describes INEI's published population projections
for **June 30 of each year**, measured as counts of persons. It is separate from
census enumeration and from census totals that include estimated omission.
A reference year does not turn a midyear projection into an annual average.

The first snapshot, `inei-population-projections-2018-2026`, release
`2026.12.11.3`, contains 234 observations: Peru and 25 department-level areas
over nine years. Those areas comprise 24 departments and the Constitutional
Province of Callao. Province and district rows in the workbook are excluded.

## Source edition and qualification

The [INEI publication](https://www.gob.pe/es/institucion/inei/informes-publicaciones/6894980-peru-projected-total-population-as-of-june-30-of-each-year-according-department-province-and-district-2018-2026)
is dated December 31, 2025. The pinned workbook's technical metadata records
January 9, 2026 as its modification date; that is not asserted to be a formal
publication or revision date.

The workbook labels its projections **preliminary and referential pending
definitive 2025 census results**. The snapshot preserves that historical source
qualification. It does not claim that definitive census results remain
unavailable today, that these projections incorporate them, or that this is the
latest available population vintage.

Every observation is marked `referential`, with a note explaining the source-wide
qualification. This is not the poverty survey's CV-greater-than-15% rule. No
confidence intervals, CVs or sample counts are supplied or inferred. A numeric
value remains discoverable through `coverage()` despite its qualification.

The recipe preserves direct published integer cells and their exact source
locators. Department-level totals reconcile to the published national count for
each year; this is a validation check, not a replacement for the national cell.
No population is calculated from microdata or interpolated between years.

## Full areas and reporting subsets

| Place ID | Meaning in this snapshot |
|---|---|
| `pe` | Peru, national total |
| `01`–`25` | Full department-level areas identified by INEI's UBIGEO codes |
| `07` | Constitutional Province of Callao, separate from Lima |
| `15` | Whole Lima department, including all ten provinces and excluding Callao |

The poverty datasets instead distinguish Lima Metropolitana (Lima province) and
the nine other provinces. Neither is equivalent to full Lima. Do not attach
full-Lima population to either poverty rate or infer population counts by
multiplying unrelated percentages. Matching a code or year alone does not
establish geographic or statistical compatibility across datasets.

New source recipes can reuse the reviewed, checksum-pinned
[department-area resource](../recipes/geographies/inei_department_areas_v1.json).
It contains geographic definitions and source locators, not population values.
Each dataset retains its own place version and source-boundary provenance;
reusing the resource requires reviewing those boundaries for the new source.
Historical poverty mappings remain unchanged.

## Use the existing local API

```python
import peru_indicators as pe

path = pe.download_dataset(
    "inei-population-projections-2018-2026", release="2026.12.11.3", dest="data"
)
population = pe.load_dataset(path)
result = population.get("projected_population_count", places=["pe", "15", "07"], years=[2025])
print(result.rows())
print(result.provenance)
print(population.coverage("projected_population_count"))
print(population.places)
```

Download is explicit; loading, queries, coverage and definition lookup stay
offline. The [source recipe](../recipes/POPULATION_2026.md) documents rebuilding
the snapshot with optional spreadsheet-reading tools. Ordinary library users
do not need those tools or the source workbook.

Population Data Commons export remains unsupported until its count unit,
projection concept, reference date and geographic mapping are separately
reviewed. Existing poverty and population-water exports remain available.
