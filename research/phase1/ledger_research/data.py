"""Seeded fictional descriptors, schemas and pre-scoring leakage checks."""

import argparse
import hashlib
import itertools
import json
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path

SEED = 20261206
TAXONOMY = "ledger-spend-8-v1"
LABELS = (
    "Food and dining",
    "Groceries",
    "Utilities",
    "Transportation",
    "Shopping",
    "Entertainment",
    "Healthcare",
    "Education",
)
NOUNS = (
    ("Cafe", "Bistro", "Coffee", "Kitchen", "Diner", "Bakery", "Restaurant", "Grill"),
    ("Market", "Produce", "Foods", "Pantry", "Mart", "Supermarket", "Greengrocer", "Provisions"),
    ("Electric", "Water", "Internet", "Energy", "Broadband", "Gasworks", "Power", "Wireless"),
    ("Transit", "Parking", "Taxi", "Fuel", "Cabs", "Shuttle", "Rail", "Petrol"),
    ("Bookstore", "Outfitters", "Apparel", "Hardware", "Furnishings", "Boutique", "Shoes", "Goods"),
    ("Cinema", "Arcade", "Theatre", "Bowling", "Playhouse", "Games", "Museum", "Concerts"),
    ("Pharmacy", "Dental", "Medical", "Clinic", "Optometry", "Physio", "Dentist", "Care"),
    ("Course", "Tuition", "Academy", "Tutoring", "Lessons", "School", "Learning", "Institute"),
)
STEMS = ("Alder", "Copper", "Juniper", "Lantern", "Meadow", "Willow", "Cobalt", "Harbor")
FORMATS = (
    "SQ *{alias} #{number} CA",
    "POS {alias} {number} NY",
    "TST-{alias} #{number} TX",
    "PAYPAL *{alias} {number} ONLINE",
    "CARD PURCHASE | {alias} | REF {number}",
    "MERCHANT: {alias} / TERMINAL {number} / AUTHORIZED",
)
FIELDS = set(
    "schema_version id description direction merchant_id alias_group_id alias_id "
    "format_family_id category category_status merchant_name merchant_span provenance "
    "seed label_review observed_merchant".split()
)


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def digest(value):
    return hashlib.sha256(value).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def grams(text):
    text = normalized(text)
    return {text[i : i + n] for n in (3, 4, 5) for i in range(max(0, len(text) - n + 1))}


def similarity(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def masked(row):
    text = row["description"]
    if row["merchant_span"] is not None:
        start, end = row["merchant_span"]
        text = text[:start] + "<merchant>" + text[end:]
    return re.sub(r"\d+", "<number>", normalized(text))


def validate(row):
    if set(row) != FIELDS or row["schema_version"] != 1:
        raise ValueError("Invalid schema fields/version")
    if not isinstance(row["description"], str) or not 1 <= len(row["description"]) <= 500:
        raise ValueError("Invalid description")
    if row["direction"] not in {"debit", "credit"}:
        raise ValueError("Invalid direction")
    status = row["category_status"]
    if status not in {"in_scope", "ambiguous", "out_of_scope", "insufficient"}:
        raise ValueError("Invalid category status")
    if (row["category"] in LABELS) != (status == "in_scope"):
        raise ValueError("Invalid category label/status")
    if status != "in_scope" and row["category"] is not None:
        raise ValueError("Excluded category must be null")
    for field in ("id", "format_family_id", "provenance", "label_review"):
        if not isinstance(row[field], str) or not row[field]:
            raise ValueError(f"Missing {field}")
    if not isinstance(row["seed"], int):
        raise ValueError("Invalid seed")
    span = row["merchant_span"]
    observed = row["observed_merchant"]
    gold = [row[f] for f in ("merchant_id", "alias_group_id", "alias_id", "merchant_name")]
    if span is None:
        if observed is not None or any(v is not None for v in gold):
            raise ValueError("Unsupported merchant must have null gold")
    else:
        if (
            not isinstance(span, list)
            or len(span) != 2
            or not all(type(x) is int for x in span)
            or not 0 <= span[0] < span[1] <= len(row["description"])
        ):
            raise ValueError("Invalid original-text span")
        if observed != row["description"][span[0] : span[1]]:
            raise ValueError("Merchant span must reproduce observed alias")
        if not all(isinstance(v, str) and v for v in gold):
            raise ValueError("Missing merchant gold")
        if row["alias_group_id"] != row["merchant_id"]:
            raise ValueError("Alias group must link canonical merchant")
    return row


def generated(seed=SEED):
    parts = {key: [] for key in ("train", "unseen_merchants", "unseen_formats", "joint")}
    for ci, (category, nouns) in enumerate(zip(LABELS, NOUNS, strict=True)):
        order = sorted(range(8), key=lambda i: digest(f"{seed}:{category}:{i}".encode()))
        for i, noun in enumerate(nouns):
            name, mid = f"{STEMS[i]} {noun}", f"fictional-{ci:02d}-{i:02d}"
            aliases = (name, name + " Co", f"{STEMS[i]} {noun[: max(3, len(noun) // 2)]}")
            for ai, alias in enumerate(aliases):
                for fi, template in enumerate(FORMATS):
                    rid = f"g-{ci}-{i}-{ai}-{fi}"
                    rng = random.Random(f"{seed}:{rid}")
                    observed = alias.upper() if rng.randrange(2) else alias
                    desc = template.format(alias=observed, number=rng.randrange(1000, 9999))
                    start = desc.index(observed)
                    unseen = i in order[-2:]
                    split = (
                        ("joint" if unseen else "unseen_formats")
                        if fi >= 4
                        else ("unseen_merchants" if unseen else "train")
                    )
                    parts[split].append(
                        validate(
                            {
                                "schema_version": 1,
                                "id": rid,
                                "description": desc,
                                "direction": "debit" if (i + ai + fi) % 2 else "credit",
                                "merchant_id": mid,
                                "alias_group_id": mid,
                                "alias_id": f"{mid}-a{ai}",
                                "format_family_id": f"format-{fi}",
                                "category": category,
                                "category_status": "in_scope",
                                "merchant_name": name,
                                "merchant_span": [start, start + len(observed)],
                                "observed_merchant": observed,
                                "seed": seed,
                                "provenance": "fictional-generator-v1; business noun author intent",
                                "label_review": "generator_intent_not_independently_verified",
                            }
                        )
                    )
    return parts


def overlap(left, right):
    right_grams = [grams(r["description"]) for r in right]
    counts = dict.fromkeys(
        ("raw_pairs", "normalized_pairs", "direction_exact_pairs", "near_pairs_ge_085"), 0
    )
    affected = set()
    for row in left:
        a = grams(row["description"])
        for other, b in zip(right, right_grams, strict=True):
            exact = normalized(row["description"]) == normalized(other["description"])
            counts["raw_pairs"] += row["description"] == other["description"]
            counts["normalized_pairs"] += exact
            counts["direction_exact_pairs"] += exact and row["direction"] == other["direction"]
            close = similarity(a, b) >= 0.85
            counts["near_pairs_ge_085"] += close
            if exact or close:
                affected.add(row["id"])
    for field in ("merchant_id", "alias_group_id", "format_family_id"):
        counts[field + "_intersection"] = sorted(
            {r[field] for r in left if r[field] is not None}
            & {r[field] for r in right if r[field] is not None}
        )
    return {
        **counts,
        "affected_left_ids": sorted(affected),
        "masked_template_intersection": sorted(
            {masked(r) for r in left} & {masked(r) for r in right}
        ),
    }


def support(rows):
    return {
        "rows": len(rows),
        **{
            f: dict(sorted(Counter(str(r[f]) for r in rows).items()))
            for f in (
                "category",
                "category_status",
                "merchant_id",
                "alias_group_id",
                "alias_id",
                "format_family_id",
                "direction",
                "label_review",
            )
        },
    }


def assert_isolation(parts):
    for split in ("unseen_merchants", "unseen_formats", "joint"):
        report = overlap(parts[split], parts["train"])
        if report["affected_left_ids"]:
            raise ValueError(f"Cross-train duplicates: {split}")
        if split != "unseen_formats" and report["merchant_id_intersection"]:
            raise ValueError(f"Merchant leakage: {split}")
        if split != "unseen_merchants" and report["format_family_id_intersection"]:
            raise ValueError(f"Format leakage: {split}")


def build(output, challenge_path, seed=SEED):
    output.mkdir(parents=True, exist_ok=True)
    parts = generated(seed)
    parts["challenge"] = [validate(r) for r in json.loads(challenge_path.read_text())]
    exclusions = {}
    for split in sorted(parts.keys() - {"train"}):
        excluded = overlap(parts[split], parts["train"])["affected_left_ids"]
        exclusions[split] = excluded
        parts[split] = [r for r in parts[split] if r["id"] not in excluded]
    assert_isolation(parts)
    manifests = {}
    for split, rows in parts.items():
        payload = b"".join(
            (json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n").encode() for r in rows
        )
        (output / f"{split}.jsonl").write_bytes(payload)
        manifests[split] = {"sha256": digest(payload), **support(rows)}
    pairwise = {
        f"{a}__{b}": overlap(parts[a], parts[b]) for a, b in itertools.combinations(parts, 2)
    }
    within = {}
    for split, rows in parts.items():
        report = overlap(rows, rows)
        within[split] = {
            k: (report[k] - len(rows)) // 2
            for k in ("raw_pairs", "normalized_pairs", "direction_exact_pairs", "near_pairs_ge_085")
        }
    manifest = {
        "taxonomy": TAXONOMY,
        "seed": seed,
        "splits": manifests,
        "pre_score_excluded_ids": exclusions,
        "cross_partition": pairwise,
        "within_partition_unordered_duplicate_pairs": within,
        "inputs_sha256": {
            "generator": digest(Path(__file__).read_bytes()),
            "challenge": digest(challenge_path.read_bytes()),
        },
    }
    (output / "manifest.json").write_bytes(encoded(manifest))
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = build(args.output, Path(__file__).parents[1] / "challenge.json")
    print(
        json.dumps(
            {
                s: {k: v for k, v in m.items() if k in {"rows", "sha256"}}
                for s, m in manifest["splits"].items()
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
