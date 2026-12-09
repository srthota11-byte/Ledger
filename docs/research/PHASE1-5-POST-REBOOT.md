# Phase1.5 — single user-authorized follow-up attempt

**Preflight stopped; quality remains unmeasured.** Starting from2463d25da822f5099a7f5bffe8579ece2c22ef56, the user authorized one controlled attempt after reporting a Mac reboot. Exactly one calibration invocation ran in a fresh directory; no retry or comparison invocation followed. No prompts, model digest, runtime, datasets, scorer, thresholds or memory limits changed. User applications were not closed and the Mac was not restarted by the agent. Builds and test suites were kept out of the timed run.

[Startup snapshot](results/phase1-5/post-reboot-20261209/startup.json), [complete raw preflight artifact](results/phase1-5/post-reboot-20261209/calibration-preflight.json), [explicit outcome](results/phase1-5/post-reboot-20261209/outcome.json).

## Observed startup and stop

Before starting the dedicated server/loading Qwen: pressure1 (normal), swap2,578.88MiB. The frozen monitor's immediate pre-load baseline was also pressure1 and2,704,151,674 bytes swap. The raw kernel boot timestamp still reported Sunday2026-12-06 at20:17:59, predating the prior attempts. The user's reboot report is recorded as provenance; a clean reboot was not independently verified or assumed, and existing swap is reported rather than called zero.

| Measurement | Observed |
|---|---:|
| Cold model load | 11.3557s |
| Peak pressure | 2 (warning) |
| Swap growth from pre-load baseline | 875,225,416 bytes (834.68MiB) |
| Peak sampled Ollama process RSS | 6,348,603,392 bytes |
| Peak sampled Metal allocation | 5,557,547,171 bytes |
| Calibration evaluation responses | 0 |
| Comparison calls | 0 |

The inherited three-elevated-pressure-sample condition triggered; swap growth remained below the unchanged1GiB stop threshold. The in-flight first original-prompt training warm-up returned, the runner stopped, and Qwen was unloaded. `/api/ps` was confirmed empty, then the dedicated11439 server was stopped. RSS and Metal allocations overlap; do not sum them as independent RAM. The training warm-up and cold load are not development inference p50/p95 or quality evidence.

All cached Qwen blob hashes and the runtime binary hash matched the frozen identity. Model `qwen3.5:9b-q4_K_M`, digest56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90, Ollama0.34.4, M4/16GiB, Metal acceleration. No weight download or substitution. Model configuration/decoding and the original/evidence prompts remain exactly as at2463d25.

## Interpretation

Precision, classifiable coverage, unsupported guesses, correct suggestions lost, paired accuracy/F1 and evaluation latency are **unmeasured**, not zero. No95%/80% quality-gate conclusion is possible. The raw inherited scorer contains missing-row placeholders for completeness verification; those are not model predictions. No category or abstention-policy improvement/harm is inferred. The separate outcome file leaves quality fields null. Historical Phase1.3/1.5 results, labels and all previous attempts remain intact.

This establishes a stop under the current machine state and frozen conservative startup policy, not that the model is universally impractical on16GiB hardware. The attempt ends here as requested. There are no additional retries, safety-policy changes, prompt changes, training or holdout access.

## Exact execution and verification

The dedicated server used the existing offline cache and no concurrent model workloads:

```bash
OLLAMA_HOST=127.0.0.1:11439 OLLAMA_MODELS=/tmp/ledger-phase13-ollama-models OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=2048 OLLAMA_NO_CLOUD=true ollama serve
# separate terminal, from research/phase12
uv run python -u -m encoder_pilot.evidence_pilot --part calibration --output results/phase15/post-reboot-20261209/calibration
```

The existing runner automatically performed strict offline verification on completion. After the timed run ended, the copied artifact was verified again without loading a model:

```bash
cd research/phase12
uv run python -m encoder_pilot.evidence_pilot --verify ../../docs/research/results/phase1-5/post-reboot-20261209/calibration-preflight.json
```

Result: records0, scores_recomputed true, complete false. Both prompt hashes, both data hashes, the manifest, generator, scorer, runner and original plan source hashes match the frozen baseline. Git comparison against2463d25 also confirms the memory monitor and production code are unchanged. Publication scans and remote CI are performed only after the model is unloaded; CI remains weight-free. Only this report, new sanitized measurements/outcome and a report link are added.
