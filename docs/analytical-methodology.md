# Analytical Methodology

## Fiscal scope

Fiscal year 2024.
The target population consists of the 26 state capitals.

The principal measure is liquidated expenditure
excluding intra-budgetary transactions.

Only reconciled primary-stage groups contribute
to the analytical tables.

Execution identities and subfunction reconciliations
are supplementary diagnostics.

Negative functional amounts and ambiguous reporting
scopes require review rather than automatic correction.

## Population denominator

IBGE SIDRA 6579, July 1, 2024.

The DCA population is preserved for sensitivity analysis
when positive and internally consistent.

## Descriptive statistics

The unweighted mean gives equal weight to each
observed capital.

The population-weighted measure divides observed
total expenditure by the population of the same
observed capitals.

Functional statistics exclude unreported observations
without replacing them with zero.

Pooled functional shares use the expenditure totals
of the same capitals included in the numerator.

Incomplete capital coverage requires explicit review.

## Monetary precision

Raw JSON numbers are parsed with Decimal.

Financial records are stored as Arrow decimal128(24,2).

Per-inhabitant measures are rounded only for output.

## Component provenance

Fiscal classification and calculation functions
were reused from Municipal Spending Comparator,
commit 2d9b555.

The original component and its tests were preserved
in the source repository.

## Limitations

Reconciliation and cross-engine verification are
computational checks, not independent financial audits.

This descriptive cross-sectional study does not
establish causal relationships, service quality,
administrative efficiency or constitutional compliance.

This source-code distribution excludes original datasets and generated institutional artifacts.
