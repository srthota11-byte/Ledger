import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest
from ledger_research.data import LABELS, generated

from encoder_pilot.datasets import FrozenDataset
from encoder_pilot.evaluation import paired, score
from encoder_pilot.head import TextClassifier, choose_threshold, descriptions, fit_head
from encoder_pilot.run import fit_before_evaluation, timing
from encoder_pilot.snapshot import ROOT, outside_checkout, verify_snapshot


class FakeEncoder:
    def __init__(self):
        self.seen = []

    def encode(self, texts, batch_size=32):
        assert all(isinstance(t, str) for t in texts)
        self.seen.extend(texts)
        values = []
        for text in texts:
            rng = np.random.default_rng(int(hashlib.sha256(text.encode()).hexdigest()[:8], 16))
            values.append(rng.standard_normal(384))
        return np.array(values)


def test_selection_only_encodes_original_training_and_is_grouped():
    train = generated()["train"]
    encoder = FakeEncoder()
    head, selection, _ = fit_head(train, encoder)
    assert encoder.seen == [r["description"] for r in train]
    assert head.coef_.shape == (8, 384)
    assert selection["training_rows"] == 576
    for fold in selection["folds"]:
        assert not set(fold["fit_merchants"]) & set(fold["validation_merchants"])
        assert not set(fold["fit_ids"]) & set(fold["validation_ids"])
    with pytest.raises(ValueError, match="576"):
        fit_head(train[:10], encoder)


def test_development_access_cannot_precede_selection(tmp_path):
    data = FrozenDataset.__new__(FrozenDataset)
    data.selected = False
    with pytest.raises(ValueError, match="blocked"):
        data.evaluation()
    data.original = tmp_path
    with pytest.raises(ValueError, match="blocked"):
        data.read("joint")
    with pytest.raises(ValueError, match="Unapproved"):
        data.read("unapproved")
    with pytest.raises(ValueError, match="576|original"):
        data.freeze_selection({"training_rows": 575, "training_merchants": 48})


def test_orchestration_freezes_after_training_only(monkeypatch):
    from encoder_pilot import run

    events = []
    train = [{"description": "training-only"}]

    class Data:
        def read(self, split):
            assert split == "train"
            events.append("train")
            return train

        def freeze_selection(self, selection):
            events.append("freeze")

    def fit(rows, encoder):
        assert rows == train
        events.append("fit")
        return "head", {"threshold": 1.01}, {}

    monkeypatch.setattr(run, "fit_head", fit)
    fit_before_evaluation(Data(), None)
    assert events == ["train", "fit", "freeze"]


def test_gate_requires_both_precision_and_coverage():
    rows = [{"category": LABELS[0], "category_status": "in_scope"}] * 10
    classes = np.array(LABELS)
    good = np.zeros((10, 8))
    good[:, 0] = 0.99
    threshold, _ = choose_threshold(rows, good, classes)
    assert threshold == 0.5
    low_coverage = good.copy()
    low_coverage[2:] = 0.125
    threshold, grid = choose_threshold(rows, low_coverage, classes)
    assert threshold == 1.01
    assert grid[0]["valid_accepted_accuracy"] == 1
    assert grid[0]["coverage"] == 0.2
    wrong = np.zeros((10, 8))
    wrong[:, 1] = 0.99
    assert choose_threshold(rows, wrong, classes)[0] == 1.01


def test_input_allowlist_and_uncached_text_prediction():
    class Head:
        classes_ = np.array(LABELS)

        def predict_proba(self, features):
            result = np.zeros((len(features), 8))
            result[:, 0] = 1
            return result

    encoder = FakeEncoder()
    classifier = TextClassifier(encoder, Head(), 1.01)
    row = {
        "description": "Fictional text",
        "direction": "credit",
        "category": LABELS[4],
        "notes": "excluded",
        "merchant_id": "excluded",
    }
    assert classifier.predict([row]) == [None]
    changed = {**row, "direction": "debit", "category": LABELS[1]}
    classifier.predict([changed])
    assert encoder.seen == ["Fictional text", "Fictional text"]
    assert descriptions([row]) == descriptions([changed])
    with pytest.raises(ValueError):
        descriptions([{**row, "description": ""}])


def test_metrics_and_paired_exact_counts():
    rows = [
        {
            "id": str(i),
            "description": "fictional",
            "category": c,
            "category_status": "in_scope" if c else "insufficient",
        }
        for i, c in enumerate([LABELS[0], LABELS[1], None])
    ]
    a, b = [LABELS[0], None, LABELS[0]], ["Other", LABELS[1], None]
    result = score(rows, a)
    assert result["valid_label_coverage"] == 0.5
    assert result["accuracy_among_valid_predictions"] == 1
    assert result["full_set_macro_f1"] == 1 / 8
    assert result["excluded_valid_false_accept_rate"] == 1
    comparison = paired(rows, a, b)["counts"]
    assert comparison["encoder_only_correct"] == 1
    assert comparison["tfidf_only_correct"] == 1
    assert comparison["excluded_tfidf_only_abstain"] == 1
    with pytest.raises(ValueError):
        paired(rows, a, b[:1])


def test_snapshot_hashes_and_external_location(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        outside_checkout(ROOT / "model")
    (tmp_path / "test.txt").write_bytes(b"frozen")
    manifest = {
        "files": [{"file": "test.txt", "bytes": 6, "sha256": hashlib.sha256(b"frozen").hexdigest()}]
    }
    verify_snapshot(tmp_path, manifest)
    (tmp_path / "test.txt").write_bytes(b"mutate")
    with pytest.raises(ValueError, match="checksum"):
        verify_snapshot(tmp_path, manifest)


def test_loading_is_lazy_and_download_only_explicit():
    # Importing and testing the pilot does not import the optional model libraries.
    assert "sentence_transformers" not in sys.modules
    assert "torch" not in sys.modules
    source = (Path(__file__).parents[1] / "encoder_pilot/snapshot.py").read_text()
    assert "local_files_only=True" in source
    assert "trust_remote_code=False" in source
    assert '"use_safetensors": True' in source


def test_timing_calls_predict_on_raw_rows_for_every_sample():
    rows = [{"description": "raw"}] * 100
    seen = []
    timing(lambda rs: seen.extend(rs), rows)
    assert len(seen) == 310  # 10 warm-ups + 100 rows × 3 passes


def test_local_loader_contract_with_fake_optional_libraries(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from encoder_pilot import snapshot

    calls = {}

    class Normalize:
        pass

    class Model:
        max_seq_length = 256

        def float(self):
            return self

        def eval(self):
            return self

        def requires_grad_(self, flag):
            calls["trainable"] = flag

        def __getitem__(self, i):
            return (
                SimpleNamespace(pooling_mode_mean_tokens=True, pooling_mode_cls_token=False)
                if i == 1
                else Normalize()
            )

    def construct(path, **kwargs):
        calls["load"] = kwargs
        return Model()

    torch = SimpleNamespace(
        set_num_threads=lambda n: calls.update(threads=n), get_num_interop_threads=lambda: 1
    )
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(
        sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=construct)
    )
    monkeypatch.setattr(snapshot, "verify_snapshot", lambda path: {})
    snapshot.FrozenEncoder(tmp_path)
    assert calls["load"]["local_files_only"] is True
    assert calls["load"]["trust_remote_code"] is False
    assert calls["load"]["model_kwargs"] == {"use_safetensors": True}
    assert calls["load"]["device"] == "cpu"
    assert calls["trainable"] is False
    assert calls["threads"] == 4
