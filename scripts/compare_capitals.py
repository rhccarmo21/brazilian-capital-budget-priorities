"""Compare fiscal intensity, composition and denominator sensitivity."""

import csv
import hashlib
import json
from collections import defaultdict
from decimal import Decimal
from itertools import groupby
from pathlib import Path
from statistics import correlation, median

import matplotlib
import matplotlib.pyplot as plt
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/processed/capitals-2024-v1"
OUT = ROOT / "reports/outputs/comparative-v1"

CENT = Decimal("0.01")
FOUR = Decimal("0.0001")
SP = "3550308"

PRIORITY = {
    "04": "Administração",
    "08": "Assistência social",
    "10": "Saúde",
    "12": "Educação",
    "15": "Urbanismo",
    "17": "Saneamento",
}

COLORS = {
    "Norte": "#527D9B",
    "Nordeste": "#CB9257",
    "Sudeste": "#28766D",
    "Sul": "#8174AA",
    "Centro-Oeste": "#9C6666",
}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_json(name, data):
    with (OUT / name).open("x", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False,
            default=str,
            allow_nan=False,
        )
        file.write("\n")


def write_csv(name, rows):
    assert rows

    with (OUT / name).open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def pc(row, denominator="ibge_population"):
    return row["expenditure_brl"] / Decimal(row[denominator])


def weighted(rows, denominator="ibge_population"):
    return sum(row["expenditure_brl"] for row in rows) / Decimal(
        sum(row[denominator] for row in rows)
    )


def ranks(values):
    """Descending ranks, using average ranks for ties."""

    result = [None] * len(values)

    ordered = sorted(
        enumerate(values),
        key=lambda item: item[1],
        reverse=True,
    )

    position = 1

    for _, group in groupby(ordered, key=lambda item: item[1]):
        tied = list(group)

        rank = Decimal(position) + Decimal(len(tied) - 1) / 2

        for index, _ in tied:
            result[index] = rank

        position += len(tied)

    return result


def coefficients(x, y):
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return {"pearson": None, "spearman": None}

    return {
        "pearson": correlation(
            [float(v) for v in x],
            [float(v) for v in y],
        ),
        "spearman": correlation(
            [float(v) for v in ranks(x)],
            [float(v) for v in ranks(y)],
        ),
    }


def save_figure(fig, name):
    fig.savefig(
        OUT / f"{name}.png",
        dpi=180,
        bbox_inches="tight",
        facecolor="white",
    )

    fig.savefig(
        OUT / f"{name}.svg",
        bbox_inches="tight",
        facecolor="white",
        metadata={"Date": None},
    )

    plt.close(fig)


def main():
    assert ranks([10, 20, 20, 5]) == [
        Decimal(3),
        Decimal("1.5"),
        Decimal("1.5"),
        Decimal(4),
    ]

    assert coefficients([1, 2, 3], [3, 2, 1]) == {
        "pearson": -1.0,
        "spearman": -1.0,
    }

    totals = pq.read_table(SOURCE / "capital-totals.parquet").to_pylist()

    functions = pq.read_table(SOURCE / "functional-indicators.parquet").to_pylist()

    normalized = pq.read_table(SOURCE / "fiscal-normalized.parquet").to_pylist()

    original = json.loads((SOURCE / "analytical-summary.json").read_text())

    assert len(totals) == 26
    assert len(functions) == 521
    assert len(normalized) == 9528
    assert original["complete_capital_coverage"]

    total_by_code = {row["municipality_code"]: row for row in totals}

    assert len(total_by_code) == 26

    for row in totals:
        assert row["year"] == 2024
        assert row["stage"] == "liquidated"
        assert row["ibge_population"] > 0
        assert row["dca_population"] > 0

        assert pc(row).quantize(CENT) == (row["ibge_per_capita_brl"])

        assert pc(row, "dca_population").quantize(CENT) == (row["dca_per_capita_brl"])

    OUT.mkdir(exist_ok=False)

    print("=== FISCAL EXCEPTION REVIEW ===")

    checks = json.loads((SOURCE / "reconciliation.json").read_text())

    identities = json.loads((SOURCE / "stage-identities.json").read_text())

    flagged = [row for row in checks if not row["accepted"]]

    failed_identities = [row for row in identities if not row["exact_match"]]

    negative = [
        row
        for row in normalized
        if row["level"] == "function" and row["amount_brl"] < 0
    ]

    checks_by_key = {(row["municipality_code"], row["stage"]): row for row in checks}

    diagnostic_identities = []

    for row in failed_identities:
        code = row["municipality_code"]

        stages = (
            ("committed", "liquidated", "unprocessed_payables")
            if row["identity"].startswith("committed")
            else ("liquidated", "paid", "processed_payables")
        )

        parts = [checks_by_key[(code, stage)] for stage in stages]

        amounts = [
            Decimal(part["reported"]) if part["reported"] is not None else None
            for part in parts
        ]

        diagnostic_difference = None

        if all(value is not None for value in amounts):
            diagnostic_difference = amounts[0] - amounts[1] - amounts[2]

        diagnostic_identities.append(
            {
                "original_identity": row,
                "classification": (
                    "not_evaluable_under_acceptance_rules"
                    if row["difference_brl"] is None
                    else "numerical_mismatch"
                ),
                "components": parts,
                "diagnostic_difference_brl": diagnostic_difference,
                "original_acceptance_changed": False,
            }
        )

    exceptions = {
        "flagged_groups": flagged,
        "failed_identity_diagnostics": diagnostic_identities,
        "negative_function_records": negative,
        "primary_liquidated_groups_accepted": 26,
        "source_values_modified": False,
    }

    write_json("fiscal-exception-review.json", exceptions)

    print(
        json.dumps(
            exceptions,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )

    print("=== POPULATION DENOMINATOR SENSITIVITY ===")

    ibge_values = [pc(row) for row in totals]

    dca_values = [pc(row, "dca_population") for row in totals]

    ibge_ranks = ranks(ibge_values)
    dca_ranks = ranks(dca_values)

    sensitivity = []

    for index, row in enumerate(totals):
        ibge = ibge_values[index]
        dca = dca_values[index]

        sensitivity.append(
            {
                "municipality_code": row["municipality_code"],
                "municipality_name": row["municipality_name"],
                "region": row["region"],
                "ibge_population": row["ibge_population"],
                "dca_population": row["dca_population"],
                "ibge_per_capita_brl": ibge.quantize(CENT),
                "dca_per_capita_brl": dca.quantize(CENT),
                "difference_brl": (ibge - dca).quantize(CENT),
                "difference_pct": ((ibge / dca - 1) * 100).quantize(FOUR),
                "ibge_rank": ibge_ranks[index],
                "dca_rank": dca_ranks[index],
                "rank_change": (ibge_ranks[index] - dca_ranks[index]),
            }
        )

    sensitivity.sort(key=lambda row: row["ibge_rank"])

    write_csv("denominator-sensitivity.csv", sensitivity)

    denominator_correlations = coefficients(ibge_values, dca_values)

    print("Denominator correlations:", denominator_correlations)

    for row in sensitivity:
        print(json.dumps(row, ensure_ascii=False, default=str))

    print("=== LEAVE-ONE-OUT ROBUSTNESS ===")

    aggregate = weighted(totals)
    without_sp = weighted([row for row in totals if row["municipality_code"] != SP])

    leave_one_out = []

    for excluded in totals:
        subset = [
            row
            for row in totals
            if row["municipality_code"] != excluded["municipality_code"]
        ]

        value = weighted(subset)

        leave_one_out.append(
            {
                "excluded_code": excluded["municipality_code"],
                "excluded_capital": excluded["municipality_name"],
                "remaining_capitals": len(subset),
                "weighted_per_capita_brl": value.quantize(CENT),
                "difference_brl": (value - aggregate).quantize(CENT),
                "difference_pct": ((value / aggregate - 1) * 100).quantize(FOUR),
            }
        )

    leave_one_out.sort(
        key=lambda row: abs(row["difference_pct"]),
        reverse=True,
    )

    write_csv("leave-one-out.csv", leave_one_out)

    for row in leave_one_out[:5]:
        print(json.dumps(row, ensure_ascii=False, default=str))

    print("=== REGIONAL DESCRIPTIVE COMPARISON ===")

    groups = defaultdict(list)

    for row in totals:
        groups[row["region"]].append(row)

    regional = []

    for region, rows in sorted(groups.items()):
        regional.append(
            {
                "region": region,
                "capitals": len(rows),
                "population": sum(row["ibge_population"] for row in rows),
                "expenditure_brl": sum(row["expenditure_brl"] for row in rows),
                "weighted_per_capita_brl": weighted(rows).quantize(CENT),
                "unweighted_mean_per_capita_brl": (
                    sum(pc(row) for row in rows) / len(rows)
                ).quantize(CENT),
                "median_per_capita_brl": median([pc(row) for row in rows]).quantize(
                    CENT
                ),
            }
        )

    assert sum(row["capitals"] for row in regional) == 26

    write_csv("regional-comparison.csv", regional)

    for row in regional:
        print(json.dumps(row, ensure_ascii=False, default=str))

    print("=== INTENSITY AND COMPOSITION ===")

    composition = []

    all_codes = set(total_by_code)

    for function_code, label in PRIORITY.items():
        observed = [row for row in functions if row["function_code"] == function_code]

        observed_codes = {row["municipality_code"] for row in observed}

        assert len(observed_codes) == len(observed)

        missing_names = [
            total_by_code[code]["municipality_name"]
            for code in sorted(all_codes - observed_codes)
        ]

        for scenario in ("all_observed", "without_sao_paulo"):
            selected = [
                row
                for row in observed
                if scenario == "all_observed" or row["municipality_code"] != SP
            ]

            x = []
            y = []
            rest = []

            for row in selected:
                total = total_by_code[row["municipality_code"]]

                amount = row["expenditure_brl"]
                denominator = total["expenditure_brl"]

                x.append(pc(total))

                y.append(amount / denominator * 100)

                rest.append((denominator - amount) / Decimal(total["ibge_population"]))

            relation = coefficients(x, y)

            alternative = coefficients(rest, y)

            composition.append(
                {
                    "function_code": function_code,
                    "function": label,
                    "scenario": scenario,
                    "observations": len(selected),
                    "pearson_total_intensity_vs_share": relation["pearson"],
                    "spearman_total_intensity_vs_share": relation["spearman"],
                    "pearson_other_expenditure_vs_share": alternative["pearson"],
                    "spearman_other_expenditure_vs_share": alternative["spearman"],
                    "unreported_capitals": " | ".join(missing_names),
                }
            )

    write_csv("composition-associations.csv", composition)

    for row in composition:
        print(json.dumps(row, ensure_ascii=False, default=str))

    print("=== SCIENTIFIC VISUALIZATIONS ===")

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.hashsalt": "capital-budget-2024-v1",
        }
    )

    ordered = sorted(totals, key=pc)

    fig, ax = plt.subplots(figsize=(10, 10))

    ax.barh(
        [row["municipality_name"] for row in ordered],
        [float(pc(row)) for row in ordered],
        color=[COLORS[row["region"]] for row in ordered],
    )

    ax.axvline(
        float(median(ibge_values)),
        color="#333333",
        linestyle="--",
        label="Mediana das capitais",
    )

    ax.set_title(
        "Despesa municipal liquidada por habitante — 2024",
        loc="left",
        fontweight="bold",
    )

    ax.set_xlabel("R$ por habitante — população IBGE 2024")
    ax.grid(axis="x", alpha=0.2)
    ax.legend(loc="lower right")

    fig.text(
        0.02,
        0.01,
        "Fontes: SICONFI/DCA e IBGE. Exclui despesas intraorçamentárias.",
        fontsize=8,
    )

    fig.tight_layout(rect=(0, 0.03, 1, 1))

    save_figure(fig, "01-capital-expenditure")

    print("Figure 01: capital expenditure")

    fig, ax = plt.subplots(figsize=(9, 7))

    for region, rows in sorted(groups.items()):
        ax.scatter(
            [float(pc(row, "dca_population")) for row in rows],
            [float(pc(row)) for row in rows],
            color=COLORS[region],
            label=region,
            s=50,
            alpha=0.85,
        )

    limits = [
        min(float(min(ibge_values)), float(min(dca_values))) - 300,
        max(float(max(ibge_values)), float(max(dca_values))) + 300,
    ]

    ax.plot(limits, limits, "--", color="#777777")

    for row in sensitivity:
        if abs(row["rank_change"]) >= 4:
            ax.annotate(
                row["municipality_name"],
                (
                    float(row["dca_per_capita_brl"]),
                    float(row["ibge_per_capita_brl"]),
                ),
                xytext=(5, 5),
                textcoords="offset points",
                fontsize=8,
            )

    ax.set_xlim(limits)
    ax.set_ylim(limits)

    ax.set_xlabel("Despesa por habitante — DCA (R$)")
    ax.set_ylabel("Despesa por habitante — IBGE (R$)")
    ax.set_title(
        "Sensibilidade ao denominador populacional",
        loc="left",
        fontweight="bold",
    )

    ax.grid(alpha=0.2)
    ax.legend(fontsize=8)

    save_figure(fig, "02-denominator-sensitivity")

    print("Figure 02: denominator sensitivity")

    fig, axes = plt.subplots(
        2,
        3,
        figsize=(15, 8),
        constrained_layout=True,
    )

    for ax, (code, label) in zip(axes.flat, PRIORITY.items(), strict=True):
        selected = [row for row in functions if row["function_code"] == code]

        for row in selected:
            total = total_by_code[row["municipality_code"]]

            share = row["expenditure_brl"] / total["expenditure_brl"] * 100

            ax.scatter(
                float(pc(total)),
                float(share),
                color=COLORS[total["region"]],
                s=26,
                alpha=0.8,
            )

        result = next(
            row
            for row in composition
            if row["function_code"] == code and row["scenario"] == "all_observed"
        )

        rho = result["spearman_total_intensity_vs_share"]

        statistic = (
            f"Spearman = {rho:.2f}" if rho is not None else "Spearman indisponível"
        )

        ax.set_title(
            f"{label} | n={len(selected)}",
            loc="left",
        )

        ax.text(
            0.03,
            0.96,
            statistic,
            transform=ax.transAxes,
            va="top",
            fontsize=8,
        )

        ax.set_xlabel("Despesa total por habitante (R$)")
        ax.set_ylabel("Participação na despesa (%)")
        ax.grid(alpha=0.15)

    fig.suptitle(
        "Intensidade fiscal e composição orçamentária — 2024",
        fontsize=15,
        fontweight="bold",
    )

    save_figure(fig, "03-budget-composition")

    print("Figure 03: budget composition")

    total_amount = sum(row["expenditure_brl"] for row in totals)

    total_population = sum(row["ibge_population"] for row in totals)

    assert total_amount == Decimal("293759627893.72")
    assert total_population == 46192631

    sp = total_by_code[SP]

    summary = {
        "capitals": 26,
        "functional_observations": 521,
        "total_expenditure_brl": total_amount,
        "population": total_population,
        "weighted_ibge_per_capita_brl": aggregate.quantize(CENT),
        "weighted_dca_per_capita_brl": weighted(totals, "dca_population").quantize(
            CENT
        ),
        "weighted_without_sao_paulo_brl": without_sp.quantize(CENT),
        "without_sao_paulo_difference_pct": (
            (without_sp / aggregate - 1) * 100
        ).quantize(FOUR),
        "sao_paulo_expenditure_share_pct": (
            sp["expenditure_brl"] / total_amount * 100
        ).quantize(FOUR),
        "sao_paulo_population_share_pct": (
            Decimal(sp["ibge_population"]) / total_population * 100
        ).quantize(FOUR),
        "denominator_correlations": denominator_correlations,
        "flagged_fiscal_groups": len(flagged),
        "failed_or_unavailable_stage_identities": len(failed_identities),
        "negative_function_records": len(negative),
        "regional_results": regional,
        "composition_associations": composition,
        "leave_one_out": leave_one_out,
        "matplotlib_version": matplotlib.__version__,
        "source_manifest_sha256": digest(SOURCE / "SHA256SUMS"),
        "figures_generated": 3,
        "causal_inference": False,
        "inferential_significance_tests": False,
    }

    write_json("comparative-summary.json", summary)

    report = f"""# Prioridades orçamentárias nas capitais brasileiras

## Resultados exploratórios — 2024

A investigação abrange 26 capitais estaduais.

Despesa liquidada total: R$ {total_amount}.
População de referência: {total_population}.

Despesa agregada por habitante:
R$ {aggregate.quantize(CENT)}.

Sem São Paulo:
R$ {without_sp.quantize(CENT)}.

Correlação de Spearman entre os indicadores
calculados com os denominadores IBGE e DCA:
{denominator_correlations["spearman"]:.6f}.

As associações entre intensidade fiscal e composição
orçamentária são descritivas e exploratórias.
Não constituem evidência causal.

## Exploratory findings — 2024

The study covers all 26 Brazilian state capitals.

Total liquidated expenditure:
BRL {total_amount}.

Reference population: {total_population}.

Population-weighted expenditure per inhabitant:
BRL {aggregate.quantize(CENT)}.

Excluding Sao Paulo:
BRL {without_sp.quantize(CENT)}.

Spearman correlation between expenditure indicators
using IBGE and DCA population denominators:
{denominator_correlations["spearman"]:.6f}.

Expenditure levels do not directly measure public
service quality or administrative efficiency.

See the comparative tables and fiscal exception
diagnostics for further results and limitations.
"""

    with (OUT / "research-findings.md").open("x", encoding="utf-8") as file:
        file.write(report)

    print("=== FINAL COMPARATIVE SUMMARY ===")

    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            default=str,
            indent=2,
        )
    )

    print("Comparative analysis: PASSED")


if __name__ == "__main__":
    main()
