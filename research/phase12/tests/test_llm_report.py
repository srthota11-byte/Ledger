import copy
import json

import pytest
from ledger_research.data import generated
from ledger_research.phase11_run import verify_artifacts

from encoder_pilot.datasets import ROOT
from encoder_pilot.llm_summary import summarize
from encoder_pilot.llm_verify import verify


@pytest.fixture
def saved():
    folder = ROOT / "docs/research/results/local-llm"
    result = json.loads((folder / "qwen/results.json").read_text())
    original = generated()
    original["challenge"] = json.loads((ROOT / "research/phase1/challenge.json").read_text())
    diag, _ = verify_artifacts(ROOT / "docs/research/results/phase1-1")
    parts = {f"original/{s}": rs for s, rs in original.items() if s != "train"}
    parts.update(
        {
            f"diagnostic/{c}": [r for r in diag if r["condition"] == c]
            for c in ["familiar", "novel_vocabulary", "opaque"]
        }
    )
    return result, parts, folder


def test_saved_response_metrics_are_weight_free_reproducible(saved):
    result, parts, _ = saved
    assert verify(result, parts) == {
        "verified_rows": 788,
        "metrics_recomputed": True,
        "gate_passes": False,
    }
    changed = copy.deepcopy(result)
    changed["records"][1]["id"] = changed["records"][0]["id"]
    with pytest.raises(ValueError, match="duplicated"):
        verify(changed, parts)
    changed = copy.deepcopy(result)
    changed["gate"]["passes"] = True
    with pytest.raises(ValueError, match="gate mismatch"):
        verify(changed, parts)


def test_feasibility_does_not_imply_quality_winner(saved):
    _, _, folder = saved
    summary = summarize(folder)
    assert summary["winner"] is None
    assert not summary["models"]["gemma"]["smoke_feasible"]
    qwen = summary["models"]["qwen"]
    assert qwen["complete"] and qwen["smoke_feasible"] and not qwen["gate"]["passes"]
    assert qwen["slices"]["all_rows"]["latency"]["n"] == 788
