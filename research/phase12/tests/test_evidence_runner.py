import json
from unittest.mock import Mock

import pytest

from encoder_pilot import evidence_pilot as pilot

REASON = "sustained elevated memory pressure"


@pytest.fixture
def simulate(monkeypatch, tmp_path):
    def execute(stop_after=None, stop_between_arms=False):
        monitor = Mock(reason=REASON if stop_after == 0 else None)
        monitor.finish.side_effect = lambda: {"stop_reason": monitor.reason}
        calls = []
        cleanup = Mock()

        def client(path, body):
            if path == "/api/generate":
                calls.append("load")
                response = {}
            else:
                assert path == "/api/chat"
                decision = {"decision": "Needs review"}
                arm = "original"
                if "evidence" in body["format"]["properties"]:
                    decision["evidence"] = ""
                    arm = "evidence"
                calls.append(arm)
                response = {"message": {"content": json.dumps(decision)}, "done_reason": "stop"}
            if len(calls) == stop_after:
                monitor.reason = REASON
            return response

        if stop_between_arms:
            schedule = pilot.schedule

            def controlled_schedule(rows):
                for index, entry in enumerate(schedule(rows)):
                    if index == 6:  # First evaluation returned and was journaled.
                        monitor.reason = REASON
                    yield entry

            monkeypatch.setattr(pilot, "schedule", controlled_schedule)
        monkeypatch.setattr(pilot, "Monitor", lambda: monitor)
        monkeypatch.setattr(pilot, "identity", lambda: {})
        monkeypatch.setattr(pilot, "api", client)
        monkeypatch.setattr(pilot, "unload", cleanup)
        monkeypatch.setattr(pilot.subprocess, "check_output", lambda *a, **kw: "")
        output = tmp_path / "run"
        pilot.run("calibration", output)
        assert cleanup.call_count == 2
        artifact = json.loads((output / "results.json").read_text())
        assert [
            json.loads(line) for line in (output / "journal.jsonl").read_text().splitlines()
        ] == artifact["records"]
        pilot.verify(artifact)
        return calls, artifact

    return execute


def test_stop_during_cold_load(simulate):
    calls, artifact = simulate(stop_after=1)
    assert calls == ["load"]
    assert artifact["records"] == []
    assert artifact["stop"] == {"stage": "cold_load", "reason": REASON}
    assert artifact["response_counts"] == {"cold_load": 1, "warmup": 0, "evaluation": 0}
    assert artifact["scores"] is None


@pytest.mark.parametrize(
    ("stop_after", "stage"), [(0, "cold_load"), (2, "warmup"), (6, "evaluation")]
)
def test_stop_boundaries(simulate, stop_after, stage):
    calls, artifact = simulate(stop_after)
    order = ["load", "original", "evidence", "original", "evidence", "original"]
    assert calls == order[:stop_after]
    assert artifact["stop"] == {"stage": stage, "reason": REASON}
    if stage == "evaluation":
        assert artifact["response_counts"]["evaluation"] == len(artifact["records"]) == 1
        assert not artifact["scores"]["complete"]
        artifact["response_counts"]["evaluation"] = 2
        with pytest.raises(ValueError, match="count drift"):
            pilot.verify(artifact)


def test_stop_between_paired_requests(simulate):
    calls, artifact = simulate(stop_between_arms=True)
    assert calls == ["load", "original", "evidence", "original", "evidence", "original"]
    assert [r["arm"] for r in artifact["records"]] == ["original"]
    assert artifact["response_counts"]["evaluation"] == 1
    assert artifact["stop"] == {"stage": "evaluation", "reason": REASON}
    assert not artifact["scores"]["complete"]


def test_successful_run(simulate):
    calls, artifact = simulate()
    assert (
        calls
        == ["load", "original", "evidence", "original", "evidence"]
        + ["original", "evidence", "evidence", "original"] * 24
    )
    assert artifact["stop"] is None
    assert artifact["response_counts"] == {"cold_load": 1, "warmup": 4, "evaluation": 96}
    assert artifact["scores"]["complete"]
    assert artifact["scores"]["arms"]["original"]["all"]["reasonable_abstentions"] == 16


def test_post_reboot_artifact_checks_original_hash():
    path = pilot.FOLDER / "post-reboot-20261209/calibration-preflight.json"
    artifact = json.loads(path.read_text())
    assert pilot.verify(artifact)["scores_recomputed"]
    artifact["source_sha256"]["research/phase12/encoder_pilot/evidence_pilot.py"] = "0" * 64
    with pytest.raises(ValueError, match="Frozen source changed"):
        pilot.verify(artifact)
