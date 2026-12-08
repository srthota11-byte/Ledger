"""Compare reproducible wrapper/calibration scores without loading any model."""

import argparse
import json
from pathlib import Path

from ledger_research.verify import compare

from .datasets import ROOT


def verify(path):
    actual = json.loads(path.read_text())
    expected = json.loads((ROOT / "docs/research/results/phase1-3/results.json").read_text())
    for field in [
        "variants",
        "predictions",
        "paired",
        "calibration_manifest",
        "encoder_state_unchanged",
        "scores_sha256",
    ]:
        compare(actual[field], expected[field], field)
    for variant in actual["selections"]:
        for field in ["training", "calibration"]:
            compare(
                actual["selections"][variant][field], expected["selections"][variant][field], field
            )
    print("PASS: wrapper predictions, calibration-only selections and all metrics reproduce")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--result", type=Path, required=True)
    a = p.parse_args()
    verify(a.result)
