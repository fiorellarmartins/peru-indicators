# Reproduce the 2016–2025 poverty preview

This recipe creates the separate dataset `inei-monetary-poverty-2016-2025`,
release `2026.12.11.1`. It reads a local, checksum-pinned INEI report and uses
the versioned [shared recipe support](../docs/recipes.md). It never downloads
inputs, changes previous releases, or overwrites an output directory.

## Scope and choices

| Indicator | Coverage | Source |
| --- | --- | --- |
| `poverty_rate` | National and 26 departmental/reporting areas, 2016–2025: 270 observations | Cuadro III.1, printed/PDF pages 231–232 |
| `extreme_poverty_rate` | National only, 2016–2025: 10 observations | Cuadro III.4, printed/PDF page 235 |

Values retain the PDF's published **one decimal place**. The companion Excel
annex stores additional digits; those are not substituted for the published
values. The selected Excel cells, with their one-decimal formatting, were
independently checked against all 280 PDF estimates and all 84 confidence-bound
and CV fields. Production extraction requires only Poppler, not Excel tooling.

Confidence intervals and coefficients of variation belong to **2025 only** in
these tables. Earlier precision and referential classification remain unknown;
an `observed` status does not establish adequate precision. The source's rule
marks estimates with CV greater than 15% as `referential`. Significance stars
apply to differences between years, not to individual estimate quality.

Lima Metropolitana means Lima province's 43 districts, excluding Callao.
`inei:lima-provincias` means the nine other provinces: Barranca, Cajatambo,
Canta, Cañete, Huaral, Huarochirí, Huaura, Oyón and Yauyos. The recipe reuses
the checksum-pinned administrative crosswalk after reviewing these unchanged
boundaries in page 232's footnotes, and assigns the new edition's place version
and source locators. Combined Lima Metropolitana plus Callao rows elsewhere in
the report are excluded. Extreme-poverty departmental robust-group intervals
are not individual departmental observations and are excluded.

The report defines these expenditure-based proportions of persons in section
4.1, page 67, with extreme poverty also described in section 4.3, page 77.
Total poverty uses the basic food and non-food basket; extreme poverty uses
the basic food basket. Existing indicator meanings are unchanged.

This is a source-vintage-specific preview, not complete coverage of every table
or a claim to the latest available series. All 84 overlapping point estimates
from release `2026.12.10.3` match this edition at published precision. That
comparison does not establish identical raw estimates, uncertainty or survey
inputs. No precision is borrowed from the older release.

## Explicit setup and build

From the repository root, install the package and Poppler (`pdftotext`) yourself.
For example, on macOS:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
brew install poppler
```

Download the report explicitly into a data directory outside the repository:

```sh
mkdir -p ../peru-indicators-data/inputs/poverty-2025
curl --fail --location 'https://cdn.www.gob.pe/uploads/document/file/9911812/8088591-peru-evolucion-de-la-pobreza-monetaria-2016-2025.pdf?v=1777997141' --output ../peru-indicators-data/inputs/poverty-2025/report.pdf
.venv/bin/python -m recipes.inei_poverty_2025 --pdf ../peru-indicators-data/inputs/poverty-2025/report.pdf --output ../peru-indicators-data/builds/poverty-2025-first
```

The PDF SHA-256 must be
`475cc9c6b9c3539eef644a0b19551f0974cb78430777520b0a56f2869cadfe9c`.
The recipe verifies it before extracting pages from a private snapshot. It also
pins the helper, geographic crosswalk and two definition files. Changed bytes,
unexpected columns, labels, boundaries, precision rules or coverage fail with
an error rather than silently creating a new interpretation. Only known
Poppler glyph-spacing artifacts are accepted.

The new directory contains the dataset JSON, `catalog-entry.json` and
`validation-summary.json`. A second run into another new directory produces
identical files. Generation metadata records all interpretation-input hashes.
Keep the source, generated data and validation artifacts outside the code
repository. The dataset catalog's place/year lists are a union; query
`dataset.coverage("extreme_poverty_rate")` for its national-only coverage.

## Primary sources and attribution

The [INEI publication page](https://www.gob.pe/institucion/inei/informes-publicaciones/8088591-peru-evolucion-de-la-pobreza-monetaria-2016-2025)
is dated 5 May 2026 and links both the PDF and the
[Excel annex archive](https://cdn.www.gob.pe/uploads/document/file/9925114/8088591-anexo-estadistico-en-exce.zip?v=1778104566).
For an independent annex check:

| Input | SHA-256 / locators |
| --- | --- |
| Annex ZIP | `d17ba9bd74928629e446b83d27b5648f0342338072b3bb1dfbe7be7f5ce606c4` |
| ZIP member `03_FGT de Pobreza 2016-2025_informe.xlsx` | `eac168953a0d2f085bf296de7a8fc6a422d7ea9e75b691e25257fa4970f0f47b` |
| Total poverty | Sheet `3.1`, national `B10:N10`, departmental/reporting rows `B40:N65` |
| National extreme poverty | Sheet `3.4`, `B10:N10` |

In both sheets, B:K are 2016–2025 estimates and L:N are the 2025 lower/upper
confidence bounds and CV. Formula columns for differences are not input values.

Attribute the observations to **Instituto Nacional de Estadística e Informática
(INEI), Encuesta Nacional de Hogares, 2016–2025**. The PDF's credits on page 2
permit total or partial reproduction with attribution to INEI; they state no
standard license identifier. These source reproduction terms are distinct
from the library code's MIT license.
