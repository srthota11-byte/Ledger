"""Offline pinned Qwen run; interleaved prompt arms, no fitting or adaptive decisions."""

import argparse
import hashlib
import json
import platform
import subprocess
import time
from pathlib import Path

from ledger_research.data import digest, encoded

from .datasets import ROOT
from .evidence_eval import score, validate
from .local_llm import Monitor, api, unload

MODEL = "qwen3.5:9b-q4_K_M"
DIGEST = "56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90"
STORE = Path("/tmp/ledger-phase13-ollama-models")
FOLDER = ROOT / "docs/research/results/phase1-5"
PROMPTS = {
    "original": ROOT / "research/phase13/prompt.json",
    "evidence": ROOT / "research/phase15/prompt.json",
}
FROZEN = [
    *PROMPTS.values(),
    FOLDER / "calibration.json",
    FOLDER / "comparison.json",
    FOLDER / "manifest.json",
    ROOT / "docs/research/PHASE1-5-PLAN.md",
    ROOT / "research/phase12/encoder_pilot/evidence_data.py",
    ROOT / "research/phase12/encoder_pilot/evidence_eval.py",
    Path(__file__).resolve(),
]


def load_rows(part):
    rows = json.loads((FOLDER / f"{part}.json").read_text())
    manifest = json.loads((FOLDER / "manifest.json").read_text())
    if digest(encoded(rows)) != manifest["splits"][part]["sha256"]:
        raise ValueError("Frozen data changed")
    return rows


def identity():
    old = json.loads((ROOT / "docs/research/results/local-llm/qwen/identity.json").read_text())
    if api("/api/version")["version"] != "0.34.4":
        raise ValueError("Runtime drift")
    binary_hash = digest(Path("/opt/homebrew/bin/ollama").read_bytes())
    if binary_hash != old["binary_sha256"]:
        raise ValueError("Ollama binary changed")
    item = next(x for x in api("/api/tags")["models"] if x["name"] == MODEL)
    manifest = STORE / "manifests/registry.ollama.ai/library/qwen3.5/9b-q4_K_M"
    if item["digest"] != DIGEST or digest(manifest.read_bytes()) != DIGEST:
        raise ValueError("Model manifest drift")
    show = api("/api/show", {"model": MODEL})
    if show["details"]["quantization_level"] != "Q4_K_M":
        raise ValueError("Quantization drift")
    blobs = json.loads(manifest.read_text())
    for blob in [blobs["config"], *blobs["layers"]]:
        path = STORE / "blobs" / blob["digest"].replace(":", "-")
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != blob["digest"].split(":")[1]:
            raise ValueError("Cached blob checksum mismatch")
    return {
        "model": MODEL,
        "digest": DIGEST,
        "runtime": "0.34.4",
        "binary_sha256": binary_hash,
        "all_blob_hashes_verified": True,
        "manifest": blobs,
        "machine": platform.machine(),
        "cpu": subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        "memory_bytes": int(subprocess.check_output(["sysctl", "-n", "hw.memsize"])),
    }


def request(arm, description, config):
    start = time.perf_counter()
    try:
        result = api(
            "/api/chat",
            {
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": config["system"]},
                    {"role": "user", "content": json.dumps({"description": description})},
                ],
                "format": config["schema"],
                "options": config["options"],
                "think": False,
                "stream": False,
                "keep_alive": "30m",
            },
        )
        content = result.get("message", {}).get("content", "")
        value = validate(content, description, result.get("done_reason"), arm)
        return {
            **value,
            "response": content,
            "wall_seconds": time.perf_counter() - start,
            "thinking_emitted": bool(result.get("message", {}).get("thinking")),
            **{
                k: result.get(k)
                for k in [
                    "done_reason",
                    "load_duration",
                    "prompt_eval_count",
                    "prompt_eval_cached_count",
                    "prompt_eval_duration",
                    "eval_count",
                    "eval_duration",
                ]
            },
        }
    except Exception as exc:
        return {
            "prediction": "<invalid>",
            "valid": False,
            "quote": None,
            "wall_seconds": time.perf_counter() - start,
            "error": type(exc).__name__,
        }


def verify(result):
    rows = load_rows(result["part"])
    lookup = {r["id"]: r for r in rows}
    for record in result["records"]:
        if not record.get("error"):
            checked = validate(
                record["response"],
                lookup[record["id"]]["description"],
                record["done_reason"],
                record["arm"],
            )
            if any(record[k] != v for k, v in checked.items()):
                raise ValueError("Saved validation drift")
    if score(rows, result["records"]) != result["scores"]:
        raise ValueError("Saved score drift")
    if result["source_sha256"] != {
        str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in FROZEN
    }:
        raise ValueError("Frozen source changed")
    return {
        "records": len(result["records"]),
        "scores_recomputed": True,
        "complete": result["scores"]["complete"],
    }


def run(part, output):
    if output.exists():
        raise ValueError("Use a new output directory; no selective reruns or overwrite")
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *map(str, FROZEN)], cwd=ROOT, text=True
    )
    if dirty:
        raise ValueError("Frozen artifacts must be committed and clean before calls")
    rows = load_rows(part)
    configs = {a: json.loads(p.read_text()) for a, p in PROMPTS.items()}
    info = identity()
    unload()
    output.mkdir(parents=True)
    monitor = Monitor()
    monitor.start()
    records, warmup = [], []
    started = time.perf_counter()
    try:
        cold = time.perf_counter()
        api("/api/generate", {"model": MODEL, "keep_alive": "30m"})
        cold_seconds = time.perf_counter() - cold
        for text in ["SQ *ALDER CAFE #4807 CA", "SQ *Alder Course #5827 CA"]:
            for arm in ["original", "evidence"]:
                item = request(arm, text, configs[arm])
                warmup.append({"arm": arm, **item})
                if item.get("error") or item["wall_seconds"] > 60 or monitor.reason:
                    monitor.reason = monitor.reason or "warmup runtime failure"
                    break
            if monitor.reason:
                break
        with (output / "journal.jsonl").open("x") as journal:
            for index, row in enumerate(rows):
                if monitor.reason:
                    break
                arms = ["original", "evidence"] if index % 2 == 0 else ["evidence", "original"]
                for arm in arms:
                    item = {
                        "id": row["id"],
                        "arm": arm,
                        **request(arm, row["description"], configs[arm]),
                    }
                    records.append(item)
                    journal.write(json.dumps(item, ensure_ascii=False) + "\n")
                    journal.flush()
                    if len(records) % 8 == 0:
                        print(part, len(records), "/96 calls", flush=True)
                    if item.get("error") or item["wall_seconds"] > 60 or monitor.reason:
                        monitor.reason = monitor.reason or "runtime failure or timeout"
                        break
                if monitor.reason:
                    break
        memory = monitor.finish()
        result = {
            "part": part,
            "identity": info,
            "cold_model_load_seconds": cold_seconds,
            "warmup": warmup,
            "records": records,
            "scores": score(rows, records),
            "memory": memory,
            "run_wall_seconds": time.perf_counter() - started,
            "review": "agent-authored proposals; independent human review pending",
            "source_sha256": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in FROZEN},
            "cache_note": "interleaved arms; common prefix KV reuse possible; counts if supplied",
        }
        (output / "results.json").write_bytes(encoded(result))
        print(json.dumps(verify(result)), flush=True)
    finally:
        monitor.event.set()
        monitor.thread.join(timeout=3)
        unload()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--part", choices=["calibration", "comparison"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        print(json.dumps(verify(json.loads(args.verify.read_text()))))
    elif args.part and args.output:
        run(args.part, args.output)
    else:
        parser.error("Use --part/--output or --verify")
