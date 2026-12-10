# Check national poverty against ENAHO 2024

This recipe reproduces one national point estimate from INEI's processed Sumaria
households and compares it with a local published `peru-indicators` dataset. It
creates an aggregate diagnostic report, not a calculated series or dataset release.
It runs offline and never writes or prints household records or keys.

## Obtain the input separately

Use `inei-microdatos` 0.6.0's public Python API to download only the annual 2024
Sumaria CSV archive. Run this explicit network step separately from the diagnostic;
keep the destination outside the code repository. A later source revision can have
a different checksum and will require review before this recipe supports it.

```sh
python -m pip install 'inei-microdatos==0.6.0'
python - <<'PY'
from copy import deepcopy
from inei_microdatos import load_catalog, download_modules

selected = []
for entry in load_catalog():
    for period, data in entry.get("years", {}).get("2024", {}).items():
        modules = [m for m in data["modules"] if m.get("csv_code") == "966-Modulo34"]
        if modules:
            item = deepcopy(entry)
            item["years"] = {"2024": {period: {**data, "modules": modules}}}
            selected.append(item)
assert len(selected) == 1, "Expected one annual ENAHO 2024 Sumaria module"
download_modules(selected, "../private-enaho", fmt="CSV", fallback=False)
PY
```

The source is [INEI's module 34 CSV archive](https://proyectos.inei.gob.pe/iinei/srienaho/descarga/CSV/966-Modulo34.zip).
This recipe pins the archive SHA-256
`500d0dee38263c44afc58b6835b5baeb5e9f211ea67ac9893ebd89ec4826a691`
and member `966-Modulo34/Sumaria-2024-12g.csv` SHA-256
`f628718886a304718324701f1810e1d6a49029113ab75733325d56d7ac3c4086`.
ZIP member timestamps are not verified publication or revision dates.

## Run the diagnostic

From a repository checkout with `peru-indicators` installed, supply the downloaded
ZIP and a separately obtained published dataset explicitly. The published file
must contain national `pe`, year `2024`, indicator `poverty_rate`, series
`inei-published` with kind `published`, in percent at one-decimal precision.

```sh
python -m recipes.enaho_poverty_check \
  --zip '../private-enaho/Condiciones de Vida y Pobreza - ENAHO/2024/Anual - (Ene-Dic)/966-Modulo34.zip' \
  --published '../data/inei-monetary-poverty-2015-2024.json' \
  --output '../data/enaho-2024-check.json'
```

The output parent directory must exist, and the output file must be new. Exit code
0 means the estimate matches the selected published value after rounding; 1 means
a valid calculation differs and the report records that difference; 2 means an
input or output error. Existing output is never overwritten. A checksum failure
stops the check rather than automatically trusting a changed download.

## Method and limits

[INEI's ODS indicator 1.2.1 methodology, pages 13–14](https://ods.inei.gob.pe/ods/assets/download/metodologia.pdf#page=13)
specifies SUMARIA-12g and the person weight `FACTOR07 × MIEPERHO`. The
[2024 Sumaria specifications](https://proyectos.inei.gob.pe/iinei/srienaho/Descarga/DocumentosMetodologicos/2024-55/28_Sumaria_2024-12G.pdf)
define these processed household variables. `POBREZA` codes 1 and 2 identify
extreme and non-extreme poverty; 3 identifies nonpoor households. The formula is:

```text
100 × sum(FACTOR07 × MIEPERHO × I(POBREZA in {1, 2}))
    / sum(FACTOR07 × MIEPERHO)
```

This is a person rate. Using only `FACTOR07` would produce a household rate;
`TOTMIEHO` is a different population count and must not replace `MIEPERHO`.
The recipe validates all household keys, the year, poverty codes, finite positive
weights, and positive integer household-member counts. Missing or invalid input
fails the check; no households are silently excluded. It uses INEI's processed
membership and poverty classification rather than rebuilding either from rosters
or expenditure records.

The JSON report records both input checksums, the selected published dataset's
checksum and release, the formula, aggregate validation counts, the point estimate,
and its difference from the reference. Decimal quantities are strings to retain
precision. Matching uses one decimal with `ROUND_HALF_UP`: a half-step of 0.05
percentage points, with the lower boundary included and the upper excluded. This
is an explicit comparison convention, not a claim about INEI's rounding software.

No confidence interval or coefficient of variation is estimated or copied from the
published table. The report does not estimate official population counts. Matching
the rounded rate does not establish a full reproduction of INEI's poverty process,
population totals, or survey-design uncertainty.

The reviewed input reproduces the rounded rate, but its weighted population
totals differ from the publication's headline counts. Those totals are not
reported as official estimates by this diagnostic.
