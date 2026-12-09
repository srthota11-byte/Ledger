"""Precommitted evidence validation and paired scoring, separate from model inference."""

import json

import numpy as np
from ledger_research.data import LABELS

from .calibration import policy_metrics
from .evidence_data import quote_support
from .local_llm import validate_output


def validate(text, description, reason, arm):
    if arm == "original":
        prediction, valid = validate_output(text, reason)
        return {
            "prediction": prediction,
            "valid": valid,
            "quote": None,
            "schema_valid": valid,
            "literal_valid": None,
        }
    result = {
        "prediction": "<invalid>",
        "valid": False,
        "quote": None,
        "schema_valid": False,
        "literal_valid": None,
        "claimed_decision": None,
    }
    if reason != "stop" or not isinstance(text, str) or len(text) > 2048:
        return result
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return result
    if not isinstance(obj, dict):
        return result
    result["claimed_decision"] = obj.get("decision")
    if (
        set(obj) != {"decision", "evidence"}
        or obj["decision"] not in (*LABELS, "Needs review")
        or not isinstance(obj["evidence"], str)
        or len(obj["evidence"]) > 64
    ):
        return result
    result["schema_valid"] = True
    quote = obj["evidence"]
    result["quote"] = quote
    if obj["decision"] == "Needs review":
        if quote:
            return result
        result.update(prediction=None, valid=True)
    else:
        result["literal_valid"] = bool(quote.strip()) and quote in description
        if result["literal_valid"]:
            result.update(prediction=obj["decision"], valid=True)
    return result


def score(rows, records):
    by = {(r["id"], r["arm"]): r for r in records}
    if any(r["arm"] not in {"original", "evidence"} for r in records):
        raise ValueError("Unknown arm")
    if len(by) != len(records) or any(r["id"] not in {x["id"] for x in rows} for r in records):
        raise ValueError("Unknown or duplicate result")
    complete = all((r["id"], arm) in by for r in rows for arm in ["original", "evidence"])
    result = {"complete": complete, "rows": len(rows), "arms": {}, "paired": {}}
    for arm in ["original", "evidence"]:
        outputs = {}
        for condition in ["all", "clear", "unfamiliar", "abbreviation", "mixed"]:
            subset = (
                rows if condition == "all" else [r for r in rows if r["condition"] == condition]
            )
            observed = [by[(r["id"], arm)] for r in subset if (r["id"], arm) in by]
            preds = [by.get((r["id"], arm), {}).get("prediction", "<not_run>") for r in subset]
            metric = policy_metrics(subset, preds)
            c = metric["counts"]
            valid_quotes = [
                by[(r["id"], arm)]
                for r, p in zip(subset, preds, strict=True)
                if isinstance(p, str) and p in LABELS
            ]
            semantic = (
                sum(
                    quote_support(r, p, by[(r["id"], arm)]["quote"] or "")
                    for r, p in zip(subset, preds, strict=True)
                    if isinstance(p, str) and p in LABELS
                )
                if arm == "evidence"
                else None
            )
            latencies = [r["wall_seconds"] for r in observed]
            outputs[condition] = {
                "metrics": metric,
                "wrong_categories": c["valid_in_scope"] - c["correct_valid"],
                "excluded_false_accepts": c["valid_excluded"],
                "unsupported_suggestions": metric["all_valid_accepted_n"] - c["correct_valid"],
                "reasonable_abstentions": c["null_excluded"],
                "semantic_proxy_supported_quotes": semantic,
                "jointly_supported_suggestions": sum(
                    r["category_status"] == "in_scope"
                    and p == r["category"]
                    and quote_support(r, p, by[(r["id"], arm)]["quote"] or "")
                    for r, p in zip(subset, preds, strict=True)
                    if isinstance(p, str) and p in LABELS
                )
                if arm == "evidence"
                else None,
                "valid_suggestion_quotes_n": len(valid_quotes) if arm == "evidence" else None,
                "literal_failures": sum(r.get("literal_valid") is False for r in observed),
                "p50_seconds": float(np.quantile(latencies, 0.5)) if latencies else None,
                "p95_seconds": float(np.quantile(latencies, 0.95)) if latencies else None,
                "inference_rows_per_second": len(latencies) / sum(latencies) if latencies else None,
                "gate_passes": bool(
                    complete
                    and metric["all_accepted_accuracy"] is not None
                    and metric["all_accepted_accuracy"] >= 0.95
                    and metric["valid_label_coverage"] is not None
                    and metric["valid_label_coverage"] >= 0.8
                ),
            }
        result["arms"][arm] = outputs
    for condition in ["all", "clear", "unfamiliar", "abbreviation", "mixed"]:
        counts = dict.fromkeys(
            [
                "both_correct",
                "original_only_correct",
                "evidence_only_correct",
                "neither_correct",
                "original_correct_lost_to_review",
                "original_correct_lost_to_invalid",
                "original_correct_lost_to_wrong",
                "excluded_both_suggest",
                "excluded_original_only_suggest",
                "excluded_evidence_only_suggest",
                "excluded_neither_suggest",
            ],
            0,
        )
        examples = []
        for row in rows:
            if condition != "all" and row["condition"] != condition:
                continue
            a = by.get((row["id"], "original"), {}).get("prediction", "<not_run>")
            b = by.get((row["id"], "evidence"), {}).get("prediction", "<not_run>")
            if row["category_status"] == "in_scope":
                ca, cb = a == row["category"], b == row["category"]
                key = (
                    "both_correct"
                    if ca and cb
                    else "original_only_correct"
                    if ca
                    else "evidence_only_correct"
                    if cb
                    else "neither_correct"
                )
                if ca and not cb:
                    reason = "review" if b is None else "wrong" if b in LABELS else "invalid"
                    counts["original_correct_lost_to_" + reason] += 1
            else:
                va, vb = a in LABELS, b in LABELS
                key = (
                    "excluded_both_suggest"
                    if va and vb
                    else "excluded_original_only_suggest"
                    if va
                    else "excluded_evidence_only_suggest"
                    if vb
                    else "excluded_neither_suggest"
                )
            counts[key] += 1
            if a != b:
                examples.append(
                    {
                        "id": row["id"],
                        "description": row["description"],
                        "proposed_category": row["category"],
                        "original": a,
                        "evidence": b,
                        "quote": by.get((row["id"], "evidence"), {}).get("quote"),
                    }
                )
        result["paired"][condition] = {"counts": counts, "disagreements": examples}
    return result
