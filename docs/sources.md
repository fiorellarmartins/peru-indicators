# Source coverage and candidate datasets

This inventory separates source availability from implemented indicators. A
survey, its annual edition, a downloadable module and a statistical indicator
are different things. Listing a source here does not make it queryable through
the library or establish a reviewed Data Commons mapping.

The [dataset catalog](../datasets/index.json) is the authoritative list of
published library snapshots. Each entry records its actual indicator, place and
year coverage. Current snapshots contain selected monetary-poverty, extreme-
poverty, public-water-network, sanitary-excreta-disposal and electricity-network
observations, a preliminary population-projection subset and national child
stunting estimates, not all INEI statistics.

## Source families

| Family | Candidate measures | What must be reviewed |
|---|---|---|
| [ENAHO and poverty publications](https://www.gob.pe/institucion/inei/informes-publicaciones/8088591-peru-evolucion-de-la-pobreza-monetaria-2016-2025) | Poverty, household expenditure and income, education, insurance, housing and connectivity | Survey population, weights, monetary basis, precision and comparable editions. Poverty has implemented subsets. |
| [ENAPRES](https://www.gob.pe/institucion/inei/informes-publicaciones/8370672-encuesta-nacional-de-programas-presupuestales-2025) | Water, sanitation, electricity and public-program results | Whether each denominator is people, households or dwellings; exact service definition and reporting period. Population water, household water/sanitation and dwelling electricity have implemented subsets. |
| [ENDES](https://www.gob.pe/es/institucion/inei/informes-publicaciones/8284085-peru-demographic-and-family-health-survey-endes-2025) | Nutrition, maternal and child health, fertility | Age/sex eligibility, sample domains and methodological breaks, including alternative anemia definitions. National under-five stunting (WHO 2006), 2021–2025, is implemented; other measures remain candidates. |
| [EPEN](https://www.inei.gob.pe/media/difusion/apps/files/basic-html/page8.html) | Employment, unemployment, participation and earnings | City versus department boundaries, annual versus quarterly or rolling periods, survey methods. Candidate only. |
| [Population projections](https://www.gob.pe/es/institucion/inei/informes-publicaciones/6894980-peru-projected-total-population-as-of-june-30-of-each-year-according-department-province-and-district-2018-2026) | Population by reference date and administrative area | Estimation/projection method, revision vintage, preliminary status and boundaries. June 30 projections for national and department-level areas, 2018–2026, are implemented; census counts remain separate. |
| [Population and housing censuses](https://www.inei.gob.pe/estadisticas/censos/) | Population, households, housing and local services | Available tabulations, census population, geographic edition and publication status. Candidate only. |
| [RENAMU](https://www.datosabiertos.gob.pe/dataset/registro-nacional-de-municipalidades-renamu-2025-instituto-nacional-de-estad%C3%ADstica-e) | Municipal services, staffing, equipment and infrastructure | Administrative response coverage; a municipality reporting a service does not measure residents receiving it. Candidate only. |
| [ENA and CENAGRO](https://www.inei.gob.pe/media/difusion/apps/files/basic-html/page7.html) | Agricultural units, producers, irrigation and land use | Producer/unit denominators, survey frames, census versus survey and geographic precision. Candidate only. |
| [Economic surveys and censuses](https://www.inei.gob.pe/media/difusion/apps/files/basic-html/page6.html) | Enterprises, establishments, employment and activity | Coverage thresholds, enterprise versus establishment, classifications and reference year. Candidate only. |
| [National accounts](https://www.inei.gob.pe/estadisticas/indice-tematico/national-accounts/) and [prices](https://www.gob.pe/es/institucion/inei/informes-publicaciones/2439722-methodologies-for-prices) | GDP, regional production, price indexes and inflation | Current/constant prices, index base, currency scale, frequency and revision vintage. Candidate only. |

INEI's November 2026 microdata catalog enumerates 53 entries across its
[first](https://www.inei.gob.pe/media/difusion/apps/files/basic-html/page4.html)
and [second](https://www.inei.gob.pe/media/difusion/apps/files/basic-html/page5.html)
contents pages. These include specialized modules and different editions; this
is not a count of compatible series or of supported library datasets. Additional
sources include time-use, migration, disability and other specialized surveys.

## From a candidate to a published snapshot

For each addition, the reproducible recipe must establish:

1. **Source identity:** publication, reference period, exact local input hashes,
   attribution and reuse terms. A newer publication becomes a new snapshot.
2. **Meaning:** numerator, denominator, unit and eligible population. Similar
   labels are not sufficient to reuse an existing indicator ID.
3. **Coverage:** actual places and years, geographic definitions, and the
   difference between an absent observation and an explicit missing value.
4. **Quality:** published uncertainty and flags, with unavailable precision left
   unknown. Microdata geography does not establish a reliable estimate at that
   geographic level.
5. **Reproduction:** pinned inputs and recipe dependencies, strict parsing,
   deterministic output and independent comparison with the source tables.
6. **Publication:** immutable external dataset assets, a verified catalog entry
   and public usage documentation. Data Commons compatibility is reviewed
   separately for each definition and geography.

Published tables, survey microdata and census tabulations are separate input
routes. Start with published tables when they provide the required measure;
prefer structured annexes when their content and semantics are verified. A
microdata-derived series must identify its own estimator and survey design and
must remain distinguishable from published results.

New recipes share the mechanical work of verifying inputs and writing validated
bundles. Table layouts and statistical decisions remain explicit in each recipe.
Previously published recipes and their pinned dependencies remain reproducible;
reuse must not silently change old output. See the
[recipe authoring guide](recipes.md) for the shared functions and pinning pattern.

## Boundaries of the current implementation

The reader currently accepts annual observations. Monthly, quarterly and rolling
periods need an explicit time model before ingestion. Population subgroups and
geographic boundary changes also need reviewed representations; do not encode
them as ambiguous place labels. Source-building dependencies stay separate from
the zero-runtime-dependency query package.

The same snapshot format can eventually accommodate other producers, including
[BCRP series](https://estadisticas.bcrp.gob.pe/) and
[MEF spending](https://www.datosabiertos.gob.pe/dataset/presupuesto-y-ejecuci%C3%B3n-de-gasto).
Those are candidate integrations, not implemented adapters.
