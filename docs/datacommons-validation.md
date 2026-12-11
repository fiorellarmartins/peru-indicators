# Reproduce the Data Commons format check

The repository's `scripts/validate_datacommons.py` compares one local export with
the official preprocessor's output. It uses Python's standard library, reads
files without modifying them, and makes no network requests. The preprocessor
and its dependencies belong in a separate environment; they are not library
runtime dependencies.

This checks format and preservation of the emitted mapping. It does not publish
anything, establish acceptance by Data Commons, or independently approve the
statistical definition or geographic crosswalk.

## Prepare explicit local inputs

Start in a checkout of this repository with the library installed. Choose a new
working directory outside the checkout. Replace the following paths with your
own absolute paths:

```bash
project_dir="$PWD"
validation_dir=/absolute/path/to/new-dc-validation
mkdir "$validation_dir"
```

Load a separately downloaded dataset and create the exports. For example, with
poverty dataset release `2026.12.10.3` at `/absolute/path/to/poverty.json`:

```python
from peru_indicators import load_dataset
from peru_indicators.exports import export_datacommons

dataset = load_dataset("/absolute/path/to/poverty.json")
for name, indicator, series, policy in [
    ("poverty_include", "poverty_rate", "inei-published", "include"),
    ("poverty_exclude", "poverty_rate", "inei-published", "exclude"),
    ("extreme", "extreme_poverty_rate", "inei-published-extreme-poverty", "exclude"),
]:
    export_datacommons(
        dataset, f"/absolute/path/to/new-dc-validation/input/{name}",
        indicator_id=indicator, series=series, referential=policy,
    )
```

For the separate water dataset release `2026.12.10.4`, create a fourth export:

```python
water = load_dataset("/absolute/path/to/water.json")
export_datacommons(
    water, "/absolute/path/to/new-dc-validation/input/water",
    indicator_id="public_water_network_population_rate",
    series="inei-enapres-published-water-network", referential="exclude",
)
```

All destinations must be new. Keep `quality.json` with every export: it preserves
confidence intervals, CVs, notes, source records and excluded observations that
ordinary Data Commons charts do not automatically display.

## Install the pinned official preprocessor separately

These are explicit network setup steps. Python 3.11 is used for the pinned
upstream dependencies, independently of the Python version running the library.

```bash
git clone https://github.com/datacommonsorg/import.git "$validation_dir/importer"
git -C "$validation_dir/importer" checkout --detach 6d320109242e1537d7736f444f0cea11ad195237
git -C "$validation_dir/importer" rev-parse HEAD
git -C "$validation_dir/importer" diff --exit-code HEAD -- simple
python3.11 -m venv "$validation_dir/importer-env"
"$validation_dir/importer-env/bin/python" -m pip install -r "$validation_dir/importer/simple/requirements.txt"
```

Verify the printed revision is exactly
`6d320109242e1537d7736f444f0cea11ad195237` and the diff is empty. The public checker
reports this expected revision, but cannot infer which executable produced an
existing output directory. Recording the checkout and environment is the runner's
responsibility. The upstream requirements do not lock every transitive
dependency; save `pip freeze` with your local validation evidence when needed.

## Run and check each export

Run each import separately into a fresh output directory. Local files require
no Data Commons account, cloud credentials or publication step.

```bash
cd "$validation_dir/importer/simple"
for name in poverty_include poverty_exclude extreme water; do
  test ! -e "$validation_dir/output-$name" || exit 1
  "$validation_dir/importer-env/bin/python" -m stats.main \
    --input_dir="$validation_dir/input" \
    --imports="$name" \
    --output_dir="$validation_dir/output-$name" \
    --max_workers=1 || exit 1
  python3 "$project_dir/scripts/validate_datacommons.py" \
    --export-dir "$validation_dir/input/$name" \
    --output-dir "$validation_dir/output-$name" || exit 1
done
```

The checker exits nonzero with a specific error on disagreement. A successful
run prints a small JSON report with verified counts and dataset/quality hashes.
For release `2026.12.10.3`, the three observation counts are respectively 81, 78
and 3. The separate water release produces three observations. The count changes reflect the explicit referential policy and indicator
coverage. They are not hardcoded into the checker.

The newer poverty release `2026.12.11.1` uses the same three export calls with
its separately loaded file. Its counts are 270 (include), 267 (exclude), and 10
(national extreme poverty), covering 2016–2025. Its Lima reporting-area node
has a separate edition identity. The three new household/dwelling services
indicators, population projections and child-health estimates do not yet have reviewed Data Commons mappings.

For another supported export, use its directory basename for `--imports` and
pass that directory to `--export-dir`. The custom schema check reads the emitted
MCF and therefore covers every emitted variable, property, enumeration, value
and geographic-membership node, rather than recognizing only poverty names.

## What is checked

- The report describes one successful import of the selected directory, with
  matching observation counts and no reported errors.
- CSV/config and JSON-LD contain exactly the numeric observations selected by
  `quality.json`, including zero. Missing/suppressed rows and excluded referential
  values remain omitted. Duplicate, extra or missing observations fail.
- Values, places, years, statistical variables, percent units, methods and
  provenance IDs survive exactly. Numeric comparison ignores harmless formatting
  differences such as `0` versus `0.0`; it allows no rounding tolerance.
- Source and method definitions, recorded source checksums, and the dataset
  checksum agree with the content-derived IDs and provenance. This verifies
  consistency of the supplied export; it does not fetch source documents or
  rehash the original dataset file. Verify that file with its catalog checksum
  or the dataset loader separately.
- Every emitted metadata/schema property survives, including exact province
  membership lists and custom-variable constraints. Only the pinned importer's
  two root group nodes and derived source domain are expected additions.
- Duplicate JSON keys/node IDs, conflicting nodes, unexpected schema nodes and
  mixed output from several runs are rejected. The checker intentionally accepts
  this project's bounded format, not arbitrary MCF or JSON-LD.

Shard filenames and run directories include importer-generated identifiers and
timestamps. Validation compares graph content, not byte equality of entire
output directories. It also does not authenticate an importer run: keep the
original export, report, shards and command/environment evidence together.

The exporter rejects MCF string literals that the pinned importer cannot
preserve, including quotes, backslashes, control characters, edge whitespace
and initial reference prefixes. Quality-only notes remain unrestricted. The
checker also detects altered properties in existing exports; it does not
normalize away lost text. Interior Unicode separators remain literal text.

Run synthetic tests without installing the importer:

```bash
python -m pytest tests/test_datacommons_validation.py
```

## Reproduce the source dataset before exporting

Published assets are immutable. The following table distinguishes the original
manual archive from releases built by the public recipes:

| Data release | Reproduction route |
|---|---|
| `2026.12.10.1` | Three manually transcribed national poverty observations. Verify the archived asset's catalog checksum and source table; no automated byte-reproduction recipe is claimed. |
| `2026.12.10.2` | `recipes.inei_poverty_2024`: 81 total-poverty observations. |
| `2026.12.10.3` | `recipes.inei_poverty_2024_extended`: the same 81 observations plus three national extreme-poverty observations. |
| `2026.12.10.4` | `recipes.inei_water_2024`: three national public-water-network observations. |
| `2026.12.11.1` | `recipes.inei_poverty_2025`: 270 total-poverty and ten national extreme-poverty observations. |
| `2026.12.11.2` | `recipes.inei_services_2025`: 33 national household-water, household-sanitation and dwelling-electricity observations; no Data Commons mappings yet. |
| `2026.12.11.3` | `recipes.inei_population_2026`: 234 June 30 population projections for 2018–2026, national and department level; no Data Commons mapping yet. See [population reproduction](../recipes/POPULATION_2026.md) for the optional spreadsheet builder. |

The child-health release `2026.12.11.4` uses
[`recipes.inei_child_health_2025`](../recipes/CHILD_HEALTH_2025.md) to reproduce five
national estimates and their supplied precision. It has no Data Commons mapping.

From this repository checkout, with Poppler's `pdftotext` installed, pass the
explicit local source PDFs and three new output directories outside the checkout:

```bash
python -m recipes.inei_poverty_2024 \
  --pdf /absolute/path/to/inei-poverty-2015-2024.pdf \
  --output /absolute/path/to/new-release-2026.12.10.2
python -m recipes.inei_poverty_2024_extended \
  --pdf /absolute/path/to/inei-poverty-2015-2024.pdf \
  --output /absolute/path/to/new-release-2026.12.10.3
python -m recipes.inei_water_2024 \
  --pdf /absolute/path/to/enapres-results-2024.pdf \
  --output /absolute/path/to/new-release-2026.12.10.4
```

These recipes pin source inputs and preserve historical output bytes. Compare
each generated JSON's SHA-256 and size against its entry in
[`datasets/index.json`](../datasets/index.json). See the
[poverty](../recipes/README.md), [extreme poverty](../recipes/EXTREME_POVERTY.md)
and [water](../recipes/WATER_2024.md) instructions for exact sources, checksum
requirements and limitations. Do not edit frozen recipes to update a published
release; a correction needs a new recipe/release. Source PDFs, generated datasets
and importer outputs remain outside the code repository.
