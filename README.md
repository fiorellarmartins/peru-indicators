# peru-indicators

Indicadores del Perú, comparables y trazables hasta su fuente.

Comparable Peruvian indicators with explicit definitions, reproducible methods,
and traceable sources. Built on INEI data and
[inei-microdatos](https://github.com/fiorellarmartins/inei-microdatos).

**Early development.** The first version is an offline indicator dictionary.
It includes a sourced definition of monetary poverty in Spanish and English.
Datasets are separate; downloading and querying observations is not implemented yet.
The package has not been published to PyPI.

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

## Development

```bash
python -m pip install ".[test]"
python -m pytest
```

This is an independent project, not an official INEI product.

Code and project documentation are MIT licensed. Source datasets retain their
own terms and attribution requirements; each dataset release must record them.
