# June 30 population projections, 2018–2026

This recipe selects 234 published integer counts: Peru, the 24 departments and
the Constitutional Province of Callao, for each June 30 from 2018 through 2026.
The indicator is `projected_population_count` (`unit="count"`,
`population="persons"`), for both sexes and all ages. These are demographic
projections, not enumerated census counts or annual averages.

Download the [official workbook](https://cdn.www.gob.pe/uploads/document/file/8261096/6894980-peru-poblacion-total-proyectada-al-30-de-junio-de-cada-ano-segun-departamento-provincia-y-distrito-2018-2026.xlsx?v=1768402069)
outside the repository. Its pinned SHA-256 is
`9436df29b883fd4a9db3705040a6668ff4efe7047c2643249b6b6bedd90d5c8b`.

From the checkout root, using Python 3.11 or newer:

```bash
python -m pip install '.[recipes]'
python -m recipes.inei_population_2026 \
  --xlsx /absolute/path/to/population-projections-2018-2026.xlsx \
  --output /absolute/path/to/new-population-release
```

The optional `recipes` dependency pins `openpyxl==3.1.5`; ordinary package use
has no spreadsheet dependency. The recipe reads the verified source bytes once
and opens that in-memory snapshot in read-only mode with formulas visible.
Selected observations must be direct, nonnegative integer cells. Formulas,
missing cells, numeric UBIGEO codes, changed source labels, reordered years and
unexpected aggregate rows fail before the destination is created.

The output directory must be new. It receives
`inei-population-projections-2018-2026.json`, `catalog-entry.json` and
`validation-summary.json`; data release is `2026.12.11.3`. Raw inputs and generated
observations stay outside the code repository and package.

## Source edition and status

The [official publication page](https://www.gob.pe/es/institucion/inei/informes-publicaciones/6894980-peru-projected-total-population-as-of-june-30-of-each-year-according-department-province-and-district-2018-2026)
is dated December 31, 2025. The downloaded workbook's modified metadata says
January 9, 2026; this technical timestamp is retained separately, not asserted
to be a formal publication date. Each observation's reference date is June 30
of its own year.

Worksheet `POB. PROYECTADA 2018-2026`, cell A3 calls the information referential.
A2122 additionally calls it preliminary pending definitive 2025 census results.
The recipe preserves this **historical source qualification**; it makes no claim
about current census availability or whether newer projections exist.

All observations therefore have `status="referential"`; the dataset has
`source_status="preliminary"` and project release status `preview`. Here
referential status comes from the publication's qualification, **not a survey
CV threshold**. No confidence intervals, standard errors or CVs are invented.
The series remains `kind="published"`: INEI produced the projections and this
recipe copies its values. This is distinct from project-calculated estimates.

## Geography and reproducibility

The frozen metadata-only resource `geographies/inei_department_areas_v1.json`
records native text UBIGEO codes, exact source labels and rows. It carries no
population observations. The recipe adds the source-specific place version
`inei-population-projections-2018-2026-areas`.

- `pe` selects `000000`, the published national total.
- `01`–`25` select the department-level source codes ending in `0000`.
- `07` selects `070000`, Callao at department-equivalent level, without also
  selecting its province or district rows.
- `15` selects `150000`, the complete Lima department with all ten provinces,
  excluding Callao. It is not either poverty-specific Lima reporting area.

The recipe checks that department-level values sum to the published national
value, and Lima's ten province values sum to the published full-Lima value, in
every year. These are validation checks; source totals are never replaced by
calculated sums, and province observations are not added to the output.
Identical codes do not prove equivalent boundaries across source editions.

Generation metadata records source, recipe, frozen shared-helper, definition
and geography checksums plus the spreadsheet-reader version. A new edition
requires reviewing the source and geography again; it is not an unchecked file
replacement. No standard data license is inferred from the package's MIT
software license. INEI attribution is retained. Data Commons export remains
explicitly unsupported until this indicator and geography mapping are reviewed.
