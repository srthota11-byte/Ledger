"""Explicit pinned download, then strictly local safetensors-only CPU loading."""

import argparse
import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = Path(__file__).parents[1] / "model-manifest.json"


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def outside_checkout(path):
    path = path.resolve()
    if path.is_relative_to(ROOT):
        raise ValueError("Model weights must be outside the checkout")
    return path


def verify_snapshot(path, manifest=None):
    path = outside_checkout(path)
    manifest = manifest or json.loads(MANIFEST.read_text())
    for item in manifest["files"]:
        file = path / item["file"]
        if not file.is_file() or file.stat().st_size != item["bytes"]:
            raise ValueError(f"Missing/wrong-size pinned model file: {item['file']}")
        if sha256(file) != item["sha256"]:
            raise ValueError(f"Model checksum mismatch: {item['file']}")
    return manifest


def download(path):
    path = outside_checkout(path)
    manifest = json.loads(MANIFEST.read_text())
    for item in manifest["files"]:
        file = path / item["file"]
        if (
            file.is_file()
            and file.stat().st_size == item["bytes"]
            and sha256(file) == item["sha256"]
        ):
            continue
        file.parent.mkdir(parents=True, exist_ok=True)
        url = (
            f"https://huggingface.co/{manifest['model_id']}/resolve/"
            f"{manifest['revision']}/{item['file']}"
        )
        temporary = file.with_suffix(file.suffix + ".partial")
        with urllib.request.urlopen(url, timeout=120) as source, temporary.open("wb") as dest:
            while chunk := source.read(1024 * 1024):
                dest.write(chunk)
        if temporary.stat().st_size != item["bytes"] or sha256(temporary) != item["sha256"]:
            temporary.unlink()
            raise ValueError(f"Downloaded checksum mismatch: {item['file']}")
        temporary.replace(file)
    (path / "2_Normalize").mkdir(exist_ok=True)
    verify_snapshot(path)
    print("Pinned model files downloaded and verified; no inference performed")


class FrozenEncoder:
    """No downloads, gradients, MPS/CUDA, or dataset-dependent transforms."""

    def __init__(self, path):
        start = time.perf_counter()
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        self.manifest = verify_snapshot(path)
        import torch
        from sentence_transformers import SentenceTransformer

        self.torch = torch
        torch.set_num_threads(4)
        if torch.get_num_interop_threads() != 1:
            torch.set_num_interop_threads(1)
        self.model = SentenceTransformer(
            str(path.resolve()),
            device="cpu",
            trust_remote_code=False,
            local_files_only=True,
            model_kwargs={"use_safetensors": True},
            tokenizer_kwargs={"use_fast": True},
        )
        self.model.float().eval()
        self.model.requires_grad_(False)
        if self.model.max_seq_length != 256:
            raise ValueError("Unexpected tokenizer truncation limit")
        if not self.model[1].pooling_mode_mean_tokens or self.model[1].pooling_mode_cls_token:
            raise ValueError("Unexpected pooling mode")
        if type(self.model[2]).__name__ != "Normalize":
            raise ValueError("Expected normalized mean pooling")
        self.cold_local_load_seconds = time.perf_counter() - start

    def encode(self, texts, batch_size=32):
        with self.torch.inference_mode():
            return self.model.encode(
                texts,
                batch_size=batch_size,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
                device="cpu",
            )

    def state_hash(self):
        h = hashlib.sha256()
        for name, value in sorted(self.model.state_dict().items()):
            h.update(name.encode())
            h.update(value.detach().cpu().numpy().tobytes())
        return h.hexdigest()

    def inspection(self, texts):
        lengths = [len(self.model.tokenizer(t, truncation=False)["input_ids"]) for t in texts]
        return {
            "tokenizer": type(self.model.tokenizer).__name__,
            "lower_case": self.model.tokenizer.do_lower_case,
            "max_sequence_length": self.model.max_seq_length,
            "max_observed_tokens_before_truncation": max(lengths),
            "truncated_rows": sum(n > 256 for n in lengths),
            "parameters_requiring_grad": sum(
                p.numel() for p in self.model.parameters() if p.requires_grad
            ),
            "device": str(next(self.model.parameters()).device),
            "dtype": str(next(self.model.parameters()).dtype),
            "intra_op_threads": self.torch.get_num_threads(),
            "inter_op_threads": self.torch.get_num_interop_threads(),
            "tokenizer_parallelism": False,
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    download(args.destination)


if __name__ == "__main__":
    main()
