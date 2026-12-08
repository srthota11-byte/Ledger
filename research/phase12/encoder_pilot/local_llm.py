"""Bounded localhost-only Ollama comparison with one loaded candidate at a time."""

import argparse
import hashlib
import json
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
from ledger_research.data import LABELS, digest, encoded

from .calibration import policy_metrics
from .datasets import ROOT, FrozenDataset
from .evaluation import paired

URL = "http://127.0.0.1:11439"
PROMPT = ROOT / "research/phase13/prompt.json"
MODELS = ["gemma4:12b-it-q4_K_M", "qwen3.5:9b-q4_K_M"]


def api(path, body=None, timeout=60):
    request = urllib.request.Request(
        URL + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as stream:
        return json.load(stream)


def validate_output(text, reason="stop"):
    if reason != "stop" or not isinstance(text, str) or len(text) > 2048:
        return "<invalid>", False
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return "<invalid>", False
    if (
        not isinstance(obj, dict)
        or set(obj) != {"decision"}
        or obj["decision"] not in (*LABELS, "Needs review")
    ):
        return "<invalid>", False
    return (None if obj["decision"] == "Needs review" else obj["decision"]), True


def memory_sample():
    def cmd(args):
        return subprocess.check_output(args, text=True).strip()

    swap = cmd(["sysctl", "vm.swapusage"])
    used = float(re.search(r"used\s*=\s*([\d.]+)M", swap)[1]) * 1024**2
    vm = cmd(["vm_stat"])
    page = int(re.search(r"page size of (\d+)", vm)[1])
    fields = {}
    for line in vm.splitlines()[1:]:
        if ":" in line:
            key, value = line.split(":", 1)
            try:
                fields[key] = int(value.strip().strip(".")) * page
            except ValueError:
                pass
    loaded = api("/api/ps")["models"]
    pid = cmd(["lsof", "-nP", "-iTCP:11439", "-sTCP:LISTEN", "-t"]).splitlines()[0]
    try:
        children = cmd(["pgrep", "-P", pid]).splitlines()
    except subprocess.CalledProcessError:
        children = []
    rss = cmd(["ps", "-p", ",".join([pid, *children]), "-o", "rss="])
    return {
        "pressure_level": int(cmd(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"])),
        "swap_used_bytes": int(used),
        "compressed_bytes": fields.get("Pages occupied by compressor", 0),
        "ollama_rss_bytes": sum(int(x) for x in rss.split()) * 1024,
        "ollama_allocation_bytes": sum(x.get("size", 0) for x in loaded),
        "ollama_vram_bytes": sum(x.get("size_vram", 0) for x in loaded),
        "loaded_names": [x["name"] for x in loaded],
    }


class Monitor:
    def __init__(self):
        self.baseline = memory_sample()
        self.samples = []
        self.event = threading.Event()
        self.reason = None

    def start(self):
        def loop():
            high = 0
            while not self.event.is_set():
                try:
                    sample = memory_sample()
                    self.samples.append(sample)
                    high = (
                        high + 1
                        if sample["pressure_level"] > max(1, self.baseline["pressure_level"])
                        else 0
                    )
                    if high >= 3:
                        self.reason = "sustained elevated memory pressure"
                    if sample["swap_used_bytes"] - self.baseline["swap_used_bytes"] >= 1024**3:
                        self.reason = "swap growth >=1 GiB"
                except Exception as exc:
                    self.reason = "memory sampler " + type(exc).__name__
                self.event.wait(1)

        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()

    def finish(self):
        self.event.set()
        self.thread.join(timeout=3)
        self.samples.append(memory_sample())
        return {
            "baseline": self.baseline,
            "samples": self.samples,
            "stop_reason": self.reason,
            "max_pressure": max(s["pressure_level"] for s in self.samples),
            "swap_growth_bytes": max(s["swap_used_bytes"] for s in self.samples)
            - self.baseline["swap_used_bytes"],
            "max_ollama_rss_bytes": max(s["ollama_rss_bytes"] for s in self.samples),
            "max_ollama_vram_bytes": max(s["ollama_vram_bytes"] for s in self.samples),
            "note": "shared RSS/Metal allocations overlap; never sum as independent RAM",
        }


def request_prediction(model, description, config):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": config["system"]},
            {"role": "user", "content": json.dumps({"description": description})},
        ],
        "format": config["schema"],
        "options": config["options"],
        "think": False,
        "stream": False,
        "keep_alive": "30m",
    }
    start = time.perf_counter()
    try:
        response = api("/api/chat", payload)
        content = response.get("message", {}).get("content", "")
        pred, valid = validate_output(content, response.get("done_reason", ""))
        return {
            "prediction": pred,
            "valid": valid,
            "response": content,
            "wall_seconds": time.perf_counter() - start,
            "thinking_emitted": bool(response.get("message", {}).get("thinking")),
            **{
                k: response.get(k)
                for k in (
                    "load_duration",
                    "prompt_eval_count",
                    "prompt_eval_cached_count",
                    "prompt_eval_duration",
                    "eval_count",
                    "eval_duration",
                    "done_reason",
                )
            },
        }
    except Exception as exc:
        return {
            "prediction": "<invalid>",
            "valid": False,
            "wall_seconds": time.perf_counter() - start,
            "error": type(exc).__name__,
            "message": (
                exc.read().decode(errors="replace")[:500]
                if isinstance(exc, urllib.error.HTTPError)
                else str(exc)[:300]
            ),
        }


def unload():
    for item in api("/api/ps")["models"]:
        api("/api/generate", {"model": item["name"], "keep_alive": 0})
    if api("/api/ps")["models"]:
        raise ValueError("Previous model remains loaded")


def run_model(model, original, output):
    output.mkdir(parents=True, exist_ok=True)
    config = json.loads(PROMPT.read_text())
    version = api("/api/version")["version"]
    if version != "0.34.4":
        raise ValueError("Runtime drift")
    tag = next(x for x in api("/api/tags")["models"] if x["name"] == model)
    show = api("/api/show", {"model": model})
    if show["details"]["quantization_level"] != "Q4_K_M":
        raise ValueError("Wrong quantization")
    model_name, tag_name = model.split(":", 1)
    manifest_path = (
        Path("/tmp/ledger-phase13-ollama-models/manifests/registry.ollama.ai/library")
        / model_name
        / tag_name
    )
    downloaded_manifest = json.loads(manifest_path.read_text())
    identity = {
        "name": model,
        "digest": tag["digest"],
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "blob_manifest": downloaded_manifest,
        "bytes": tag["size"],
        "details": show["details"],
        "thinking": show.get("thinking"),
        "capabilities": show.get("capabilities"),
        "runtime": version,
        "prompt_sha256": digest(PROMPT.read_bytes()),
        "binary_sha256": hashlib.sha256(Path("/opt/homebrew/bin/ollama").read_bytes()).hexdigest(),
    }
    (output / "identity.json").write_bytes(encoded(identity))
    unload()
    monitor = Monitor()
    monitor.start()
    smoke = []
    for description in ["Alder Cafe", "Copper Parking", "Unspecified payment", "Cafe and Market"]:
        item = request_prediction(model, description, config)
        smoke.append({"description": description, **item})
        if item.get("error") or item["wall_seconds"] > 60 or monitor.reason:
            break
    memory = monitor.finish()
    feasible = (
        not memory["stop_reason"] and len(smoke) == 4 and not any(r.get("error") for r in smoke)
    )
    (output / "smoke.json").write_bytes(
        encoded(
            {
                "identity": identity,
                "smoke": smoke,
                "memory": memory,
                "feasible": feasible,
                "ledger_open": (
                    "visibly confirmed fictional Ledger on port5189; "
                    "disposable /tmp/ledger-phase13-ui/fictional.db"
                ),
            }
        )
    )
    print(model, "smoke feasible", feasible, "swap growth", memory["swap_growth_bytes"], flush=True)
    if not feasible:
        unload()
        return
    data = FrozenDataset(original)
    data.freeze_selection({"training_rows": 576, "training_merchants": 48})
    old, diag = data.evaluation()
    parts = {f"original/{s}": rs for s, rs in old.items()}
    parts.update(
        {
            f"diagnostic/{c}": [r for r in diag if r["condition"] == c]
            for c in ["familiar", "novel_vocabulary", "opaque"]
        }
    )
    records = []
    monitor = Monitor()
    monitor.start()
    with (output / "journal.jsonl").open("w") as journal:
        for split, rows in parts.items():
            for row in rows:
                if monitor.reason:
                    break
                item = {
                    "id": row["id"],
                    "split": split,
                    **request_prediction(model, row["description"], config),
                }
                records.append(item)
                journal.write(json.dumps(item, ensure_ascii=False) + "\n")
                journal.flush()
                if len(records) % 25 == 0:
                    print(model, len(records), "rows", flush=True)
                if item.get("error") or item["wall_seconds"] > 60:
                    monitor.reason = "request error or >60s"
                    break
            if monitor.reason:
                break
    memory = monitor.finish()
    by_id = {r["id"]: r for r in records}
    metrics = {}
    comparisons = {}
    baseline = json.loads((ROOT / "docs/research/results/phase1-2/results.json").read_text())
    for split, rows in parts.items():
        pred = [by_id[r["id"]]["prediction"] if r["id"] in by_id else "<not_run>" for r in rows]
        metrics[split] = policy_metrics(rows, pred)
        comparisons[split] = {
            arm: paired(rows, pred, [r[arm] for r in baseline["predictions"][split]])
            for arm in ["encoder_raw", "tfidf_description_raw"]
        }
    all_rows = [row for rows in parts.values() for row in rows]
    all_pred = [by_id[r["id"]]["prediction"] if r["id"] in by_id else "<not_run>" for r in all_rows]
    metrics["all_rows"] = policy_metrics(all_rows, all_pred)
    latencies = [r["wall_seconds"] for r in records]
    result = {
        "identity": identity,
        "rows_attempted": len(records),
        "expected_rows": sum(map(len, parts.values())),
        "complete": len(records) == sum(map(len, parts.values())),
        "metrics": metrics,
        "gate": {
            "complete": len(records) == len(all_rows),
            "passes": (
                len(records) == len(all_rows)
                and metrics["all_rows"]["all_accepted_accuracy"] is not None
                and metrics["all_rows"]["all_accepted_accuracy"] >= 0.95
                and metrics["all_rows"]["valid_label_coverage"] >= 0.8
            ),
        },
        "paired_with_existing": comparisons,
        "records": records,
        "memory": memory,
        "p50_seconds": float(np.quantile(latencies, 0.5)) if latencies else None,
        "p95_seconds": float(np.quantile(latencies, 0.95)) if latencies else None,
        "throughput_rows_per_second": len(latencies) / sum(latencies) if latencies else None,
        "review": "pending; synthetic development only",
        "cache_note": "Ollama may reuse common prompt KV prefix; counts recorded if supplied",
    }
    (output / "results.json").write_bytes(encoded(result))
    unload()
    print(model, "complete", result["complete"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", choices=MODELS, required=True)
    p.add_argument("--original", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run_model(a.model, a.original, a.output)
