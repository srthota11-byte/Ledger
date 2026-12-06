"""Run from backend: uv run python -m benchmarks.run --help."""

import argparse
import hashlib
import importlib.metadata
import json
import math
import platform
import sqlite3
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns

from sqlalchemy import select

from app.api.router import MAX_CSV_BYTES
from app.models import Transaction
from benchmarks.api import api_client, assert_totals, require, upload
from benchmarks.workload import csv_bytes, expected_totals, generate_rows, manifest

QUERY = {
    "search": "Fictional Cafe",
    "category": "Food and dining",
    "sort": "amount_desc",
    "start_date": "2026-01-01",
    "end_date": "2026-12-31",
    "page": 1,
    "page_size": 25,
}
RANGE = {"start_date": "2026-01-01", "end_date": "2026-12-31"}


def summary(samples):
    ordered = sorted(samples)
    return {
        "samples_ms": samples,
        "count": len(samples),
        "p50_ms": ordered[math.ceil(len(ordered) * 0.50) - 1],
        "p95_ms": ordered[math.ceil(len(ordered) * 0.95) - 1],
    }


def timed(action):
    start = perf_counter_ns()
    response = action()
    elapsed = (perf_counter_ns() - start) / 1_000_000
    return response, elapsed


def classify_intents(client, database, rows):
    # Outside the import timer: CSV cannot explicitly label refunds or transfers.
    with database.session_factory() as session:
        stored = session.scalars(select(Transaction).order_by(Transaction.source_row)).all()
        assert [t.amount_cents for t in stored] == [r.cents for r in rows]
        for transaction, row in zip(stored, rows, strict=True):
            if row.kind in {"refund", "transfer"}:
                require(
                    client.patch(f"/api/transactions/{transaction.id}", json={"kind": row.kind})
                )


def measure_size(size, seed, trials, warmup, repetitions, directory):
    rows = generate_rows(size, seed)
    content = csv_bytes(rows)
    assert len(content) <= MAX_CSV_BYTES
    samples = {name: [] for name in ("fresh_import", "repeat_import", "search", "dashboard")}
    settings = None
    for trial in range(trials):
        with api_client(directory / f"fictional-{size}-{trial}.db") as (client, database):
            response, ms = timed(lambda: upload(client, "commit", content))
            assert require(response, 201) == {"imported_count": size, "already_processed": False}
            samples["fresh_import"].append(ms)
            for _ in range(repetitions):
                response, ms = timed(lambda: upload(client, "commit", content))
                assert require(response)["already_processed"] is True
                samples["repeat_import"].append(ms)
            assert require(client.get("/api/transactions"))["total"] == size
            classify_intents(client, database, rows)
            observed = assert_totals(client, expected_totals(rows))
            search = require(client.get("/api/transactions", params=QUERY))
            assert search["total"] == size * 7 // 10
            with database.engine.connect() as connection:
                settings = {
                    name: connection.exec_driver_sql(f"PRAGMA {name}").scalar()
                    for name in [
                        "journal_mode",
                        "synchronous",
                        "foreign_keys",
                        "page_size",
                        "cache_size",
                        "temp_store",
                    ]
                }
            for name, path, params in [
                ("search", "/api/transactions", QUERY),
                ("dashboard", "/api/dashboard", RANGE),
            ]:
                for _ in range(warmup):
                    require(client.get(path, params=params))
                for _ in range(repetitions):
                    response, ms = timed(
                        lambda path=path, params=params: client.get(path, params=params)
                    )
                    require(response)
                    samples[name].append(ms)
    return {
        "fixture": manifest(rows),
        "observed_classified_totals": observed,
        "search_matches": search["total"],
        "sqlite_pragmas": settings,
        "timings": {k: summary(v) for k, v in samples.items()},
        "fresh_rows_per_second": [size / (ms / 1000) for ms in samples["fresh_import"]],
    }


def machine():
    hardware = {
        "system": platform.system(),
        "release": platform.release(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
    }
    if platform.system() == "Darwin":
        for key in ["machdep.cpu.brand_string", "hw.memsize", "hw.ncpu"]:
            hardware[key] = subprocess.check_output(["sysctl", "-n", key], text=True).strip()
    hardware["packages"] = {
        p: importlib.metadata.version(p) for p in ["fastapi", "sqlalchemy", "httpx", "starlette"]
    }
    return hardware


def run(sizes, seed, trials, warmup, repetitions):
    if trials < 1 or repetitions < 1 or warmup < 0:
        raise ValueError("Trials/repetitions must be positive; warmup must be nonnegative")
    source = Path(__file__).parent
    digest = hashlib.sha256()
    for path in sorted(source.glob("*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    with tempfile.TemporaryDirectory(prefix="ledger-fictional-benchmark-") as scratch:
        directory = Path(scratch)
        # Unmeasured process/router import warm-up; measured trials always use fresh DBs.
        with api_client(directory / "warmup.db") as (client, _):
            require(upload(client, "commit", csv_bytes(generate_rows(10, seed))), 201)
        results = [measure_size(n, seed, trials, warmup, repetitions, directory) for n in sizes]
    return {
        "schema_version": 1,
        "recorded_at_utc": datetime.now(UTC).isoformat(),
        "app_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "harness_sha256": digest.hexdigest(),
        "seed": seed,
        "machine": machine(),
        "transport": "in-process Starlette TestClient HTTP/ASGI; no socket or browser",
        "trials": trials,
        "warmup_gets_per_route_per_trial": warmup,
        "repetitions_per_route_per_trial": repetitions,
        "percentile": "nearest rank ceil(p*n), p=.50/.95; milliseconds",
        "search_query": QUERY,
        "dashboard_range": RANGE,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000])
    parser.add_argument("--seed", type=int, default=20261206)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--repetitions", type=int, default=30)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.sizes, args.seed, args.trials, args.warmup, args.repetitions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Sanitized results written; sizes={args.sizes}, trials={args.trials}")


if __name__ == "__main__":
    main()
