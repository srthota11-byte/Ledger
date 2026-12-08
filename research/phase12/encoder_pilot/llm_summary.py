"""Derive slice latencies and a transparent feasibility/quality verdict from saved evidence."""

import argparse
import json
from pathlib import Path

import numpy as np
from ledger_research.data import encoded


def summarize(folder):
    summary = {
        "evidence": "provisional synthetic development; all labels pending independent review",
        "models": {},
        "winner": None,
        "quality_head_to_head": "Gemma full quality unverified after failed memory smoke",
    }
    for name in ["gemma", "qwen"]:
        path = folder / name
        smoke = json.loads((path / "smoke.json").read_text())
        item = {
            "identity": smoke["identity"],
            "smoke_feasible": smoke["feasible"],
            "smoke_memory": {
                k: smoke["memory"][k]
                for k in [
                    "max_pressure",
                    "swap_growth_bytes",
                    "max_ollama_rss_bytes",
                    "max_ollama_vram_bytes",
                    "stop_reason",
                ]
            },
            "smoke_seconds": [r["wall_seconds"] for r in smoke["smoke"]],
        }
        if (path / "results.json").exists():
            result = json.loads((path / "results.json").read_text())
            item.update(
                {
                    "complete": result["complete"],
                    "rows": result["rows_attempted"],
                    "gate": result["gate"],
                    "memory": {
                        k: result["memory"][k]
                        for k in [
                            "max_pressure",
                            "swap_growth_bytes",
                            "max_ollama_rss_bytes",
                            "max_ollama_vram_bytes",
                            "stop_reason",
                        ]
                    },
                    "p50_seconds": result["p50_seconds"],
                    "p95_seconds": result["p95_seconds"],
                    "throughput_rows_per_second": result["throughput_rows_per_second"],
                    "thinking_emitted_n": sum(
                        r.get("thinking_emitted", False) for r in result["records"]
                    ),
                    "invalid_n": sum(not r["valid"] for r in result["records"]),
                    "slices": {},
                }
            )
            for split, metric in result["metrics"].items():
                latencies = [
                    r["wall_seconds"]
                    for r in result["records"]
                    if split == "all_rows" or r["split"] == split
                ]
                item["slices"][split] = {
                    k: metric[k]
                    for k in [
                        "n",
                        "classifiable_n",
                        "full_set_macro_f1",
                        "full_set_accuracy",
                        "valid_label_coverage",
                        "accuracy_among_valid_predictions",
                        "all_accepted_accuracy",
                        "all_valid_accepted_n",
                        "excluded_by_status",
                        "invalid_outputs",
                        "counts",
                    ]
                }
                item["slices"][split]["latency"] = {
                    "n": len(latencies),
                    "p50_seconds": float(np.quantile(latencies, 0.5)) if latencies else None,
                    "p95_seconds": float(np.quantile(latencies, 0.95)) if latencies else None,
                }
        else:
            item.update(
                {
                    "complete": False,
                    "rows": 0,
                    "gate": {"passes": False},
                    "reason": "full quality not scored: failed feasibility smoke",
                }
            )
        summary["models"][name] = item
    qualified = [
        k
        for k, v in summary["models"].items()
        if v["smoke_feasible"]
        and v["complete"]
        and v["gate"]["passes"]
        and not v.get("memory", {}).get("stop_reason")
    ]
    summary["winner"] = qualified[0] if len(qualified) == 1 else None
    summary["verdict"] = (
        "qualified synthetic candidate, not a shipping claim"
        if qualified
        else "neither candidate meets feasibility plus 95/80 quality gate"
    )
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.write_bytes(encoded(summarize(a.folder)))
