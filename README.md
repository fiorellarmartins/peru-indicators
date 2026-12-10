# peru-indicators

Indicadores del Perú, comparables y trazables hasta su fuente.

Comparable Peruvian indicators with explicit definitions, reproducible methods,
and traceable sources. Built on INEI data and
[inei-microdatos](https://github.com/fiorellarmartins/inei-microdatos).

**Early development.** Includes an offline indicator dictionary and a reader for
separate local datasets. The dictionary contains a sourced definition of monetary
poverty in Spanish and English. The package has not been published to PyPI;
dataset downloads and published dataset releases are not available yet.

## Install from source

Requires Python 3.11 or newer. From a checkout of this repository:

```bash
python -m pip install .
```

## Discover and understand an indicator

```python
import peru_indicators as pe

matches = pe.search("pobreza")  # Also accepts English; ignores case and accents
definition = pe.describe("poverty_rate")

print(definition["label"]["es"])
print(definition["unit"])
print(definition["sources"])
```

Both functions return ordinary Python dictionaries (`search` returns a list).
They work offline and include no observation values. `describe` expects an exact
indicator ID; use `search` to find it. Empty or unmatched searches return `[]`.

## Query a selected dataset

Load a compatible dataset file that you obtained separately:

```python
dataset = pe.load_dataset("poverty.json")
print(dataset.release)

result = dataset.get("poverty_rate", places=["pe"], years=[2022, 2023, 2024])
print(result.rows())
print(result.provenance)
print(result.missing)
```

Queries use the dataset's definition snapshots and never download data or
contact its source URLs. Omit `places` or `years` to select all available values.
Place IDs must match the selected dataset; `pe` identifies Peru in the initial
national preview. IDs are strings, so geographic codes retain leading zeroes.

When several series exist for an indicator, select one with
`series="series-id"`. Published and calculated results are never mixed
automatically. Missing/suppressed values remain null; absent place/year pairs
appear in `result.missing`. An entirely unavailable query raises `ValueError`.

The initial reader accepts UTF-8 JSON with `schema_version: 1`, dataset `id` and
`release`, plus `indicators`, `places`, `sources`, `series`, and `observations`
lists. It supports annual observations and one geographic definition per place
within a file. Load-time validation checks references, duplicate observations,
units, values, and quality fields. The input file's SHA-256 fingerprint is
available as `dataset.sha256`; source-document hashes are provenance supplied by
the dataset, not an automatic check of the remote documents.

## Development

```bash
python -m pip install ".[test]"
python -m pytest
```

This is an independent project, not an official INEI product.

Code and project documentation are MIT licensed. Source datasets retain their
own terms and attribution requirements; each dataset release must record them.
