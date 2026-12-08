"""Category-only scoring and paired comparison on identical rows."""

from ledger_research.phase11_metrics import diagnostic_metrics


def paired(rows, encoder_predictions, tfidf_predictions):
    if not len(rows) == len(encoder_predictions) == len(tfidf_predictions):
        raise ValueError("Paired predictions must cover identical rows")
    counts = dict.fromkeys(
        (
            "both_correct",
            "encoder_only_correct",
            "tfidf_only_correct",
            "neither_correct",
            "excluded_both_abstain",
            "excluded_encoder_only_abstain",
            "excluded_tfidf_only_abstain",
            "excluded_neither_abstain",
        ),
        0,
    )
    disagreements = []
    for row, a, b in zip(rows, encoder_predictions, tfidf_predictions, strict=True):
        if row["category_status"] == "in_scope":
            ac, bc = a == row["category"], b == row["category"]
            key = (
                "both_correct"
                if ac and bc
                else "encoder_only_correct"
                if ac
                else ("tfidf_only_correct" if bc else "neither_correct")
            )
        else:
            key = (
                "excluded_both_abstain"
                if a is None and b is None
                else (
                    "excluded_encoder_only_abstain"
                    if a is None
                    else "excluded_tfidf_only_abstain"
                    if b is None
                    else "excluded_neither_abstain"
                )
            )
        counts[key] += 1
        if a != b:
            disagreements.append(
                {
                    "id": row["id"],
                    "description": row["description"],
                    "proposed_category": row["category"],
                    "encoder": a,
                    "tfidf": b,
                }
            )
    return {"rows": len(rows), "counts": counts, "disagreements": disagreements}


def score(rows, predictions):
    return diagnostic_metrics(rows, predictions)
