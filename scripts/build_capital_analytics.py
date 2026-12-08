"""Normalize and analyze official state-capital expenditure."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import median

import pyarrow as pa
import pyarrow.parquet as pq

from brazilian_capital_budget_priorities.fiscal import (
    STAGES,
    classify_account,
    money,
    per_capita,
    percentage,
)

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT.parents[1]

RAW = ROOT / "data/raw/capitals-2024-v1"
OUT = ROOT / "data/processed/capitals-2024-v1"

POP = (
    LAB
    / "datasets/catalog/library-interoperability-v1.0"
    / "territorial-dimension-2024.parquet"
)

YEAR = 2024
CENT = Decimal("0.01")

PRIORITY = {
    "04": "Administration",
    "08": "Social assistance",
    "10": "Health",
    "12": "Education",
    "15": "Urban development",
    "17": "Sanitation",
}

REGIONS = {
    "1": "Norte",
    "2": "Nordeste",
    "3": "Sudeste",
    "4": "Sul",
    "5": "Centro-Oeste",
}

TEXT = pa.string()
INTEGER = pa.int64()
MONEY = pa.decimal128(24, 2)
PERCENT = pa.decimal128(12, 4)


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_json(name, value):
    with (OUT / name).open("x", encoding="utf-8") as file:
        json.dump(
            value,
            file,
            ensure_ascii=False,
            indent=2,
            default=str,
            allow_nan=False,
        )
        file.write("\n")


def write_table(name, rows, schema):
    table = pa.Table.from_pylist(rows, schema=schema)

    path = OUT / f"{name}.parquet"

    assert not path.exists()

    pq.write_table(table, path, compression="zstd")

    assert pq.read_table(path).equals(table)

    with (OUT / f"{name}.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=schema.names,
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)

    print("TABLE:", name, len(rows))


def load_sources():
    metadata = json.loads((RAW / "acquisition-metadata.json").read_text())

    assert metadata["complete_acquisition"]
    assert metadata["acquired_municipalities"] == 26
    assert metadata["fiscal_records_acquired"] == 9528

    assert digest(POP) == metadata["population_source_sha256"]

    config = ROOT / "configs/capitals.json"

    assert digest(config) == metadata["cohort_configuration_sha256"]

    capitals = json.loads(config.read_text())

    cohort = json.loads((RAW / "research-cohort.json").read_text())

    reference = {
        (row["territorial_code"], row["year"]): row
        for row in pq.read_table(POP).to_pylist()
    }

    assert len(cohort) == 26
    assert {row["municipality_code"] for row in cohort} == set(capitals)

    for row in cohort:
        ref = reference[(row["municipality_code"], YEAR)]

        assert ref["status"] == "observed"
        assert ref["population"] == row["ibge_population"]
        assert row["ibge_population"] > 0

    records = []
    counts = Counter()

    assert len(metadata["pages"]) == 26

    assert {page["file"] for page in metadata["pages"]} == {
        p.name for p in RAW.glob("dca-*-page-*.json")
    }

    for page in metadata["pages"]:
        path = RAW / page["file"]

        assert digest(path) == page["sha256"]

        payload = json.loads(
            path.read_text(),
            parse_float=Decimal,
        )

        assert payload["hasMore"] is False

        assert len(payload["items"]) == page["rows"]

        for row in payload["items"]:
            code = str(row["cod_ibge"])

            assert code in capitals
            assert row["exercicio"] == YEAR
            assert row["anexo"] == "DCA-Anexo I-E"

            level, function, subfunction = classify_account(row["conta"])

            stage = STAGES.get(row["coluna"], "unknown")

            counts[code] += 1

            records.append(
                {
                    "municipality_code": code,
                    "year": YEAR,
                    "institution": row["instituicao"],
                    "annex": row["anexo"],
                    "source_label": row["rotulo"],
                    "source_account_code": row["cod_conta"],
                    "account_label": row["conta"],
                    "source_stage": row["coluna"],
                    "stage": stage,
                    "level": level,
                    "function_code": function,
                    "subfunction_code": subfunction,
                    "amount_brl": money(row["valor"]),
                    "dca_population": row["populacao"],
                    "source_file": path.name,
                }
            )

    assert len(records) == 9528

    for result in metadata["results"]:
        assert counts[result["code"]] == result["rows"]

    return records, cohort


def reconcile_group(rows, duplicated):
    external = [row for row in rows if row["level"] == "external_total"]

    internal = [row for row in rows if row["level"] == "internal_total"]

    functions = [row for row in rows if row["level"] == "function"]

    reasons = []

    if len(external) != 1:
        reasons.append("external_total_not_unique")

    if len(internal) > 1:
        reasons.append("internal_total_not_unique")

    if not functions:
        reasons.append("missing_functions")

    codes = [row["function_code"] for row in functions]

    if len(codes) != len(set(codes)):
        reasons.append("duplicate_function_codes")

    if duplicated:
        reasons.append("duplicate_candidate_key")

    if any(row["level"] == "unknown" for row in rows):
        reasons.append("unknown_account_label")

    scopes = {
        (
            row["institution"],
            row["annex"],
            row["source_label"],
            row["source_account_code"],
        )
        for row in rows
    }

    if len(scopes) != 1:
        reasons.append("ambiguous_reporting_scope")

    reported = external[0]["amount_brl"] if len(external) == 1 else None

    calculated = sum(
        (row["amount_brl"] for row in functions),
        Decimal("0.00"),
    )

    difference = calculated - reported if reported is not None else None

    if difference != 0:
        reasons.append("function_total_mismatch")

    if reported is None or reported <= 0:
        reasons.append("missing_or_nonpositive_total")

    if any(row["amount_brl"] < 0 for row in functions):
        reasons.append("negative_function_amount")

    return {
        "accepted": not reasons,
        "reasons": reasons,
        "reported": reported,
        "calculated": calculated,
        "difference": difference,
        "function_count": len(functions),
        "internal_total": (internal[0]["amount_brl"] if len(internal) == 1 else None),
    }, functions


def main():
    records, cohort = load_sources()

    OUT.mkdir(exist_ok=False)

    print("=== NORMALIZED SOURCE PROFILE ===")

    print("Rows:", len(records))
    print("Levels:", dict(Counter(r["level"] for r in records)))
    print("Stages:", dict(Counter(r["stage"] for r in records)))

    groups = defaultdict(list)
    populations = defaultdict(set)

    def key(row):
        return (
            row["municipality_code"],
            row["year"],
            row["institution"],
            row["annex"],
            row["source_label"],
            row["source_account_code"],
            row["account_label"],
            row["source_stage"],
        )

    keys = Counter(key(row) for row in records)

    for row in records:
        groups[(row["municipality_code"], row["stage"])].append(row)

        populations[row["municipality_code"]].add(row["dca_population"])

    duplicate_count = sum(count > 1 for count in keys.values())

    print("Duplicate candidate keys:", duplicate_count)

    checks = []
    accepted_totals = []
    indicators = []
    stage_results = {}
    subfunction_issues = []

    print("=== FISCAL RECONCILIATION ===")

    for city in cohort:
        code = city["municipality_code"]
        name = city["municipality_name"]
        ibge = city["ibge_population"]

        observed_populations = populations[code]

        dca = None

        if len(observed_populations) == 1:
            candidate = next(iter(observed_populations))

            if type(candidate) is int and candidate > 0:
                dca = candidate

        for stage in STAGES.values():
            rows = groups.get((code, stage), [])

            result, functions = reconcile_group(
                rows,
                any(keys[key(row)] > 1 for row in rows),
            )

            if (code, "unknown") in groups:
                result["accepted"] = False
                result["reasons"].append("unknown_source_stage")

            check = {
                "municipality_code": code,
                "municipality_name": name,
                "stage": stage,
                **result,
            }

            checks.append(check)

            stage_results[(code, stage)] = check

            print(
                name,
                stage,
                "functions:",
                result["function_count"],
                "difference:",
                result["difference"],
                "PASSED" if result["accepted"] else "REVIEW",
                result["reasons"],
            )

            for function in functions:
                children = [
                    row["amount_brl"]
                    for row in rows
                    if row["function_code"] == function["function_code"]
                    and row["level"] in {"subfunction", "other_subfunctions"}
                ]

                if children:
                    difference = sum(children, Decimal("0.00")) - function["amount_brl"]

                    if difference != 0:
                        subfunction_issues.append(
                            {
                                "municipality_code": code,
                                "stage": stage,
                                "function_code": function["function_code"],
                                "difference_brl": difference,
                            }
                        )

            if stage != "liquidated" or not result["accepted"]:
                continue

            total = result["reported"]

            common = {
                "municipality_code": code,
                "municipality_name": name,
                "state": city["state"],
                "region": REGIONS[code[0]],
                "year": YEAR,
                "stage": "liquidated",
                "ibge_population": ibge,
                "dca_population": dca,
            }

            accepted_totals.append(
                {
                    **common,
                    "expenditure_brl": total,
                    "ibge_per_capita_brl": per_capita(total, ibge),
                    "dca_per_capita_brl": (per_capita(total, dca) if dca else None),
                }
            )

            for function in functions:
                amount = function["amount_brl"]

                indicators.append(
                    {
                        **common,
                        "function_code": function["function_code"],
                        "function_label": function["account_label"],
                        "expenditure_brl": amount,
                        "ibge_per_capita_brl": per_capita(amount, ibge),
                        "dca_per_capita_brl": (
                            per_capita(amount, dca) if dca else None
                        ),
                        "expenditure_share_pct": percentage(amount, total),
                    }
                )

    print("=== BUDGET EXECUTION IDENTITIES ===")

    identities = []

    for city in cohort:
        code = city["municipality_code"]

        for left, right, payable in (
            ("committed", "liquidated", "unprocessed_payables"),
            ("liquidated", "paid", "processed_payables"),
        ):
            parts = [stage_results[(code, stage)] for stage in (left, right, payable)]

            difference = None

            if all(part["accepted"] for part in parts):
                difference = (
                    parts[0]["reported"] - parts[1]["reported"] - parts[2]["reported"]
                )

            identities.append(
                {
                    "municipality_code": code,
                    "identity": f"{left}_minus_{right}_minus_{payable}",
                    "difference_brl": difference,
                    "exact_match": difference == 0,
                }
            )

    print(
        "Exact identities:",
        sum(row["exact_match"] for row in identities),
        "/",
        len(identities),
    )

    print("Subfunction discrepancies:", len(subfunction_issues))

    write_json("reconciliation.json", checks)
    write_json("stage-identities.json", identities)
    write_json("subfunction-diagnostics.json", subfunction_issues)

    print("=== ANALYTICAL TABLES ===")

    normalized_schema = pa.schema(
        [
            ("municipality_code", TEXT),
            ("year", INTEGER),
            ("institution", TEXT),
            ("annex", TEXT),
            ("source_label", TEXT),
            ("source_account_code", TEXT),
            ("account_label", TEXT),
            ("source_stage", TEXT),
            ("stage", TEXT),
            ("level", TEXT),
            ("function_code", TEXT),
            ("subfunction_code", TEXT),
            ("amount_brl", MONEY),
            ("dca_population", INTEGER),
            ("source_file", TEXT),
        ]
    )

    common_fields = [
        ("municipality_code", TEXT),
        ("municipality_name", TEXT),
        ("state", TEXT),
        ("region", TEXT),
        ("year", INTEGER),
        ("stage", TEXT),
        ("ibge_population", INTEGER),
        ("dca_population", INTEGER),
    ]

    measures = [
        ("expenditure_brl", MONEY),
        ("ibge_per_capita_brl", MONEY),
        ("dca_per_capita_brl", MONEY),
    ]

    write_table(
        "fiscal-normalized",
        records,
        normalized_schema,
    )

    write_table(
        "capital-totals",
        accepted_totals,
        pa.schema(common_fields + measures),
    )

    write_table(
        "functional-indicators",
        indicators,
        pa.schema(
            common_fields
            + [
                ("function_code", TEXT),
                ("function_label", TEXT),
            ]
            + measures
            + [
                ("expenditure_share_pct", PERCENT),
            ]
        ),
    )

    print("=== DESCRIPTIVE ANALYSIS ===")

    totals_by_code = {row["municipality_code"]: row for row in accepted_totals}

    assert len(totals_by_code) == len(accepted_totals)

    accepted_codes = set(totals_by_code)

    all_codes = {row["municipality_code"] for row in cohort}

    observed_keys = {
        (row["municipality_code"], row["function_code"]) for row in indicators
    }

    assert len(observed_keys) == len(indicators)

    function_codes = {row["function_code"] for row in indicators} | set(PRIORITY)

    missing = []

    for code in sorted(all_codes):
        for function in sorted(function_codes):
            if (code, function) not in observed_keys:
                missing.append(
                    {
                        "municipality_code": code,
                        "function_code": function,
                        "status": (
                            "not_reported"
                            if code in accepted_codes
                            else "capital_not_accepted"
                        ),
                    }
                )

    write_json("missing-observations.json", missing)

    summaries = []

    def summarize(label, rows):
        if not rows:
            return {
                "scope": label,
                "observed_capitals": 0,
                "statistics_available": False,
            }

        amount = sum(
            (row["expenditure_brl"] for row in rows),
            Decimal("0.00"),
        )

        population = sum(row["ibge_population"] for row in rows)

        # Compute descriptive statistics before rounding.
        values = [
            row["expenditure_brl"] / Decimal(row["ibge_population"]) for row in rows
        ]

        return {
            "scope": label,
            "observed_capitals": len(rows),
            "statistics_available": True,
            "coverage_of_target_pct": percentage(Decimal(len(rows)), Decimal(26)),
            "observed_population": population,
            "total_expenditure_brl": amount,
            "minimum_per_capita_brl": min(values).quantize(CENT),
            "maximum_per_capita_brl": max(values).quantize(CENT),
            "median_per_capita_brl": median(values).quantize(CENT),
            "unweighted_mean_per_capita_brl": (
                sum(values) / Decimal(len(values))
            ).quantize(CENT),
            "population_weighted_per_capita_brl": per_capita(amount, population),
        }

    summaries.append(summarize("total_expenditure", accepted_totals))

    for code, label in PRIORITY.items():
        rows = [row for row in indicators if row["function_code"] == code]

        result = summarize(f"{code} - {label}", rows)

        if rows:
            shares = [
                row["expenditure_brl"]
                / totals_by_code[row["municipality_code"]]["expenditure_brl"]
                * Decimal(100)
                for row in rows
            ]

            denominator = sum(
                totals_by_code[row["municipality_code"]]["expenditure_brl"]
                for row in rows
            )

            result["mean_function_share_pct"] = (
                sum(shares) / Decimal(len(shares))
            ).quantize(Decimal("0.0001"))

            result["pooled_function_share_pct"] = percentage(
                result["total_expenditure_brl"], denominator
            )

        summaries.append(result)

    write_json("descriptive-statistics.json", summaries)

    for row in summaries:
        print(json.dumps(row, ensure_ascii=False, default=str))

    print("=== CAPITAL TOTALS ===")

    for row in sorted(
        accepted_totals,
        key=lambda row: row["ibge_per_capita_brl"],
        reverse=True,
    ):
        print(json.dumps(row, ensure_ascii=False, default=str))

    print("=== RESEARCH ACCEPTANCE SUMMARY ===")

    summary = {
        "year": YEAR,
        "source_rows": len(records),
        "target_capitals": len(cohort),
        "accepted_capitals": len(accepted_totals),
        "excluded_capitals": sorted(all_codes - accepted_codes),
        "complete_capital_coverage": accepted_codes == all_codes,
        "functional_indicators": len(indicators),
        "distinct_observed_functions": len(
            {row["function_code"] for row in indicators}
        ),
        "duplicate_candidate_keys": duplicate_count,
        "reconciliation_groups": len(checks),
        "accepted_reconciliations": sum(row["accepted"] for row in checks),
        "stage_identities_passed": sum(row["exact_match"] for row in identities),
        "stage_identities_checked": len(identities),
        "subfunction_discrepancies": len(subfunction_issues),
        "missing_combinations": len(missing),
        "population_denominator": "IBGE 2024-07-01",
        "missing_values_imputed": False,
        "causal_inference_performed": False,
        "descriptive_statistics_provisional": (accepted_codes != all_codes),
        "population_source_sha256": digest(POP),
        "raw_manifest_sha256": digest(RAW / "SHA256SUMS"),
        "descriptive_statistics": summaries,
    }

    write_json("analytical-summary.json", summary)

    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
