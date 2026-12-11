# Public water network access

`public_water_network_population_rate` is the percentage of usual household
residents whose household's main water source is a public network. INEI includes
three sources: a connection inside the dwelling, a connection outside the
dwelling but inside the building, and a public standpipe.

The denominator is **people**, not households or dwellings. The measure includes
treated and untreated water. It does not establish drinking-water safety,
chlorination, continuous supply or a safely managed service.

## What this dataset includes

The first basic-services dataset contains the national observations for 2022,
2023 and 2024 from INEI's *Encuesta Nacional de Programas Presupuestales:
Resultados de los Programas Presupuestales, 2024*, published in
April 2025. It uses indicator 594, the Total row on page 51, and the definition
on page 267 of the [source report](https://proyectos.inei.gob.pe/iinei/srienaho/Descarga/DocumentosMetodologicos/2024-18/26_Resultados_Programas_Presupuestales_2024.pdf).

This is a bounded subset of one annual publication. The selected table is not
marked provisional; this project does not infer an explicit final status or
claim the latest available vintage. Other publications, denominators and
rolling-year estimates are separate series and are not substituted here.

| Choice | Meaning for users |
|---|---|
| People as the denominator | Interpret the result as a share of residents; household percentages answer a different question. |
| Main water source | Having another water source does not by itself qualify a household for this measure. |
| Annual observations | Each year represents the published annual estimate, not a quarter or rolling year. |
| National coverage first | Only `pe` is available; no regional values are inferred. |
| Separate topic and source edition | Load basic services separately from the poverty report, with its own source and method. |
| Published estimates | Values and available uncertainty come from INEI; the recipe does not estimate them from microdata. |
| Explicit source limits | Unknown uncertainty remains unknown; network access does not imply safe water. |

## Reproduce and inspect

Download the separately published snapshot explicitly:

```python
import peru_indicators as pe

path = pe.download_dataset(
    "inei-basic-services-2024", release="2026.12.10.4", dest="data"
)
water = pe.load_dataset(path)
```

Alternatively, follow the [water recipe](../recipes/WATER_2024.md) to rebuild a
local snapshot from the checksum-pinned report, then load the generated file:

```python
import peru_indicators as pe

water = pe.load_dataset("water-output/inei-basic-services-2024.json")
print(water.coverage("public_water_network_population_rate"))
result = water.get("public_water_network_population_rate", places=["pe"])
print(result.rows())
print(result.provenance)
```

The indicator's definition travels with the dataset. `water.indicators`,
`water.sources`, `water.series` and `water.metadata` expose the definition,
source location, estimation method, edition and generation checksums. Loading,
coverage and queries work offline.

## Data Commons scope

The [Data Commons exporter](datacommons.md) supports this national series through
a project-specific statistical variable. It preserves the usual-resident
denominator and the three main-source categories, including untreated water.

The export defines a scoped population class and denominator variable so the
survey's household-residency eligibility is explicit. These are definitions,
not invented population-count observations. The exported values remain the
published percentages; confidence intervals, standard errors, CVs and sample
counts stay in the accompanying quality file.

This mapping does not equate public-network access with basic or safely managed
drinking-water services, and it does not imply acceptance into the central Data
Commons graph. Regional water exports remain unsupported until their coverage
and geographic mapping are reviewed.
