# Discover an indicator's coverage

Dataset catalog entries summarize the whole file. Inside a file, different
indicators or series can cover different places and years. Use the local
dataset to inspect the exact coverage before choosing a query:

```python
coverage = dataset.coverage("extreme_poverty_rate")
for place in coverage["places"]:
    print(place["place_id"], place["years_with_values"])
```

`coverage(indicator_id, *, series=None)` returns an ordinary dictionary with
`indicator_id`, the selected `series_id`, and a `places` list. Each place entry
contains:

- `place_id`: the exact ID used by `get()` and `dataset.places`.
- `years_with_values`: years with numeric observations, including zero and
  estimates marked `referential`.
- `years_without_values`: years with explicit null observations marked
  `missing` or `suppressed`.

Both year lists are sorted. Places are sorted by ID. An absent place/year pair
appears in neither list; coverage does not fill gaps or infer additional years.
A place with only null observations still appears. Look up labels and geographic
definitions in `dataset.places`. Retrieve values, status, notes and uncertainty
through `get()`; a numeric observation does not establish adequate precision.

When an indicator has several series, choose one explicitly, just as with
`get()`:

```python
coverage = dataset.coverage("poverty_rate", series="inei-published")
```

Published and calculated series are never combined. Unknown indicators or
series raise `ValueError`. An indicator without a defined series also raises
`ValueError`; a defined series with no observations returns `places: []`.

Coverage reads the already loaded snapshot without network access. Each result
contains new dictionaries and lists, so editing it cannot change the dataset or
later results. It does not change the dataset, its provenance or its checksum.
