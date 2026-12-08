"""Training-only grouped head selection; no model libraries needed for CI tests."""

import time

import numpy as np
from ledger_research.data import LABELS, SEED
from ledger_research.phase11_metrics import diagnostic_metrics
from ledger_research.run import THRESHOLDS, threshold_predictions
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold


def descriptions(rows):
    values = [r["description"] for r in rows]
    if any(not isinstance(v, str) or not 1 <= len(v) <= 500 for v in values):
        raise ValueError("Expected original descriptions of 1-500 characters")
    return values


def choose_threshold(rows, probabilities, classes):
    grid = []
    for threshold in THRESHOLDS:
        score = diagnostic_metrics(rows, threshold_predictions(probabilities, classes, threshold))
        grid.append(
            {
                "threshold": threshold,
                "coverage": score["valid_label_coverage"],
                "valid_accepted_accuracy": score["accuracy_among_valid_predictions"],
            }
        )
    eligible = [
        r
        for r in grid
        if r["valid_accepted_accuracy"] is not None
        and r["valid_accepted_accuracy"] >= 0.95
        and r["coverage"] >= 0.80
    ]
    return min(r["threshold"] for r in eligible) if eligible else 1.01, grid


def fit_head(train, encoder):
    if len(train) != 576 or any(r["category_status"] != "in_scope" for r in train):
        raise ValueError("Fit requires exactly the original 576 classifiable training rows")
    start = time.perf_counter()
    features = np.asarray(encoder.encode(descriptions(train), batch_size=32))
    encoding_seconds = time.perf_counter() - start
    if features.shape != (576, 384) or not np.isfinite(features).all():
        raise ValueError("Expected finite 384-dimensional frozen embeddings")
    y = np.array([r["category"] for r in train])
    groups = np.array([r["merchant_id"] for r in train])
    folds = list(
        StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED).split(features, y, groups)
    )
    fold_manifest = []
    for fit, val in folds:
        if set(groups[fit]) & set(groups[val]) or set(y[fit]) != set(LABELS):
            raise ValueError("Invalid merchant-grouped training folds")
        fold_manifest.append(
            {
                "fit_ids": [train[i]["id"] for i in fit],
                "validation_ids": [train[i]["id"] for i in val],
                "fit_merchants": sorted(set(groups[fit])),
                "validation_merchants": sorted(set(groups[val])),
            }
        )
    classes = np.unique(y)
    start = time.perf_counter()
    candidates, grid = [], []
    for c in (0.1, 1.0, 10.0):
        oof = np.zeros((len(train), len(classes)))
        for fit, val in folds:
            head = LogisticRegression(C=c, max_iter=2000, random_state=17)
            head.fit(features[fit], y[fit])
            oof[val] = head.predict_proba(features[val])
        metric = diagnostic_metrics(train, threshold_predictions(oof, classes, 0))
        score = metric["full_set_macro_f1"]
        grid.append({"C": c, "oof_macro_f1": score})
        candidates.append((score, -c, oof))
    _, neg_c, oof = max(candidates, key=lambda item: (item[0], item[1]))
    threshold, risks = choose_threshold(train, oof, classes)
    selection_seconds = time.perf_counter() - start
    start = time.perf_counter()
    head = LogisticRegression(C=-neg_c, max_iter=2000, random_state=17).fit(features, y)
    final_head_seconds = time.perf_counter() - start
    return (
        head,
        {
            "C": -neg_c,
            "seed": 17,
            "threshold": threshold,
            "training_rows": len(train),
            "training_merchants": len(set(groups)),
            "C_grid": grid,
            "threshold_grid": risks,
            "folds": fold_manifest,
        },
        {
            "training_encoding_seconds": encoding_seconds,
            "training_grouped_selection_seconds": selection_seconds,
            "final_head_fit_seconds": final_head_seconds,
        },
    )


class TextClassifier:
    def __init__(self, encoder, head, threshold):
        self.encoder, self.head, self.threshold = encoder, head, threshold

    def probabilities(self, rows, batch_size=32):
        # Raw text always passes through tokenization/encoder, including timing calls.
        return self.head.predict_proba(
            self.encoder.encode(descriptions(rows), batch_size=batch_size)
        )

    def predict(self, rows):
        return threshold_predictions(
            self.probabilities(rows, batch_size=1), self.head.classes_, self.threshold
        )
