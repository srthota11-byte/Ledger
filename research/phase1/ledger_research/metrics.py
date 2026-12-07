"""Explicit denominators: abstentions/invalid predictions remain in scope."""

from collections import Counter

import numpy as np

from .data import LABELS, normalized


def category_metrics(rows, predictions):
    if len(rows) != len(predictions):
        raise ValueError("One prediction required per row")
    matrix = {label: Counter() for label in LABELS}
    scope = accepted = correct = invalid = oos = false_accept = 0
    by_status = {}
    for row, pred in zip(rows, predictions, strict=True):
        if pred is not None and (not isinstance(pred, str) or pred not in LABELS):
            invalid += 1
        if row["category_status"] != "in_scope":
            oos += 1
            false_accept += pred is not None
            status = by_status.setdefault(row["category_status"], {"n": 0, "false_accepts": 0})
            status["n"] += 1
            status["false_accepts"] += pred is not None
            continue
        scope += 1
        accepted += pred is not None
        correct += pred == row["category"]
        matrix[row["category"]][pred if isinstance(pred, str) else "<abstain_or_invalid>"] += 1
    per_class = {}
    for label in LABELS:
        tp = matrix[label][label]
        support = sum(matrix[label].values())
        fp = sum(matrix[other][label] for other in LABELS if other != label)
        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / support if support else 0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "support": support,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
        }
    return {
        "n": len(rows),
        "in_scope_n": scope,
        "excluded_n": oos,
        "macro_f1": sum(v["f1"] for v in per_class.values()) / len(LABELS),
        "accuracy": correct / scope if scope else None,
        "micro_f1_including_invalid_output_labels": correct / scope if scope else None,
        "coverage": accepted / scope if scope else None,
        "accepted_accuracy": correct / accepted if accepted else None,
        "accepted_n": accepted,
        "correct_n": correct,
        "invalid_taxonomy_outputs": invalid,
        "invalid_rate": invalid / len(rows) if rows else None,
        "excluded_false_accepts": false_accept,
        "excluded_false_accept_rate": false_accept / oos if oos else None,
        "excluded_by_status": by_status,
        "per_category": per_class,
        "confusion": {k: dict(v) for k, v in matrix.items()},
    }


def merchant_metrics(rows, names, train_ids, alias_lookup):
    supported = [(r, p) for r, p in zip(rows, names, strict=True) if r["merchant_name"] is not None]
    groups = {}
    for row, pred in supported:
        match = normalized(pred) == normalized(row["merchant_name"]) if pred else False
        groups.setdefault(row["merchant_id"], []).append(int(match))
    seen = [(r, p) for r, p in supported if r["merchant_id"] in train_ids]
    return {
        "gold_supported_n": len(supported),
        "unsupported_gold_n": len(rows) - len(supported),
        "canonical_name_accuracy": sum(sum(v) for v in groups.values()) / len(supported)
        if supported
        else None,
        "merchant_macro_name_accuracy": sum(sum(v) / len(v) for v in groups.values()) / len(groups)
        if groups
        else None,
        "known_merchant_n": len(seen),
        "training_alias_id_accuracy": sum(
            alias_lookup.get(normalized(p)) == r["merchant_id"] for r, p in seen
        )
        / len(seen)
        if seen
        else None,
        "span_exact": None,
        "span_token_f1": None,
        "span_status": "unsupported: normalizer returns no original-text span",
        "learned_merchant_arm": "not implemented; no category-only merchant ground truth",
    }


def bootstrap(rows, predictions, seed=20261206, repetitions=1000):
    """Merchant-group resampling; templates are fixed, not independent uncertainty."""
    groups = {}
    for row, pred in zip(rows, predictions, strict=True):
        if row["category_status"] == "in_scope":
            groups.setdefault(row["merchant_id"], []).append((row, pred))
    keys = sorted(groups)
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(repetitions):
        pairs = [
            pair for key in rng.choice(keys, size=len(keys), replace=True) for pair in groups[key]
        ]
        values.append(category_metrics([p[0] for p in pairs], [p[1] for p in pairs])["macro_f1"])
    return {
        "resamples": repetitions,
        "group": "canonical merchant",
        "seed": seed,
        "macro_f1_95_percentile_interval": np.quantile(values, [0.025, 0.975]).tolist(),
        "limitation": "conditional on authored formats; not real-world uncertainty",
    }
