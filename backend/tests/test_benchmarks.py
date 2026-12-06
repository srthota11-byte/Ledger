from collections import Counter

import pytest

from benchmarks.run import run, summary
from benchmarks.verify_baseline import verify
from benchmarks.workload import csv_bytes, expected_totals, generate_rows, manifest


def test_workload_determinism_and_legitimate_duplicate_intent():
    rows = generate_rows(1000, 20261206)
    assert csv_bytes(rows) == csv_bytes(generate_rows(1000, 20261206))
    assert csv_bytes(rows) != csv_bytes(generate_rows(1000, 20261207))
    assert manifest(rows)["identical_row_excess"] == 100
    assert manifest(rows)["deliberate_identical_purchase_pairs"] == 100
    assert Counter(r.kind for r in rows) == {
        "expense": 600,
        "income": 100,
        "refund": 100,
        "transfer": 100,
        "needs_review": 100,
    }
    assert expected_totals(rows)["income_cents"] == 20000000
    assert expected_totals(rows)["unresolved_credit_cents"] == 1200000
    assert len(csv_bytes(generate_rows(10000, 20261206))) < 5 * 1024 * 1024
    with pytest.raises(ValueError):
        generate_rows(11, 1)


def test_functional_audit_assertions():
    result = verify()
    assert result["imports"]["identical_retry_row_delta"] == 0
    assert result["imports"]["overlapping_purchase_count"] == 3
    assert result["walkthrough"]["income_delta_cents"] == 120000
    assert result["accounting"]["observed"]["expense_cents"] == 13000


def test_small_benchmark_smoke_without_timing_thresholds():
    result = run([10], seed=7, trials=1, warmup=1, repetitions=2)
    measured = result["results"][0]
    assert measured["fixture"]["rows"] == 10
    assert measured["search_matches"] == 7
    assert (
        measured["observed_classified_totals"] == measured["fixture"]["expected_classified_totals"]
    )
    assert measured["timings"]["fresh_import"]["count"] == 1
    assert measured["timings"]["repeat_import"]["count"] == 2
    assert measured["timings"]["search"]["count"] == 2
    assert measured["timings"]["dashboard"]["count"] == 2


def test_nearest_rank_percentiles():
    stats = summary(list(range(1, 21)))
    assert stats["p50_ms"] == 10
    assert stats["p95_ms"] == 19
