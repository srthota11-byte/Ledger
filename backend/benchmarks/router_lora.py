"""One native Windows run: verify, smoke step, bounded fit, then matched evaluation."""

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import random
import statistics
import subprocess
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

from app.ask_ai import SYSTEM_PROMPT
from app.database import create_database
from app.models import Transaction
from benchmarks.ask_ai_eval import memory_sample
from benchmarks.router_lora_study import (
    DATA,
    ORIGINAL,
    REVISED_PROMPT,
    load_fixture,
    measure_case,
    promotion,
    score_arm,
)

ROOT = Path(__file__).resolve().parents[2]
REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
CHECKPOINT = "Qwen/Qwen2.5-1.5B-Instruct"
FILES = {
    "model.safetensors": "dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee",
    "config.json": "98d2ff8cc47488d08a2b0b3acf4eb99ef210779b42bd48605f6b8e36acdbf670",
    "generation_config.json": "e558847a8b4402616f1273797b015104dc266fe4b520056fcaa88823ba8f8ebe6",
    "merges.txt": "599bab54075088774b1733fde865d5bd747cbcc7a547c5bc12610e874e26f5e3",
    "vocab.json": "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910",
    "tokenizer.json": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "tokenizer_config.json": "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
}
GIB = 2**30
SEED = 20261209
STEPS = 96
TOKENS = 384
NEW_TOKENS = 48
FIT_SECONDS = 360
EVAL_SECONDS = 420


class Stopped(RuntimeError):
    """The pilot cannot make another model call."""


class Guard:
    def __init__(self):
        self.phase = "preflight"
        self.samples = []
        self.reason = None
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def collect(self, baseline=False):
        try:
            s = memory_sample()
        except (ValueError, OSError, subprocess.SubprocessError):
            self.reason = self.reason or "Windows or NVIDIA memory telemetry unavailable"
            return
        self.samples.append({"phase": self.phase, **s})
        if s["gpu"] != "NVIDIA GeForce RTX 3060" or s["gpu_total_mib"] != 12288:
            self.reason = self.reason or "RTX 3060 12 GiB not verified"
        if s["host_commit_headroom_bytes"] < (10 if baseline else 4) * GIB:
            self.reason = self.reason or "host commit headroom below threshold"
        if s["host_available_bytes"] < (8 if baseline else 4) * GIB:
            self.reason = self.reason or "available physical memory below threshold"
        if s["gpu_free_mib"] < (10240 if baseline else 2048):
            self.reason = self.reason or "free dedicated VRAM below threshold"

    def watch(self):
        while not self.done.wait(1) and self.reason is None:
            self.collect()

    def check(self, torch=None, deadline=None):
        if self.reason:
            raise Stopped(self.reason)
        if deadline is not None and time.monotonic() >= deadline:
            raise Stopped(f"{self.phase} wall limit reached")
        if torch is not None and torch.cuda.max_memory_reserved(0) >= 9 * GIB:
            raise Stopped("PyTorch reserved VRAM reached 9 GiB")

    def close(self):
        self.done.set()
        if self.thread.is_alive():
            self.thread.join(4)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def base_hash(torch, model, guard):
    value = hashlib.sha256()
    for name, param in model.named_parameters():
        if ".lora_" in name:
            continue
        guard.check()
        if param.requires_grad or param.grad is not None:
            raise Stopped("a base tensor was trainable or received a gradient")
        value.update(name.encode("utf-8"))
        value.update(param.detach().contiguous().view(torch.uint8).cpu().numpy())
    return value.hexdigest()


def prefix(tokenizer, prompt, question):
    return tokenizer.apply_chat_template(
        [{"role": "system", "content": prompt}, {"role": "user", "content": question}],
        tokenize=True,
        add_generation_prompt=True,
    )


def example(tokenizer, row):
    head = prefix(tokenizer, REVISED_PROMPT, row["question"])
    target = json.dumps(
        {k: row[k] for k in ("operation", "topic")}, separators=(",", ":"), ensure_ascii=False
    )
    tail = tokenizer(target, add_special_tokens=False)["input_ids"] + [tokenizer.eos_token_id]
    if len(head) + len(tail) > TOKENS:
        raise Stopped("training input exceeded the token cap")
    return head + tail, [-100] * len(head) + tail


def loss_for(torch, model, sample):
    inputs, labels = sample
    return model(
        input_ids=torch.tensor([inputs], device="cuda"),
        labels=torch.tensor([labels], device="cuda"),
        use_cache=False,
    ).loss


def memory_peaks(torch):
    return {
        "allocated_bytes": torch.cuda.max_memory_allocated(0),
        "reserved_bytes": torch.cuda.max_memory_reserved(0),
    }


def train_step(torch, model, optimizer, params, sample, guard, deadline):
    guard.check(torch, deadline)
    optimizer.zero_grad(set_to_none=True)
    loss = loss_for(torch, model, sample)
    if not torch.isfinite(loss).item():
        raise Stopped("nonfinite training loss")
    loss.backward()
    gradients = [p.grad for p in params if p.grad is not None]
    if (
        not gradients
        or not all(torch.isfinite(g).all().item() for g in gradients)
        or not any(torch.count_nonzero(g).item() for g in gradients)
    ):
        raise Stopped("missing, zero or nonfinite adapter gradients")
    torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
    guard.check(torch, deadline)
    optimizer.step()
    torch.cuda.synchronize()
    return loss.item()


def development(torch, model, samples, guard):
    guard.phase = "development"
    model.eval()
    deadline = time.monotonic() + 90
    values = []
    with torch.no_grad():
        for sample in samples:
            guard.check(torch, deadline)
            values.append(loss_for(torch, model, sample).item())
    if not all(math.isfinite(x) for x in values):
        raise Stopped("nonfinite development loss")
    return {"n": len(values), "mean_response_loss": statistics.mean(values)}


def fit(torch, model, tokenizer, splits, guard, report, output):
    train = [example(tokenizer, row) for row in splits["train"]]
    dev = [example(tokenizer, row) for row in splits["dev"]]
    report["train_max_tokens"] = max(len(inputs) for inputs, _ in train)
    params = [p for name, p in model.named_parameters() if ".lora_" in name and p.requires_grad]
    if not params or sum(p.numel() for p in params) != sum(
        p.numel() for p in model.parameters() if p.requires_grad
    ):
        raise Stopped("optimizer parameter allowlist did not match the adapter")
    report["adapter_trainable_parameters"] = sum(p.numel() for p in params)
    initial = [p.detach().cpu().clone() for p in params]
    guard.phase = "smoke"
    deadline = time.monotonic() + 90
    torch.cuda.reset_peak_memory_stats()
    before = base_hash(torch, model, guard)
    model.train()
    optimizer = torch.optim.AdamW(params, lr=2e-4, weight_decay=0, foreach=False)
    loss = train_step(torch, model, optimizer, params, train[0], guard, deadline)
    report["smoke"]["completed_steps"] = 1
    guard.check(torch, deadline)
    changed = sum(
        not torch.equal(p.detach().cpu(), old) for p, old in zip(params, initial, strict=True)
    )
    after = base_hash(torch, model, guard)
    report["smoke"].update(
        {
            "loss": loss,
            "adapter_tensors_changed": changed,
            "base_hash_before": before,
            "base_hash_after": after,
            "base_unchanged": before == after,
            "memory": memory_peaks(torch),
        }
    )
    if changed == 0 or before != after:
        raise Stopped("optimizer smoke did not isolate the adapter update")
    with torch.no_grad():
        for param, old in zip(params, initial, strict=True):
            param.copy_(old)
    del optimizer
    report["smoke"]["adapter_reset_for_fit"] = True

    report["development_before"] = development(torch, model, dev, guard)
    guard.phase = "training"
    torch.cuda.reset_peak_memory_stats()
    model.train()
    optimizer = torch.optim.AdamW(params, lr=2e-4, weight_decay=0, foreach=False)
    order = list(range(len(train)))
    random.Random(SEED).shuffle(order)
    started = time.monotonic()
    try:
        for step, i in enumerate(order[:STEPS], start=1):
            loss = train_step(
                torch, model, optimizer, params, train[i], guard, started + FIT_SECONDS
            )
            report["training"]["losses"].append(loss)
            if step % 16 == 0:
                print(f"training step {step}/{STEPS}", flush=True)
            guard.check(torch, started + FIT_SECONDS)
    finally:
        report["training"]["seconds"] = time.monotonic() - started
        report["training"]["memory"] = memory_peaks(torch)
        del optimizer
    model.zero_grad(set_to_none=True)
    exact = base_hash(torch, model, guard) == before
    report["training"]["base_unchanged"] = exact
    if not exact:
        raise Stopped("base digest changed during fitting")
    report["development_after"] = development(torch, model, dev, guard)
    model.save_pretrained(output / "adapter", safe_serialization=True)
    report["adapter_sha256"] = sha(output / "adapter/adapter_model.safetensors")


def generate(torch, model, tokenizer, prompt, question):
    ids = prefix(tokenizer, prompt, question)
    if len(ids) + NEW_TOKENS > TOKENS:
        raise Stopped("evaluation input plus output cap exceeded the token budget")
    encoded = torch.tensor([ids], device="cuda")
    with torch.no_grad():
        result = model.generate(
            input_ids=encoded,
            do_sample=False,
            max_new_tokens=NEW_TOKENS,
            use_cache=True,
            temperature=None,
            top_k=None,
            top_p=None,
            pad_token_id=tokenizer.eos_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    torch.cuda.synchronize()
    tail = result[0, encoded.shape[1] :].tolist()
    return tokenizer.decode(tail, skip_special_tokens=True), len(tail)


def cases_db(path):
    database = create_database(f"sqlite:///{path}")
    database.create_all()
    with database.session_factory.begin() as session:
        for year in (2031, 2032):
            for month in range(1, 8):
                rows = [
                    (1, -1001 - month, "expense", "Fictional supplies"),
                    (3, 880 + month, "refund", "Fictional tickets"),
                    (4, 224, "needs_review", "Other"),
                    (5, -1200, "transfer", "Transfers"),
                    (5, -353, "expense", "Fictional books"),
                ]
                session.add_all(
                    [
                        Transaction(
                            date=date(year, month, day),
                            description="Fictional fixture",
                            merchant_normalized="FICTIONAL FIXTURE",
                            amount_cents=cents,
                            category=category,
                            kind=kind,
                        )
                        for day, cents, kind, category in rows
                    ]
                )
    return database


def evaluate(torch, model, tokenizer, cases, warmup, guard, report):
    guard.phase = "evaluation"
    model.eval()
    arms = ("base", "prompt", "lora")
    deadline = time.monotonic() + EVAL_SECONDS

    def request(arm, question):
        guard.check(torch, deadline)
        p = SYSTEM_PROMPT if arm == "base" else REVISED_PROMPT
        start = time.perf_counter()
        if arm == "lora":
            raw, tokens = generate(torch, model, tokenizer, p, question)
        else:
            with model.disable_adapter():
                raw, tokens = generate(torch, model, tokenizer, p, question)
        return raw, tokens, time.perf_counter() - start

    with tempfile.TemporaryDirectory(prefix="ledger-router-lora-") as temp:
        db = cases_db(Path(temp) / "fictional.sqlite")
        try:
            for arm in arms:
                request(arm, warmup)
            with db.session_factory() as session:
                for index, row in enumerate(cases):
                    i = index % len(arms)
                    for arm in (*arms[i:], *arms[:i]):
                        torch.cuda.reset_peak_memory_stats()
                        raw, tokens, seconds = request(arm, row["question"])
                        report["arms"][arm].append(
                            {
                                "id": row["id"],
                                "elapsed_seconds": seconds,
                                "generated_tokens": tokens,
                                **memory_peaks(torch),
                                **measure_case(raw, row, session),
                            }
                        )
                        guard.check(torch, deadline)
                    if (index + 1) % 12 == 0:
                        print(f"evaluation {index + 1}/{len(cases)} pairs", flush=True)
        finally:
            db.engine.dispose()


def summarize(cases, report):
    summary = {}
    for arm, rows in report["arms"].items():
        metrics = score_arm(cases, rows)
        times = sorted(r["elapsed_seconds"] for r in rows)
        if times:
            metrics.update(
                {
                    "p50_seconds": statistics.median(times),
                    "p95_seconds": times[math.ceil(0.95 * len(times)) - 1],
                    "max_allocated_bytes": max(r["allocated_bytes"] for r in rows),
                    "max_reserved_bytes": max(r["reserved_bytes"] for r in rows),
                }
            )
        summary[arm] = metrics
    report["metrics"] = summary
    report["promotion"] = promotion(cases, report["arms"], summary)
    if report["stop_reason"]:
        report["promotion"]["eligible"] = False


def run(checkpoint, output):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    splits, audit = load_fixture()
    guard = Guard()
    report = {
        "checkpoint": CHECKPOINT,
        "model_revision": REVISION,
        "tokenizer_revision": REVISION,
        "runtime": {
            name: importlib.metadata.version(name)
            for name in (
                "torch",
                "transformers",
                "peft",
                "accelerate",
                "tokenizers",
                "safetensors",
            )
        },
        "files_sha256": FILES,
        "fixture_hashes": {name: sha(DATA / f"{name}.jsonl") for name in splits},
        "original_diagnostic_sha256": sha(ORIGINAL),
        "near_overlap_max": audit,
        "os": platform.platform(),
        "seed": SEED,
        "smoke": {"completed_steps": 0},
        "training": {"scheduled_steps": STEPS, "losses": []},
        "arms": {arm: [] for arm in ("base", "prompt", "lora")},
        "stop_reason": None,
    }
    try:
        if any(sha(checkpoint / name) != expected for name, expected in FILES.items()):
            raise Stopped("checkpoint or tokenizer hash mismatch")
        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise Stopped("CUDA BF16 unavailable")
        report["cuda"] = {
            "runtime": torch.version.cuda,
            "device": torch.cuda.get_device_name(0),
            "capability": torch.cuda.get_device_capability(0),
        }
        guard.collect(baseline=True)
        guard.check()
        guard.thread.start()
        guard.phase = "load"
        torch.cuda.set_per_process_memory_fraction(0.75, 0)
        torch.manual_seed(SEED)
        tokenizer = AutoTokenizer.from_pretrained(
            checkpoint, local_files_only=True, trust_remote_code=False
        )
        base = AutoModelForCausalLM.from_pretrained(
            checkpoint,
            local_files_only=True,
            trust_remote_code=False,
            use_safetensors=True,
            dtype=torch.bfloat16,
            device_map={"": 0},
            attn_implementation="sdpa",
        )
        model = get_peft_model(
            base,
            LoraConfig(
                r=8,
                lora_alpha=16,
                lora_dropout=0,
                bias="none",
                target_modules=["q_proj", "v_proj"],
                task_type="CAUSAL_LM",
            ),
        )
        guard.check(torch)
        fit(torch, model, tokenizer, splits, guard, report, output)
        evaluate(
            torch,
            model,
            tokenizer,
            splits["evaluation"],
            splits["train"][0]["question"],
            guard,
            report,
        )
    except (Stopped, torch.OutOfMemoryError) as exc:
        report["stop_reason"] = (
            "CUDA out of memory" if isinstance(exc, torch.OutOfMemoryError) else str(exc)
        )
    except Exception as exc:
        report["stop_reason"] = f"unexpected {type(exc).__name__}"
        raise
    finally:
        guard.close()
        report["memory_samples"] = guard.samples
        if guard.reason and report["stop_reason"] is None:
            report["stop_reason"] = guard.reason
        summarize(splits["evaluation"], report)
        (output / "result.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
        print(json.dumps({"metrics": report["metrics"], "stop_reason": report["stop_reason"]}))
    return 1 if report["stop_reason"] else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if platform.system() != "Windows":
        parser.error("Use native Windows for the frozen RTX 3060 pilot")
    if args.checkpoint.resolve().is_relative_to(ROOT) or args.output.resolve().is_relative_to(ROOT):
        parser.error("Keep checkpoints, adapters and raw results outside Git")
    args.output.mkdir()
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    raise SystemExit(run(args.checkpoint.resolve(), args.output.resolve()))


if __name__ == "__main__":
    main()
