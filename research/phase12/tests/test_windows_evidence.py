import json
import threading

import pytest

from encoder_pilot import evidence_pilot as pilot
from encoder_pilot import local_llm, windows_evidence
from encoder_pilot.windows_evidence import GIB, WindowsMonitor, pressure


def sample(**changes):
    return {
        "host_available_bytes": 10 * GIB,
        "host_commit_bytes": 15 * GIB,
        "host_commit_limit_bytes": 35 * GIB,
        "gpu_used_mib": 50,
        "gpu_free_mib": 12000,
        **changes,
    }


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"host_available_bytes": 4 * GIB - 1}, "available host RAM below 4 GiB"),
        ({"host_commit_limit_bytes": 19 * GIB - 1}, "host commit headroom below 4 GiB"),
        ({"gpu_free_mib": 1023}, "free dedicated GPU memory below 1 GiB"),
    ],
)
def test_pressure_thresholds(change, reason):
    assert pressure(sample(**change)) == reason
    assert (
        pressure(
            sample(
                host_available_bytes=4 * GIB, host_commit_limit_bytes=19 * GIB, gpu_free_mib=1024
            )
        )
        is None
    )


@pytest.mark.parametrize("offload", [False, True])
def test_windows_stops_before_evaluation_and_unloads(monkeypatch, tmp_path, offload):
    loaded = []
    chat_calls = []
    blocked = threading.Event()
    await_sample = threading.Event()
    consecutive = 0
    calls = []

    class Monitor(WindowsMonitor):
        def __init__(self):
            super().__init__()
            self.event.wait = lambda _: not await_sample.wait(timeout=3)

        def sample(self):
            nonlocal consecutive
            reading = super().sample()
            if (
                threading.current_thread() is getattr(self, "thread", None)
                and await_sample.is_set()
            ):
                consecutive += 1
            return reading

        @property
        def reason(self):
            return self.stop_reason

        @reason.setter
        def reason(self, value):
            self.stop_reason = value
            if value:
                blocked.set()

    def memory_sample():
        if not loaded:
            return sample()
        return sample(
            gpu_used_mib=6800 if offload else 50,
            host_available_bytes=3 * GIB if await_sample.is_set() else 10 * GIB,
        )

    def api(path, body=None, timeout=60):
        if path == "/api/ps":
            return {"models": loaded}
        if path == "/api/generate":
            if body.get("keep_alive") == 0:
                calls.append("unload")
                loaded.clear()
            else:
                calls.append("load")
                loaded.append(
                    {
                        "name": pilot.MODEL,
                        "digest": pilot.DIGEST,
                        "size": 7 * GIB,
                        "size_vram": 7 * GIB if offload else 0,
                    }
                )
            return {}
        assert path == "/api/chat"
        chat_calls.append(body)
        await_sample.set()
        assert blocked.wait(3)
        return {"message": {"content": '{"decision":"Needs review"}'}, "done_reason": "stop"}

    monitor = Monitor()
    monkeypatch.setattr(windows_evidence, "memory_sample", memory_sample)
    monkeypatch.setattr(pilot, "WindowsMonitor", lambda: monitor)
    monkeypatch.setattr(pilot, "identity", lambda **kwargs: {})
    monkeypatch.setattr(pilot.subprocess, "check_output", lambda *args, **kwargs: "")
    monkeypatch.setattr(local_llm, "api", api)
    monkeypatch.setattr(pilot, "api", api)
    output = tmp_path / "calibration"
    pilot.run("calibration", output, windows=True)
    artifact = json.loads((output / "results.json").read_text())
    assert calls == ["load", "unload"] and not loaded
    assert len(chat_calls) == int(offload)
    assert artifact["response_counts"] == {"cold_load": 1, "warmup": int(offload), "evaluation": 0}
    assert artifact["scores"] is None
    if offload:
        assert consecutive == 3
        assert artifact["stop"] == {"stage": "warmup", "reason": "available host RAM below 4 GiB"}
        assert artifact["warmup"][0]["response"] == '{"decision":"Needs review"}'
    else:
        assert artifact["stop"]["stage"] == "cold_load"
        assert "offload could not be verified" in artifact["stop"]["reason"]
