"""Recompute saved local-model metrics without a model runtime or network access."""

import argparse
import json
from pathlib import Path

from .calibration import policy_metrics
from .datasets import ROOT, FrozenDataset
from .evaluation import paired
from .local_llm import PROMPT, validate_output


def verify(result, parts):
    expected = {r["id"]: split for split, rows in parts.items() for r in rows}
    records = result["records"]
    ids = [r["id"] for r in records]
    if len(set(ids)) != len(ids) or any(expected.get(r["id"]) != r["split"] for r in records):
        raise ValueError("Unexpected, duplicated or misassigned row")
    for record in records:
        if not record.get("error"):
            pred, valid = validate_output(record["response"], record["done_reason"])
            if (pred, valid) != (record["prediction"], record["valid"]):
                raise ValueError("Saved response does not match validated prediction")
    by_id = {r["id"]: r["prediction"] for r in records}
    all_rows = [r for rows in parts.values() for r in rows]
    metrics = {
        split: policy_metrics(rows, [by_id.get(r["id"], "<not_run>") for r in rows])
        for split, rows in {**parts, "all_rows": all_rows}.items()
    }
    baseline = json.loads((ROOT / "docs/research/results/phase1-2/results.json").read_text())
    comparisons = {}
    for split, rows in parts.items():
        saved_baseline = baseline["predictions"][split]
        if [r["id"] for r in rows] != [r["id"] for r in saved_baseline]:
            raise ValueError("Comparator row ordering mismatch")
        comparisons[split] = {
            arm: paired(
                rows,
                [by_id.get(r["id"], "<not_run>") for r in rows],
                [r[arm] for r in saved_baseline],
            )
            for arm in ["encoder_raw", "tfidf_description_raw"]
        }
    if result["paired_with_existing"] != comparisons:
        raise ValueError("Saved paired comparison mismatch")
    complete = len(ids) == len(expected)
    accuracy = metrics["all_rows"]["all_accepted_accuracy"]
    passes = (
        complete
        and accuracy is not None
        and accuracy >= 0.95
        and metrics["all_rows"]["valid_label_coverage"] >= 0.8
    )
    if metrics != result["metrics"] or result["gate"] != {"complete": complete, "passes": passes}:
        raise ValueError("Saved metric or gate mismatch")
    if result["complete"] != complete or result["rows_attempted"] != len(ids):
        raise ValueError("Saved completion mismatch")
    return {"verified_rows": len(ids), "metrics_recomputed": True, "gate_passes": passes}


if __name__ == "__main__":
    from ledger_research.data import digest

    p = argparse.ArgumentParser()
    p.add_argument("--original", type=Path, required=True)
    p.add_argument("--result", type=Path, required=True)
    a = p.parse_args()
    data = FrozenDataset(a.original)
    data.freeze_selection({"training_rows": 576, "training_merchants": 48})
    old, diag = data.evaluation()
    parts = {f"original/{s}": rs for s, rs in old.items()}
    parts.update(
        {
            f"diagnostic/{c}": [r for r in diag if r["condition"] == c]
            for c in ["familiar", "novel_vocabulary", "opaque"]
        }
    )
    result = json.loads(a.result.read_text())
    if result["identity"]["prompt_sha256"] != digest(PROMPT.read_bytes()):
        raise ValueError("Frozen prompt changed")
    print(json.dumps(verify(result, parts)))
