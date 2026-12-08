import numpy as np
import pytest
from ledger_research.data import LABELS, generated
from ledger_research.phase11_data import make_rows

from encoder_pilot.calibration import generate_calibration, policy_metrics, select_calibration
from encoder_pilot.wrapper import preprocess


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("SQ *Fictional Cafe #1234 CA", "Fictional Cafe"),
        ("TST-Fictional Dental #6789 TX", "Fictional Dental"),
        ("PAYPAL *Route 1234 ONLINE", "Route 1234 ONLINE"),
        ("POS Route 1234 NY", "POS Route 1234 NY"),
        ("CARD PURCHASE | Cafe | REF 1234", "CARD PURCHASE | Cafe | REF 1234"),
        ("SQ *Cafe", "SQ *Cafe"),
        ("SQ * #1234 CA", "SQ * #1234 CA"),
        ("SQ *TST-Cafe #1234 CA", "SQ *TST-Cafe #1234 CA"),
        ("SQ *Cafe #1234 CA extra", "SQ *Cafe #1234 CA extra"),
    ],
)
def test_safe_preprocessing(raw, expected):
    assert preprocess(raw) == expected


def test_calibration_isolation_and_seeded_hash():
    parts = generated()
    parts["diagnostic"] = make_rows(parts["train"])
    rows, manifest = generate_calibration(parts)
    assert (rows, manifest) == generate_calibration(parts)
    assert len(rows) == 128 and manifest["merchants"] == 32
    assert manifest["status_support"] == {"in_scope": 64, "insufficient": 32, "ambiguous": 32}
    assert all(v == 8 for v in manifest["class_support"].values())
    assert not {r["merchant_id"] for r in rows} & {
        r["merchant_id"] for rs in parts.values() for r in rs
    }
    assert all(not a["affected_left_ids"] for a in manifest["overlap"].values())
    for r in parts["diagnostic"]:
        if r["cue_span"]:
            a, b = r["cue_span"]
            assert r["description"][a:b] in preprocess(r["description"])


def test_excluded_false_accepts_are_errors_in_calibration_gate():
    rows = [{"category": LABELS[0], "category_status": "in_scope"}] * 8 + [
        {"category": None, "category_status": "ambiguous"}
    ] * 2
    p = np.zeros((10, 8))
    p[:, 0] = 0.9
    result = select_calibration(rows, p, np.array(LABELS))
    assert not result["qualified"] and result["threshold"] == 1.01
    metric = policy_metrics(rows, [LABELS[0]] * 10)
    assert metric["accuracy_among_valid_predictions"] == 1
    assert metric["all_accepted_accuracy"] == 0.8
    p[8:] = 0.125
    result = select_calibration(rows, p, np.array(LABELS))
    assert result["qualified"] and result["threshold"] == 0.2
