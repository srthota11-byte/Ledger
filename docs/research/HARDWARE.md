# Observed machine and GPU readiness

Observed locally on 2026-12-06 using read-only `uname -sm`, `sw_vers`, `sysctl -n machdep.cpu.brand_string hw.memsize hw.ncpu`, a filtered `system_profiler SPDisplaysDataType -json`, `df -h .`, and version commands. Serial numbers, hostname, user identifiers and device UUIDs are excluded.

| Fact | Observed |
|---|---|
| Host | macOS 26.6.2 (25G83), Darwin 25.6.0, arm64 |
| CPU / memory | Apple M4, 10 CPU cores; 17,179,869,184 bytes (16 GiB) unified RAM |
| Display GPU | Apple M4; no NVIDIA device verified on this host |
| Free disk at inspection | Approximately 9.7 GiB on the workspace volume (changes with system use) |
| Benchmark runtime | Python 3.14.7, SQLite 3.53.4, uv 0.12.17, Node 26.10.0 |
| App libraries | FastAPI 0.165.0, SQLAlchemy 2.1.9, httpx 0.28.1, Starlette 1.10.0; exact locked graph in existing uv/npm locks |
| RTX 3060 PC / Windows / WSL / CUDA | **Unverified**: no accessible PC endpoint established, no `nvidia-smi` installed locally, no remote scan/login attempted |
| GPU inference or training results | **Not measured**; no PyTorch/Transformers/PEFT/bitsandbytes installation and no weights downloaded |

The app benchmark is CPU/local-filesystem work. Unified-memory capacity is not NVIDIA VRAM. A model card's stated size does not establish training memory. The current free-disk observation is below the proposed later 20 GiB working-space gate; do not start model downloads/training on that basis. No personal directories were examined to make space.

## Minimal PC diagnostics for a later authorized session

Run on the actual RTX PC, save only sanitized fields, and record timestamps. This is a checklist, **not executed evidence**:

```powershell
nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,OSArchitecture
Get-CimInstance Win32_ComputerSystem | Select-Object Model,TotalPhysicalMemory
Get-PSDrive -PSProvider FileSystem | Select-Object Name,Free,Used
wsl --version
wsl --list --verbose
```

Inside the intended WSL2 distro (use its observed name, not a guessed one):

```bash
uname -sm
cat /etc/os-release
nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv
command -v nvcc && nvcc --version
python --version
df -h .
```

If PyTorch is **already installed** in the intended isolated training environment, inspect its version, `torch.version.cuda`, `torch.cuda.is_available()`, device name/capability, total memory and `torch.cuda.is_bf16_supported()`. Record a failed import as unavailable; do not auto-install. The CUDA version displayed by `nvidia-smi` is the driver's supported maximum, not proof of a matching toolkit or PyTorch CUDA runtime. Verify WSL2 NVIDIA passthrough and the intended precision/quantization backend using [PyTorch's official CUDA notes](https://docs.pytorch.org/docs/stable/notes/cuda.html) and [NVIDIA's WSL guide](https://docs.nvidia.com/cuda/wsl-user-guide/index.html) in that later session.

## Bounded later 0.6B forward/backward gate

Only after separate authorization, admitted synthetic smoke inputs, a pinned training-environment lock, verified local-only caches, ≥20 GiB free scratch disk and actual NVIDIA/WSL facts:

1. Pin Qwen3-0.6B and tokenizer to `c1899de289a04d12100db370d81485cdf75e47ca`. Use a separate environment/cache outside Git; no production DB, no final holdout. Download only then. Disable thinking; max input 128 tokens and response 128 tokens. Record CPU/RAM/VRAM before loading.
2. Baseline forward pass: batch 1, sequence 64 then 128. Use FP16 first when supported; select 4-bit NF4 only if the verified runtime supports it. Do not infer BF16 support from model family. Stop on OOM or nonfinite outputs; no automatic larger-model retry.
3. Attach rank-8 q/v LoRA (alpha 16, dropout .05), freeze base; response-only loss. Run **one backward step first**, verify finite loss, finite nonzero adapter gradients, optimizer update and unchanged base parameters. At most 30 total steps, microbatch 1, accumulation 4, max 10 minutes. A repeated tiny fictional smoke batch proves execution only, not learning quality.
4. Record wall time/step, precision, optimizer, peak allocated **and reserved** VRAM, host RSS and free disk. Synchronize CUDA around timers. Reject if reserved memory exceeds 80% of observed total VRAM, gradients are invalid, parameters update outside adapters, validation output is invalid, or device/disk errors occur. Do not silently shorten sequence length to call the original configuration passed.
5. Attempt 1.7B only after all 0.6B checks pass at the intended sequence length, peak reserved memory is ≤40% of observed device VRAM, ≥4 GiB VRAM remains free, observed device has ≥12 GiB VRAM, disk remains ≥20 GiB free, and a later task explicitly permits that comparison. This is a conservative **attempt criterion**, not a promise it fits. Pin `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, start one forward/backward step under the same 80%/10-minute bounds, then report success or failure. Keep 0.6B results even if 1.7B fails.

LoRA/QLoRA runtime compatibility, actual training memory and speed remain open. The [Qwen model cards](https://huggingface.co/Qwen/Qwen3-0.6B) and [PEFT documentation](https://huggingface.co/docs/peft/v0.22.0/package_reference/lora) describe supported methods; they are not measurements on the user's PC. Neither this checklist nor Phase 0 installs or runs a training stack.
