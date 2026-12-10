# Build the INEI poverty dataset

This offline recipe reads an explicit local copy of INEI’s **Perú: Evolución de
la Pobreza Monetaria, 2015–2024** report and builds a separate dataset release.
It does not download inputs, publish releases or change the dataset catalog.

From a checkout with the package installed, obtain the [original report](https://cdn.www.gob.pe/uploads/document/file/8037677/6749463-evolucion-de-la-pobreza-monetaria-2015-2024.pdf?v=1748034232)
and install Poppler’s `pdftotext` separately. The recipe requires Python 3.11+
and checks the exact PDF SHA-256 before parsing. Its layout was verified with
Poppler 26.04.0; incompatible output causes an error rather than a partial dataset.

```bash
python -m recipes.inei_poverty_2024 \
  --pdf /path/to/inei-poverty-2015-2024.pdf \
  --output /path/outside/this/checkout/releases/2026.12.10.2
```

The output directory must not exist. The recipe validates the complete dataset
with `peru_indicators.load_dataset` and writes:

- `inei-monetary-poverty-2015-2024.json`: versioned observations and provenance.
- `catalog-entry.json`: coverage, file size, checksum and anticipated release URL.
- `validation-summary.json`: counts, referential estimates and unknown precision.

Verify the anticipated URL when publishing. Existing releases are never updated
or overwritten. The same recipe, definition snapshot, mapping and source bytes
produce the same output bytes. Generation metadata records their checksums and
recipe version. Generated data and source PDFs belong outside the code checkout.

## Coverage and interpretation

The recipe extracts Cuadro III.1, printed pages 219–220 (PDF pages 221–222):
**81 observations across 27 places for 2022–2024**, comprising the country and
the 26 departmental/reporting rows. This is a subset of the source report, not
its complete temporal/geographic coverage or a claim to the latest series.

Place IDs preserve two-digit INEI codes on the administrative areas. Callao is
`07`. Two reporting areas remain explicit:

- `inei:lima-metropolitana`: the 43 districts of Lima province (`1501`), excluding Callao.
- `inei:lima-provincias`: Barranca, Cajatambo, Canta, Cañete, Huaral, Huarochirí,
  Huaura, Oyón and Yauyos; excludes Lima province and Callao.

Neither is a whole Lima-department estimate (`15`). The mapping includes the
report footnotes and primary INEI sources for administrative-code crosschecks.

Published 2024 confidence intervals and CV are retained; CV **greater than 15%**
is marked `referential` according to the source note. Precision for 2022 and
2023 is unknown in this table and stays absent. `observed` indicates an available
estimate, not a guarantee of adequate precision. No rates are averaged or
summed to reconstruct national or regional values.

Source data: Instituto Nacional de Estadística e Informática (INEI), Encuesta
Nacional de Hogares. The report’s credits permit reproduction with INEI
attribution; no standard license identifier is stated. Those source-data terms
are separate from the project’s MIT software license.

Tests use synthetic values only:

```bash
python -m pytest tests/test_poverty_recipe.py
```
