"""Phase1.3 raw versus conservative framing, independent calibration thresholds."""

import argparse
import json
from pathlib import Path

from ledger_research.data import digest, encoded
from ledger_research.run import threshold_predictions
from ledger_research.verify import compare
from threadpoolctl import threadpool_limits

from .calibration import generate_calibration, policy_metrics, select_calibration
from .datasets import ROOT, FrozenDataset
from .evaluation import paired
from .head import TextClassifier, fit_head
from .run import timing
from .snapshot import FrozenEncoder
from .wrapper import PreprocessedEncoder, preprocess


def run(original, snapshot, output):
    data = FrozenDataset(original)
    train = data.read("train")
    encoder = FrozenEncoder(snapshot)
    before = encoder.state_hash()
    variants = {"raw": encoder, "preprocessed": PreprocessedEncoder(encoder)}
    fits = {k: fit_head(train, enc) for k, enc in variants.items()}
    data.freeze_selection(fits["raw"][1])
    old, diag = data.evaluation()
    prior = {"train": train, **old, "diagnostic": diag}
    calibration, manifest = generate_calibration(prior)
    parts = {f"original/{s}": rs for s, rs in old.items()}
    parts.update(
        {
            f"diagnostic/{c}": [r for r in diag if r["condition"] == c]
            for c in ["familiar", "novel_vocabulary", "opaque"]
        }
    )
    result = {}
    predictions = {}
    selections = {}
    latency = {}
    for name, enc in variants.items():
        head, training_selection, fit_times = fits[name]
        model = TextClassifier(enc, head, training_selection["threshold"])
        selected = select_calibration(calibration, model.probabilities(calibration), head.classes_)
        selections[name] = {
            "training": training_selection,
            "calibration": selected,
            "fit_times": fit_times,
        }
        result[name] = {}
        predictions[name] = {}
        for split, rows in {"calibration": calibration, **parts}.items():
            prob = model.probabilities(rows)
            raw = threshold_predictions(prob, head.classes_, 0)
            pred = threshold_predictions(prob, head.classes_, selected["threshold"])
            result[name][split] = {
                "argmax": policy_metrics(rows, raw),
                "calibrated": policy_metrics(rows, pred),
            }
            predictions[name][split] = {"argmax": raw, "calibrated": pred}
        model.threshold = selected["threshold"]
        latency[name] = timing(model.predict, diag)
    historical = json.loads((ROOT / "docs/research/results/phase1-2/results.json").read_text())
    for split in parts:
        compare(
            predictions["raw"][split]["argmax"],
            [r["encoder_raw"] for r in historical["predictions"][split]],
            "raw_reproduction",
        )
    comparisons = {
        split: {
            mode: paired(
                rows, predictions["preprocessed"][split][mode], predictions["raw"][split][mode]
            )
            for mode in ["argmax", "calibrated"]
        }
        for split, rows in parts.items()
    }
    examples = []
    for split, rows in parts.items():
        for i, row in enumerate(rows):
            new = preprocess(row["description"])
            a = predictions["raw"][split]["argmax"][i]
            b = predictions["preprocessed"][split]["argmax"][i]
            if new != row["description"] or a != b:
                examples.append(
                    {
                        "id": row["id"],
                        "split": split,
                        "before": row["description"],
                        "after": new,
                        "proposed_category": row["category"],
                        "raw": a,
                        "preprocessed": b,
                    }
                )
    if before != encoder.state_hash():
        raise ValueError("Encoder changed")
    report = {
        "evidence": "provisional synthetic development; review pending",
        "variants": result,
        "selections": selections,
        "predictions": predictions,
        "paired": comparisons,
        "examples": examples,
        "latency": latency,
        "raw_phase12_predictions_reproduced": True,
        "calibration_manifest": manifest,
        "encoder_state_unchanged": True,
        "scores_sha256": digest(encoded(result)),
        "independent_review": "pending; no independent annotations supplied",
        "source_hashes": [
            {"file": p.name, "sha256": digest(p.read_bytes())}
            for p in [
                Path(__file__),
                Path(__file__).with_name("wrapper.py"),
                Path(__file__).with_name("calibration.py"),
            ]
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "results.json").write_bytes(encoded(report))
    (output / "calibration.json").write_bytes(encoded(calibration))
    print(
        json.dumps(
            {
                "selections": {k: v["calibration"]["threshold"] for k, v in selections.items()},
                "unseen_formats": {
                    k: v["original/unseen_formats"]["argmax"]["full_set_accuracy"]
                    for k, v in result.items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--original", type=Path, required=True)
    p.add_argument("--snapshot", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.original, a.snapshot, a.output)
