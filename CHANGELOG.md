# Changelog

## 0.8.0 — 2026-12-11

- Add `under5_stunting_who_rate`, with the WHO 2006 growth standard and ENDES
  age, residence and measurement eligibility explicit.
- Add five national annual estimates for 2021–2025 from the ENDES 2025 main
  publication annex, preserving displayed precision and 2022–2025 uncertainty.
- Reuse the frozen recipe helper and optional spreadsheet builder without adding
  runtime dependencies or changing the query/download API.

Child-health Data Commons export remains unsupported pending a separate mapping
review. Historical recipes, data assets and reviewed exports remain unchanged.

## 0.7.0 — 2026-12-11

- Add `projected_population_count`: published June 30 population projections,
  separate from census enumeration and census totals adjusted for omission.
- Add a reproducible 2018–2026 population snapshot with 234 observations for Peru,
  24 departments and Callao. Preserve the source's preliminary/referential
  qualification, direct integer counts and exact annual reference dates.
- Add a checksum-pinned department-area resource for new recipes, distinguishing
  full Lima from the poverty publication's two Lima reporting areas.
- Add optional spreadsheet-reading dependencies for source builders. The query
  package retains zero runtime dependencies and the existing download/query API.

Population Data Commons export remains unsupported pending its own mapping
review. Historical definitions, recipes, data assets and exports remain unchanged.

## 0.6.0 — 2026-12-11

- Add frozen shared recipe support for verified source snapshots, PDF extraction,
  deterministic validation and non-overwriting release bundles. New recipes pin
  the helper and resource hashes; historical recipes remain unchanged.
- Add the 2016–2025 poverty edition: total poverty for national and 26 reporting
  areas, plus national extreme poverty, with published 2025 precision.
- Add national 2015–2025 household public-water-network coverage, household
  sanitary-excreta disposal and dwelling public-electricity-network coverage.
  Each definition retains its published denominator; population water stays
  distinct from household water.
- Add explicit reviewed edition profiles for poverty Data Commons exports.
  The three new services definitions await separate semantic export review.
- Document source families, implemented coverage and the reusable recipe workflow.

Dataset assets remain separate and immutable. Older releases, definition
resources and recipe outputs retain their original bytes. The query package
still has no runtime dependencies.

## 0.5.0 — 2026-12-10

- Export the national public-water-network series with a project-specific Data
  Commons definition that preserves ENAPRES's usual-household-resident denominator.
  Keep main-source coverage distinct from safe drinking water and household rates.
- Add a public offline checker and complete instructions for reproducing the
  pinned official preprocessor validation, including metadata and custom schema.
- Reject MCF text that the pinned importer cannot preserve before writing an
  export, with an explicit compatibility error.
- Verify downloaded coverage from the already validated dataset snapshot,
  preventing a concurrent file change from substituting coverage metadata.

All three reviewed indicators can now be exported. Existing dataset releases,
recipe outputs and poverty export bytes remain unchanged. The package still has
no runtime dependencies; central Data Commons ingestion and the public explorer
are separate work.

## 0.4.0 — 2026-12-10

- Add the bilingual `public_water_network_population_rate` definition with an
  explicit person denominator, main water-source categories and service limits.
- Add an independent, checksum-pinned recipe for three national annual ENAPRES
  observations (2022–2024), with published 2024 precision and source attribution.
- Register the separate basic-services dataset release `2026.12.10.4`.
- Explain the library components and dataset scope in public usage documentation.

The existing download, load, query and coverage APIs support the new topic
without changes. Water Data Commons export awaits separate semantic review.


## 0.3.0 — 2026-12-10

- Add offline `Dataset.coverage()` to inspect exact places and years for one
  indicator and series. Numeric observations and explicit missing/suppressed
  records are reported separately; absent combinations are not inferred.
- Export the reviewed national `extreme_poverty_rate` series with a
  project-specific Data Commons variable and INEI food-basket constraint.
  Keep total poverty's existing mapping separate and preserve quality metadata.
- Include the custom schema in the export and validate it with the pinned
  official preprocessor. This supports local imports and does not imply
  acceptance into the central Data Commons graph.

The APIs remain offline after explicit downloading, with no runtime dependencies.
Existing dataset releases and reproducible recipe inputs remain unchanged.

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
