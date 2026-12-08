"""Versioned fictional calibration, isolated from fitting and prior development."""

import random
from collections import Counter

from ledger_research.data import FORMATS, LABELS, digest, encoded, overlap
from ledger_research.phase11_data import tokens
from ledger_research.run import threshold_predictions

from .evaluation import score

GRID = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 0.99]
CUES = [
    ("Cafe", "Restaurant"),
    ("Market", "Produce"),
    ("Electric", "Water"),
    ("Parking", "Taxi"),
    ("Bookstore", "Hardware"),
    ("Cinema", "Arcade"),
    ("Pharmacy", "Dental"),
    ("Tuition", "Tutoring"),
]
AMBIGUOUS = [
    "Cafe and Market",
    "Bookstore and Tuition",
    "Pharmacy and Market",
    "Electric and Hardware",
    "Restaurant and Produce",
    "Cinema and Tutoring",
    "Dental and Bookstore",
    "Parking and Pharmacy",
]


def generate_calibration(prior):
    rng = random.Random(20261208)
    names = [
        a + b
        for a in ("Brax", "Drex", "Frax", "Grev", "Hux", "Jex", "Luv", "Sov")
        for b in ("alune", "emori", "osavi", "uvaxi")
    ]
    rng.shuffle(names)
    old_tokens = set().union(*(tokens(r["description"]) for rs in prior.values() for r in rs))
    rows = []
    for i, name in enumerate(names):
        if tokens(name) & old_tokens:
            raise ValueError("Calibration merchant token collision")
        status = "in_scope" if i < 16 else "insufficient" if i < 24 else "ambiguous"
        category = LABELS[i // 2] if i < 16 else None
        cue = CUES[i // 2][i % 2] if i < 16 else "" if i < 24 else AMBIGUOUS[i - 24]
        alias = name + (" " + cue if cue else "")
        for family in range(4):
            desc = FORMATS[family].format(alias=alias, number=rng.randrange(1000, 9999))
            start = desc.index(alias)
            rows.append(
                {
                    "id": f"cal13-{i:02d}-{family}",
                    "description": desc,
                    "direction": "debit" if family % 2 else "credit",
                    "category": category,
                    "category_status": status,
                    "merchant_id": f"cal13-m-{i}",
                    "alias_group_id": f"cal13-m-{i}",
                    "merchant_name": name,
                    "merchant_span": [start, start + len(name)],
                    "format_family_id": f"format-{family}",
                    "cue_span": [start + len(name) + 1, start + len(alias)] if cue else None,
                    "review": "pending",
                    "seed": 20261208,
                }
            )
    audit = {s: overlap(rows, rs) for s, rs in prior.items()}
    if any(a["affected_left_ids"] or a["merchant_id_intersection"] for a in audit.values()):
        raise ValueError("Calibration cross-corpus overlap")
    manifest = {
        "version": "ledger-calibration-13-v1",
        "rows": len(rows),
        "merchants": len(names),
        "status_support": dict(Counter(r["category_status"] for r in rows)),
        "class_support": dict(Counter(r["category"] for r in rows if r["category"])),
        "format_support": dict(Counter(r["format_family_id"] for r in rows)),
        "format_reuse": "all four original training families; intentional",
        "overlap": audit,
        "review": "pending; agent-authored proposals only",
        "data_sha256": digest(encoded(rows)),
    }
    return rows, manifest


def policy_metrics(rows, pred):
    result = score(rows, pred)
    accepted = sum(isinstance(p, str) and p in LABELS for p in pred)
    correct = sum(
        r["category_status"] == "in_scope" and p == r["category"]
        for r, p in zip(rows, pred, strict=True)
    )
    result["all_valid_accepted_n"] = accepted
    result["all_accepted_accuracy"] = correct / accepted if accepted else None
    return result


def select_calibration(rows, probabilities, classes):
    grid = []
    for t in GRID:
        result = policy_metrics(rows, threshold_predictions(probabilities, classes, t))
        grid.append(
            {
                "threshold": t,
                "coverage": result["valid_label_coverage"],
                "all_accepted_accuracy": result["all_accepted_accuracy"],
                "accepted_n": result["all_valid_accepted_n"],
                "excluded": result["excluded_by_status"],
            }
        )
    eligible = [
        g
        for g in grid
        if g["all_accepted_accuracy"] is not None
        and g["all_accepted_accuracy"] >= 0.95
        and g["coverage"] >= 0.8
    ]
    choice = (
        max(eligible, key=lambda g: (g["coverage"], g["all_accepted_accuracy"], -g["threshold"]))
        if eligible
        else None
    )
    return {
        "threshold": choice["threshold"] if choice else 1.01,
        "qualified": bool(choice),
        "grid": grid,
        "selection_data": "separate calibration only; no development selection",
    }
