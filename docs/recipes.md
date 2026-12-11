# Adding another reproducible source edition

Recipes turn explicit local source files into separately released datasets. A
new edition gets a new recipe and release; it never rewrites a published asset.
The library schema already supports annual poverty and basic-service snapshots
with their own definitions, places, sources, series and uncertainty.

New recipes can share `recipes/_support_v1.py`. Published 2024 recipes retain
their original implementation and bytes. Once a release uses this helper, its
bytes are frozen too: changed helper behavior belongs in a new versioned file.

## Shared operations, explicit source interpretation

The support module provides these ordinary functions:

| Function | Contract |
|---|---|
| `read_verified(path, expected_sha256)` | Read bytes once and reject a checksum mismatch. |
| `extract_pdf_pages(path, expected_sha256, pages)` | Verify the PDF, snapshot those bytes, and extract each requested page with `pdftotext -layout`. |
| `sha256(payload)` / `encode(value)` | Hash bytes and encode deterministic UTF-8 JSON with a trailing newline; reject non-finite numbers. |
| `require(condition, message)` | Raise a clear validation error without relying on Python assertions. |
| `validate_document(document)` | Return a validated, independent `Dataset` for source-specific coverage checks. |
| `write_bundle(document, output, *, dataset_id, release, title, description)` | Revalidate exact encoded bytes and write a new dataset, catalog entry and validation summary. |

A recipe still checks its exact table titles, column order, row labels,
denominator, geographic definitions, source flags and precision fields. The
helper does not infer these from another edition. For example, a new poverty
edition must review its two Lima reporting areas and its revised historical
estimates; a new services edition must review service categories and
whether its denominator is people, households or dwellings. Shared extraction does not establish comparability.

`validate_document` lets each recipe require its reviewed observations before
writing. `write_bundle` independently checks identity and schema, then derives
catalog coverage from actual rows, including zero and explicit null records.
It excludes unused definitions and empty series and does not fill absent years.
A release bundle must have observations and fit the download reader's 100 MiB
JSON limit. The returned summary includes its checksum, size and coverage counts.

The output directory must be new. Validation and encoding finish before it is
created; an interrupted write removes only files created by that invocation.
The anticipated GitHub asset URL is metadata, not a publication action. Keep
source PDFs and output bundles outside the checkout. Poppler remains a separately
installed tool; extraction makes no network requests.

## Pin every input that can change the artifact

Each new recipe explicitly pins the support file, source PDFs, indicator
resources and geographic mapping resources it uses. Check those hashes before
parsing or constructing observations. Record the actual recipe and dependency
hashes in `generation`, which the dataset API preserves in query provenance.

For example, after recording the reviewed helper checksum as a recipe constant:

```python
from pathlib import Path
from recipes import _support_v1 as support

helper_bytes = support.read_verified(Path(support.__file__), SUPPORT_SHA256)
generation = {
    "recipe_sha256": support.sha256(Path(__file__).read_bytes()),
    "support_sha256": support.sha256(helper_bytes),
    # Add the verified source, definition and mapping hashes used by this recipe.
}
```

A small, recipe-specific JSON manifest may hold the source URL/checksum/pages,
resource paths/checksums, dataset ID, release, edition and expected coverage.
Keep it declarative: no dynamic imports, executable expressions or automatic
source discovery. If used, record its checksum too. A manifest containing the
expected recipe hash must not also be checksum-pinned inside that recipe: that
would create a circular hash dependency. Keep expected final dataset checksums
in the external release catalog, not inside a manifest whose hash contributes
to the dataset itself.

Changing a shared helper in place would either change output bytes for every
recipe or cause pinned builds to fail. Versioned helpers avoid that silent
coupling. A new recipe can adopt a new helper after review; historical recipes
continue using their frozen dependencies. Hashes document reviewed inputs, not
an independent security signature or proof of statistical correctness.

Record the reviewed Poppler version and extraction command. Version differences
can affect layout even with identical source bytes. The strict source parser
must reject incompatible layouts. Before publishing, reproduce the complete
bundle twice from pinned inputs, compare bytes, and check the resulting dataset
checksum against the proposed catalog entry. Retain the checkout/tool version
with reproduction evidence; the helper does not pin the external executable.

## Tests for the next edition

Shared tests cover checksum mismatch before extraction, snapshot isolation,
extraction failures, zero versus null coverage, deterministic output, existing
output preservation and rollback. Each recipe adds synthetic tests for its
specific layout, denominator, geography, flags and precision, plus exact expected
coverage. A changed pinned helper or resource must fail before output.

Validate real reviewed sources separately outside the repository. Before a
release, also reproduce the historical assets and compare their published
checksums. Do not generalize a historical parser merely to accommodate a new
edition; keep the old bytes and add the reviewed new recipe.

## Worked examples

The [2016–2025 poverty recipe](../recipes/POVERTY_2025.md) reuses the verified
geographic crosswalk and common I/O functions, then applies its own precision
and Lima-boundary checks. The [2025 services recipe](../recipes/SERVICES_2025.md)
shares one reviewed table parser across three explicit indicator specifications.

For a similar addition, reuse those operations, add the source-specific
specification and definition, verify the changed table against its source, and
publish a new immutable bundle. A genuinely different layout gets its own parser;
it does not need a change to the query API or to historical recipes. The growing
collection of reviewed examples should reduce the work for the next source
without hiding the decisions that give each number its meaning.


## Spreadsheet sources and geographic reuse

The [population recipe](../recipes/POPULATION_2026.md) reads a local workbook with
an optional, pinned spreadsheet reader. Install builder tools explicitly with
`python -m pip install '.[recipes]'` from a checkout. They are not query-package
runtime dependencies, and downloading an already published JSON snapshot does
not require them.

Verify the workbook bytes before opening their in-memory snapshot. Read typed
cells with formulas visible, reject unexpected formulas or cell types, and check
headers, source qualifications, exact geographic codes and source-specific totals.
Record the reader version with the other generation inputs. Never replace a
published national cell with a computed sum; use the sum as a consistency check.

The frozen [department-area resource](../recipes/geographies/inei_department_areas_v1.json)
provides source-reviewed names and native codes for Peru, 24 departments and
Callao. It contains no population values. A new recipe must review its own
boundaries, preserve source locators and assign its own place version. Reuse
keeps code consistent without declaring two source editions interchangeable.
Full Lima is distinct from the poverty publication's two reporting subsets.

## Subgroup measures and displayed spreadsheet precision

The [child-health recipe](../recipes/CHILD_HEALTH_2025.md) keeps the dictionary's
population category as `persons` and describes exact age, residence and measurement
eligibility in the definition. A shared category does not make denominators
interchangeable: eligible ENDES children and projected residents cannot be joined
into an estimator without a separate methodological review.

For a spreadsheet, verify each selected cell's number format as well as its type.
Copy its displayed precision consistently for estimates and uncertainty, retain
direct integer sample counts, and check source flags against unrounded values
before rounding. A CV just above a quality threshold must not become unflagged
because its displayed value rounds down. Preserve an ambiguous statistical column
under its original source label rather than assigning it a stronger meaning.
Record exact cells and keep unavailable precision absent.
