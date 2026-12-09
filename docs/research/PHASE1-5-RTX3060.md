# Phase 1.5 on Windows and RTX 3060

The precommitted memory guard stopped calibration after **48 of 96 evaluation responses**, covering 24 paired rows. The Windows host commit headroom fell below 4 GiB for three consecutive samples. Ollama completed the in-flight call, the runner saved its response, and Qwen was unloaded. Comparison had zero calls. Full-partition quality and latency metrics remain unmeasured, and neither prompt received a gate verdict. [Verified calibration artifact](results/phase1-5/rtx3060-20261209/calibration-stop.json) · [Run outcome](results/phase1-5/rtx3060-20261209/outcome.json)

## Protocol and execution

- Base `1cea7ae692e8566469cb0d1b42973ae43574b979`. The execution policy and Windows runner were committed at `d064c8fe6ede9edb4c692ac8cfe4ecfe0882cf33` before the model was loaded. Calibration ran once in a fresh directory. The final holdout stayed sealed. [Precommitted execution policy](PHASE1-5-RTX3060-POLICY.md) · [Frozen study](PHASE1-5.md)
- Windows 11 Home x64 build 26300, 31.11 GiB visible physical RAM, NVIDIA GeForce RTX 3060 with 12,288 MiB dedicated VRAM. `nvidia-smi` reported WDDM, NVIDIA driver 616.92 and CUDA driver support 13.4. Ollama selected CUDA compute capability 8.6. Inference used native Windows.
- The dedicated loopback server reported Ollama 0.34.4 from the checksum-verified Windows release. The platform-specific executable hash is recorded in the artifact. The only model pulled was `qwen3.5:9b-q4_K_M`, manifest digest `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`. The runner verified the local manifest, API tag, quantization and all cached blob digests. The macOS executable and Metal counters were replaced with the recorded Windows binary, CUDA, and Windows memory counters.
- The unloaded dedicated server started with zero models. Cold-load and all four warm-up checks showed one pinned model, context 2048, and 5,520,354,180 bytes in VRAM out of 5,520,354,180 bytes of Ollama allocation. Dedicated device usage rose by 6,267–6,273 MiB at those checks. CUDA logs recorded 33/33 layers offloaded and a 4,812.25 MiB CUDA model buffer. The two CUDA load confirmations occurred during cold load and transition to the first warm-up. The server received 52 sequential chat requests, matching four warm-ups and 48 evaluation responses. The two generate requests were the cold load and unload. `/api/ps` confirmed no loaded models before the dedicated server was stopped.
- Both prompts, decoding settings, the two 48-row partitions, the scorer and the gate were held fixed. Inference used fictional descriptions on loopback. No app database was opened for this experiment.

## Observed calibration prefix

These counts cover only the 24 paired rows that returned both responses. They include 17 classifiable rows and seven excluded rows. Labels and quote support cues are provisional synthetic annotations pending independent review.

| Measure | Original | Evidence |
|---|---:|---:|
| Correct among accepted classifiable suggestions | 17/17 (100%) | 17/17 (100%) |
| Classifiable coverage | 17/17 (100%) | 17/17 (100%) |
| All-suggestion precision | 17/19 (89.47%) | 17/17 (100%) |
| Unsupported suggestions | 2/19, both on excluded rows | 0/17 |
| Literal quote validity among category responses | — | 17/17 |
| Standalone quote support by the frozen proxy | — | 17/17 |
| Jointly supported category and quote | — | 17/17 |

On the 17 classifiable pairs, both prompts were correct on 17. The evidence arm gained 0 correct suggestions and lost 0. On the seven excluded pairs, the evidence arm abstained on all seven, including the two that received an unsupported original-prompt suggestion. All seven evidence-arm abstentions returned an empty quote.

The frozen gate requires a complete partition and at least 95% all-suggestion precision and 80% classifiable coverage. Calibration stopped before 24 rows could be evaluated. Comparison did not start. Full-partition accepted accuracy, classifiable coverage, precision and unsupported suggestion counts, quote validity and support, paired gains and losses, and evaluation p50/p95 remain unmeasured for both partitions. Calibration supplies no prompt or threshold selection.

## Windows latency and memory

| Windows calibration measurement | Observed |
|---|---:|
| Cold model load | 3.143 s |
| Wall time through stop and snapshot | 35.907 s |
| Original response latency p50 / p95, 24 observed calls | 0.438 / 0.481 s |
| Evidence response latency p50 / p95, 24 observed calls | 0.664 / 0.723 s |
| Host available physical RAM, baseline / sampled minimum | 15.33 / 12.74 GiB |
| Host commit headroom, baseline / sampled minimum | 11.83 / 2.19 GiB |
| GPU-wide used VRAM, baseline / sampled peak | 45 / 6,326 MiB |
| Driver-reported free VRAM, baseline / sampled minimum | 12,069 / 5,788 MiB |
| Ollama VRAM allocation at the five checks | 5,520,354,180 bytes |

The last three background samples before the stop were at 3.584, 2.219 and 2.194 GiB of commit headroom. Commit headroom is the system limit minus committed memory. The minimum available RAM and free VRAM stayed above their respective floors. Device-wide usage and Ollama's reported allocation overlap.

**Historical Mac measurements.** The three original Phase 1.5 M4 preflights and the post-reboot follow-up had zero evaluation responses. Cold loads were 14.646, 3.301, 3.048 and 11.356 seconds. They used unified-memory pressure, swap and Metal counters. The earlier Phase 1.3 Qwen M4 benchmark reported 4.359/5.479 s p50/p95 over its separate 788-row workload. [Original Mac preflights](PHASE1-5.md) · [Post-reboot follow-up](PHASE1-5-POST-REBOOT.md) · [Earlier M4 workload](LOCAL-LLM.md)

## Verification

The Phase 1 CPU verifier recognizes the exact digest of the reviewed Windows RSS compatibility change. It still checks the historical artifact, every other source digest, the dataset, grouped selections and scores.

The four historical Mac preflight artifacts and the Windows calibration artifact passed offline verification. The Windows verifier recomputed the incomplete scorer output and matched all 48 saved evaluation records to the flushed journal. The raw artifact retains missing-row placeholders for the complete-partition audit. The table above counts only responses on the 24 complete pairs.

From `research/phase12`:

```powershell
$env:PYTHONPATH = '..\phase1'
uv run python -m encoder_pilot.evidence_pilot --verify ../../docs/research/results/phase1-5/rtx3060-20261209/calibration-stop.json
```
