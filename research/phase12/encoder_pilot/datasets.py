"""Checksum-checked benchmark access with an explicit train-before-evaluation gate."""

import json
from pathlib import Path

from ledger_research.data import digest, validate
from ledger_research.phase11_run import verify_artifacts

ROOT = Path(__file__).resolve().parents[3]


class FrozenDataset:
    def __init__(self, original):
        self.original = original
        self.manifest = json.loads((original / "manifest.json").read_text())
        expected = json.loads((ROOT / "docs/research/results/phase1/manifest.json").read_text())
        if self.manifest != expected:
            raise ValueError("Only the frozen original train/development manifest is allowed")
        self.selected = False

    def read(self, split):
        if split not in {"train", "challenge", "joint", "unseen_formats", "unseen_merchants"}:
            raise ValueError("Unapproved split")
        if split != "train" and not self.selected:
            raise ValueError("Development access is blocked until training selection is frozen")
        payload = (self.original / f"{split}.jsonl").read_bytes()
        if digest(payload) != self.manifest["splits"][split]["sha256"]:
            raise ValueError("Frozen dataset hash mismatch")
        return [validate(json.loads(line)) for line in payload.splitlines()]

    def freeze_selection(self, selection):
        if selection["training_rows"] != 576 or selection["training_merchants"] != 48:
            raise ValueError("Selection must use the original training partition")
        self.selected = True

    def evaluation(self):
        if not self.selected:
            raise ValueError("Development access is blocked until training selection is frozen")
        original = {s: self.read(s) for s in self.manifest["splits"] if s != "train"}
        supplemental, _ = verify_artifacts(ROOT / "docs/research/results/phase1-1")
        return original, supplemental
