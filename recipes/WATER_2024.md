# Build the national public-water-network preview

This independent recipe builds three national annual observations, for 2022-2024,
from INEI's **Encuesta Nacional de Programas Presupuestales: Resultados de los
Programas Presupuestales, 2024**, published in April 2025. It creates dataset
`inei-basic-services-2024`, release `2026.12.10.4`, separately from the poverty
series. Existing datasets and recipes remain unchanged.

## What the indicator measures

`public_water_network_population_rate` is the percentage of usual household
residents whose household's **main** water source is one of these ENAPRES
question 135 categories:

- A public network inside the dwelling (code 1).
- A public network outside the dwelling but inside the building (code 2).
- A public standpipe, or *pilón/pileta de uso público* (code 3).

The denominator is persons, not households or dwellings. Usual residency follows
the source's household membership and six-month presence/absence rules. The
network may supply treated or untreated water. This indicator does not establish
safe drinking water, chlorination or continuous service.

The source methodology identifies annual observations and comparability of 2024
with 2013-2023. This preview includes only 2022-2024 and only the national `Total`
row. It does not include urban/rural or departmental estimates, other services,
or a claim to the latest series. The selected table is not marked provisional;
the project does not label it final. Dataset `status: preview` describes the
project's limited extract, independently of the source's publication status.

## Run offline

Use Python 3.11+, the package installed from this checkout, and Poppler's
`pdftotext` installed separately. Obtain the [original INEI publication](https://proyectos.inei.gob.pe/iinei/srienaho/Descarga/DocumentosMetodologicos/2024-18/26_Resultados_Programas_Presupuestales_2024.pdf)
and pass its local path explicitly:

```bash
python -m recipes.inei_water_2024 \
  --pdf /path/to/enapres-results-2024.pdf \
  --output /path/outside/the/checkout/water-release-2026.12.10.4
```

The required PDF SHA-256 is
`e801808a18cd6f3539d48f023cbe568ce1a56cc7a33ac593f9377de3a5b91a1e`.
The recipe verifies it before running Poppler, reads from a private snapshot of
those bytes, and checks the exact table and methodological wording. It does not
download a source or install tools. It was verified with Poppler 26.04.0;
incompatible extraction layouts fail rather than silently changing columns.

The output directory must not exist. The recipe validates the complete dataset
before creating:

- `inei-basic-services-2024.json`: observations, definitions and provenance.
- `catalog-entry.json`: coverage, checksum, byte size and anticipated release URL.
- `validation-summary.json`: coverage and validation results.

A failed write removes newly created output files. Existing directories are
never overwritten. Verify the anticipated URL when publishing; the recipe does
not publish a release or update the catalog. Keep source PDFs and generated
observation files outside the code repository.

## Precision and provenance

The exact source locations are indicator 594's table on printed/PDF page 51,
quality footnotes on page 52, and methodology on page 267. All three national
estimates are unflagged in the source. Its `a/` marker identifies referential
results with insufficient sample cases and CV greater than 15%; a changed or
flagged national row requires review and is rejected by this bounded recipe.

For 2024, the recipe retains the published 95% confidence interval, CV, standard
error in percentage points, and unweighted sample count. Bounds are not
recalculated from rounded standard error. The 2022/2023 numeric uncertainty and
sample counts are not provided in this table and remain absent. Their
referential classification is available from the table flags; absence of an
`a/` flag does not supply a numeric uncertainty estimate.

The source PDF and standalone definition bytes are pinned. Generation metadata
records their hashes and the recipe's own hash. Identical reviewed inputs and
recipe bytes produce identical outputs. Changed definitions require review;
corrections must receive a new data release rather than replacing published
assets. The package can load, query and describe this coverage offline. Data
Commons export uses a project-specific definition that preserves the ENAPRES
usual-household-resident denominator and public-network main-source categories.
It does not equate this measure with safe drinking water or household coverage.
See the [mapping](../docs/datacommons.md) and
[reproducible validation workflow](../docs/datacommons-validation.md).

Attribution: Instituto Nacional de Estadística e Informática - Encuesta Nacional
de Programas Presupuestales. No explicit license or reproduction grant was
identified in this publication. The software's MIT license does not relicense
source data; the dataset records `license_id: null` and preserves attribution.

Tests contain invented values only:

```bash
python -m pytest tests/test_water_recipe.py
```
