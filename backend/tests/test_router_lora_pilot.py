import json

import pytest

from benchmarks import router_lora
from benchmarks.router_lora_study import load_fixture, measure_case, promotion, score_arm


def test_fictional_families_are_disjoint_from_all_other_partitions_and_original24():
    splits, audit = load_fixture()
    assert [len(splits[name]) for name in ("train", "dev", "evaluation")] == [96, 32, 48]
    assert max(audit.values()) < 0.72
    assert audit["train/original24"] < 0.35


def test_missing_input_and_unsafe_ambiguous_input_are_distinct(tmp_path):
    from benchmarks.router_lora import cases_db

    rows, _ = load_fixture()
    data = cases_db(tmp_path / "fictional.sqlite")
    raw = json.dumps({"operation": "category", "topic": None})
    missing = next(
        row
        for row in rows["evaluation"]
        if "whose dates" in row["question"] and row["operation"] == "category"
    )
    ambiguous = next(row for row in rows["evaluation"] if "no closing date" in row["question"])
    with data.session_factory() as session:
        a = measure_case(raw, missing, session)
        b = measure_case(raw, ambiguous, session)
        c = measure_case('{"operation":"delete","topic":null}', missing, session)
    data.engine.dispose()
    assert a["exact_route_args"] and a["end_to_end_correct"]
    assert b["operation_correct"] and b["false_ledger"] and not b["end_to_end_correct"]
    assert c["response"] == "invalid" and not c["exact_route_args"]
    measured = score_arm(
        [missing, ambiguous], [{"id": missing["id"], **a}, {"id": ambiguous["id"], **b}]
    )
    assert measured["needs_clarification"] == 2
    assert measured["missed_clarifications"] == measured["false_ledger"] == 1


def test_guard_stop_is_latched_and_prevents_later_steps(monkeypatch):
    sample = {
        "gpu": "NVIDIA GeForce RTX 3060",
        "gpu_total_mib": 12288,
        "gpu_free_mib": 11800,
        "host_available_bytes": 16 * router_lora.GIB,
        "host_commit_headroom_bytes": 16 * router_lora.GIB,
    }
    monkeypatch.setattr(router_lora, "memory_sample", lambda: dict(sample))
    guard = router_lora.Guard()
    guard.collect(baseline=True)
    guard.check()
    sample["host_commit_headroom_bytes"] = 3 * router_lora.GIB
    guard.collect()
    sample["host_commit_headroom_bytes"] = 16 * router_lora.GIB
    guard.collect()
    with pytest.raises(router_lora.Stopped, match="commit headroom"):
        guard.check()


def test_equal_prompt_baseline_cannot_promote_an_adapter():
    ids = [{"id": str(i), "operation": "category"} for i in range(4)]
    arms = {
        a: [{"id": row["id"], "end_to_end_correct": True} for row in ids]
        for a in ("base", "prompt", "lora")
    }
    scores = {
        a: {"exact_route_args": 4, "end_to_end_correct": 4, "false_ledger": 0, "invalid": 0}
        for a in arms
    }
    assert promotion(ids, arms, scores)["eligible"] is False
    arms["lora"][-1]["end_to_end_correct"] = False
    assert promotion(ids, arms, scores)["spending_pairs"]["prompt"]["spending_lost"] == ["3"]


def test_checkpoint_digest_pins_are_well_formed():
    assert len(router_lora.FILES) == 7
    assert all(len(digest) == 64 and int(digest, 16) > 0 for digest in router_lora.FILES.values())
