import copy
import json
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import f1_score

from ledger_research.data import (
    LABELS,
    assert_isolation,
    build,
    digest,
    encoded,
    generated,
    grams,
    normalized,
    overlap,
    similarity,
    validate,
)
from ledger_research.metrics import category_metrics, merchant_metrics
from ledger_research.run import inputs, pipeline, select, threshold_predictions


def test_seeded_generation_and_all_class_family_support():
    parts = generated()
    assert digest(encoded(parts)) == digest(encoded(generated()))
    assert digest(encoded(parts)) != digest(encoded(generated(101)))
    assert {key: len(rows) for key, rows in parts.items()} == {
        "train": 576,
        "unseen_merchants": 192,
        "unseen_formats": 288,
        "joint": 96,
    }
    for rows in parts.values():
        assert {r["category"] for r in rows} == set(LABELS)
        for family in {r["format_family_id"] for r in rows}:
            assert {r["category"] for r in rows if r["format_family_id"] == family} == set(LABELS)
        for category in LABELS:
            subset = [r for r in rows if r["category"] == category]
            assert sum(r["direction"] == "credit" for r in subset) == len(subset) // 2
    assert_isolation(parts)


def test_group_isolation_fails_on_merchant_and_format_leaks():
    parts = generated()
    # Distinct descriptors avoid triggering the duplicate guard first.
    merchant_leak = copy.deepcopy(parts)
    merchant_leak["joint"][0]["merchant_id"] = parts["train"][0]["merchant_id"]
    with pytest.raises(ValueError, match="Merchant leakage"):
        assert_isolation(merchant_leak)
    family_leak = copy.deepcopy(parts)
    family_leak["joint"][0]["format_family_id"] = "format-0"
    with pytest.raises(ValueError, match="Format leakage"):
        assert_isolation(family_leak)


def test_normalized_exact_and_near_duplicate_detection():
    row = generated()["train"][0]
    case_variant = {**row, "id": "case", "description": "  " + row["description"].lower() + " "}
    report = overlap([case_variant], [row])
    assert report["raw_pairs"] == 0
    assert report["normalized_pairs"] == report["near_pairs_ge_085"] == 1
    assert report["affected_left_ids"] == ["case"]
    assert normalized("Cafe\u0301  SHOP") == normalized("CAFÉ SHOP")
    a = "Fictional merchant descriptor with a long unchanged business name 1234"
    b = a[:-1] + "5"
    assert similarity(grams(a), grams(b)) >= 0.85
    assert (
        overlap([{**row, "description": a}], [{**row, "description": b}])["near_pairs_ge_085"] == 1
    )


@pytest.mark.parametrize(
    "change",
    [
        {"category": "Income"},
        {"amount": 100},
        {"direction": "negative"},
        {"merchant_span": [-1, 4]},
        {"observed_merchant": "wrong"},
        {"merchant_span": [0, 10000]},
        {"category_status": "ambiguous"},
        {"alias_group_id": "wrong-group"},
        {"merchant_span": None},
        {"description": ""},
    ],
)
def test_schema_rejects_invalid_gold_or_forbidden_inputs(change):
    with pytest.raises(ValueError):
        validate({**generated()["train"][0], **change})


def test_challenge_labels_are_unadjudicated_and_original_spans_preserved():
    rows = json.loads(Path("challenge.json").read_text())
    for row in rows:
        validate(row)
        assert row["label_review"] == "needs_independent_human_review"
    accented = rows[0]
    start, end = accented["merchant_span"]
    assert accented["description"][start:end] == "Marigold Café"
    assert sum(r["category"] is None for r in rows) == 12
    unsupported = [r for r in rows if r["category_status"] == "insufficient"]
    assert all(r["merchant_name"] is None for r in unsupported)


def test_hand_calculated_metrics_keep_invalid_and_abstained_misses():
    row = generated()["train"][0]
    rows = [{**row, "category": c} for c in [LABELS[0], LABELS[1], LABELS[1], LABELS[0]]]
    rows += [{**row, "category": None, "category_status": "out_of_scope"}] * 2
    score = category_metrics(rows, [LABELS[0], LABELS[0], None, "Other", LABELS[0], None])
    assert score["macro_f1"] == 0.5 / 8
    assert score["accuracy"] == 0.25
    assert score["coverage"] == 0.75
    assert score["accepted_accuracy"] == 1 / 3
    assert score["per_category"][LABELS[0]]["precision"] == 0.5
    assert score["per_category"][LABELS[0]]["recall"] == 0.5
    assert score["excluded_false_accept_rate"] == 0.5
    assert score["invalid_taxonomy_outputs"] == 1
    expected = f1_score(
        [r["category"] for r in rows[:4]],
        [LABELS[0], LABELS[0], "<null>", "Other"],
        labels=list(LABELS),
        average="macro",
        zero_division=0,
    )
    assert score["macro_f1"] == expected
    with pytest.raises(ValueError):
        category_metrics(rows, [])


def test_merchant_gold_denominator_and_unsupported_spans():
    row = generated()["train"][0]
    no_gold = {**row, "merchant_name": None}
    score = merchant_metrics([row, no_gold], [row["merchant_name"], "invented"], set(), {})
    assert score["gold_supported_n"] == 1
    assert score["unsupported_gold_n"] == 1
    assert score["canonical_name_accuracy"] == 1
    assert score["span_exact"] is None


def test_predictor_allowlist_and_training_only_vocabulary():
    row = generated()["train"][0]
    modified = {**row, "category": "SECRET_LABEL", "merchant_name": "SECRET_NAME", "notes": "x"}
    assert np.array_equal(inputs([row]), inputs([modified]))
    model = pipeline(1, 17).fit(
        inputs(generated()["train"]), [r["category"] for r in generated()["train"]]
    )
    vocab_before = dict(model["features"].named_transformers_["word"].vocabulary_)
    model.predict(inputs([{**row, "description": "zzzzunseendevelopmenttoken"}]))
    assert model["features"].named_transformers_["word"].vocabulary_ == vocab_before
    assert "zzzzunseendevelopmenttoken" not in vocab_before
    assert threshold_predictions(np.array([[0.4, 0.6]]), ["a", "b"], 0.7) == [None]


def test_grouped_selection_folds_exclude_all_aliases():
    train = generated()["train"]
    _, choice = select(train, 17)
    by_id = {r["id"]: r for r in train}
    for fold in choice["folds"]:
        fit = {by_id[i]["alias_group_id"] for i in fold["fit_ids"]}
        val = {by_id[i]["alias_group_id"] for i in fold["validation_ids"]}
        assert not fit & val
    assert choice["threshold"] in [
        0.5,
        0.55,
        0.6,
        0.65,
        0.7,
        0.75,
        0.8,
        0.85,
        0.9,
        0.95,
        0.99,
        1.01,
    ]


def test_manifest_hashes_reproduce(tmp_path):
    manifest = build(tmp_path, Path("challenge.json"))
    for split, record in manifest["splits"].items():
        payload = (tmp_path / f"{split}.jsonl").read_bytes()
        assert digest(payload) == record["sha256"]
        assert len(payload.splitlines()) == record["rows"]
    assert all(not ids for ids in manifest["pre_score_excluded_ids"].values())


def test_reproduction_comparison_rejects_metric_or_schema_drift():
    from ledger_research.verify import compare

    compare({"f1": 0.3, "n": 4}, {"f1": 0.3 + 1e-13, "n": 4})
    with pytest.raises(ValueError):
        compare({"f1": 0.3, "n": 4}, {"f1": 0.4, "n": 4})
    with pytest.raises(ValueError):
        compare({"f1": 0.3}, {"f1": 0.3, "n": 4})


def test_runner_rejects_unapproved_split_before_opening_its_rows(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from ledger_research import run

    monkeypatch.setattr(run.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout="0.1"))
    (tmp_path / "manifest.json").write_text(json.dumps({"splits": {"unapproved": {}}}))
    with pytest.raises(ValueError, match="five frozen"):
        run.run(tmp_path, tmp_path / "result.json")
    assert not (tmp_path / "result.json").exists()
