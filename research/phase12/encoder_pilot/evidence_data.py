"""Frozen fictional evidence study; original review rows and all prior groups excluded."""

import json
import random
import re
from collections import Counter

from ledger_research.data import LABELS, digest, encoded, generated, grams, normalized, similarity
from ledger_research.phase11_run import verify_artifacts

from .datasets import ROOT

SEED = 1501
CLEAR = [
    ("cafe counter", ["cafe"]),
    ("produce shop", ["produce shop"]),
    ("home electric bill", ["electric bill", "home electric"]),
    ("taxi fare", ["taxi"]),
    ("clothing retailer", ["clothing retailer", "clothing"]),
    ("cinema tickets", ["cinema"]),
    ("pharmacy purchase", ["pharmacy"]),
    ("tutoring lesson", ["tutoring"]),
]
UNFAMILIAR = [
    ("ready-served luncheon", ["ready-served luncheon"]),
    ("uncooked produce provisions", ["uncooked produce"]),
    ("residential wastewater supply", ["residential wastewater", "wastewater supply"]),
    ("passenger conveyance fare", ["passenger conveyance"]),
    ("wearable garment outlet", ["garment outlet", "wearable garment"]),
    ("dramatic performance entry", ["dramatic performance"]),
    ("outpatient therapeutic consultation", ["outpatient", "therapeutic consultation"]),
    ("instructor-led skills session", ["instructor-led", "instructor-led skills"]),
]
ABBREVIATIONS = ["CLIN...", "ACAD...", "TRANS...", "PROV..."]
PAIRS = [(0, 1), (4, 7), (6, 3), (2, 5)]
FORMATS = ["SQ *{name} {activity} #{ref} CA", "CARD PURCHASE | {name} {activity} | REF {ref}"]


def prior_rows():
    old = generated()
    rows = [r for rs in old.values() for r in rs]
    rows += json.loads((ROOT / "research/phase1/challenge.json").read_text())
    diagnostic, _ = verify_artifacts(ROOT / "docs/research/results/phase1-1")
    rows += diagnostic
    rows += json.loads((ROOT / "docs/research/results/phase1-3/calibration.json").read_text())
    review = json.loads((ROOT / "docs/research/results/phase1-4/share/inputs.json").read_text())
    return rows, review


def audit(left, right):
    exact = {normalized(r["description"]) for r in right}
    right_grams = [grams(r["description"]) for r in right]
    return {
        "merchant_group_overlap": sorted(
            {r.get("merchant_id") for r in left} & {r.get("merchant_id") for r in right} - {None}
        ),
        "merchant_name_token_overlap": sorted(
            {r["merchant_name"].casefold() for r in left}
            & {
                token
                for r in right
                for token in re.findall(
                    r"[a-z]+", (r.get("merchant_name") or r["description"]).casefold()
                )
            }
        ),
        "normalized_exact_overlap": sum(normalized(r["description"]) in exact for r in left),
        "near_pairs_ge_085": sum(
            similarity(grams(r["description"]), g) >= 0.85 for r in left for g in right_grams
        ),
    }


def generate():
    rng = random.Random(SEED)
    names = [
        a + b
        for a in [
            "Brum",
            "Calv",
            "Dorv",
            "Esv",
            "Frov",
            "Glim",
            "Henv",
            "Jolm",
            "Krev",
            "Lorv",
            "Nolv",
            "Prav",
        ]
        for b in ["alith", "erune", "ivaro", "ovelle", "useni", "yrelo"]
    ]
    rng.shuffle(names)
    parts = {}
    for split in ["calibration", "comparison"]:
        rows = []
        specs = []
        for condition, items in [("clear", CLEAR), ("unfamiliar", UNFAMILIAR)]:
            for label, (activity, options) in zip(LABELS, items, strict=True):
                specs.append((condition, activity, label, {label: options}))
        for activity in ABBREVIATIONS:
            specs.append(("abbreviation", activity, None, {}))
        for a, b in PAIRS:
            specs.append(
                (
                    "mixed",
                    CLEAR[a][0] + " and " + CLEAR[b][0],
                    None,
                    {LABELS[a]: CLEAR[a][1], LABELS[b]: CLEAR[b][1]},
                )
            )
        for index, (condition, activity, category, options) in enumerate(specs):
            name = names.pop()
            for family, pattern in enumerate(FORMATS):
                rows.append(
                    {
                        "id": f"p15-{split}-{index:02d}-{family}",
                        "split": split,
                        "description": pattern.format(
                            name=name, activity=activity, ref=rng.randrange(1000, 9999)
                        ),
                        "merchant_id": f"p15-{name.casefold()}",
                        "merchant_name": name,
                        "condition": condition,
                        "format_family_id": ["format-0", "format-4"][family],
                        "category": category,
                        "category_status": "in_scope"
                        if category
                        else "ambiguous"
                        if condition == "mixed"
                        else "insufficient",
                        "evidence_options": options,
                        "seed": SEED,
                        "label_provenance": (
                            "agent-authored visible-text rubric; independent review pending"
                        ),
                    }
                )
        rng.shuffle(rows)
        parts[split] = rows
    prior, review = prior_rows()
    audits = {
        "calibration_vs_prior": audit(parts["calibration"], prior),
        "comparison_vs_prior": audit(parts["comparison"], prior),
        "calibration_vs_comparison": audit(parts["calibration"], parts["comparison"]),
        "all_vs_48_review_rows": audit(parts["calibration"] + parts["comparison"], review),
    }
    if any(any(values.values()) for values in audits.values()):
        raise ValueError(f"Isolation failed: {audits}")
    manifest = {
        "version": "ledger-evidence-15-v1",
        "seed": SEED,
        "overlap": audits,
        "format_reuse": "original format-0 and format-4 reused equally in all conditions",
        "labels": "agent-authored before inference; no independent human review",
        "splits": {
            s: {
                "rows": len(rs),
                "groups": len({r["merchant_id"] for r in rs}),
                "conditions": dict(Counter(r["condition"] for r in rs)),
                "class_support": dict(Counter(r["category"] for r in rs if r["category"])),
                "sha256": digest(encoded(rs)),
            }
            for s, rs in parts.items()
        },
    }
    return parts, manifest


def quote_support(row, category, quote):
    """Frozen semantic proxy: full approved cues, one category; separate from literal validity."""
    found = {
        label
        for label, cues in row["evidence_options"].items()
        if any(
            re.search(r"(?<!\w)" + re.escape(cue.casefold()) + r"(?!\w)", quote.casefold())
            for cue in cues
        )
    }
    return found == {category}
