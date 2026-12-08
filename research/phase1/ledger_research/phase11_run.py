"""Evaluate supplemental rows with the unchanged Phase 1 fit and threshold."""

import argparse
import json
from pathlib import Path

from threadpoolctl import threadpool_limits

from .data import digest, encoded, normalized, validate
from .metrics import merchant_metrics
from .phase11_data import CONDITIONS, ROOT, validate_pairs
from .phase11_metrics import diagnostic_metrics, paired_counts
from .run import RULES, inputs, pipeline, threshold_predictions
from .verify import compare

EVIDENCE = ROOT / "docs/research/results/phase1-1"


def verify_artifacts(data):
    manifest = json.loads((data / "manifest.json").read_text())
    if {r["file"] for r in manifest["artifact_sha256"]} != {
        "diagnostic.jsonl",
        "review-inputs.json",
        "answer-key.json",
        "review-packet.md",
    }:
        raise ValueError("Only frozen diagnostic/review artifacts are allowed")
    for record in manifest["artifact_sha256"]:
        name, sha = record["file"], record["sha256"]
        if digest((data / name).read_bytes()) != sha:
            raise ValueError(f"Diagnostic artifact hash mismatch: {name}")
    rows = [json.loads(line) for line in (data / "diagnostic.jsonl").read_text().splitlines()]
    validate_pairs(rows)
    return rows, manifest


def score_arm(rows, predictions, challenge, challenge_predictions):
    return {
        "by_condition": {
            condition: diagnostic_metrics(
                [r for r in rows if r["condition"] == condition],
                [p for r, p in zip(rows, predictions, strict=True) if r["condition"] == condition],
            )
            for condition in CONDITIONS
        },
        "combined": diagnostic_metrics(rows, predictions),
        "original_challenge_reference": diagnostic_metrics(challenge, challenge_predictions),
        "paired": paired_counts(rows, predictions),
        "predictions": [
            {"id": r["id"], "prediction": p} for r, p in zip(rows, predictions, strict=True)
        ],
    }


def run(original, diagnostic, output):
    history = json.loads((ROOT / "docs/research/results/phase1/cpu-baseline.json").read_text())
    source_manifest = json.loads((original / "manifest.json").read_text())
    if source_manifest != json.loads(
        (ROOT / "docs/research/results/phase1/manifest.json").read_text()
    ):
        raise ValueError("Original manifest changed")
    for split in ("train", "challenge"):
        if digest((original / f"{split}.jsonl").read_bytes()) != history["dataset_hashes"][split]:
            raise ValueError("Original fixtures changed")
    train = [
        validate(json.loads(line)) for line in (original / "train.jsonl").read_text().splitlines()
    ]
    challenge = [
        validate(json.loads(line))
        for line in (original / "challenge.jsonl").read_text().splitlines()
    ]
    # Freeze fit before loading supplemental labels, never call select() on new data.
    models = []
    for selection in history["selection"]:
        if selection["C"] != 10 or selection["threshold"] != 1.01:
            raise ValueError("Historical C/threshold policy changed")
        model = pipeline(selection["C"], selection["seed"]).fit(
            inputs(train), [r["category"] for r in train]
        )
        models.append((model, selection))
    rows, manifest = verify_artifacts(diagnostic)

    def predictions(rs):
        return [
            RULES.categorize(r["description"], 1 if r["direction"] == "credit" else -1) for r in rs
        ]

    category = {"rules": score_arm(rows, predictions(rows), challenge, predictions(challenge))}
    for model, selection in models:
        probabilities = model.predict_proba(inputs(rows))
        old_prob = model.predict_proba(inputs(challenge))
        for arm, threshold in (("raw_diagnostic", 0), ("frozen_policy", selection["threshold"])):
            pred = threshold_predictions(probabilities, model.classes_, threshold)
            old_pred = threshold_predictions(old_prob, model.classes_, threshold)
            category[f"tfidf_{arm}_seed_{selection['seed']}"] = score_arm(
                rows, pred, challenge, old_pred
            )
    alias_lookup = {normalized(r["observed_merchant"]): r["merchant_id"] for r in train}
    merchant = {
        condition: merchant_metrics(
            [r for r in rows if r["condition"] == condition],
            [
                RULES.normalize_merchant(r["description"])
                for r in rows
                if r["condition"] == condition
            ],
            {r["merchant_id"] for r in train},
            alias_lookup,
        )
        for condition in CONDITIONS
    }
    result = {
        "schema_version": 1,
        "evidence": "supplemental synthetic development; review pending",
        "historical_score_digest": history["score_digest"],
        "diagnostic_manifest_sha256": digest((diagnostic / "manifest.json").read_bytes()),
        "frozen_fit": [{k: s[k] for k in ("seed", "C", "threshold")} for _, s in models],
        "category": category,
        "merchant_normalizer": merchant,
        "score_digest": digest(encoded(category)),
        "human_review": "pending; no independent human labels submitted",
        "input_contract": ["description", "direction"],
        "source_sha256": {
            p.name: digest(p.read_bytes())
            for p in (Path(__file__), Path(__file__).with_name("phase11_metrics.py"))
        },
        "limitations": [
            "Proposed classifiability/labels require independent human review",
            "Only 16 merchants; four wrappers create correlated observations",
            "Word absence is not character/subword absence",
            "Historical non-null coverage differs from valid-label coverage",
            "Normalizer has no span output; canonical brand convention is supplemental",
            "No model uplift, encoder/LLM or final-holdout claim",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded(result))
    print(
        json.dumps(
            {
                k: {
                    c: {
                        m: v["by_condition"][c][m]
                        for m in (
                            "full_set_macro_f1",
                            "valid_label_coverage",
                            "accuracy_among_valid_predictions",
                            "invalid_outputs",
                            "excluded_null_abstention_rate",
                        )
                    }
                    for c in CONDITIONS
                }
                for k, v in category.items()
                if k in ("rules", "tfidf_raw_diagnostic_seed_17", "tfidf_frozen_policy_seed_17")
            },
            indent=2,
        )
    )
    return result


def verify(data, result):
    _, manifest = verify_artifacts(data)
    compare(manifest, json.loads((EVIDENCE / "manifest.json").read_text()), "supplemental_manifest")
    actual = json.loads(result.read_text())
    expected = json.loads((EVIDENCE / "results.json").read_text())
    compare(actual, expected, "supplemental_results")
    print("PASS: supplemental hashes, packet/key, frozen fits and scores reproduce")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--diagnostic", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.original, args.diagnostic, args.output)
    if args.verify:
        verify(args.diagnostic, args.output)


if __name__ == "__main__":
    main()
