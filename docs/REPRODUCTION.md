# Reproduction guide

## Source-only verification

From the project directory, use Python 3.12.16 and uv:

    uv sync --locked
    uv run --locked pytest
    uv run --locked ruff check .

35 tests passed in the institutional validation of this source-code
candidate. The full fiscal inputs are not required by these tests.

## Exact historical input layout

The acquisition and analytical scripts resolve paths relative to
their source files, NOT from DATASETS_ROOT. Arrange the checkout as:

    laboratory/
      projects/
        brazilian-capital-budget-priorities/
          data/raw/capitals-2024-v1/
      datasets/
        catalog/library-interoperability-v1.0/
          territorial-dimension-2024.parquet
        collections/brazil/public-finance/siconfi/pilot-v1/

The raw snapshot must contain acquisition-metadata.json,
research-cohort.json, sao-paulo-pilot-provenance.json, 26 DCA JSON
pages and SHA256SUMS. The original acquisition metadata must report
26 acquired municipalities, 9,528 records, a complete acquisition,
per-page hashes, the cohort configuration hash and the population file hash.

The population Parquet reference must include territorial_code,
year, status, population, territorial_name and state_name. The code
requires the exact population reference hash recorded in the raw
acquisition metadata. Do not substitute an unrelated table.

Official source endpoints:

- SICONFI DCA Annex I-E: https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca
- IBGE SIDRA 6579, variable 9324: https://sidra.ibge.gov.br/tabela/6579

The original acquisition script reuses the preserved São Paulo
pilot file dca-3550308-2024-page-001.json (SHA-256:
e8648200f0cd5638ce65c2f082e552a705fd40ab5a7c499c7ef67bfd4256b13f)
and acquisition-metadata.json in the pilot directory.

If those prerequisites are available, the acquisition script is:

    uv run --locked python scripts/acquire_capital_expenditure.py

It contacts SICONFI for the other municipalities. It does not build
the population catalog or create SHA256SUMS. Review the resulting
metadata and pages before generating a new manifest:

    (cd data/raw/capitals-2024-v1 && sha256sum *.json > SHA256SUMS)

This command is for a new acquisition only; never overwrite a
preserved historical manifest. Fresh data may differ and may fail
the fixed-cohort acceptance checks. Do not bypass those checks.

## Analysis with preserved inputs

Verify the preserved snapshot first:

    (cd data/raw/capitals-2024-v1 && sha256sum -c SHA256SUMS)
    uv run --locked python scripts/build_capital_analytics.py

The analysis does not itself create the output manifest. For a
new successful run, create it from the generated files:

    (cd data/processed/capitals-2024-v1 && sha256sum *.csv *.parquet *.json > SHA256SUMS)
    MPLBACKEND=Agg uv run --locked python scripts/compare_capitals.py

Output directories must not already exist. The institutional
verification used an exact preserved manifest; manifest ordering
or formatting differences can affect downstream hashes. The
original outputs and original manifests are not distributed.

To compare against a preserved institutional project tree, run
from the newly generated project's root:

    uv run --locked python scripts/verify_reproduction.py /absolute/path/to/reference-project /absolute/path/to/new-report.json

The institutional study reproduced 25 output files byte-for-byte
on a second computer. This does not establish independent
replication from fresh official downloads.

The exact historical snapshot, pilot and population catalog are
not included. Their reconstruction from public endpoints alone
has not been demonstrated by this release.
