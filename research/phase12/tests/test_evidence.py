import copy
import json

import pytest
from ledger_research.data import encoded

from encoder_pilot.evidence_data import ROOT, generate, quote_support
from encoder_pilot.evidence_eval import score, validate


def test_frozen_generation_and_partition_isolation():
    parts, manifest = generate()
    assert (parts, manifest) == generate()
    folder = ROOT / "docs/research/results/phase1-5"
    assert json.loads((folder / "manifest.json").read_text()) == manifest
    for split, rows in parts.items():
        assert len(rows) == 48
        assert len({r["merchant_id"] for r in rows}) == 24
        assert (folder / f"{split}.json").read_bytes() == encoded(rows)
    assert all(not any(a.values()) for a in manifest["overlap"].values())
    candidate = json.loads((ROOT / "research/phase15/prompt.json").read_text())
    original = json.loads((ROOT / "research/phase13/prompt.json").read_text())
    assert candidate["options"] == original["options"]
    assert candidate["example_source_ids"] == original["example_source_ids"]
    assert candidate["schema"]["additionalProperties"] is False


@pytest.mark.parametrize(
    "output,reason,valid",
    [
        ({"decision": "Food and dining", "evidence": "cafe"}, "stop", True),
        ({"decision": "Food and dining", "evidence": "Cafe"}, "stop", False),
        ({"decision": "Food and dining", "evidence": "nonliteral"}, "stop", False),
        ({"decision": "Food and dining", "evidence": ""}, "stop", False),
        ({"decision": "Needs review", "evidence": ""}, "stop", True),
        ({"decision": "Needs review", "evidence": "cafe"}, "stop", False),
        ({"decision": "Income", "evidence": "cafe"}, "stop", False),
        ({"decision": "Food and dining", "evidence": "cafe", "extra": 1}, "stop", False),
        ({"decision": "Food and dining", "evidence": "cafe"}, "length", False),
    ],
)
def test_literal_contract(output, reason, valid):
    value = validate(json.dumps(output), "Fictional cafe", reason, "evidence")
    assert value["valid"] is valid


def test_literal_evidence_is_not_semantic_or_context_support():
    row = {"evidence_options": {"Food and dining": ["cafe"], "Healthcare": ["pharmacy"]}}
    desc = "Fictional cafe and pharmacy"
    v = validate('{"decision":"Food and dining","evidence":"Fictional"}', desc, "stop", "evidence")
    assert v["valid"]
    assert not quote_support(row, "Food and dining", v["quote"])
    assert quote_support(row, "Food and dining", "cafe")
    assert not quote_support(row, "Food and dining", "cafe and pharmacy")


def test_hand_counted_paired_metrics_and_lost_correct_suggestion():
    rows = [
        {
            "id": "a",
            "description": "Fictional cafe",
            "condition": "clear",
            "category": "Food and dining",
            "category_status": "in_scope",
            "evidence_options": {"Food and dining": ["cafe"]},
        },
        {
            "id": "b",
            "description": "Fictional cafe and pharmacy",
            "condition": "mixed",
            "category": None,
            "category_status": "ambiguous",
            "evidence_options": {"Food and dining": ["cafe"], "Healthcare": ["pharmacy"]},
        },
    ]
    records = [
        {
            "id": "a",
            "arm": "original",
            "prediction": "Food and dining",
            "quote": None,
            "wall_seconds": 1,
        },
        {"id": "a", "arm": "evidence", "prediction": None, "quote": "", "wall_seconds": 2},
        {
            "id": "b",
            "arm": "original",
            "prediction": "Food and dining",
            "quote": None,
            "wall_seconds": 1,
        },
        {
            "id": "b",
            "arm": "evidence",
            "prediction": "Food and dining",
            "quote": "cafe",
            "wall_seconds": 2,
        },
    ]
    original = copy.deepcopy(rows)
    result = score(rows, records)
    assert rows == original
    assert result["arms"]["original"]["all"]["metrics"]["all_accepted_accuracy"] == 0.5
    assert result["arms"]["evidence"]["all"]["metrics"]["all_accepted_accuracy"] == 0
    assert result["arms"]["evidence"]["mixed"]["semantic_proxy_supported_quotes"] == 1
    assert result["arms"]["evidence"]["mixed"]["excluded_false_accepts"] == 1
    assert result["paired"]["all"]["counts"]["original_correct_lost_to_review"] == 1
    assert not result["arms"]["evidence"]["all"]["gate_passes"]
    assert not score(rows, records[:-1])["complete"]
    with pytest.raises(ValueError):
        score(rows, records + records[:1])


def test_runtime_sends_only_description_and_checks_quote(monkeypatch):
    from encoder_pilot import evidence_pilot

    seen = []

    def fake(path, body):
        seen.append((path, body))
        return {
            "message": {"content": '{"decision":"Food and dining","evidence":"cafe"}'},
            "done_reason": "stop",
        }

    monkeypatch.setattr(evidence_pilot, "api", fake)
    cfg = json.loads((ROOT / "research/phase15/prompt.json").read_text())
    record = evidence_pilot.request("evidence", "Newname cafe", cfg)
    assert record["valid"] and record["quote"] == "cafe"
    path, payload = seen[0]
    assert path == "/api/chat"
    assert json.loads(payload["messages"][1]["content"]) == {"description": "Newname cafe"}
    assert payload["think"] is False and "tools" not in payload
    assert payload["options"] == cfg["options"]


@pytest.mark.parametrize(
    "name", ["preflight-load-failure", "preflight-retry-failure", "preflight-user-memory-failure"]
)
def test_failed_preflight_artifacts_do_not_invent_evaluation(name):
    from encoder_pilot.evidence_pilot import verify

    result = json.loads((ROOT / f"docs/research/results/phase1-5/{name}.json").read_text())
    assert verify(result) == {"records": 0, "scores_recomputed": True, "complete": False}
    assert result["memory"]["stop_reason"]
    assert not result["scores"]["arms"]["evidence"]["all"]["gate_passes"]
