# Extend the poverty dataset with national extreme poverty

Run this repository recipe with Python 3.11+, `peru-indicators` installed, Poppler's
`pdftotext` available, and an explicit local copy of the reviewed INEI report:

```sh
python -m recipes.inei_poverty_2024_extended \
  --pdf /path/to/inei-poverty-2015-2024.pdf \
  --output /path/to/new-data-release-directory
```

It produces release `2026.12.10.3` of `inei-monetary-poverty-2015-2024`, a catalog
entry and validation summary. It never downloads a source, overwrites an output
directory, or modifies an earlier release. Keep generated data outside the code
repository.

The source is [INEI's 2015–2024 report, published in 2025](https://cdn.www.gob.pe/uploads/document/file/8037677/6749463-evolucion-de-la-pobreza-monetaria-2015-2024.pdf?v=1748034232).
Its required SHA-256 is
`ed964c41c963f0ac5ce11b1713680ec93519838b9db0cd8fa139e6bb922d6c73`.

## Coverage

- `poverty_rate`: the original 81 observations, covering national and 26 INEI
  departmental/reporting areas for 2022–2024, reproduced by the unchanged original
  recipe. Its source, definitions, geographic mappings and observation rows remain
  unchanged.
- `extreme_poverty_rate`: three **national-only** observations for 2022–2024 from
  Cuadro III.4, Nacional row, printed page 223 / PDF page 225. They have a separate
  source locator and series ID, `inei-published-extreme-poverty`.

The catalog's place list is the union across indicators. It does not mean every
indicator has all 27 areas. Querying extreme poverty defaults to national data;
requesting an unsupported department raises a coverage error. No departmental
values are inferred from the report's robust-group intervals.

Extreme poverty uses the basic **food** basket threshold, defined in section 4.3,
printed page 72 / PDF page 74. It is distinct from total monetary poverty's food
and nonfood threshold and from international poverty lines. The dataset preserves
published 2024 confidence intervals and CV; 2022–2023 precision remains unknown.
CV greater than 15% is referential. Missing precision never means zero uncertainty.

## Reproducibility

The extension pins the original recipe, mapping and definition bytes as well as
the new extreme-poverty definition. Changed inputs require review. Generation
metadata records the new recipe and definition hashes and retains the original
recipe's full generation metadata. The national extreme-poverty rate must not
exceed the corresponding total-poverty rate. Synthetic tests cover table parsing,
quality rules, unchanged original rows, distinct series and mixed coverage.

The result remains a preview subset of one publication vintage, not complete
source coverage or a claim to the latest available series. INEI's source
reproduction terms and attribution remain separate from the code's MIT license.
