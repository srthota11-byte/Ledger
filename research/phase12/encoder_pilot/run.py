"""Local-only real encoder pilot; never invoked by ordinary CI."""

import argparse
import json
import pickle
import platform
import subprocess
import time
from pathlib import Path

import numpy as np
from ledger_research.data import digest, encoded
from ledger_research.phase11_metrics import paired_counts
from ledger_research.run import evaluate, inputs, pipeline, threshold_predictions
from ledger_research.verify import compare
from threadpoolctl import threadpool_limits

from .datasets import ROOT, FrozenDataset
from .evaluation import paired, score
from .head import TextClassifier, descriptions, fit_head
from .snapshot import MANIFEST, FrozenEncoder


def timing(predict, rows):
    rows = rows[:100]
    for row in rows[:10]:
        predict([row])
    samples = []
    start_all = time.perf_counter()
    for _ in range(3):
        for row in rows:
            start = time.perf_counter_ns()
            predict([row])
            samples.append((time.perf_counter_ns() - start) / 1e6)
    elapsed = time.perf_counter() - start_all
    return {
        "batch_size": 1,
        "unique_rows": len(rows),
        "passes": 3,
        "samples": len(samples),
        "warmup_predictions": 10,
        "p50_ms": float(np.quantile(samples, 0.5)),
        "p95_ms": float(np.quantile(samples, 0.95)),
        "throughput_rows_per_second": len(samples) / elapsed,
        "includes": (
            "raw text validation, tokenization/feature transform, encoding and classification"
        ),
        "cached_embeddings_used": False,
    }


def fit_before_evaluation(data, encoder):
    train = data.read("train")
    head, selection, times = fit_head(train, encoder)
    data.freeze_selection(selection)
    return train, head, selection, times


def run(original, snapshot, output):
    start_all = time.perf_counter()
    data = FrozenDataset(original)
    encoder = FrozenEncoder(snapshot)
    before = encoder.state_hash()
    train, head, selection, fit_times = fit_before_evaluation(data, encoder)
    history = json.loads((ROOT / "docs/research/results/phase1/cpu-baseline.json").read_text())
    tfidf_choice = history["description_only_selection"]
    if tfidf_choice["C"] != 10 or tfidf_choice["threshold"] != 1.01:
        raise ValueError("Description-only TF-IDF historical recipe changed")
    start = time.perf_counter()
    tfidf = pipeline(tfidf_choice["C"], 17, direction=False).fit(
        inputs(train), [r["category"] for r in train]
    )
    tfidf_fit_seconds = time.perf_counter() - start
    original_parts, diagnostic = data.evaluation()
    parts = {f"original/{s}": rows for s, rows in original_parts.items()}
    parts.update(
        {
            f"diagnostic/{c}": [r for r in diagnostic if r["condition"] == c]
            for c in ("familiar", "novel_vocabulary", "opaque")
        }
    )
    primary = TextClassifier(encoder, head, selection["threshold"])
    outputs = {
        arm: {}
        for arm in (
            "encoder_raw",
            "encoder_policy",
            "tfidf_description_raw",
            "tfidf_description_policy",
        )
    }
    row_predictions = {}
    all_tfidf_raw = {}
    for split, rows in parts.items():
        pe = primary.probabilities(rows)
        pt = tfidf.predict_proba(inputs(rows))
        predictions = {
            "encoder_raw": threshold_predictions(pe, head.classes_, 0),
            "encoder_policy": threshold_predictions(pe, head.classes_, selection["threshold"]),
            "tfidf_description_raw": threshold_predictions(pt, tfidf.classes_, 0),
            "tfidf_description_policy": threshold_predictions(
                pt, tfidf.classes_, tfidf_choice["threshold"]
            ),
        }
        for arm, values in predictions.items():
            outputs[arm][split] = score(rows, values)
        row_predictions[split] = [
            {"id": r["id"], **{a: p[i] for a, p in predictions.items()}} for i, r in enumerate(rows)
        ]
        if split.startswith("original/"):
            all_tfidf_raw[split.split("/", 1)[1]] = predictions["tfidf_description_raw"]
    # Exact same historical scorer, bootstrap and row order; no old evidence overwritten.
    historical_tfidf = evaluate(original_parts, all_tfidf_raw)
    compare(
        historical_tfidf,
        history["category"]["tfidf_description_only_raw"],
        "historical_description_only_tfidf",
    )
    comparisons = {}
    for split, rows in parts.items():
        predictions = row_predictions[split]
        comparisons[split] = {
            mode: paired(
                rows,
                [r[f"encoder_{mode}"] for r in predictions],
                [r[f"tfidf_description_{mode}"] for r in predictions],
            )
            for mode in ("raw", "policy")
        }
    full_diag_predictions = []
    lookup = {
        r["id"]: r
        for s, rows in row_predictions.items()
        if s.startswith("diagnostic/")
        for r in rows
    }
    for r in diagnostic:
        full_diag_predictions.append(lookup[r["id"]])
    triplets = {
        arm: paired_counts(diagnostic, [r[arm] for r in full_diag_predictions]) for arm in outputs
    }
    inspection = encoder.inspection(
        descriptions(train) + [r["description"] for rows in parts.values() for r in rows]
    )
    after = encoder.state_hash()
    if before != after or inspection["parameters_requiring_grad"]:
        raise ValueError("Encoder was modified or trainable")

    def predict_tfidf(rows):
        descriptions(rows)
        return threshold_predictions(
            tfidf.predict_proba(inputs(rows)), tfidf.classes_, tfidf_choice["threshold"]
        )

    latency = {
        "encoder_end_to_end": timing(primary.predict, diagnostic),
        "tfidf_description_end_to_end": timing(predict_tfidf, diagnostic),
    }
    if encoder.state_hash() != before:
        raise ValueError("Encoder changed during inference timing")
    head_bytes = len(pickle.dumps(head, protocol=5))
    manifest = json.loads(MANIFEST.read_text())
    performance = {
        **fit_times,
        "tfidf_final_fit_seconds": tfidf_fit_seconds,
        "cold_local_model_load_including_imports_seconds": encoder.cold_local_load_seconds,
        "cold_load_note": "first load in fresh process; OS page cache may be warm",
        "inference": latency,
        "embedding_batch_size_for_fitting_and_scoring": 32,
        "snapshot_file_bytes": sum(f["bytes"] for f in manifest["files"]),
        "safetensors_bytes": next(
            f["bytes"] for f in manifest["files"] if f["file"] == "model.safetensors"
        ),
        "head_artifact_bytes": head_bytes,
        "tfidf_artifact_bytes": len(pickle.dumps(tfidf, protocol=5)),
        "total_wall_seconds": time.perf_counter() - start_all,
    }
    result = {
        "schema_version": 1,
        "evidence": "synthetic development only; all labels pending review",
        "task": "description-only category prediction; frozen encoder, head-only fitting",
        "model_manifest": manifest,
        "selection": selection,
        "tfidf_frozen_description_only_selection": {
            k: tfidf_choice[k] for k in ("C", "seed", "threshold")
        },
        "historical_description_only_tfidf_reproduced": True,
        "categories": outputs,
        "paired_comparisons": comparisons,
        "matched_diagnostic_triplets": triplets,
        "predictions": row_predictions,
        "encoder_verification": {
            **inspection,
            "state_before_sha256": before,
            "state_after_sha256": after,
            "unchanged": before == after,
        },
        "scores_sha256": digest(encoded(outputs)),
        "predictions_sha256": digest(encoded(row_predictions)),
        "performance": performance,
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.system(),
            "machine": platform.machine(),
            "cpu": (
                subprocess.check_output(
                    ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
                ).strip()
                if platform.system() == "Darwin"
                else platform.processor()
            ),
            "blas_threads": 1,
        },
        "review": {
            "status": "pending",
            "independent_annotations_available": False,
            "reviewed_subset_scores": None,
        },
        "data_hashes": {s: v["sha256"] for s, v in data.manifest["splits"].items()},
        "diagnostic_sha256": digest(
            (ROOT / "docs/research/results/phase1-1/diagnostic.jsonl").read_bytes()
        ),
        "source_sha256": [
            {"file": p.name, "sha256": digest(p.read_bytes())}
            for p in (
                Path(__file__),
                Path(__file__).with_name("head.py"),
                Path(__file__).with_name("snapshot.py"),
                Path(__file__).parents[1] / "uv.lock",
                ROOT / "docs/research/PHASE1-2-PLAN.md",
            )
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded(result))
    print(
        json.dumps(
            {
                "selection": {k: selection[k] for k in ("C", "threshold")},
                "novel": {
                    a: outputs[a]["diagnostic/novel_vocabulary"]["full_set_macro_f1"]
                    for a in outputs
                },
                "performance": performance,
            },
            indent=2,
        )
    )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.original, args.snapshot, args.output)


if __name__ == "__main__":
    main()
