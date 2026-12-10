# Dataset metadata and provenance

`Dataset.metadata` exposes the metadata supplied at the root of a dataset file:

```python
import peru_indicators as pe

dataset = pe.load_dataset("poverty.json")
print(dataset.metadata.get("source_edition"))
print(dataset.metadata.get("generation"))
```

The returned dictionary includes `id`, `release`, `schema_version`, notes, and
any additional root metadata. It excludes the five record collections:
`indicators`, `places`, `sources`, `series`, and `observations`. Definitions and
source records remain available through their existing properties; retrieve
observations with `get()`.

Queries retain the same metadata in `result.provenance["metadata"]`. When
present in the input, `source_edition`, `status`, `generation`, and `notes` also
appear directly in `result.provenance`. This keeps recipe, source, mapping and
definition checksums available alongside the selected observations:

```python
result = dataset.get("poverty_rate", places=["pe"], years=[2024])
generation = result.provenance.get("generation", {})
print(generation.get("recipe_sha256"))
```

These optional fields describe what the producer recorded; their presence does
not independently verify the recipe or remote source. `dataset.sha256` and
`result.provenance["sha256"]` are computed from the loaded file's exact bytes.

Metadata and provenance return independent copies, including nested values.
Editing them cannot change the loaded dataset or another query result. Local
loading rejects duplicate JSON keys and non-finite numbers anywhere in the
file, including exponent overflow such as `1e999` in metadata, consistently
with downloaded datasets.
