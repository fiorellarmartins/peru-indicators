# Changelog

## 0.2.0 — 2026-12-10

- Add `extreme_poverty_rate` to the offline bilingual dictionary, using INEI's
  basic-food-basket definition.
- Load separate indicator definition resources while preserving the original
  monetary-poverty definition file and recipe inputs unchanged.
- Add a reproducible combined-dataset recipe: the original 81 total-poverty
  observations plus three national extreme-poverty observations for 2022–2024.
  Retain published 2024 confidence bounds and CV; earlier precision is unknown.
- Keep dataset releases separate from the package. Different indicators can
  have different geographic coverage within one topic/source-edition bundle.

No departmental extreme-poverty point estimates are inferred from group
confidence ranges. Data Commons export remains limited to the reviewed
`poverty_rate` mapping. The existing dataset releases remain unchanged.

## 0.1.0 — 2026-12-10

First library release, focused on INEI monetary poverty.

- Offline bilingual indicator discovery and definitions.
- Explicit, checksum-verified dataset downloads and offline local queries.
- Versioned source, geographic and quality metadata with defensive provenance.
- Separate dataset releases: national and 26 reporting areas for 2022–2024,
  preserving Lima distinctions and published uncertainty.
- Reproducible published-table builder and a separate ENAHO national-rate
  diagnostic, with no microdata or observation bundles in the package.
- Explicit Data Commons export validated with the pinned official preprocessor,
  including reviewed place mappings and a quality manifest.

Requires Python 3.11+ and has no runtime dependencies. Source-building tools
and the Data Commons preprocessor are installed separately when needed.
Dataset coverage is a bounded preview of the 2015–2024 publication; this release
does not claim the latest INEI estimates, central Data Commons ingestion, or
a public website.
