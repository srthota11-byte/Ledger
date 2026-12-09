# Phase 1.5 RTX 3060 execution policy

Frozen before the first model load on this host. The [experiment plan](PHASE1-5-PLAN.md) and both frozen 48-row partitions govern the comparison. The base is 1cea7ae692e8566469cb0d1b42973ae43574b979. The Windows adaptation changes execution and provenance. Prompt text, schemas, warm-up order, decoding, row order, scorer, and the 95% all-suggestion precision and 80% classifiable coverage gate retain their frozen definitions. The final holdout is sealed. Calibration is a fixed diagnostic, followed once by comparison if calibration returns every response without a stop, regardless of quality. Both invocations use distinct, fresh directories.

## Runtime and isolation

- Use native 64-bit Windows 11 Home, build 26300, with NVIDIA driver 616.92 (WDDM). The driver reports CUDA 13.4 and an RTX 3060 with 12,288 MiB of dedicated VRAM at GPU index 0.
- Use the [official Ollama 0.34.4 Windows AMD64 ZIP](https://github.com/ollama/ollama/releases/tag/v0.34.4), verified with the release asset SHA-256 before extraction. The Windows executable has a different SHA-256 from the Mac binary and is pinned independently in the guard. The already installed 0.40.19 serves no experiment requests.
- Unpack to `%LOCALAPPDATA%\LedgerPhase15RTX3060`. Start that executable with `OLLAMA_HOST=127.0.0.1:11439`, `OLLAMA_MODELS=%LOCALAPPDATA%\LedgerPhase15RTX3060\models`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_CONTEXT_LENGTH=2048`, and `OLLAMA_NO_CLOUD=true`. Keep unrelated model workloads idle. The runner issues one blocking request at a time.
- Admit only `qwen3.5:9b-q4_K_M` at manifest digest `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`. Before pulling the tag, check the registry manifest bytes against this digest. Before each run, check the Ollama server version, Windows binary, full tag digest, local manifest bytes, quantization, and every cached blob digest. A mismatch blocks execution. Weights stay outside the worktree.
- After the cold load and after each of the four training warm-ups, verify that `/api/ps` reports exactly one loaded model with the pinned name and digest, positive Ollama VRAM allocation, and at least 1,024 MiB of dedicated device memory growth from the unloaded baseline. Missing or failed verification stops the schedule before evaluation. Retain the CUDA backend and layer-offload counts from server logs as sanitized corroboration.

## Stops and measurement

- Use Windows `GetPerformanceInfo` for available physical memory and system commit headroom (commit limit minus current commitment). Use `nvidia-smi` for device-wide used and free dedicated VRAM. These counters are specific to Windows and the discrete GPU. The Mac's pressure, swap growth, and Metal counters have different semantics. WDDM device totals include other clients. Ollama's allocation is reported separately. Windows polling does not measure per-process working set, actual pagefile use, or allocator transients between samples.
- At the unloaded baseline, stop if available RAM or commit headroom falls below 4 GiB, free dedicated VRAM falls below 1 GiB, or a signal is unavailable. During the run, stop after three consecutive background samples with the same threshold breach, or immediately on a sampler error. Take samples after one-second waits, plus offload checks and a final sample. The thresholds reserve room for Windows and GPU clients during sequential inference. A cold load failure, a guarded request failure or timeout, and a failed offload check also stop the run.
- A latched stop prevents further inference calls. The runner preserves the response that returns from a call already in flight, then saves the stop stage, reason, and actual counts. It unloads the model and confirms an empty dedicated `/api/ps`. A stopped partition has no complete quality or latency result. Keep its raw partial scorer output for audit and use response counts for interpretation.
- Use a worktree with LF checkout bytes so historical source digests and serialized fixture bytes can be verified. The earlier CPU benchmark's Unix peak RSS field is unavailable when run on native Windows. This does not affect Phase 1.5 memory sampling or scoring.

## Commands

From `research/phase12`, with the dedicated server running and an unused output path for each invocation:

```powershell
$env:PYTHONPATH = '..\phase1'
uv run python -u -m encoder_pilot.evidence_pilot --windows --part calibration --output results/phase15/rtx3060-20261209/calibration
uv run python -u -m encoder_pilot.evidence_pilot --windows --part comparison --output results/phase15/rtx3060-20261209/comparison
```

Run comparison only after verifying safe completion of calibration. Use the runner's `--verify` command on each saved result. Run tests and publication checks outside the timed intervals.
