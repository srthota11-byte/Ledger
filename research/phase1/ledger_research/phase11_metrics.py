"""Supplemental explicit valid-label denominators; historical metrics stay untouched."""

from .data import LABELS
from .metrics import category_metrics


def diagnostic_metrics(rows, predictions):
    historical = category_metrics(rows, predictions)

    def valid(p):
        return isinstance(p, str) and p in LABELS

    counts = dict.fromkeys(
        (
            "valid_in_scope",
            "correct_valid",
            "invalid_in_scope",
            "null_in_scope",
            "valid_excluded",
            "invalid_excluded",
            "null_excluded",
        ),
        0,
    )
    excluded = {}
    for row, pred in zip(rows, predictions, strict=True):
        in_scope = row["category_status"] == "in_scope"
        if in_scope:
            counts["valid_in_scope"] += valid(pred)
            counts["correct_valid"] += valid(pred) and pred == row["category"]
            counts["invalid_in_scope"] += pred is not None and not valid(pred)
            counts["null_in_scope"] += pred is None
        else:
            counts["valid_excluded"] += valid(pred)
            counts["invalid_excluded"] += pred is not None and not valid(pred)
            counts["null_excluded"] += pred is None
            status = excluded.setdefault(
                row["category_status"],
                {
                    "n": 0,
                    "null_abstentions": 0,
                    "valid_false_accepts": 0,
                    "non_null_false_accepts": 0,
                },
            )
            status["n"] += 1
            status["null_abstentions"] += pred is None
            status["valid_false_accepts"] += valid(pred)
            status["non_null_false_accepts"] += pred is not None
    scope, out = historical["in_scope_n"], historical["excluded_n"]
    return {
        "n": len(rows),
        "classifiable_n": scope,
        "excluded_n": out,
        "full_set_macro_f1": historical["macro_f1"] if scope else None,
        "full_set_accuracy": historical["accuracy"],
        "valid_label_coverage": counts["valid_in_scope"] / scope if scope else None,
        "accuracy_among_valid_predictions": counts["correct_valid"] / counts["valid_in_scope"]
        if counts["valid_in_scope"]
        else None,
        "valid_label_rate_all_rows": (counts["valid_in_scope"] + counts["valid_excluded"])
        / len(rows)
        if rows
        else None,
        "non_null_rate_all_rows": sum(p is not None for p in predictions) / len(rows)
        if rows
        else None,
        "excluded_null_abstention_rate": counts["null_excluded"] / out if out else None,
        "excluded_valid_false_accept_rate": counts["valid_excluded"] / out if out else None,
        "invalid_outputs": counts["invalid_in_scope"] + counts["invalid_excluded"],
        "counts": counts,
        "excluded_by_status": excluded,
        "historical_non_null_metrics": historical,
    }


def paired_counts(rows, predictions):
    paired = {}
    for row, pred in zip(rows, predictions, strict=True):
        paired.setdefault(row["pair_id"], {})[row["condition"]] = (row, pred)
    counts = dict.fromkeys(
        (
            "both_correct",
            "familiar_only_correct",
            "novel_only_correct",
            "neither_correct",
            "opaque_abstained",
        ),
        0,
    )
    examples = []
    for pair_id, group in sorted(paired.items()):
        a, pa = group["familiar"]
        b, pb = group["novel_vocabulary"]
        c, pc = group["opaque"]
        ca, cb = pa == a["category"], pb == b["category"]
        result = (
            "both_correct"
            if ca and cb
            else "familiar_only_correct"
            if ca
            else ("novel_only_correct" if cb else "neither_correct")
        )
        counts[result] += 1
        counts["opaque_abstained"] += pc is None
        examples.append(
            {
                "pair_id": pair_id,
                "proposed_category": a["category"],
                "transition": result,
                "members": [
                    {
                        "description": r["description"],
                        "condition": r["condition"],
                        "prediction": p,
                        "merchant_span": r["merchant_span"],
                        "cue_span": r["cue_span"],
                    }
                    for r, p in ((a, pa), (b, pb), (c, pc))
                ],
            }
        )
    return {
        "triplets": len(paired),
        "transitions": counts,
        "examples": examples,
        "interpretation": "matched factor diagnostic, not dataset-to-dataset model uplift",
    }
