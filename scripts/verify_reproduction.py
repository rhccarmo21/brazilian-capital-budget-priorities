"""Verify computational reproduction on a second machine."""

import csv
import hashlib
import json
import math
import os
import platform
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib
import pyarrow.parquet as pq
from PIL import Image


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def compare_values(expected, actual):
    if isinstance(expected, dict):
        assert isinstance(actual, dict)
        assert expected.keys() == actual.keys()

        for key in expected:
            compare_values(expected[key], actual[key])

    elif isinstance(expected, list):
        assert isinstance(actual, list)
        assert len(expected) == len(actual)

        for left, right in zip(expected, actual, strict=True):
            compare_values(left, right)

    elif isinstance(expected, float):
        assert isinstance(actual, float)

        assert math.isclose(
            expected,
            actual,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ), (expected, actual)

    else:
        assert type(expected) is type(actual)
        assert expected == actual, (expected, actual)


def compare_csv(expected, actual):
    with expected.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        left_fields = reader.fieldnames
        left = list(reader)

    with actual.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        right_fields = reader.fieldnames
        right = list(reader)

    assert left_fields == right_fields
    assert len(left) == len(right)

    for first, second in zip(left, right, strict=True):
        assert first.keys() == second.keys()

        for key in first:
            a, b = first[key], second[key]

            if a == b:
                continue

            assert key.startswith(("pearson_", "spearman_"))

            assert math.isclose(
                float(a),
                float(b),
                rel_tol=1e-12,
                abs_tol=1e-12,
            ), (key, a, b)


def verify_figure(path):
    if path.suffix == ".png":
        with Image.open(path) as image:
            image.verify()

    else:
        assert ET.parse(path).getroot().tag.endswith("}svg")


def main():
    expected_root = Path(sys.argv[1])
    output = Path(sys.argv[2])

    actual_root = Path.cwd()

    processed = Path("data/processed/capitals-2024-v1")
    comparative = Path("reports/outputs/comparative-v1")

    results = []

    for directory, count in (
        (processed, 12),
        (comparative, 13),
    ):
        expected_dir = expected_root / directory
        actual_dir = actual_root / directory

        expected_names = {
            path.name
            for path in expected_dir.iterdir()
            if path.is_file() and path.name != "SHA256SUMS"
        }

        actual_names = {
            path.name
            for path in actual_dir.iterdir()
            if path.is_file() and path.name != "SHA256SUMS"
        }

        assert expected_names == actual_names
        assert len(expected_names) == count

        for name in sorted(expected_names):
            expected = expected_dir / name
            actual = actual_dir / name

            expected_hash = digest(expected)
            actual_hash = digest(actual)

            if actual.suffix == ".parquet":
                assert pq.read_table(actual).equals(
                    pq.read_table(expected),
                    check_metadata=True,
                )

                method = "arrow_table_equivalence"

            elif actual.suffix == ".json":
                left = json.loads(expected.read_text())
                right = json.loads(actual.read_text())

                if name == "comparative-summary.json":
                    # Parquet binary encodings may differ between
                    # environments despite equal table contents.
                    assert left["source_manifest_sha256"] == digest(
                        expected_root / processed / "SHA256SUMS"
                    )

                    assert right["source_manifest_sha256"] == digest(
                        actual_root / processed / "SHA256SUMS"
                    )

                    del left["source_manifest_sha256"]
                    del right["source_manifest_sha256"]

                compare_values(left, right)

                method = "json_semantic_equivalence"

            elif actual.suffix == ".csv":
                compare_csv(expected, actual)

                method = "csv_semantic_equivalence"

            elif actual.suffix == ".md":
                assert expected.read_bytes() == actual.read_bytes()

                method = "exact_text_equivalence"

            elif actual.suffix in {".png", ".svg"}:
                verify_figure(expected)
                verify_figure(actual)

                method = "figure_structural_validation"

            else:
                raise ValueError(f"Unexpected file: {name}")

            result = {
                "file": str(directory / name),
                "method": method,
                "passed": True,
                "byte_identical": expected_hash == actual_hash,
                "institutional_sha256": expected_hash,
                "reproduced_sha256": actual_hash,
            }

            results.append(result)

            print(
                name,
                method,
                "PASSED",
                "byte_identical:",
                result["byte_identical"],
            )

    scientific = [
        row for row in results if row["method"] != "figure_structural_validation"
    ]

    figures = [
        row for row in results if row["method"] == "figure_structural_validation"
    ]

    assert len(scientific) == 19
    assert len(figures) == 6

    report = {
        "project": "brazilian-capital-budget-priorities",
        "reproduced_commit": "37c2d1b",
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "matplotlib_version": matplotlib.__version__,
        "environment_sync_mode": os.environ["SYNC_MODE"],
        "environment_reconstructed": True,
        "scientific_outputs_verified": len(scientific),
        "scientific_outputs_byte_identical": sum(
            row["byte_identical"] for row in scientific
        ),
        "figure_files_structurally_verified": len(figures),
        "figure_files_byte_identical": sum(row["byte_identical"] for row in figures),
        "floating_point_tolerance": 1e-12,
        "computational_reproduction_passed": True,
        "independent_visual_review_performed": False,
        "independent_scientific_replication_performed": False,
        "fresh_source_acquisition_performed": False,
        "files": results,
    }

    with output.open("x", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        file.write("\n")

    print(json.dumps(report, indent=2, ensure_ascii=False))

    print("Computational reproduction: PASSED")


if __name__ == "__main__":
    main()
