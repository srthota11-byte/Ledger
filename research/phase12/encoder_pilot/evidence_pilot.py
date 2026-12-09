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
from .windows_evidence import POLICY, RELEASE_SHA256, WindowsMonitor, runtime_files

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


def identity(windows=False):
    if api("/api/version")["version"] != "0.34.4":
        raise ValueError("Runtime drift")
    if windows:
        store, binary_hash = runtime_files()
        host = {
            "os": platform.platform(),
            "cpu": platform.processor(),
            "release_archive_sha256": RELEASE_SHA256,
        }
    else:
        old = json.loads((ROOT / "docs/research/results/local-llm/qwen/identity.json").read_text())
        store = STORE
        binary_hash = digest(Path("/opt/homebrew/bin/ollama").read_bytes())
        if binary_hash != old["binary_sha256"]:
            raise ValueError("Ollama binary changed")
        host = {
            "cpu": subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip(),
            "memory_bytes": int(subprocess.check_output(["sysctl", "-n", "hw.memsize"])),
        }
    item = next(x for x in api("/api/tags")["models"] if x["name"] == MODEL)
    manifest = store / "manifests/registry.ollama.ai/library/qwen3.5/9b-q4_K_M"
    if item["digest"] != DIGEST or digest(manifest.read_bytes()) != DIGEST:
        raise ValueError("Model manifest drift")
    show = api("/api/show", {"model": MODEL})
    if show["details"]["quantization_level"] != "Q4_K_M":
        raise ValueError("Quantization drift")
    blobs = json.loads(manifest.read_text())
    for blob in [blobs["config"], *blobs["layers"]]:
        path = store / "blobs" / blob["digest"].replace(":", "-")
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
        **host,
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


# Runner bytes used by the v1 artifacts at 26bd119 (including shallow CI checkouts).
V1_RUNNER_SHA256 = "46b25df3dbf65663e28cb604cec9382a5942c0cbf781b2a2784ab398d3dadb4a"


BASE_RUNNER_SHA256 = "69b36d0d437d003a981d774f7de32d037083f3fd4739cebb9b7caa1550103f9d"
WINDOWS_FROZEN = [*FROZEN, ROOT / POLICY, Path(__file__).with_name("windows_evidence.py")]


def source_hashes(paths):
    return {p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in paths}


def schedule(rows):
    yield "cold_load", None, None, None
    for text in ["SQ *ALDER CAFE #4807 CA", "SQ *Alder Course #5827 CA"]:
        for arm in ("original", "evidence"):
            yield "warmup", arm, text, None
    for index, row in enumerate(rows):
        arms = ("original", "evidence") if index % 2 == 0 else ("evidence", "original")
        for arm in arms:
            yield "evaluation", arm, row["description"], row["id"]


def response_counts(result):
    return {
        "cold_load": int(result["cold_model_load_seconds"] is not None),
        "warmup": sum("response" in item for item in result["warmup"]),
        "evaluation": sum("response" in item for item in result["records"]),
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
    version = result.get("artifact_version", 1)
    hashes = source_hashes(WINDOWS_FROZEN if version == 3 else FROZEN)
    runner = Path(__file__).resolve().relative_to(ROOT).as_posix()
    if version == 1:
        hashes[runner] = V1_RUNNER_SHA256
    elif version in (2, 3):
        if version == 2 and result["source_sha256"].get(runner) == BASE_RUNNER_SHA256:
            hashes[runner] = BASE_RUNNER_SHA256
        if version == 3 and not result["stop"] and len(result["memory"]["offload"]) != 5:
            raise ValueError("Missing Windows GPU verification")
        if result["response_counts"] != response_counts(result):
            raise ValueError("Saved response count drift")
        expected = [(stage, arm, row_id) for stage, arm, _, row_id in schedule(rows)]
        observed = []
        if result["cold_model_load_seconds"] is not None:
            observed.append(("cold_load", None, None))
        observed.extend(("warmup", r["arm"], None) for r in result["warmup"])
        observed.extend(("evaluation", r["arm"], r["id"]) for r in result["records"])
        if observed != expected[: len(observed)]:
            raise ValueError("Saved request order drift")
        reason = result["memory"]["stop_reason"]
        stop = result["stop"]
        if reason:
            # A stop can be observed during the last call or before the next one.
            nearby = expected[max(0, len(observed) - 1) : len(observed) + 1]
            if not stop or stop["reason"] != reason or stop["stage"] not in {x[0] for x in nearby}:
                raise ValueError("Invalid stop record")
        elif stop is not None or len(observed) != len(expected):
            raise ValueError("Missing or unexpected stop")
    else:
        raise ValueError("Unknown artifact version")
    if result["source_sha256"] != hashes:
        raise ValueError("Frozen source changed")
    measured = version == 1 or response_counts(result)["evaluation"] > 0
    scores = score(rows, result["records"]) if measured else None
    if scores != result["scores"]:
        raise ValueError("Saved score drift")
    return {
        "records": len(result["records"]),
        "scores_recomputed": measured,
        "complete": scores["complete"] if measured else False,
    }


def run(part, output, windows=False):
    paths = WINDOWS_FROZEN if windows else FROZEN
    if output.exists():
        raise ValueError("Use a new output directory; no selective reruns or overwrite")
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *map(str, paths)], cwd=ROOT, text=True
    )
    if dirty:
        raise ValueError("Frozen artifacts must be committed and clean before calls")
    rows = load_rows(part)
    configs = {a: json.loads(p.read_text()) for a, p in PROMPTS.items()}
    info = identity(windows=True) if windows else identity()
    unload()
    output.mkdir(parents=True)
    monitor = WindowsMonitor() if windows else Monitor()
    monitor.start()
    records, warmup = [], []
    started = time.perf_counter()
    try:
        cold_seconds = None
        with (output / "journal.jsonl").open("x") as journal:
            for stage, arm, text, row_id in schedule(rows):
                if reason := monitor.reason:
                    break
                if stage == "cold_load":
                    cold = time.perf_counter()
                    try:
                        api("/api/generate", {"model": MODEL, "keep_alive": "30m"})
                        cold_seconds = time.perf_counter() - cold
                    except Exception as exc:
                        if not windows:
                            raise
                        monitor.reason = monitor.reason or f"cold load failed: {type(exc).__name__}"
                else:
                    item = {"arm": arm, **request(arm, text, configs[arm])}
                    if stage == "warmup":
                        warmup.append(item)
                    else:
                        item["id"] = row_id
                        records.append(item)
                        journal.write(json.dumps(item, ensure_ascii=False) + "\n")
                        journal.flush()
                        if len(records) % 8 == 0:
                            print(part, len(records), "/96 calls", flush=True)
                    if item.get("error") or item["wall_seconds"] > 60:
                        failure = (
                            "warmup runtime failure"
                            if stage == "warmup"
                            else "runtime failure or timeout"
                        )
                        monitor.reason = monitor.reason or failure
                if windows and stage in ("cold_load", "warmup") and not monitor.reason:
                    try:
                        models = api("/api/ps", timeout=3)["models"]
                        monitor.check_offload(models, MODEL, DIGEST, stage)
                    except Exception as exc:
                        failure = f"GPU verification failed: {type(exc).__name__}"
                        monitor.reason = monitor.reason or failure
                if reason := monitor.reason:
                    break
        memory = monitor.finish()
        reason = reason or memory["stop_reason"]
        memory["stop_reason"] = reason
        result = {
            "artifact_version": 3 if windows else 2,
            "stop": {"stage": stage, "reason": reason} if reason else None,
            "part": part,
            "identity": info,
            "cold_model_load_seconds": cold_seconds,
            "warmup": warmup,
            "records": records,
            "memory": memory,
            "run_wall_seconds": time.perf_counter() - started,
            "review": "agent-authored proposals; independent human review pending",
            "source_sha256": source_hashes(paths),
            "cache_note": "interleaved arms; common prefix KV reuse possible; counts if supplied",
        }
        result["response_counts"] = response_counts(result)
        # Null covers both quality and evaluation latency when no answers arrived.
        result["scores"] = score(rows, records) if result["response_counts"]["evaluation"] else None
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
    parser.add_argument("--windows", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(json.dumps(verify(json.loads(args.verify.read_text()))))
    elif args.part and args.output:
        if args.windows != (platform.system() == "Windows"):
            parser.error("Use --windows for native Windows inference only")
        run(args.part, args.output, windows=args.windows)
    else:
        parser.error("Use --part/--output or --verify")
