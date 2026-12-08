import copy
import csv
import io
import json
import zipfile

import pytest
from ledger_research.data import digest, encoded, generated, normalized

from encoder_pilot.blind_review import (
    FIELDS,
    ROOT,
    RUBRIC,
    SOURCES,
    VERSION,
    bundle,
    make_packet,
    overlay,
    rescore,
    validate_annotations,
    write_new,
)


def csv_text(rows):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue()


def test_deterministic_share_bundle_is_blind_and_matches_checked_in_files():
    shared, key, manifest = make_packet()
    assert (shared, key, manifest) == make_packet()
    inputs = json.loads(shared["inputs.json"])
    assert len(inputs) == len({normalized(r["description"]) for r in inputs}) == 48
    assert all(set(r) == {"id", "description"} for r in inputs)
    assert shared["packet.md"].decode() == RUBRIC + "\n" + "\n".join(
        f"## {r['id']}\n\n{r['description']}\n" for r in inputs
    )
    template = list(csv.DictReader(io.StringIO(shared["annotations.csv"].decode())))
    assert all(not r["category"] and not r["evidence"] and not r["decision"] for r in template)
    data = bundle(shared)
    assert data == bundle(shared)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert set(archive.namelist()) == {
            "packet.md",
            "inputs.json",
            "annotations.csv",
            "instructions.md",
        }
        for name in archive.namelist():
            assert archive.read(name) == shared[name]
    output = ROOT / "docs/research/results/phase1-4"
    assert (output / "review-packet.zip").read_bytes() == data
    for name, payload in shared.items():
        assert (output / "share" / name).read_bytes() == payload
    assert json.loads((output / "coordinator/manifest.json").read_text()) == manifest
    assert json.loads((output / "coordinator/answer-key.json").read_text()) == key
    assert manifest["stratum_support"] == {
        "mixed_cues": 4,
        "opaque": 12,
        "abbreviated": 12,
        "out_of_scope": 4,
        "clear_control": 16,
    }
    assert manifest["merchant_groups"] == 32
    assert manifest["ungrouped_rows"] == 4
    assert sum(r["forced_error_enrichment"] for r in key["items"]) == 2
    assert all(
        r["source"]["description"] == i["description"]
        for r, i in zip(key["items"], inputs, strict=True)
    )
    assert all(not r["source"]["id"].startswith("cal13-") for r in key["items"])
    assert {r["source"]["id"] for r in key["items"]}.isdisjoint(
        r["id"] for r in generated()["train"]
    )


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "duplicate",
        "unknown",
        "invalid_decision",
        "invalid_category",
        "no_evidence",
        "invented_evidence",
        "abstention_category",
        "bad_header",
    ],
)
def test_validator_rejects_invalid_annotations(change):
    inputs = [{"id": "R001", "description": "Fictional Cafe"}]
    rows = [
        {
            "id": "R001",
            "decision": "supported",
            "category": "Food and dining",
            "evidence": "Cafe",
            "comment": "",
        }
    ]
    if change == "missing":
        rows = []
    elif change == "duplicate":
        rows *= 2
    elif change == "unknown":
        rows[0]["id"] = "X"
    elif change == "invalid_decision":
        rows[0]["decision"] = "guess"
    elif change == "invalid_category":
        rows[0]["category"] = "Income"
    elif change == "no_evidence":
        rows[0]["evidence"] = " "
    elif change == "invented_evidence":
        rows[0]["evidence"] = "Restaurant"
    elif change == "abstention_category":
        rows[0]["decision"] = "mixed_cues"
    text = csv_text(rows)
    if change == "bad_header":
        text = text.replace("comment", "prediction", 1)
    with pytest.raises(ValueError):
        validate_annotations(text, inputs)


def test_overlay_hand_counts_and_source_immutability():
    # Synthetic contract fixture, not independent annotations or benchmark evidence.
    inputs = [
        {"id": f"R{i:03d}", "description": t}
        for i, t in enumerate(["Fictional Shop", "Fictional Mixed", "Fictional Opaque"], 1)
    ]
    entries = [
        {
            "id": "R001",
            "decision": "supported",
            "category": "Shopping",
            "evidence": "Shop",
            "comment": "synthetic test only",
        },
        {"id": "R002", "decision": "mixed_cues", "category": "", "evidence": "", "comment": ""},
        {
            "id": "R003",
            "decision": "insufficient_evidence",
            "category": "",
            "evidence": "",
            "comment": "",
        },
    ]
    key = {
        "version": VERSION,
        "items": [
            {
                "id": r["id"],
                "source": {"category_status": "in_scope", "category": "Food and dining"},
                "predictions": {"qwen": p, "minilm_raw": p, "minilm_policy": None},
            }
            for r, p in zip(inputs, ["Food and dining", "Shopping", None], strict=True)
        ],
    }
    before = copy.deepcopy(key)
    hashes = {p: digest((ROOT / p).read_bytes()) for p in SOURCES}
    review = overlay(csv_text(entries), inputs, "synthetic-test-only", "2026-12-08", True)
    result = rescore(review, inputs, key)
    assert key == before
    assert hashes == {p: digest((ROOT / p).read_bytes()) for p in SOURCES}
    assert result["agreement_n"] == 0
    arm = result["models"]["qwen"]
    assert (
        arm["wrong_categories"] == arm["unsupported_guesses"] == arm["reasonable_abstentions"] == 1
    )
    assert arm["metrics"]["all_accepted_accuracy"] == 0
    policy = result["models"]["minilm_policy"]
    assert policy["reasonable_abstentions"] == 2
    assert policy["missed_classifiable_abstentions"] == 1
    assert policy["metrics"]["all_accepted_accuracy"] is None
    assert review["annotations_sha256"] == digest(encoded(entries))
    for field, value in [
        ("version", "wrong"),
        ("inputs_sha256", "wrong"),
        ("human_blind_attestation", False),
    ]:
        changed = {**review, field: value}
        with pytest.raises(ValueError):
            rescore(changed, inputs, key)
    changed = copy.deepcopy(review)
    changed["annotations"][0]["comment"] = "edited after ingestion"
    with pytest.raises(ValueError, match="changed after ingestion"):
        rescore(changed, inputs, key)
    with pytest.raises(ValueError, match="attestation"):
        overlay(csv_text(entries), inputs, "test", "2026-12-08", False)


def test_outputs_cannot_overwrite_existing_files(tmp_path):
    path = tmp_path / "historical.json"
    write_new(path, b"original")
    with pytest.raises(FileExistsError):
        write_new(path, b"replacement")
    assert path.read_bytes() == b"original"


def test_unicode_csv_evidence_and_changed_input_are_validated():
    inputs = [{"id": "R001", "description": 'Fictional Café, "branch"\nprepared coffee'}]
    text = csv_text(
        [
            {
                "id": "R001",
                "decision": "supported",
                "category": "Food and dining",
                "evidence": 'Café, "branch"',
                "comment": "synthetic fixture only",
            }
        ]
    )
    review = overlay(text, inputs, "synthetic-test", "2026-12-08", True)
    assert review["annotations"][0]["evidence"] == 'Café, "branch"'
    with pytest.raises(ValueError):
        overlay(text, inputs, "test", "not-a-date", True)
    with pytest.raises(ValueError):
        overlay(text, inputs, " ", "2026-12-08", True)
