"""Acquire a defined cohort of official municipal fiscal records."""

import hashlib
import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

import pyarrow.parquet as pq

PROJECT = Path(__file__).resolve().parents[1]
LAB = PROJECT.parents[1]

OUTPUT = PROJECT / "data/raw/capitals-2024-v1"

POPULATION = (
    LAB
    / "datasets/catalog/library-interoperability-v1.0"
    / "territorial-dimension-2024.parquet"
)

PILOT = LAB / "datasets/collections/brazil/public-finance" / "siconfi/pilot-v1"

BASE = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca"

HOST = "apidatalake.tesouro.gov.br"

YEAR = 2024
LIMIT = 5000
MAX_PAGES = 10
MAX_BYTES = 20 * 1024**2

SAO_PAULO_HASH = "e8648200f0cd5638ce65c2f082e552a705fd40ab5a7c499c7ef67bfd4256b13f"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_json(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        file.write("\n")


def validate_page(raw, code):
    payload = json.loads(raw, parse_float=Decimal)

    assert isinstance(payload, dict)
    assert isinstance(payload["items"], list)
    assert type(payload["hasMore"]) is bool

    for row in payload["items"]:
        assert str(row["cod_ibge"]) == code
        assert row["exercicio"] == YEAR
        assert row["anexo"] == "DCA-Anexo I-E"

        assert {
            "instituicao",
            "rotulo",
            "coluna",
            "cod_conta",
            "conta",
            "valor",
            "populacao",
        } <= row.keys()

    return payload


def acquire(code, pages):
    offset = 0
    total = 0

    for number in range(1, MAX_PAGES + 1):
        query = urlencode(
            {
                "an_exercicio": YEAR,
                "id_ente": code,
                "no_anexo": "DCA-Anexo I-E",
                "limit": LIMIT,
                "offset": offset,
            }
        )

        url = f"{BASE}?{query}"

        filename = f"dca-{code}-{YEAR}-page-{number:03d}.json"

        target = OUTPUT / filename

        print("REQUEST:", url, flush=True)

        reused = code == "3550308" and number == 1

        if reused:
            original = PILOT / filename

            assert digest(original) == SAO_PAULO_HASH

            raw = original.read_bytes()

            provenance = {
                "file": filename,
                "source_url": url,
                "reused_preserved_response": True,
                "original_collection": str(PILOT.relative_to(LAB)),
                "original_acquisition_metadata": "sao-paulo-pilot-provenance.json",
            }

        else:
            request = Request(
                url,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "ScientificDataLibrary/1.0",
                },
            )

            with urlopen(request, timeout=90) as response:
                assert response.status == 200

                final_url = response.geturl()

                parsed = urlparse(final_url)

                assert parsed.scheme == "https"
                assert parsed.hostname == HOST

                content_type = response.headers.get_content_type()

                raw = response.read(MAX_BYTES + 1)

            assert len(raw) <= MAX_BYTES

            provenance = {
                "file": filename,
                "source_url": url,
                "final_url": final_url,
                "retrieved_at": datetime.now(UTC).isoformat(),
                "content_type": content_type,
                "reused_preserved_response": False,
            }

        with target.open("xb") as file:
            file.write(raw)

        provenance["bytes"] = len(raw)
        provenance["sha256"] = digest(target)

        pages.append(provenance)

        if not reused:
            assert content_type in {
                "application/json",
                "application/vnd.oracle.resource+json",
            }

        payload = validate_page(raw, code)

        count = len(payload["items"])

        provenance["rows"] = count
        provenance["has_more"] = payload["hasMore"]

        total += count

        print(
            "PAGE:",
            filename,
            "records:",
            count,
            "SHA256:",
            provenance["sha256"],
            "reused:",
            reused,
            flush=True,
        )

        if not payload["hasMore"]:
            return total

        assert not reused
        assert count > 0

        offset += count
        time.sleep(0.5)

    raise RuntimeError("Pagination limit exceeded")


def main():
    capitals = json.loads((PROJECT / "configs/capitals.json").read_text())

    assert len(capitals) == 26
    assert len({code[:2] for code in capitals}) == 26
    assert "5300108" not in capitals

    reference = {
        (row["territorial_code"], row["year"]): row
        for row in pq.read_table(POPULATION).to_pylist()
    }

    cohort = []

    for code, name in capitals.items():
        row = reference[(code, YEAR)]

        assert row["status"] == "observed"
        assert row["population"] > 0

        assert row["territorial_name"].rsplit(" - ", 1)[0] == name

        cohort.append(
            {
                "municipality_code": code,
                "municipality_name": name,
                "year": YEAR,
                "state": row["state_name"],
                "ibge_population": row["population"],
            }
        )

    OUTPUT.mkdir(exist_ok=False)

    write_json(OUTPUT / "research-cohort.json", cohort)

    provenance_source = PILOT / "acquisition-metadata.json"

    with (OUTPUT / "sao-paulo-pilot-provenance.json").open("xb") as file:
        file.write(provenance_source.read_bytes())

    pages = []
    results = []
    stop_requests = False

    for row in cohort:
        code = row["municipality_code"]
        name = row["municipality_name"]

        if stop_requests:
            results.append(
                {
                    "code": code,
                    "name": name,
                    "status": "not_attempted",
                    "rows": None,
                }
            )
            continue

        print("\n=== MUNICIPALITY:", name, code, "===")

        try:
            count = acquire(code, pages)

            status = "acquired" if count else "empty_response"

            result = {
                "code": code,
                "name": name,
                "status": status,
                "rows": count,
            }

        except Exception as exc:
            result = {
                "code": code,
                "name": name,
                "status": "acquisition_error",
                "rows": None,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }

            if isinstance(exc, HTTPError) and exc.code in {429, 503}:
                stop_requests = True

        results.append(result)

        print(json.dumps(result, ensure_ascii=False))

        time.sleep(0.5)

    accepted = [row for row in results if row["status"] == "acquired"]

    summary = {
        "year": YEAR,
        "target_municipalities": len(cohort),
        "acquired_municipalities": len(accepted),
        "fiscal_records_acquired": sum(row["rows"] for row in accepted),
        "complete_acquisition": len(accepted) == len(cohort),
        "population_source_sha256": digest(POPULATION),
        "cohort_configuration_sha256": digest(PROJECT / "configs/capitals.json"),
        "monetary_aggregation_performed": False,
        "scientific_analysis_authorized": False,
        "results": results,
        "pages": pages,
    }

    write_json(
        OUTPUT / "acquisition-metadata.json",
        summary,
    )

    for page in pages:
        assert digest(OUTPUT / page["file"]) == page["sha256"]

    print("\n=== ACQUISITION SUMMARY ===")

    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
    )

    if summary["complete_acquisition"]:
        print("Cohort acquisition: COMPLETE")
    else:
        print("Cohort acquisition: INCOMPLETE - REVIEW REQUIRED")


if __name__ == "__main__":
    main()
