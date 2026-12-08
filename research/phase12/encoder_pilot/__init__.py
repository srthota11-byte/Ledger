"""Offline head-only pilot. Reuse unchanged benchmark scoring, never app startup."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/phase1"))
