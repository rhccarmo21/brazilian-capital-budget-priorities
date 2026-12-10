# Budget Priorities in Brazilian State Capitals

**Roberto Cunha | Public Management, Data Science and Applied AI**

## Project overview

Reproducible descriptive analysis of municipal public expenditure across 26 Brazilian state capitals in fiscal year 2024.

## Apresentação

Análise descritiva reprodutível das despesas municipais das 26 capitais estaduais brasileiras no exercício de 2024.

## Institutional results

9,528 normalized fiscal records; 521 functional indicators; 25 byte-identical reproduced outputs.

## Limitations

Cross-sectional descriptive research. No causal inference or service-quality assessment.

## Development disclosure

Developed through hands-on technical work with AI assistance.

## Quick start: source-code tests

From a source checkout on Linux, with Python 3.12.16 and uv installed:

    uv sync --locked
    uv run --locked pytest
    uv run --locked ruff check .

The included tests use small fixtures and do not require the original
fiscal data or language model. For functions requiring a dataset root,
copy `.env.example` to `.env` and set `DATASETS_ROOT` to an existing
absolute path; also export the variable in your shell. Never commit `.env`.

## Reproduction

See [Reproduction Guide](docs/REPRODUCTION.md) for the exact layout,
prerequisites, commands and limitations.

The reported institutional results were obtained with preserved inputs
and locked dependencies. This is a source-code release, not a complete
scientific archive. Original data, generated products, model weights
and runtime binaries are not included. Independent end-to-end
reproduction from this release alone has not been demonstrated.

## Licensing

See [LICENSE-SCOPE.md](LICENSE-SCOPE.md). MIT applies to the original
software and tests in `src/`, `scripts/` and `tests/` to the extent
the author holds the necessary rights. The MIT text is in those
directories. Other materials are not licensed under that grant.
Third-party dependencies and data retain their own terms.

## Documentation status

Existing release documentation retained. Reported verification results refer to the original development baseline; this editorial update does not re-run tests or establish equivalence between local and public revisions.

---

## Historical project documentation

The following material reproduces the previously published README in its original language. It records historical project descriptions, methods, reported results and execution instructions, not a new validation. Where it conflicts with the current overview, the discrepancy remains open for project-level review. Historical claims, links, commands and dependencies have not been independently verified.

# Budget Priorities in Brazilian State Capitals

**Roberto Cunha | Public Management, Data Science and Applied AI**

## Overview

Reproducible descriptive analysis of municipal public expenditure across 26 Brazilian state capitals in fiscal year 2024.

## Apresentação

Análise descritiva reprodutível das despesas municipais das 26 capitais estaduais brasileiras no exercício de 2024.

## Institutional results

9,528 normalized fiscal records; 521 functional indicators; 25 byte-identical reproduced outputs.

## Limitations

Cross-sectional descriptive research. No causal inference or service-quality assessment.

## Development disclosure

Developed through hands-on technical work with AI assistance.

## Quick start: source-code tests

From a source checkout on Linux, with Python 3.12.16 and uv installed:

    uv sync --locked
    uv run --locked pytest
    uv run --locked ruff check .

The included tests use small fixtures and do not require the original
fiscal data or language model. For functions requiring a dataset root,
copy `.env.example` to `.env` and set `DATASETS_ROOT` to an existing
absolute path; also export the variable in your shell. Never commit `.env`.

## Reproduction

See [Reproduction Guide](docs/REPRODUCTION.md) for the exact layout,
prerequisites, commands and limitations.

The reported institutional results were obtained with preserved inputs
and locked dependencies. This is a source-code release, not a complete
scientific archive. Original data, generated products, model weights
and runtime binaries are not included. Independent end-to-end
reproduction from this release alone has not been demonstrated.

## Licensing

See [LICENSE-SCOPE.md](LICENSE-SCOPE.md). MIT applies to the original
software and tests in `src/`, `scripts/` and `tests/` to the extent
the author holds the necessary rights. The MIT text is in those
directories. Other materials are not licensed under that grant.
Third-party dependencies and data retain their own terms.
