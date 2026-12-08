"""Local real-model reproduction comparison; CI only checks structure, never inference."""

import argparse
import json
from pathlib import Path

from ledger_research.verify import compare

ROOT = Path(__file__).resolve().parents[3]


def verify(path, expected=None):
    expected = expected or ROOT / "docs/research/results/phase1-2/results.json"
    actual = json.loads(path.read_text())
    target = json.loads(expected.read_text())
    for field in (
        "model_manifest",
        "selection",
        "categories",
        "paired_comparisons",
        "predictions",
        "tfidf_frozen_description_only_selection",
        "matched_diagnostic_triplets",
        "encoder_verification",
        "data_hashes",
        "diagnostic_sha256",
        "source_sha256",
    ):
        compare(actual[field], target[field], field)
    print(
        "PASS: local selections, scores, paired predictions and frozen encoder state reproduce"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()
    verify(args.result)


if __name__ == "__main__":
    main()
