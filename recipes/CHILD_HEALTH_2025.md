# National child stunting from ENDES 2025

This recipe copies five national annual percentages, 2021–2025, from the
June 2026 ENDES main publication's complementary workbook. The indicator
`under5_stunting_who_rate` measures height-for-age below minus two standard
deviations of the WHO 2006 Child Growth Standards. It includes severe cases;
it is not a measure of wasting, underweight-for-age or anemia.

The denominator is eligible de-facto children aged 0–59 months with complete
birth dates and both height and weight measurements. De-facto children slept
in the interviewed household the previous night. ENDES measures recumbent
length below age two and standing height from age two. The published estimates
are weighted percentages, not percentages of all resident children or households.

## Inputs and reconstruction

The [main publication page](https://www.gob.pe/es/institucion/inei/informes-publicaciones/8284085-peru-demographic-and-family-health-survey-endes-2025)
is dated June 19, 2026. Download the
[complementary archive](https://www.inei.gob.pe/media/MenuRecursivo/publicaciones_digitales/Est/Lib2089/informacion_complementaria.zip)
outside the checkout and extract only its aggregate workbook member:

`Cuadros_Estadisticos/Cap. 10/Cap. 10_2025.XLSX`

The archive also contains other material, including microdata; this recipe does
not read it. Archive SHA-256 is
`0bd5763afe7a074505400419f936c82b81f6af904dc17c65cc8094e04a828dc5`.
The extracted workbook must have SHA-256
`bdc8d629c2fcbdd7215ad44e910153655f4a2dcd61e3ca0be8274b676b7890e8`.
The builder checks the workbook checksum before opening it. Archive identity is
recorded for traceability; the command accepts the already extracted workbook.

From the checkout root, using Python 3.11 or newer:

```bash
python -m pip install '.[recipes]'
python -m recipes.inei_child_health_2025 \
  --xlsx '/absolute/path/to/Cap. 10_2025.XLSX' \
  --output /absolute/path/to/new-child-health-release
```

The optional builder pins `openpyxl==3.1.5`. Ordinary library queries have no
spreadsheet dependency. Input bytes are read once and opened in memory, in
read-only mode with formulas visible. Unexpected formulas, cell types, display
formats, headers, duplicate Total rows or changed eligibility/quality notes fail.
No network request or microdata estimation occurs during the build.

The new output directory receives `inei-child-health-2025.json`,
`catalog-entry.json` and `validation-summary.json`, for release `2026.12.11.4`.
An existing destination is left untouched. Raw inputs and generated observations
remain separate from the package and code repository.

## Exact source selection and precision

Worksheet `10.18.1`, Total row 9, supplies the point values at AB9, AD9, AP9,
BB9 and BN9. The 2022–2025 blocks also supply 95% confidence limits, CVs and
unweighted sample sizes. Worksheet `10.18` cell A53 gives the age, WHO criterion
and complete-measurement eligibility. The
[main report, physical page 239](https://www.inei.gob.pe/media/MenuRecursivo/publicaciones_digitales/Est/Lib2089/libro.pdf#page=239)
confirms the WHO 2006 standard and the displayed national series.

Percentages and uncertainty retain the workbook's **one-decimal display**,
using decimal rounding with ties away from zero; hidden floating-point digits
are not presented as additional published precision. Unweighted sample counts
are copied as exact integers. Confidence limits are never clipped or borrowed
from another year. The selected 2021 historical column supplies no numeric
uncertainty or sample size, so those fields remain absent.

The column labeled `Desviación Estándar` is retained as a
`source_standard_deviation` object with its displayed value, original label and
source cell. It is not silently renamed `standard_error` or assigned a different
statistical interpretation. Weighted sample counts, annual differences and
significance tests are outside this bounded subset; no population denominator
count is created.

The source marks estimates with CV greater than 15% through 49.9% in parentheses
as referential, and suppresses those at 50% or above with `¬`. The selected
national observations are unflagged, and the four supplied CVs are below the
threshold. Their status is `observed`; that alone does not establish adequate
precision, particularly for 2021. Changed flags or CVs outside this reviewed
national scope fail rather than being silently reclassified.

## Edition and methodological provenance

The selected main-publication table is not marked preliminary; the project does
not infer explicit final status or claim it is the latest vintage. The separate
[May 2026 preliminary PPR report](https://proyectos.inei.gob.pe/endes/2025/ppr/Informe_Indicadores_de_Resultados_de_los_Programas_Presupuestales_ENDES_2025.pdf)
is used only for methodological support, physical pages 163–165: de-facto
eligibility, age/sex standardization and length/height measurement. Its values
are not substituted for the June main edition.

The definition records exact supporting PDF hashes. Generation metadata records
those reviewed source hashes plus workbook, recipe, definition and frozen-helper
hashes and the spreadsheet-reader version. The builder revalidates the workbook
and definition resource; it does not download or reparse supporting PDFs.
INEI-ENDES attribution is preserved. No explicit reproduction grant or standard
data license was identified in these sources; the package MIT license does not
relicense their data.

The snapshot is national only and uses the source-specific place version
`inei-endes-2025-national`. Data Commons export is unsupported until this
indicator's eligibility, WHO standard and geographic mapping receive a separate
review. Existing export mappings are unchanged.
