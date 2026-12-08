"""Description-only blind packets and immutable annotation overlays; no inference."""

import argparse
import copy
import csv
import io
import json
import random
import zipfile
from collections import Counter
from datetime import date as iso_date
from pathlib import Path

from ledger_research.data import LABELS, digest, encoded, generated, normalized
from ledger_research.phase11_run import verify_artifacts

from .calibration import policy_metrics
from .datasets import ROOT

VERSION = "ledger-blind-14-v1"
SEED = 1401
FIELDS = ["id", "decision", "category", "evidence", "comment"]
STATUS = {
    "supported": "in_scope",
    "mixed_cues": "ambiguous",
    "insufficient_evidence": "insufficient",
    "out_of_scope": "out_of_scope",
}
SOURCES = [
    "research/phase1/challenge.json",
    "docs/research/results/phase1/manifest.json",
    "docs/research/results/phase1-1/diagnostic.jsonl",
    "docs/research/results/phase1-1/review-inputs.json",
    "docs/research/results/phase1-2/results.json",
    "docs/research/results/local-llm/qwen/results.json",
]
RUBRIC = """# Blind description review

Use only the visible description. Decide whether it supports one spending category.
Do not look up merchants, consult models, other reviewers, hidden names or answer keys.
A name alone is not evidence of an activity. Do not infer missing abbreviation text.
Ignore statement framing when it conveys no activity. Use visible activity cues even
when they suggest something different from an unknown merchant's possible identity.
Category is independent of income, refund, transfer or other financial transaction kind.

| Category | Definition |
|---|---|
| Food and dining | Prepared food or drink |
| Groceries | Food retail |
| Utilities | Household services |
| Transportation | Mobility, fuel or parking |
| Shopping | General goods |
| Entertainment | Leisure, games or admissions |
| Healthcare | Clinical or pharmacy services |
| Education | Instruction |

Choose `supported` only when one category is supported by the text. Record the exact
category name and a literal evidence quote from the description. Otherwise choose
`mixed_cues` for multiple plausible activities, `insufficient_evidence` when the activity
cannot be established, or `out_of_scope` for an identifiable activity outside these eight.
Leave category empty on those three decisions. Evidence and a short comment are welcome
for abstentions. Record uncertainty in the comment rather than guessing. All descriptions
are fictional. Each item is independent; no private customer records are present.
"""
INSTRUCTIONS = """# Annotation instructions

Read packet.md, then fill annotations.csv without changing its header or item IDs.
Use only the descriptions and rubric in this folder. inputs.json is the exact input list.
Do not consult the source repository or request its coordinator key before submitting.
If you have already seen labels, full merchant identities or model predictions for these
items, disclose this to the coordinator; your submission must not be called blind.

Every row needs decision. Supported rows also need category and an exact evidence quote
(copy the smallest useful phrase from the original description, preserving case).
Other decisions require an empty category. comment is optional. Keep CSV quoting intact;
a spreadsheet or UTF-8 text editor is fine. No offsets, amounts or transaction types are
required. Do not enter personal information in comments.

Return the completed CSV privately to the coordinator with a pseudonymous reviewer ID,
your annotation date, and confirmation that you are a human reviewer who worked only
from this packet, independently and without seeing the answer key or predictions.
Complete all items before discussing them with another reviewer. Keep your original CSV;
any later adjudication must be a separate version, not an edit of your original response.
"""


def sources():
    original = generated()
    original["challenge"] = json.loads((ROOT / SOURCES[0]).read_text())
    diagnostic, _ = verify_artifacts(ROOT / "docs/research/results/phase1-1")
    rows = [r for s, rs in original.items() if s != "train" for r in rs] + diagnostic
    baseline = json.loads((ROOT / SOURCES[4]).read_text())
    mini = {r["id"]: r for rs in baseline["predictions"].values() for r in rs}
    qwen = json.loads((ROOT / SOURCES[5]).read_text())
    q = {r["id"]: r["prediction"] for r in qwen["records"]}
    if len(rows) != 788 or {r["id"] for r in rows} != set(q) or set(q) != set(mini):
        raise ValueError("Saved candidates do not cover identical frozen rows")
    return rows, {
        i: {
            "qwen": q[i],
            "minilm_raw": mini[i]["encoder_raw"],
            "minilm_policy": mini[i]["encoder_policy"],
        }
        for i in q
    }


def select(rows):
    rng = random.Random(SEED)
    chosen, seen = [], set()

    def take(pool, n, stratum, forced=()):
        unique = {}
        for r in sorted(pool, key=lambda r: r["id"]):
            key = normalized(r["description"])
            if key not in seen:
                unique.setdefault(key, r)
        pool = list(unique.values())
        forced_rows = [next(r for r in pool if r["description"] == text) for text in forced]
        candidates = [r for r in pool if r not in forced_rows]
        picked = forced_rows + rng.sample(candidates, n - len(forced_rows))
        for row in picked:
            seen.add(normalized(row["description"]))
            chosen.append((row, stratum, row in forced_rows))

    take([r for r in rows if r["category_status"] == "ambiguous"], 4, "mixed_cues")
    take([r for r in rows if r["category_status"] == "out_of_scope"], 4, "out_of_scope")
    take(
        [r for r in rows if r["id"].startswith("c-") and r["category_status"] == "insufficient"],
        4,
        "opaque",
    )
    take([r for r in rows if r.get("condition") == "opaque"], 8, "opaque", ["POS Zanunu 8878 NY"])
    take(
        [r for r in rows if (r.get("alias_id") or "").endswith("-a2")],
        12,
        "abbreviated",
        ["POS Harbor Car 6063 NY"],
    )
    for category in LABELS:
        for condition in ["familiar", "novel_vocabulary"]:
            take(
                [r for r in rows if r.get("condition") == condition and r["category"] == category],
                1,
                "clear_control",
            )
    rng.shuffle(chosen)
    return chosen


def make_packet():
    rows, predictions = sources()
    inputs, key = [], []
    for index, (row, stratum, forced) in enumerate(select(rows), 1):
        rid = f"R{index:03d}"
        inputs.append({"id": rid, "description": row["description"]})
        key.append(
            {
                "id": rid,
                "source": row,
                "stratum": stratum,
                "forced_error_enrichment": forced,
                "predictions": predictions[row["id"]],
            }
        )
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows({"id": r["id"]} for r in inputs)
    packet = RUBRIC + "\n" + "\n".join(f"## {r['id']}\n\n{r['description']}\n" for r in inputs)
    shared = {
        "packet.md": packet.encode(),
        "inputs.json": encoded(inputs),
        "annotations.csv": text.getvalue().encode(),
        "instructions.md": INSTRUCTIONS.encode(),
    }
    answer = {"version": VERSION, "items": key}
    manifest = {
        "version": VERSION,
        "seed": SEED,
        "rows": len(inputs),
        "review": "pending",
        "stratum_support": dict(Counter(r["stratum"] for r in key)),
        "category_support_proposed": dict(
            Counter(r["source"]["category"] or "<abstain>" for r in key)
        ),
        "merchant_groups": len(
            {r["source"]["merchant_id"] for r in key if r["source"]["merchant_id"] is not None}
        ),
        "ungrouped_rows": sum(r["source"]["merchant_id"] is None for r in key),
        "format_support": dict(Counter(r["source"]["format_family_id"] or "<none>" for r in key)),
        "source_sha256": {p: digest((ROOT / p).read_bytes()) for p in SOURCES},
        "shared_sha256": {name: digest(data) for name, data in shared.items()},
        "coordinator_sha256": digest(encoded(answer)),
        "sampling": "balanced diagnostic subset, not population accuracy; see frozen plan",
        "enrichment": "two forced errors plus census of four mixed and four out-of-scope cases",
        "annotations": "none supplied; no independent review claimed",
    }
    return shared, answer, manifest


def bundle(shared):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(shared.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 8, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return buffer.getvalue()


def validate_annotations(text, inputs):
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames != FIELDS:
        raise ValueError("Use the exact annotation template header")
    expected = {r["id"]: r["description"] for r in inputs}
    found = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Malformed CSV row")
        rid = row["id"]
        if rid not in expected or rid in found:
            raise ValueError("Unknown or duplicate item ID")
        if row["decision"] not in STATUS:
            raise ValueError(f"{rid}: choose a supported or abstention decision")
        if row["decision"] == "supported":
            if row["category"] not in LABELS:
                raise ValueError(f"{rid}: select one of the eight categories")
            if not row["evidence"].strip() or row["evidence"] not in expected[rid]:
                raise ValueError(f"{rid}: quote literal visible evidence")
        elif row["category"]:
            raise ValueError(f"{rid}: leave category empty when abstaining")
        found[rid] = row
    if set(found) != set(expected):
        raise ValueError("Complete every item before submitting")
    return [found[r["id"]] for r in inputs]


def overlay(text, inputs, reviewer, date, attest):
    if not reviewer.strip() or not date.strip() or attest is not True:
        raise ValueError("Reviewer ID, annotation date and human blind attestation are required")
    iso_date.fromisoformat(date)
    validated = validate_annotations(text, inputs)
    return {
        "version": VERSION,
        "reviewer": reviewer,
        "annotation_date": date,
        "human_blind_attestation": True,
        "independence": "reviewer attestation; not independently certified by software",
        "inputs_sha256": digest(encoded(inputs)),
        "annotation_sha256": digest(text.encode()),
        "annotations_sha256": digest(encoded(validated)),
        "annotations": validated,
    }


def rescore(review, inputs, key):
    if (
        review["version"] != VERSION
        or key["version"] != VERSION
        or review["inputs_sha256"] != digest(encoded(inputs))
        or review["human_blind_attestation"] is not True
    ):
        raise ValueError("Wrong packet version/hash or missing attestation")
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(review["annotations"])
    annotations = validate_annotations(text.getvalue(), inputs)
    if review["annotations_sha256"] != digest(encoded(annotations)):
        raise ValueError("Overlay annotations changed after ingestion")
    keyed = {r["id"]: r for r in key["items"]}
    if set(keyed) != {r["id"] for r in inputs}:
        raise ValueError("Key does not cover the exact packet")
    rows, disagreements = [], []
    for a in annotations:
        original = keyed[a["id"]]["source"]
        row = copy.deepcopy(original)
        row["category_status"] = STATUS[a["decision"]]
        row["category"] = a["category"] if a["decision"] == "supported" else None
        rows.append(row)
        if (row["category_status"], row["category"]) != (
            original["category_status"],
            original["category"],
        ):
            disagreements.append(
                {
                    "id": a["id"],
                    "original_status": original["category_status"],
                    "original_category": original["category"],
                    "review": a,
                }
            )
    result = {
        "scope": "enriched reviewed subset only; not overall model accuracy",
        "reviewer": review["reviewer"],
        "support": len(rows),
        "agreement_n": len(rows) - len(disagreements),
        "disagreements": disagreements,
        "status_support": dict(Counter(r["category_status"] for r in rows)),
        "models": {},
    }
    for arm in ["qwen", "minilm_raw", "minilm_policy"]:
        predictions = [keyed[a["id"]]["predictions"][arm] for a in annotations]
        metric = policy_metrics(rows, predictions)
        counts = metric["counts"]
        result["models"][arm] = {
            "metrics": metric,
            "wrong_categories": counts["valid_in_scope"] - counts["correct_valid"],
            "unsupported_guesses": counts["valid_excluded"],
            "reasonable_abstentions": counts["null_excluded"],
            "missed_classifiable_abstentions": counts["null_in_scope"],
        }
    return result


def write_new(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(payload)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--output", type=Path, required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--input", type=Path, required=True)
    ingest = sub.add_parser("ingest")
    ingest.add_argument("--input", type=Path, required=True)
    ingest.add_argument("--reviewer", required=True)
    ingest.add_argument("--date", required=True)
    ingest.add_argument("--attest-human-blind", action="store_true")
    ingest.add_argument("--output", type=Path, required=True)
    score = sub.add_parser("score")
    score.add_argument("--overlay", type=Path, required=True)
    score.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    shared, key, manifest = make_packet()
    inputs = json.loads(shared["inputs.json"])
    if args.command == "build":
        if args.output.exists():
            raise ValueError("Choose a new output directory; never overwrite artifacts")
        for name, payload in shared.items():
            write_new(args.output / "share" / name, payload)
        write_new(args.output / "review-packet.zip", bundle(shared))
        write_new(args.output / "coordinator" / "answer-key.json", encoded(key))
        write_new(args.output / "coordinator" / "manifest.json", encoded(manifest))
    elif args.command == "validate":
        validate_annotations(args.input.read_text(encoding="utf-8-sig"), inputs)
        print("PASS: complete annotation schema and literal evidence")
    elif args.command == "ingest":
        value = overlay(
            args.input.read_text(encoding="utf-8-sig"),
            inputs,
            args.reviewer,
            args.date,
            args.attest_human_blind,
        )
        write_new(args.output, encoded(value))
    else:
        value = rescore(json.loads(args.overlay.read_text()), inputs, key)
        write_new(args.output, encoded(value))


if __name__ == "__main__":
    main()
