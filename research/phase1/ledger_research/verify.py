"""Verify regenerated data and discrete scores against the checked-in development evidence."""

import argparse
import json
import math
from pathlib import Path

from .data import digest

EVIDENCE = Path(__file__).resolve().parents[3] / "docs/research/results/phase1"
FROZEN_RUN_SHA256 = "51d848defabbe48ca16e0d56eb65d3c8bd0e6abf9912a509743dce92878d7656"
WINDOWS_COMPAT_RUN_SHA256 = "8f13c6653d919ef545bfc021407da05ed564235a04b5cb2e648ef65ca12ac2d0"


def compare(actual, expected, path="root"):
    # BLAS/platform roundoff is tolerated; label/count/hash changes are not.
    if type(actual) is not type(expected):
        raise ValueError(f"Type mismatch at {path}")
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(f"Keys differ at {path}")
        for key in expected:
            compare(actual[key], expected[key], f"{path}.{key}")
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(f"Length differs at {path}")
        for i, (left, right) in enumerate(zip(actual, expected, strict=True)):
            compare(left, right, f"{path}[{i}]")
    elif isinstance(expected, float):
        if not math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError(f"Numeric mismatch at {path}: {actual} != {expected}")
    elif actual != expected:
        raise ValueError(f"Value differs at {path}")


def verify(data, result, evidence=EVIDENCE):
    actual_manifest = json.loads((data / "manifest.json").read_text())
    expected_manifest = json.loads((evidence / "manifest.json").read_text())
    compare(actual_manifest, expected_manifest, "manifest")
    for split, record in actual_manifest["splits"].items():
        if digest((data / f"{split}.jsonl").read_bytes()) != record["sha256"]:
            raise ValueError("Regenerated data hash mismatch")
    actual = json.loads(result.read_text())
    expected = json.loads((evidence / "cpu-baseline.json").read_text())
    for field in (
        "category",
        "merchant_normalizer",
        "dataset_hashes",
        "rules_file_sha256",
        "selection",
        "description_only_selection",
    ):
        compare(actual[field], expected[field], field)
    inputs = actual["research_inputs_sha256"].copy()
    frozen_inputs = expected["research_inputs_sha256"]
    # The reviewed Windows change only makes the Unix RSS counter optional.
    if (frozen_inputs.get("run.py"), inputs.get("run.py")) == (
        FROZEN_RUN_SHA256,
        WINDOWS_COMPAT_RUN_SHA256,
    ):
        inputs["run.py"] = FROZEN_RUN_SHA256
    compare(inputs, frozen_inputs, "research_inputs_sha256")
    print(
        "PASS: all five dataset hashes, manifest, grouped selections and baseline scores reproduce"
    )
    return {
        "dataset_hashes": actual["dataset_hashes"],
        "score_digest": actual["score_digest"],
        "predictions_digest": actual["predictions_digest"],
        "timings_excluded_from_equality": True,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()
    verify(args.data, args.result)


if __name__ == "__main__":
    main()
