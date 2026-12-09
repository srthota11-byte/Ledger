"""One guarded, native-Windows Ask AI routing probe using fictional data."""

import argparse
import ctypes
import hashlib
import json
import math
import platform
import statistics
import subprocess
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path

from fastapi.testclient import TestClient

from app.ask_ai import (
    MODEL,
    MODEL_DIGEST,
    InvalidModelOutput,
    OllamaAdapter,
    RuntimeUnavailable,
    parse_model_output,
)
from app.database import create_database
from app.main import create_app

GIB = 2**30
BINARY_SHA256 = "d571e4cf0ad4456fccd33d5b985b6d63ba5669c6e5a812391704083952aae3d5"
FIXTURE = Path(__file__).with_name("ask_ai_questions.json")


class PerformanceInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        *[
            (name, ctypes.c_size_t)
            for name in (
                "commit_total",
                "commit_limit",
                "commit_peak",
                "physical_total",
                "physical_available",
                "cache",
                "kernel_total",
                "kernel_paged",
                "kernel_nonpaged",
                "page_size",
            )
        ],
        ("handles", wintypes.DWORD),
        ("processes", wintypes.DWORD),
        ("threads", wintypes.DWORD),
    ]


def memory_sample():
    info = PerformanceInfo()
    info.cb = ctypes.sizeof(info)
    if not ctypes.WinDLL("psapi", use_last_error=True).GetPerformanceInfo(
        ctypes.byref(info), info.cb
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    query = "name,driver_version,memory.total,memory.used,memory.free"
    gpu = (
        subprocess.check_output(
            ["nvidia-smi", "-i", "0", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            text=True,
            timeout=3,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        .strip()
        .split(", ")
    )
    name, driver, total, used, free = gpu
    return {
        "host_commit_limit_bytes": info.commit_limit * info.page_size,
        "host_commit_bytes": info.commit_total * info.page_size,
        "host_commit_headroom_bytes": (info.commit_limit - info.commit_total) * info.page_size,
        "host_available_bytes": info.physical_available * info.page_size,
        "gpu": name,
        "driver": driver,
        "gpu_total_mib": int(total),
        "gpu_used_mib": int(used),
        "gpu_free_mib": int(free),
    }


class Guard:
    def __init__(self):
        self.samples = []
        self.reason = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def check(self, baseline=False):
        if self.reason is not None:
            return
        try:
            sample = memory_sample()
            self.samples.append(sample)
        except (OSError, ValueError, subprocess.SubprocessError):
            self.reason = "memory telemetry failed"
            return
        if sample["host_commit_headroom_bytes"] < (10 if baseline else 4) * GIB:
            self.reason = "insufficient host commit headroom"
        elif sample["host_available_bytes"] < 4 * GIB:
            self.reason = "available host RAM below 4 GiB"
        elif sample["gpu_free_mib"] < 1024:
            self.reason = "free GPU VRAM below 1 GiB"

    def watch(self):
        while not self.stop.wait(1) and self.reason is None:
            self.check()


def file_hash(path: Path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(adapter, binary, store):
    manifest = store / "manifests/registry.ollama.ai/library/qwen2.5/1.5b-instruct-q4_K_M"
    manifest_hash = file_hash(manifest)
    binary_hash = file_hash(binary)
    version = adapter.request("/api/version")["version"]
    tags = adapter.request("/api/tags")["models"]
    if (manifest_hash, binary_hash, version) != (MODEL_DIGEST, BINARY_SHA256, "0.34.4"):
        raise RuntimeError("Model manifest or runtime identity changed")
    if len(tags) != 1 or tags[0]["name"] != MODEL or tags[0]["digest"] != MODEL_DIGEST:
        raise RuntimeError("Expected only the pinned model in the dedicated cache")
    if adapter.request("/api/ps")["models"]:
        raise RuntimeError("Start the benchmark with the dedicated server unloaded")
    layers = json.loads(manifest.read_bytes())
    for blob in [layers["config"], *layers["layers"]]:
        path = store / "blobs" / blob["digest"].replace(":", "-")
        if path.stat().st_size != blob["size"] or file_hash(path) != blob["digest"].split(":")[1]:
            raise RuntimeError("Cached blob identity changed")
    if tags[0]["details"]["quantization_level"] != "Q4_K_M":
        raise RuntimeError("Unexpected quantization")
    return {
        "model": MODEL,
        "digest": MODEL_DIGEST,
        "size_bytes": tags[0]["size"],
        "quantization": "Q4_K_M",
        "runtime_version": version,
        "binary_sha256": binary_hash,
        "os": platform.platform(),
        "machine": platform.machine(),
        "cache_manifest_and_blobs_verified": True,
        "fixture_sha256": file_hash(FIXTURE),
        "adapter_source_sha256": file_hash(Path(__file__).parents[1] / "app/ask_ai.py"),
    }


class RecordingAdapter(OllamaAdapter):
    content: str | None = None

    def route(self, question: str) -> str:
        self.content = None
        self.content = super().route(question)
        return self.content


def run_questions(client, adapter, fixture, guard, results, offload):
    for row in fixture:
        guard.check()
        if guard.reason:
            break
        start = time.perf_counter()
        response = client.post("/api/ask-ai/question", json={"question": row["question"]})
        elapsed = time.perf_counter() - start
        response.raise_for_status()
        answer = response.json()
        try:
            route = parse_model_output(adapter.content)
        except InvalidModelOutput:
            route = None
        results.append(
            {
                "id": row["id"],
                "elapsed_seconds": elapsed,
                "operation": route.operation if route else None,
                "topic": route.topic if route else None,
                "response": answer["kind"],
                "reason": answer.get("reason"),
                "routing_correct": (
                    route is not None
                    and (route.operation, route.topic) == (row["operation"], row["topic"])
                ),
                "end_to_end_correct": (
                    answer["kind"] == row["response"]
                    and route is not None
                    and (route.operation, route.topic) == (row["operation"], row["topic"])
                ),
            }
        )
        if answer["kind"] == "ledger":
            for period in answer["periods"]:
                bounds = period["range"]
                contains_fixture = bounds["start_date"] <= "2026-11-15" <= bounds["end_date"]
                assert period["net_spending_cents"] == ("1154" if contains_fixture else "0")
                assert period["unresolved_credit_cents"] == ("45" if contains_fixture else "0")
        if guard.reason:
            break
        if answer.get("reason") == "runtime":
            guard.reason = "local runtime request failed"
            break
        models = adapter.request("/api/ps")["models"]
        if len(models) != 1 or models[0]["digest"] != MODEL_DIGEST or models[0]["size_vram"] <= 0:
            guard.reason = "GPU offload could not be verified"
            break
        offload.append(models[0]["size_vram"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if platform.system() != "Windows" or args.output.exists():
        parser.error("Use native Windows and a fresh output file")
    adapter = RecordingAdapter(args.port)
    facts = identity(adapter, args.binary, args.store)
    cases = json.loads(FIXTURE.read_bytes())
    guard = Guard()
    results = []
    offload = []
    with tempfile.TemporaryDirectory(prefix="ledger-ask-ai-eval-") as temp:
        db = create_database(f"sqlite:///{Path(temp) / 'fictional.sqlite'}")
        try:
            with TestClient(create_app(db, ask_adapter=adapter)) as client:
                for cents, kind in [(-1234, "expense"), (80, "refund"), (45, "needs_review")]:
                    response = client.post(
                        "/api/transactions",
                        json={
                            "description": "Fictional Supplies",
                            "category": "Fictional supplies",
                            "date": "2026-11-15",
                            "amount_cents": cents,
                            "kind": kind,
                        },
                    )
                    response.raise_for_status()
                guard.check(baseline=True)
                if not guard.reason:
                    guard.thread.start()
                    try:
                        run_questions(client, adapter, cases, guard, results, offload)
                    except RuntimeUnavailable:
                        guard.reason = guard.reason or "local runtime telemetry failed"
                    guard.check()
        finally:
            guard.stop.set()
            if guard.thread.is_alive():
                guard.thread.join(4)
            db.engine.dispose()
            try:
                if adapter.request("/api/ps")["models"]:
                    adapter.request("/api/generate", {"model": MODEL, "keep_alive": 0})
                unloaded = not adapter.request("/api/ps")["models"]
            except RuntimeUnavailable:
                unloaded = False
    durations = sorted(item["elapsed_seconds"] for item in results)
    evidence = {
        "identity": facts,
        "attempted": len(results),
        "scheduled": len(cases),
        "routing_correct": sum(row["routing_correct"] for row in results),
        "end_to_end_correct": sum(row["end_to_end_correct"] for row in results),
        "stop_reason": guard.reason,
        "samples": guard.samples,
        "max_ollama_vram_bytes": max(offload, default=None),
        "model_unloaded_verified": unloaded,
        "latency_seconds": {
            "first": results[0]["elapsed_seconds"],
            "p50": statistics.median(durations),
            "p95": durations[math.ceil(0.95 * len(durations)) - 1],
        }
        if durations
        else None,
        "results": results,
    }
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(evidence, output, indent=2)
        output.write("\n")
    print(json.dumps({k: v for k, v in evidence.items() if k not in ("samples", "results")}))
    if not unloaded:
        raise RuntimeError("Model unload could not be verified")


if __name__ == "__main__":
    main()
