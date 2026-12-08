import copy
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from ledger_research.data import LABELS, digest, encoded, generated
from ledger_research.phase11_data import (
    CONDITIONS,
    PACKET_CHALLENGE_IDS,
    cue_audit,
    make_rows,
    review_packet,
    tokens,
    validate_pairs,
)
from ledger_research.phase11_metrics import diagnostic_metrics, paired_counts
from ledger_research.phase11_run import verify_artifacts
from ledger_research.run import inputs


def test_seeded_triplets_and_cue_isolation():
    train = generated()["train"]
    rows = make_rows(train)
    assert digest(encoded(rows)) == digest(encoded(make_rows(train)))
    assert digest(encoded(rows)) != digest(encoded(make_rows(train, seed=12)))
    assert len(rows) == 192
    assert len(validate_pairs(rows)) == 64
    assert len({r["merchant_id"] for r in rows}) == 16
    vocabulary = set().union(*(tokens(r["description"]) for r in train))
    for cue in cue_audit(train):
        assert tokens(cue["familiar"]) <= vocabulary
        assert not tokens(cue["novel"]) & vocabulary
    for row in rows:
        assert not tokens(row["merchant_name"]) & vocabulary
    assert not {r["merchant_id"] for r in train} & {r["merchant_id"] for r in rows}
    for condition in CONDITIONS:
        subset = [r for r in rows if r["condition"] == condition]
        assert Counter(r["intended_category"] for r in subset) == dict.fromkeys(LABELS, 8)
        for category in LABELS:
            group = [r for r in subset if r["intended_category"] == category]
            assert Counter(r["format_family_id"] for r in group) == {
                f"format-{i}": 2 for i in range(4)
            }
            assert Counter(r["direction"] for r in group) == {"debit": 4, "credit": 4}
    opaque = [r for r in rows if r["condition"] == "opaque"]
    assert all(r["category"] is None and r["cue_span"] is None for r in opaque)


def test_cue_isolation_fails_before_scoring():
    train = generated()["train"]
    contaminated = [{**r, "description": r["description"] + " cooked supper"} for r in train]
    with pytest.raises(ValueError, match="Novel cue"):
        cue_audit(contaminated)
    missing = [{**r, "description": "fictional token"} for r in train]
    with pytest.raises(ValueError, match="Familiar cue"):
        cue_audit(missing)


@pytest.mark.parametrize(
    "field,value",
    [
        ("direction", "credit"),
        ("merchant_id", "different"),
        ("description", "corrupted wrapper"),
        ("cue_text", "incorrect evidence"),
        ("category", LABELS[1]),
    ],
)
def test_pair_invariants_reject_changed_factors(field, value):
    rows = copy.deepcopy(make_rows(generated()["train"])[:3])
    rows[0][field] = value
    with pytest.raises(ValueError):
        validate_pairs(rows)


def test_missing_pair_or_opaque_gold_is_rejected():
    rows = make_rows(generated()["train"])[:3]
    with pytest.raises(ValueError, match="Incomplete"):
        validate_pairs(rows[:2])
    rows[2]["category"] = LABELS[0]
    rows[2]["category_status"] = "in_scope"
    with pytest.raises(ValueError, match="Opaque"):
        validate_pairs(rows)


def test_packet_is_blind_deterministic_and_key_is_separate():
    rows = make_rows(generated()["train"])
    challenge = json.loads(Path("challenge.json").read_text())
    blind, key, packet = review_packet(rows, challenge)
    assert (blind, key, packet) == review_packet(rows, challenge)
    assert len(blind) == len(key) == 32
    assert {r["item_id"] for r in blind} == {r["item_id"] for r in key}
    assert all(set(r) == {"item_id", "description", "direction"} for r in blind)
    old = [k for k in key if k["source"] == "original_challenge"]
    assert {k["source_id"] for k in old} == set(PACKET_CHALLENGE_IDS)
    assert all(k["review_status"] == "pending" for k in key)
    assert not any(
        secret in packet
        for secret in ("triplet-", "novel_vocabulary", "intended_category", "proposed_category")
    )
    assert "pending independent human labels" in packet
    for row, answer in zip(blind, key, strict=True):
        if answer["category_evidence_span"]:
            a, b = answer["category_evidence_span"]
            assert row["description"][a:b]


def test_model_inputs_exclude_gold_pairing_and_metadata():
    row = make_rows(generated()["train"])[0]
    changed = {
        **row,
        "category": "LEAK",
        "intended_category": "LEAK",
        "cue_span": [0, 1],
        "condition": "opaque",
        "merchant_id": "LEAK",
        "pair_id": "LEAK",
        "provenance": "LEAK",
        "seed": 999,
    }
    assert np.array_equal(inputs([row]), inputs([changed]))
    assert inputs([row]).shape == (1, 2)


def test_hand_calculated_valid_label_and_historical_denominators():
    row = make_rows(generated()["train"])[0]
    # 4 classifiable: correct, wrong valid, null, invalid Other; 3 excluded outcomes.
    rows = [
        {**row, "category": LABELS[0]},
        {**row, "category": LABELS[1]},
        {**row, "category": LABELS[1]},
        {**row, "category": LABELS[0]},
    ]
    rows += [{**row, "category": None, "category_status": "insufficient"}] * 3
    pred = [LABELS[0], LABELS[0], None, "Other", None, LABELS[1], "Other"]
    score = diagnostic_metrics(rows, pred)
    assert score["classifiable_n"] == 4
    assert score["full_set_macro_f1"] == 0.5 / 8
    assert score["valid_label_coverage"] == 0.5
    assert score["accuracy_among_valid_predictions"] == 0.5
    assert score["historical_non_null_metrics"]["coverage"] == 0.75
    assert score["historical_non_null_metrics"]["accepted_accuracy"] == 1 / 3
    assert score["invalid_outputs"] == 2
    assert score["valid_label_rate_all_rows"] == 3 / 7
    assert score["excluded_null_abstention_rate"] == 1 / 3
    assert score["excluded_valid_false_accept_rate"] == 1 / 3
    only_opaque = diagnostic_metrics(rows[4:], [None, None, None])
    assert only_opaque["full_set_macro_f1"] is None
    assert only_opaque["valid_label_coverage"] is None
    assert only_opaque["excluded_null_abstention_rate"] == 1
    assert only_opaque["accuracy_among_valid_predictions"] is None
    with pytest.raises(ValueError):
        diagnostic_metrics(rows, [])


def test_paired_transition_counts():
    rows = make_rows(generated()["train"])[:6]
    correct = rows[0]["category"]
    output = paired_counts(rows, [correct, "Other", None, correct, correct, "Other"])
    assert output["triplets"] == 2
    assert output["transitions"] == {
        "both_correct": 1,
        "familiar_only_correct": 1,
        "novel_only_correct": 0,
        "neither_correct": 0,
        "opaque_abstained": 1,
    }


def test_artifact_whitelist_rejects_unapproved_data_without_reading(tmp_path):
    (tmp_path / "manifest.json").write_text(
        json.dumps({"artifact_sha256": [{"file": "unapproved", "sha256": "x"}]})
    )
    with pytest.raises(ValueError, match="Only frozen"):
        verify_artifacts(tmp_path)


def test_review_evidence_is_literal_original_text_and_pending():
    rows = make_rows(generated()["train"])
    challenge = json.loads(Path("challenge.json").read_text())
    blind, key, _ = review_packet(rows, challenge)
    by_item = {r["item_id"]: r for r in blind}
    for answer in key:
        text = by_item[answer["item_id"]]["description"]
        assert answer["review_status"] == "pending"
        for evidence in answer["proposed_evidence"]:
            a, b = evidence["span"]
            assert text[a:b] == evidence["text"]
