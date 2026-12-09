"""Native Windows execution guard for Phase 1.5."""

import ctypes
import hashlib
import os
import subprocess
import threading
from ctypes import wintypes
from pathlib import Path

GIB = 1024**3
BINARY_SHA256 = "d571e4cf0ad4456fccd33d5b985b6d63ba5669c6e5a812391704083952aae3d5"
RELEASE_SHA256 = "535193f38f3344e5b08f5d1c171c31ce11aa17f0124ff69ae26d8ec7fe06fa62"
POLICY = Path("docs/research/PHASE1-5-RTX3060-POLICY.md")


def runtime_files():
    root = Path(os.environ["LOCALAPPDATA"]) / "LedgerPhase15RTX3060"
    with (root / "ollama.exe").open("rb") as stream:
        binary_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    if binary_hash != BINARY_SHA256:
        raise ValueError("Windows Ollama binary changed")
    return root / "models", binary_hash


class PerformanceInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        *[
            (field, ctypes.c_size_t)
            for field in (
                "commit_total",
                "commit_limit",
                "commit_peak",
                "physical_total",
                "physical_available",
                "system_cache",
                "kernel_total",
                "kernel_paged",
                "kernel_nonpaged",
                "page_size",
            )
        ],
        ("handles", wintypes.DWORD),
        ("processes", wintypes.DWORD),
        ("threads", wintypes.DWORD),
    ]


def memory_sample():
    info = PerformanceInfo()
    info.cb = ctypes.sizeof(info)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    if not psapi.GetPerformanceInfo(ctypes.byref(info), info.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    query = "name,driver_version,driver_model.current,memory.total,memory.used,memory.free"
    raw = subprocess.check_output(
        ["nvidia-smi", "-i", "0", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
        text=True,
        timeout=3,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    name, driver, driver_model, total, used, free = raw.strip().split(", ")
    if name != "NVIDIA GeForce RTX 3060" or int(total) != 12288:
        raise ValueError("Expected RTX 3060 with 12 GiB unavailable")
    return {
        "host_total_bytes": info.physical_total * info.page_size,
        "host_available_bytes": info.physical_available * info.page_size,
        "host_commit_bytes": info.commit_total * info.page_size,
        "host_commit_limit_bytes": info.commit_limit * info.page_size,
        "gpu": name,
        "driver": driver,
        "driver_model": driver_model,
        "gpu_total_mib": int(total),
        "gpu_used_mib": int(used),
        "gpu_free_mib": int(free),
    }


def pressure(sample):
    if sample["host_available_bytes"] < 4 * GIB:
        return "available host RAM below 4 GiB"
    if sample["host_commit_limit_bytes"] - sample["host_commit_bytes"] < 4 * GIB:
        return "host commit headroom below 4 GiB"
    if sample["gpu_free_mib"] < 1024:
        return "free dedicated GPU memory below 1 GiB"
    return None


class WindowsMonitor:
    def __init__(self):
        self.baseline = None
        self.samples = []
        self.offload = []
        self.event = threading.Event()
        self.reason = None

    def sample(self):
        try:
            sample = memory_sample()
            self.samples.append(sample)
            return sample
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            self.reason = self.reason or f"Windows memory sampler {type(exc).__name__}"
            return None

    def start(self):
        self.baseline = self.sample()
        if self.baseline is not None:
            self.reason = pressure(self.baseline)

        def loop():
            previous = None
            count = 0
            while not self.event.wait(1) and self.reason is None:
                sample = self.sample()
                if sample is None:
                    break
                current = pressure(sample)
                count = count + 1 if current and previous == current else int(bool(current))
                previous = current
                if count >= 3:
                    self.reason = self.reason or current

        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()

    def check_offload(self, models, model, digest, stage):
        sample = self.sample()
        if sample is None:
            return
        match = [x for x in models if x["name"] == model and x["digest"] == digest]
        growth = sample["gpu_used_mib"] - self.baseline["gpu_used_mib"]
        if len(models) != 1 or len(match) != 1 or match[0]["size_vram"] <= 0 or growth < 1024:
            self.reason = self.reason or "RTX 3060 model offload could not be verified"
            return
        self.offload.append(
            {
                "stage": stage,
                "size_bytes": match[0]["size"],
                "size_vram_bytes": match[0]["size_vram"],
                "context_length": match[0].get("context_length"),
                "gpu_used_growth_mib": growth,
            }
        )

    def finish(self):
        self.event.set()
        self.thread.join(timeout=4)
        self.sample()
        return {
            "baseline": self.baseline,
            "samples": self.samples,
            "offload": self.offload,
            "stop_reason": self.reason,
            "max_gpu_used_mib": max((s["gpu_used_mib"] for s in self.samples), default=None),
            "min_gpu_free_mib": min((s["gpu_free_mib"] for s in self.samples), default=None),
            "min_host_available_bytes": min(
                (s["host_available_bytes"] for s in self.samples), default=None
            ),
            "min_host_commit_headroom_bytes": min(
                (s["host_commit_limit_bytes"] - s["host_commit_bytes"] for s in self.samples),
                default=None,
            ),
            "max_ollama_vram_bytes": max(
                (s["size_vram_bytes"] for s in self.offload), default=None
            ),
        }
