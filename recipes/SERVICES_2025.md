# ENAPRES 2025 national basic services

This recipe builds 33 published annual estimates for 2015–2025 from the July
2026 ENAPRES 2025 publication. It uses the frozen `_support_v1.py` helper for
checksum verification, PDF extraction, validation and non-overwriting output;
one annual-row parser handles three explicit measure manifests.

| Indicator | Denominator | Printed/PDF table page |
|---|---|---|
| `public_water_network_household_rate` | Households | Table 1.2, page 18 |
| `sanitary_excreta_disposal_household_rate` | Households | Table 1.5, page 21 |
| `public_electricity_network_dwelling_rate` | Private dwellings | Table 1.6, page 22 |

Only the national `Total` row is selected. The final percentage-point change
column is checked and excluded from the observations. Natural-region rows and
the departmental electricity maps are outside this release.

Download the [official source PDF](https://cdn.www.gob.pe/uploads/document/file/10301941/8370672-encuesta-nacional-de-programas-presupuestales-2025.pdf?v=1783961979)
to a location outside the code repository. Its required SHA-256 is
`c4f3a4f81cc25c10242ba76807ebd64078d907230ec5fb0bffb4d1f784688147`.
The [INEI publication page](https://www.gob.pe/institucion/inei/informes-publicaciones/8370672-encuesta-nacional-de-programas-presupuestales-2025)
is dated July 13, 2026. This is an annual publication, separate from rolling-year
basic-service bulletins.

With Python 3.11 or newer, the package installed and Poppler `pdftotext`
available, run from the checkout root:

```bash
python -m recipes.inei_services_2025 \
  --pdf /absolute/path/to/enapres-2025.pdf \
  --output /absolute/path/to/new-services-release
```

The new output directory receives `inei-basic-services-2025.json`,
`catalog-entry.json` and `validation-summary.json`. Dataset identity is
`inei-basic-services-2025`, release `2026.12.11.2`. Input data and generated
observations stay outside the package and repository. The recipe records its
own checksum, the source, frozen helper, dictionary definitions and measure
manifest checksums. The helper derives catalog coverage from validated rows.

Water includes the public network inside the dwelling, outside it but inside the
building, and public standpipes, with treated or untreated water. This household
measure is separate from `public_water_network_population_rate`.

Sanitation includes sewer connections inside the dwelling or outside it but
inside the building, or a qualifying latrine verified by direct observation.
The latrine has a privacy enclosure, a slab covering the pit and a sanitary
fixture, with or without hydraulic flushing. This is not sewer-only access or
a claim of WHO safely managed sanitation. Its 2020 and 2021 observations retain
the source's collection-interruption note: April–August 2020 and February 2021
in the named departments.

Electricity means an installed public-network connection, not measured
consumption, continuous supply, affordability or all electricity sources.

The selected tables supply no numeric confidence interval, standard error, CV
or unweighted sample count for any selected year. Those fields remain absent;
precision is unknown. Stars test year-on-year differences and are not
referential-estimate flags. The tables are not marked provisional; the recipe
does not assert they are final or methodologically unchanged across all years.

Page 2 permits full or partial reproduction with INEI source attribution. This
permission is preserved verbatim in meaning; no standard license identifier is
inferred. These three measures have no reviewed Data Commons mapping yet, so
the exporter rejects them explicitly. Historical source recipes and the
population-water release remain unchanged.
