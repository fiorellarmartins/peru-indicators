# peru-indicators

Indicadores del Perú, comparables y trazables hasta su fuente.

Comparable Peruvian indicators with explicit definitions, reproducible methods,
and traceable sources. Built on INEI data and
[inei-microdatos](https://github.com/fiorellarmartins/inei-microdatos).

**Early development.** An offline indicator dictionary, explicit dataset downloads,
local queries, reproducible source recipes, and a verified Data Commons export.
Datasets stay separate from the package and are grouped by topic and source
edition. The library is available on [PyPI](https://pypi.org/project/peru-indicators/).

The [2016–2025 poverty snapshot](https://github.com/fiorellarmartins/peru-indicators/releases/tag/data/2026.12.11.1)
contains 280 observations: total monetary poverty for Peru and 26 INEI reporting
areas over ten years, plus ten national extreme-poverty observations. It preserves
the source's two Lima areas and published 2025 uncertainty. Older snapshots remain
available unchanged.

The [2025 basic-services snapshot](https://github.com/fiorellarmartins/peru-indicators/releases/tag/data/2026.12.11.2)
contains 33 national observations for 2015–2025: household water-network coverage,
household sanitary-excreta disposal and dwelling electricity-network coverage.
The [2024 population-water snapshot](https://github.com/fiorellarmartins/peru-indicators/releases/tag/data/2026.12.10.4)
still supplies three national person-based observations for 2022–2024. Household,
dwelling and person percentages answer different questions and have separate IDs.

The [population projection snapshot](https://github.com/fiorellarmartins/peru-indicators/releases/tag/data/2026.12.11.3)
adds 234 published June 30 counts for 2018–2026: Peru, 24 departments and Callao.
It preserves the source edition's preliminary/referential qualification. These
are projections, separate from census counts; full Lima and Callao stay distinct.

The [child-health snapshot](https://github.com/fiorellarmartins/peru-indicators/releases/tag/data/2026.12.11.4)
adds five national estimates of under-five stunting for 2021–2025, using the WHO
2006 growth standard. Published uncertainty is retained for 2022–2025; the
selected table supplies no numeric precision for 2021.

## How the pieces fit

| Part | What it does | Why it is separate |
|---|---|---|
| Dictionary | Defines each indicator, denominator and unit offline. | Understanding a measure does not require downloading its data. |
| Dataset | Holds one topic/source-edition snapshot with definitions and provenance. | Different surveys and editions keep their own methods and coverage. |
| Download | Retrieves an explicitly selected release and verifies its checksum. | Queries use a known snapshot; they do not silently update it. |
| Query | Reads the local snapshot and exposes values, quality and exact coverage. | Missing or unavailable observations remain distinguishable from zero. |
| Recipe | Rebuilds a snapshot from pinned source inputs. | Anyone can inspect how published values became observations. |
| Export | Converts only measures with reviewed semantic mappings. | Similar labels do not establish equivalent statistical definitions. |

See the [source inventory](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/sources.md)
for implemented coverage, candidate source families and the requirements for
turning a new source into a reproducible dataset.

## Install

Requires Python 3.11 or newer. Install the current library release from PyPI:

```bash
python -m pip install peru-indicators==0.8.0
```

The wheel contains the dictionary and library, with zero runtime dependencies.
Download a selected dataset separately as shown below. The identical wheel and
source archive, with SHA-256 checksums, are also available in the
[GitHub release](https://github.com/fiorellarmartins/peru-indicators/releases/tag/v0.8.0).

### Install from source

From a checkout of this repository:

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

The dictionary distinguishes `poverty_rate` (food and nonfood basic needs) from
`extreme_poverty_rate` (the basic food basket only). Both use INEI's national,
expenditure-based definitions; neither is an international-dollar poverty line.
`public_water_network_population_rate` measures people whose household’s main
water source is a public network, including public standpipes. It includes
treated and untreated water; it does not measure drinking-water safety. See
[basic-services definitions and scope](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/basic-services.md).

A definition in the dictionary does not imply that every dataset release has
observations for it. Inspect the selected dataset's `indicators` and `series`.

## Select, download, then query

List the available datasets and explicitly choose a version to download:

```python
available = pe.list_datasets()  # Fetches the small catalog, not the datasets

path = pe.download_dataset(
    "inei-monetary-poverty-2016-2025",
    release="2026.12.11.1",
    dest="data",
)

dataset = pe.load_dataset(path)
print(dataset.release)

result = dataset.get("poverty_rate", places=["pe"], years=[2022, 2023, 2024])
print(result.rows())
print(result.provenance)
print(result.missing)

extreme = dataset.get("extreme_poverty_rate", places=["pe"], years=[2022, 2023, 2024])
print(extreme.rows())
```

This edition supplies total and national extreme poverty for 2016–2025.
Published confidence bounds and CVs are available for 2025; earlier numeric
precision is unknown in this source table. Extreme poverty has its own
`inei-published-extreme-poverty` series and national coverage only. Departmental
robust-group intervals are not individual point estimates and are not included.

Basic services use a separate topic/source-edition dataset with the same API:

```python
water_path = pe.download_dataset(
    "inei-basic-services-2024", release="2026.12.10.4", dest="data"
)
water = pe.load_dataset(water_path)
print(water.coverage("public_water_network_population_rate"))
print(water.get("public_water_network_population_rate", places=["pe"]).rows())
```

The definition measures people, not households, and does not establish water
safety or continuous service. The source edition and limitations are explained
in [basic services](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/basic-services.md).


The newer services edition has different denominators and its own dataset:

```python
services_path = pe.download_dataset(
    "inei-basic-services-2025", release="2026.12.11.2", dest="data"
)
services = pe.load_dataset(services_path)
print(services.get("sanitary_excreta_disposal_household_rate", places=["pe"]).rows())
print(services.get("public_electricity_network_dwelling_rate", places=["pe"]).rows())
```

`public_water_network_household_rate` is also available in that snapshot. It
measures households, so it does not replace the population-water series. The
sanitation definition includes public sewerage and qualifying latrines; the
electricity definition measures dwelling connections. These tables provide no
numeric precision, which remains unknown. Collection-interruption notes are
preserved in the dataset.

Population uses the same explicit download and local query workflow:

```python
population_path = pe.download_dataset(
    "inei-population-projections-2018-2026", release="2026.12.11.3", dest="data"
)
population = pe.load_dataset(population_path)
print(population.get("projected_population_count", places=["pe", "15", "07"], years=[2025]).rows())
print(population.places)
```

Here `"15"` means the whole Lima department and `"07"` means Callao. Neither is
an alias for the poverty dataset's Lima subsets. Values count persons on June 30;
they are not percentages or annual averages. All selected values retain the
source's preliminary/referential qualification, which is unrelated to the poverty
survey's CV threshold. See [population definitions and geography](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/population.md).

Child health follows the same workflow:

```python
health_path = pe.download_dataset(
    "inei-child-health-2025", release="2026.12.11.4", dest="data"
)
health = pe.load_dataset(health_path)
print(health.get("under5_stunting_who_rate", places=["pe"]).rows())
print(health.coverage("under5_stunting_who_rate"))
```

This is a survey percentage of eligible children aged 0–59 months, not a count
of all children. See [child-health definitions and precision](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/child-health.md)
for the measurement criteria and interpretation of the source's quality fields.

Inspect `dataset.metadata` for the source edition, release status, and generation
checksums. Query provenance preserves this information alongside the selected
definitions, places and sources. Returned metadata and rows are independent
copies; see [metadata and provenance](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/metadata.md).

`list_datasets()` returns metadata dictionaries, including available indicator
IDs, place IDs, years, source edition, and download size. It does not select a
dataset for you. `download_dataset()` requires an exact release and returns its
local `Path`; there is no automatic “latest” upgrade.

Catalog coverage lists describe the dataset as a whole. Different indicators
can cover different places or years. Inspect one indicator's coverage locally:

```python
print(dataset.coverage("extreme_poverty_rate"))
# {'indicator_id': 'extreme_poverty_rate',
#  'series_id': 'inei-published-extreme-poverty',
#  'places': [{'place_id': 'pe',
#              'years_with_values': [2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025],
#              'years_without_values': []}]}
```

Coverage separates numeric values (including zero and referential estimates)
from explicit missing/suppressed records. Absent place/year pairs appear in
neither list. See [coverage discovery](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/coverage.md).
Queries select one indicator and series, and explicitly requested places without
coverage raise an error.

Only listing and downloading require a connection. Downloading checks the
catalog, retrieves the selected file, and verifies its size, SHA-256, format,
identity, and coverage before installing it. Repeating a download reuses an
identical local file, although it still checks the online catalog. A conflicting
local file is left untouched and reported as an error. Downloads use HTTPS and
currently support JSON datasets up to 100 MiB.

Already have a compatible file? Use `pe.load_dataset("poverty.json")` directly.
Queries use the dataset's definition snapshots and never download data or
contact its source URLs. Omit `places` or `years` to select all available values.
Place IDs must match the selected dataset; `pe` identifies Peru in the initial
datasets. Administrative-area IDs retain two-digit INEI codes (for example,
`"01"` for Amazonas and `"07"` for Callao). The two Lima reporting areas use
`"inei:lima-metropolitana"` and `"inei:lima-provincias"`; neither is a whole Lima
department estimate. Inspect `dataset.places` for labels and exact definitions.
IDs are strings, so geographic codes retain leading zeroes.

The metadata catalog lives in [`datasets/index.json`](https://github.com/fiorellarmartins/peru-indicators/blob/main/datasets/index.json),
outside the Python package. The observation files live in GitHub release assets.
New data releases can be added without republishing the library. Both download
functions accept `catalog_url=` for an alternative compatible HTTPS catalog.
Published assets and catalog entries for an existing release must remain
unchanged; corrections receive a new release ID.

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

## Reproduce the published datasets

New editions use [shared, versioned recipe tools](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/recipes.md)
for verified input snapshots and validated output bundles. Their source-specific
parsers retain exact definitions, column checks and quality rules. The
[2016–2025 poverty recipe](https://github.com/fiorellarmartins/peru-indicators/blob/main/recipes/POVERTY_2025.md)
and [2025 services recipe](https://github.com/fiorellarmartins/peru-indicators/blob/main/recipes/SERVICES_2025.md)
reuse these tools and pin their dependencies. The
[population recipe](https://github.com/fiorellarmartins/peru-indicators/blob/main/recipes/POPULATION_2026.md)
reads a verified spreadsheet snapshot with an optional builder dependency and
reuses a reviewed geography resource. Historical recipes below remain unchanged.

The [offline source recipe](https://github.com/fiorellarmartins/peru-indicators/blob/main/recipes/README.md) builds historical release `2026.12.10.2`: 81 observations from an
explicit local copy of the checksum-pinned 2015–2024 INEI report. It preserves source
locators and hashes, validates all observations, and writes new output files
outside the package.

The [extended poverty recipe](https://github.com/fiorellarmartins/peru-indicators/blob/main/recipes/EXTREME_POVERTY.md)
preserves those 81 observations and adds national extreme monetary poverty for
2022–2024 from the same report. Its separate output records both recipes' input
hashes and preserves the different geographic coverage of the two indicators.

The [ENAHO diagnostic](https://github.com/fiorellarmartins/peru-indicators/blob/main/recipes/ENAHO.md) independently recomputes the national
2024 point rate from a separately downloaded Sumaria archive and compares its
rounded value with this published series. It produces a validation report, not
a calculated series, and does not estimate survey uncertainty.

The independent [water recipe](https://github.com/fiorellarmartins/peru-indicators/blob/main/recipes/WATER_2024.md)
builds a national 2022–2024 public-network water series from the annual ENAPRES
2024 publication. It keeps its own source definition and checksums.

## Export for Data Commons

```python
from peru_indicators.exports import export_datacommons

export_datacommons(
    dataset,
    "dc-input/inei_poverty",
    indicator_id="poverty_rate",
    series="inei-published",
    referential="exclude",
)

export_datacommons(
    dataset,
    "dc-input/inei_extreme_poverty",
    indicator_id="extreme_poverty_rate",
    series="inei-published-extreme-poverty",
    referential="exclude",
)
```

This explicit offline operation writes a new directory for the
[pinned official Data Commons preprocessor](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/datacommons.md), plus a quality
and provenance manifest. Choose whether to include referential estimates on each
export; standard Data Commons views do not automatically display their flags or
confidence intervals. Missing values never become zero. This format has been
round-trip checked with the official preprocessor; it does not publish to the
central Data Commons graph or establish a partnership.

Total poverty retains its reviewed national-poverty-line mapping. National
extreme poverty uses a project-specific variable with INEI's food-basket
definition, included in the export. It is distinct from international-dollar
poverty measures and does not imply adoption by the central Data Commons graph.
National public-network water uses a project-specific definition with ENAPRES's
usual-household-resident denominator and main-source categories. It does not
claim safe drinking water or reuse a household-based measure.

```python
export_datacommons(
    water,  # Loaded explicitly in the water example above
    "dc-input/inei_water",
    indicator_id="public_water_network_population_rate",
    series="inei-enapres-published-water-network",
    referential="exclude",
)
```

The newer household-water, household-sanitation and dwelling-electricity
indicators, population projections and child-health estimates are queryable locally but do not yet have
reviewed Data Commons mappings; exporting them fails explicitly.

The [reproducible validation guide](https://github.com/fiorellarmartins/peru-indicators/blob/main/docs/datacommons-validation.md)
provides the pinned importer setup and an offline checker for observations,
custom definitions, geography, units and provenance. The importer is installed
separately and adds no library runtime dependencies.

## Development

```bash
python -m pip install ".[test]"
python -m pytest
```

This is an independent project, not an official INEI product.

Code and project documentation are MIT licensed. Source datasets retain their
own terms and attribution requirements; each dataset release must record them.
