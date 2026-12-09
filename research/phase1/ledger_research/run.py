"""CPU-only category baselines with training-only grouped model selection."""

import argparse
import importlib.util
import json
import os
import pickle
import platform
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_info, threadpool_limits

from .data import LABELS, SEED, digest, encoded, normalized, validate
from .metrics import bootstrap, category_metrics, merchant_metrics

if sys.platform != "win32":
    import resource

ROOT = Path(__file__).resolve().parents[3]
RULES_PATH = ROOT / "backend/app/categorization.py"
SPEC = importlib.util.spec_from_file_location("ledger_frozen_rules", RULES_PATH)
RULES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RULES)
THRESHOLDS = [round(0.5 + 0.05 * i, 2) for i in range(10)] + [0.99]


def inputs(rows):
    # Explicit allowlist: metadata and gold never enter the feature matrix.
    return np.array([[r["description"], r["direction"]] for r in rows], dtype=object)


def pipeline(c, seed, direction=True):
    fields = [
        (
            "word",
            TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=50000),
            0,
        ),
        (
            "char",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                sublinear_tf=True,
                min_df=2,
                max_features=50000,
            ),
            0,
        ),
    ]
    if direction:
        fields.append(("direction", OneHotEncoder(handle_unknown="ignore"), [1]))
    return Pipeline(
        [
            ("features", ColumnTransformer(fields)),
            ("classifier", LogisticRegression(C=c, max_iter=2000, random_state=seed)),
        ]
    )


def threshold_predictions(probabilities, classes, threshold):
    return [
        str(classes[i]) if p[i] >= threshold else None
        for p in probabilities
        for i in [int(np.argmax(p))]
    ]


def select(train, seed, direction=True):
    x = inputs(train)
    y = np.array([r["category"] for r in train])
    groups = np.array([r["merchant_id"] for r in train])
    folds = list(
        StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED).split(x, y, groups)
    )
    fold_manifest = []
    for fit, val in folds:
        assert not set(groups[fit]) & set(groups[val])
        assert set(y[fit]) == set(LABELS)
        fold_manifest.append(
            {
                "fit_ids": [train[i]["id"] for i in fit],
                "validation_ids": [train[i]["id"] for i in val],
                "validation_support": dict(Counter(y[val])),
            }
        )
    grid, candidates = [], []
    classes = np.unique(y)
    for c in (0.1, 1.0, 10.0):
        prob = cross_val_predict(
            pipeline(c, seed, direction), x, y, cv=folds, method="predict_proba", n_jobs=1
        )
        score = category_metrics(train, threshold_predictions(prob, classes, 0))["macro_f1"]
        grid.append({"C": c, "oof_macro_f1": score})
        candidates.append((score, -c, prob))
    _, neg_c, prob = max(candidates, key=lambda item: (item[0], item[1]))
    risk = []
    for threshold in THRESHOLDS:
        metrics = category_metrics(train, threshold_predictions(prob, classes, threshold))
        risk.append(
            {
                "threshold": threshold,
                "coverage": metrics["coverage"],
                "accepted_accuracy": metrics["accepted_accuracy"],
            }
        )
    eligible = [
        r for r in risk if r["accepted_accuracy"] is not None and r["accepted_accuracy"] >= 0.95
    ]
    threshold = min(r["threshold"] for r in eligible) if eligible else 1.01
    model = pipeline(-neg_c, seed, direction).fit(x, y)
    return model, {
        "seed": seed,
        "C": -neg_c,
        "threshold": threshold,
        "C_grid": grid,
        "oof_risk_coverage": risk,
        "folds": fold_manifest,
    }


def evaluate(parts, predictions):
    output = {split: category_metrics(rows, predictions[split]) for split, rows in parts.items()}
    rows = [r for rs in parts.values() for r in rs]
    pred = [p for ps in predictions.values() for p in ps]
    output["combined"] = category_metrics(rows, pred)
    output["combined"]["merchant_bootstrap"] = bootstrap(rows, pred)
    output["failures"] = [
        {
            "id": r["id"],
            "description": r["description"],
            "gold": r["category"],
            "status": r["category_status"],
            "predicted": p,
        }
        for r, p in zip(rows, pred, strict=True)
        if p != r["category"]
    ][:12]
    return output


def warm_timing(predict, rows):
    rows = rows[:100]
    for row in rows[:10]:
        predict([row])
    durations = []
    start_all = time.perf_counter()
    for _ in range(3):
        for row in rows:
            start = time.perf_counter_ns()
            predict([row])
            durations.append((time.perf_counter_ns() - start) / 1e6)
    elapsed = time.perf_counter() - start_all
    return {
        "batch_size": 1,
        "unique_rows": len(rows),
        "passes": 3,
        "n": len(durations),
        "warm_p50_ms": float(np.quantile(durations, 0.5)),
        "warm_p95_ms": float(np.quantile(durations, 0.95)),
        "rows_per_second": len(durations) / elapsed,
    }


def run(data_path, output):
    cold_import = subprocess.run(
        [
            sys.executable,
            "-c",
            "import time; t=time.perf_counter(); "
            "import ledger_research.run; print(time.perf_counter()-t)",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    started = time.perf_counter()
    manifest = json.loads((data_path / "manifest.json").read_text())
    if set(manifest["splits"]) != {
        "train",
        "unseen_merchants",
        "unseen_formats",
        "joint",
        "challenge",
    }:
        raise ValueError("Only the five frozen train/development splits are permitted")
    if digest((data_path / "train.jsonl").read_bytes()) != manifest["splits"]["train"]["sha256"]:
        raise ValueError("Training data hash mismatch")
    train = [
        validate(json.loads(line)) for line in (data_path / "train.jsonl").read_text().splitlines()
    ]
    # Development labels are not loaded until every training selection is frozen.
    models, selection = [], []
    for seed in (17, 29, 43):
        model, choice = select(train, seed)
        models.append(model)
        selection.append(choice)
    no_direction, ablation_selection = select(train, 17, direction=False)
    selection_seconds = time.perf_counter() - started
    for split, record in manifest["splits"].items():
        if digest((data_path / f"{split}.jsonl").read_bytes()) != record["sha256"]:
            raise ValueError("Dataset hash mismatch")
    parts = {
        split: [
            validate(json.loads(line))
            for line in (data_path / f"{split}.jsonl").read_text().splitlines()
        ]
        for split in manifest["splits"]
        if split != "train"
    }

    def rules_pred(rows):
        return [
            RULES.categorize(r["description"], 1 if r["direction"] == "credit" else -1)
            for r in rows
        ]

    results = {"rules": evaluate(parts, {s: rules_pred(rows) for s, rows in parts.items()})}
    all_predictions = {}
    for model, choice in zip(models, selection, strict=True):
        raw, selective = {}, {}
        for split, rows in parts.items():
            prob = model.predict_proba(inputs(rows))
            raw[split] = threshold_predictions(prob, model.classes_, 0)
            selective[split] = threshold_predictions(prob, model.classes_, choice["threshold"])
        results[f"tfidf_raw_seed_{choice['seed']}"] = evaluate(parts, raw)
        results[f"tfidf_selective_seed_{choice['seed']}"] = evaluate(parts, selective)
        all_predictions[str(choice["seed"])] = {"raw": raw, "selective": selective}
    nodir = {
        s: threshold_predictions(no_direction.predict_proba(inputs(rows)), no_direction.classes_, 0)
        for s, rows in parts.items()
    }
    results["tfidf_description_only_raw"] = evaluate(parts, nodir)
    results["rules_description_only"] = evaluate(
        parts,
        {s: [RULES.categorize(r["description"], -1) for r in rows] for s, rows in parts.items()},
    )
    direction_majority = {
        d: Counter(r["category"] for r in train if r["direction"] == d).most_common(1)[0][0]
        for d in ("credit", "debit")
    }
    results["direction_only_diagnostic"] = evaluate(
        parts, {s: [direction_majority[r["direction"]] for r in rows] for s, rows in parts.items()}
    )
    alias_lookup = {}
    for r in train:
        a, b = r["merchant_span"]
        key = normalized(r["description"][a:b])
        if key in alias_lookup and alias_lookup[key] != r["merchant_id"]:
            raise ValueError("Ambiguous training alias")
        alias_lookup[key] = r["merchant_id"]
    merchant = {
        s: merchant_metrics(
            rows,
            [RULES.normalize_merchant(r["description"]) for r in rows],
            {r["merchant_id"] for r in train},
            alias_lookup,
        )
        for s, rows in parts.items()
    }
    timing_rows = [r for rows in parts.values() for r in rows]
    model = models[0]

    def learned_predict(rows):
        return threshold_predictions(
            model.predict_proba(inputs(rows)), model.classes_, selection[0]["threshold"]
        )

    timings = {
        "rules": warm_timing(rules_pred, timing_rows),
        "tfidf": warm_timing(learned_predict, timing_rows),
        "normalizer": warm_timing(
            lambda rs: [RULES.normalize_merchant(r["description"]) for r in rs], timing_rows
        ),
    }
    artifact = pickle.dumps(model, protocol=5)
    cold_start = time.perf_counter()
    pickle.loads(artifact)
    cold_load_seconds = time.perf_counter() - cold_start
    report = {
        "evidence": "synthetic development only; labels not independently verified",
        "dataset_hashes": {s: m["sha256"] for s, m in manifest["splits"].items()},
        "rules_file_sha256": digest(RULES_PATH.read_bytes()),
        "research_inputs_sha256": {
            p.name: digest(p.read_bytes())
            for p in [
                Path(__file__),
                Path(__file__).with_name("metrics.py"),
                Path(__file__).parents[1] / "uv.lock",
                ROOT / "docs/research/PHASE1-PLAN.md",
            ]
        },
        "selection": selection,
        "description_only_selection": ablation_selection,
        "category": results,
        "merchant_normalizer": merchant,
        "score_digest": digest(encoded(results)),
        "predictions_digest": digest(encoded(all_predictions)),
        "runtime": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "platform": platform.system(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
            "threads": [
                {k: v for k, v in item.items() if k != "filepath"} for item in threadpool_info()
            ],
        },
        "resources": {
            "fresh_interpreter_module_import_seconds": float(cold_import.stdout),
            "selection_and_fit_seconds": selection_seconds,
            "in_memory_artifact_load_seconds": cold_load_seconds,
            "artifact_bytes": len(artifact),
            "peak_process_rss_bytes": (
                None
                if sys.platform == "win32"
                else resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                * (1 if sys.platform == "darwin" else 1024)
            ),
            "warm": timings,
            "total_seconds": time.perf_counter() - started,
        },
        "limitations": [
            "No merchant ranker or normalizer span output",
            "No human adjudication or external data",
            "No final holdout",
            "Three lbfgs seeds may be identical; not independent dataset replications",
            "Raw softmax scores are uncalibrated",
            "Joint is reserved factorial challenge",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded(report))
    print(
        json.dumps(
            {
                "score_digest": report["score_digest"],
                "selection": [{k: c[k] for k in ("seed", "C", "threshold")} for c in selection],
                "combined": {
                    k: {
                        f: v["combined"][f]
                        for f in (
                            "macro_f1",
                            "accuracy",
                            "coverage",
                            "accepted_accuracy",
                            "excluded_false_accept_rate",
                        )
                    }
                    for k, v in results.items()
                },
            },
            indent=2,
        )
    )
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.data, args.output)


if __name__ == "__main__":
    main()
