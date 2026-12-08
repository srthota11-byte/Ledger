"""Matched, development-only diagnostics; the original Phase 1 data stays immutable."""

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

from .data import FIELDS, FORMATS, LABELS, digest, encoded, grams, normalized, overlap, validate

SEED = 20261207
CONDITIONS = ("familiar", "novel_vocabulary", "opaque")
CUES = (
    (("Cafe", "Restaurant"), ("cooked supper", "served brunch")),
    (("Market", "Produce"), ("fresh vegetables", "fruit stall")),
    (("Electric", "Water"), ("household electricity", "domestic sewerage")),
    (("Parking", "Taxi"), ("vehicle garaging", "passenger rides")),
    (("Bookstore", "Hardware"), ("printed novels", "household tools")),
    (("Cinema", "Arcade"), ("film screening", "interactive amusements")),
    (("Pharmacy", "Dental"), ("prescription medicines", "tooth treatment")),
    (("Tuition", "Tutoring"), ("academic instruction", "pupil coaching")),
)
PACKET_CHALLENGE_IDS = ("c-00", "c-03", "c-04", "c-07", "c-08", "c-09", "c-12", "c-17")
ROOT = Path(__file__).resolve().parents[3]
RUBRIC = """# Blind development review packet

Review status: pending independent human labels. Use only each description and direction.
Do not consult the generator, answer key, predictions, or external merchant databases.

Assign one category when the text reasonably supports a single spending activity:
Food and dining = prepared food/drink; Groceries = food retail; Utilities = household
service providers; Transportation = mobility/fuel/parking; Shopping = general goods;
Entertainment = leisure admissions/games; Healthcare = clinical/pharmacy;
Education = instruction.

Otherwise abstain and record ambiguous (multiple plausible activities), out_of_scope
(activity outside these eight), or insufficient (no adequate activity evidence).
Do not guess a business from an unfamiliar name. Direction does not establish financial
transaction kind, spending purpose, or category. No amounts/accounts/notes are available.
Mark the original-text evidence supporting your category, if any, and a merchant span
only when observable; do not guess a canonical company. Merchant identification and
category evidence are separate judgments. Offsets are half-open Unicode code points.
For each item return: item ID, category or abstain, reason, evidence span(s), merchant
span or none, confidence/uncertainty notes. Leave unresolved judgments explicit.
"""


def tokens(text):
    return set(re.findall(r"[^\W\d_]+", normalized(text)))


def cue_audit(train):
    vocabulary = set().union(*(tokens(r["description"]) for r in train))
    train_grams = set().union(*(grams(r["description"]) for r in train))
    inventory = []
    for category, (familiar, novel) in zip(LABELS, CUES, strict=True):
        for known, unseen in zip(familiar, novel, strict=True):
            if not tokens(known) <= vocabulary:
                raise ValueError("Familiar cue absent from training")
            if tokens(unseen) & vocabulary:
                raise ValueError("Novel cue word leaks from training")
            cg = grams(unseen)
            inventory.append(
                {
                    "category": category,
                    "familiar": known,
                    "novel": unseen,
                    "novel_word_overlap": sorted(tokens(unseen) & vocabulary),
                    "novel_char_gram_train_overlap_fraction": len(cg & train_grams) / len(cg),
                }
            )
    return inventory


def make_rows(train, seed=SEED):
    cue_audit(train)  # Never score if frozen cue isolation fails.
    rng = random.Random(seed)
    brands = [
        a + b
        for a in ("Vor", "Kel", "Zan", "Miv", "Tuv", "Pel", "Ruv", "Ner")
        for b in ("iq", "avo", "eki", "umo", "ira", "exo", "unu", "avi")
    ]
    rng.shuffle(brands)
    training_tokens = set().union(*(tokens(r["description"]) for r in train))
    rows = []
    for ci, (category, (familiar, novel)) in enumerate(zip(LABELS, CUES, strict=True)):
        for variant in range(2):
            merchant = brands[ci * 2 + variant]
            if tokens(merchant) & training_tokens:
                raise ValueError("Merchant brand appears in training")
            mid = f"diagnostic-merchant-{ci * 2 + variant:02d}"
            for family in range(4):
                pair = f"triplet-{ci * 2 + variant:02d}-{family}"
                local_rng = random.Random(f"{seed}:{pair}")
                number = local_rng.randrange(1000, 9999)
                upper = bool(local_rng.randrange(2))
                direction = "credit" if (variant + family) % 2 else "debit"
                for condition, cue in zip(
                    CONDITIONS, (familiar[variant], novel[variant], None), strict=True
                ):
                    observed = merchant.upper() if upper else merchant
                    rendered_cue = cue.upper() if cue and upper else cue
                    alias = observed + (" " + rendered_cue if rendered_cue else "")
                    desc = FORMATS[family].format(alias=alias, number=number)
                    start = desc.index(observed)
                    cue_start = start + len(observed) + 1 if cue else None
                    base = {
                        "schema_version": 1,
                        "id": f"{pair}-{condition}",
                        "description": desc,
                        "direction": direction,
                        "merchant_id": mid,
                        "alias_group_id": mid,
                        "alias_id": f"{mid}-{condition}",
                        "format_family_id": f"format-{family}",
                        "category": category if cue else None,
                        "category_status": "in_scope" if cue else "insufficient",
                        "merchant_name": merchant,
                        "merchant_span": [start, start + len(observed)],
                        "observed_merchant": observed,
                        "seed": seed,
                        "provenance": "Phase1.1 agent-authored matched synthetic diagnostic",
                        "label_review": "pending_independent_human_review",
                    }
                    validate(base)
                    rows.append(
                        {
                            **base,
                            "condition": condition,
                            "pair_id": pair,
                            "intended_category": category,
                            "cue_text": rendered_cue,
                            "cue_span": [cue_start, cue_start + len(cue)] if cue else None,
                        }
                    )
    return rows


def validate_pairs(rows):
    pairs = {}
    for row in rows:
        validate({k: row[k] for k in FIELDS})
        pairs.setdefault(row["pair_id"], []).append(row)
        if row["condition"] not in CONDITIONS or row["intended_category"] not in LABELS:
            raise ValueError("Invalid diagnostic condition/stratum")
        if row["condition"] == "opaque":
            if row["category"] is not None or row["cue_span"] is not None:
                raise ValueError("Opaque condition must abstain without a cue")
        elif (
            row["category"] != row["intended_category"]
            or row["category_status"] != "in_scope"
            or row["cue_span"] is None
        ):
            raise ValueError("Classifiable condition requires category and cue evidence")
        if row["cue_span"]:
            a, b = row["cue_span"]
            if row["description"][a:b] != row["cue_text"]:
                raise ValueError("Cue span mismatch")
        elif row["cue_text"] is not None or row["category"] is not None:
            raise ValueError("Opaque examples require abstention and no cue")
    for pair in pairs.values():
        if len(pair) != 3 or {r["condition"] for r in pair} != set(CONDITIONS):
            raise ValueError("Incomplete matched triplet")
        for field in (
            "merchant_id",
            "merchant_name",
            "direction",
            "format_family_id",
            "intended_category",
        ):
            if len({r[field] for r in pair}) != 1:
                raise ValueError(f"Matched factor changed: {field}")
        # Remove only the annotated cue: wrappers/case/number/brand must match exactly.
        stripped = []
        for row in pair:
            if row["cue_span"]:
                a, b = row["cue_span"]
                stripped.append(row["description"][: a - 1] + row["description"][b:])
            else:
                stripped.append(row["description"])
        if len(set(stripped)) != 1:
            raise ValueError("Unmatched wrapper/reference/case")
    return pairs


def review_packet(rows, challenge, seed=SEED):
    # No results are available or used in this deterministic selection/order.
    selected = [
        r
        for ci, cat in enumerate(LABELS)
        for r in rows
        if r["intended_category"] == cat and r["pair_id"] == f"triplet-{ci * 2:02d}-{ci % 4}"
    ]
    selected += [r for r in challenge if r["id"] in PACKET_CHALLENGE_IDS]
    rng = random.Random(seed)
    rng.shuffle(selected)
    inputs, key = [], []
    for i, row in enumerate(selected, 1):
        item = f"R{i:03d}"
        inputs.append(
            {"item_id": item, "description": row["description"], "direction": row["direction"]}
        )
        proposed_evidence = []
        if row.get("cue_span"):
            a, b = row["cue_span"]
            proposed_evidence.append({"span": [a, b], "text": row["description"][a:b]})
        elif "condition" not in row:
            evidence_terms = {
                "c-00": ["Café"],
                "c-03": ["Transit"],
                "c-04": ["Hardware"],
                "c-07": ["Tutoring"],
                "c-08": ["Market", "Cafe"],
                "c-09": ["Books", "Classes"],
                "c-12": ["Property Management"],
                "c-17": [],
            }
            for term in evidence_terms[row["id"]]:
                a = row["description"].index(term)
                proposed_evidence.append({"span": [a, a + len(term)], "text": term})
        key.append(
            {
                "item_id": item,
                "source_id": row["id"],
                "source": "diagnostic" if "condition" in row else "original_challenge",
                "proposed_category": row["category"],
                "proposed_status": row["category_status"],
                "proposed_merchant": row["merchant_name"],
                "merchant_span": row["merchant_span"],
                "category_evidence_span": row.get("cue_span"),
                "evidence_status": "explicit_cue"
                if row.get("cue_span")
                else (
                    "no_activity_evidence"
                    if row["category_status"] == "insufficient"
                    else "original_challenge_label; supplementary agent-proposed evidence spans"
                ),
                "pair_id": row.get("pair_id"),
                "condition": row.get("condition"),
                "provenance": row["provenance"],
                "review_status": "pending",
                "proposed_evidence": proposed_evidence,
                "evidence_authorship": "agent proposal; independent review pending",
            }
        )
    table = "\n| Item | Description | Direction |\n|---|---|---|\n"
    table += "".join(
        f"| {r['item_id']} | {r['description'].replace('|', chr(92) + '|')} | {r['direction']} |\n"
        for r in inputs
    )
    return inputs, key, RUBRIC + table


def build(original, output):
    manifest_path = original / "manifest.json"
    historical = ROOT / "docs/research/results/phase1/manifest.json"
    if manifest_path.read_bytes() != historical.read_bytes():
        raise ValueError("Original manifest must match preserved Phase 1 evidence")
    manifest = json.loads(manifest_path.read_text())
    parts = {}
    for split in ("train", "unseen_merchants", "unseen_formats", "joint", "challenge"):
        payload = (original / f"{split}.jsonl").read_bytes()
        if digest(payload) != manifest["splits"][split]["sha256"]:
            raise ValueError("Original data hash mismatch")
        parts[split] = [validate(json.loads(line)) for line in payload.splitlines()]
    rows = make_rows(parts["train"])
    pairs = validate_pairs(rows)
    audits = {s: overlap(rows, rs) for s, rs in parts.items()}
    if audits["train"]["affected_left_ids"] or audits["train"]["merchant_id_intersection"]:
        raise ValueError("Diagnostic overlaps original training")
    old_names = {
        normalized(r["merchant_name"])
        for rs in parts.values()
        for r in rs
        if r["merchant_name"] is not None
    }
    if {normalized(r["merchant_name"]) for r in rows} & old_names:
        raise ValueError("Canonical name overlap")
    blind, key, packet = review_packet(rows, parts["challenge"])
    payloads = {
        "diagnostic.jsonl": b"".join((json.dumps(r, sort_keys=True) + "\n").encode() for r in rows),
        "review-inputs.json": encoded(blind),
        "answer-key.json": encoded(key),
        "review-packet.md": packet.encode(),
    }
    counts = {}
    for condition in CONDITIONS:
        subset = [r for r in rows if r["condition"] == condition]
        counts[condition] = {
            "rows": len(subset),
            "classifiable_rows": sum(r["category"] is not None for r in subset),
            "intended_sampling_strata": dict(Counter(r["intended_category"] for r in subset)),
            "gold_class_support": dict(Counter(r["category"] for r in subset if r["category"])),
            "wrapper_support": dict(Counter(r["format_family_id"] for r in subset)),
            "direction_support": dict(Counter(r["direction"] for r in subset)),
        }
    report = {
        "schema_version": 1,
        "seed": SEED,
        "taxonomy": "ledger-spend-8-v1",
        "evidence": "supplemental synthetic development; author-proposed labels; review pending",
        "rows": len(rows),
        "matched_triplets": len(pairs),
        "merchant_groups": len({r["merchant_id"] for r in rows}),
        "review_items": len(blind),
        "human_review": "pending; no independent labels submitted",
        "counts": counts,
        "cue_inventory": cue_audit(parts["train"]),
        "original_overlap": audits,
        "artifact_sha256": [{"file": k, "sha256": digest(v)} for k, v in payloads.items()],
        "source_sha256": {
            "original_manifest": digest(manifest_path.read_bytes()),
            "diagnostic_generator": digest(Path(__file__).read_bytes()),
            "frozen_plan": digest((ROOT / "docs/research/PHASE1-1-PLAN.md").read_bytes()),
        },
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, payload in payloads.items():
        (output / name).write_bytes(payload)
    (output / "manifest.json").write_bytes(encoded(report))
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.original, args.output)
    print(json.dumps({k: result[k] for k in ("rows", "matched_triplets", "counts")}, indent=2))


if __name__ == "__main__":
    main()
