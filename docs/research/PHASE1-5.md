# Phase1.5 — frozen Qwen evidence requirement, quality comparison blocked

**The prompt, datasets and scorer are frozen and verified, but no evaluation rows were scored.** Three resource preflights stopped during the first original-prompt training warm-up. The requested paired comparison remains blocked under the frozen memory policy/current M4 state. Precision, coverage, paired quality differences, correct suggestions lost, semantic quote quality and evaluation p50/p95 are **unmeasured**, not zero and not a failed95/80 quality gate. No model-quality winner or abstention recommendation is inferred.

Base32e1b368d28b70d80b0cda66576f363d02b73722, branch codex/phase1-5-evidence. [Plan](PHASE1-5-PLAN.md), candidate prompt/labels/scorer committed **57168cf** before any new model response; pinned runner committed **d610dc8**. One candidate only, no prompt changes or post-output label/scorer/threshold adjustments. [Candidate prompt](../../research/phase15/prompt.json), [original prompt](../../research/phase13/prompt.json), [resource deviations and user-authorized retry](PHASE1-5-PREFLIGHT.md). Historical scores/labels, production, master and the normal checkout/database remain unchanged. No training, holdout access, new weight downloads or app integration.

## AI-assisted review provenance

The user reports the48-row review was AI-assisted; it motivates the experiment only and is not independent gold. The completed file itself is unavailable. The locally found unpacked CSV is an unfilled48-ID template, not a completed submission; its private copy is kept outside Git with restrictive permissions. No annotation contents are published or scored. Review date and independent exposure attestation were not provided and are not invented. [Sanitized provenance](../../research/phase15/review-provenance.json). All48 packet descriptions and their original merchant groups are excluded from both new partitions through prior-corpus isolation, independent of missing annotation contents. The historical Phase1.4 pending-review state is preserved.

## Frozen fresh development material

Seed1501; [calibration](results/phase1-5/calibration.json) and [comparison](results/phase1-5/comparison.json) each contain48 descriptions from24 distinct merchant groups:16 clear,16 unfamiliar wording,8 ambiguous abbreviations,8 mixed cues. Each has32 classifiable rows, four/category. Two formats/group means correlated examples, not48 independent merchants. New fictional names are shuffled from the same pool across conditions/categories. Format-0 and format-4 are intentionally reused uniformly; group/name, normalized exact and char3–5 Jaccard>=.85 near-overlap against original train/development, Phase1.1, Phase1.3 calibration and the48 review descriptions is zero. Partitions also have zero overlap with one another. [Manifest and hashes](results/phase1-5/manifest.json).

Labels and approved evidence cues were agent-authored before inference, with **no independent human review**. Incomplete prefixes are proposed insufficient; mixed activities are proposed ambiguous. The abbreviation judgments and semantic evidence rubric need human review. Unfamiliar phrasing is new authored wording, not guaranteed unseen in model pretraining. These are balanced synthetic development diagnostics, not overall accuracy estimates or final holdout data. Neither these labels nor the AI-assisted review enter a model input.

## Candidate and three scoring questions

Both prompts use description only, the same eight original training examples and identical settings: context2048, output limit48 tokens, temperature0, seed20261208, threads4, thinking disabled. The original schema is unchanged. The candidate requires exactly `decision` and `evidence`; a valid category needs a nonempty literal quote<=64 characters, and Needs review needs an empty quote. The prompt rejects name-only guesses, truncation and conflicting cues. No continuous confidence or threshold is selected; calibration was planned as a fixed-policy diagnostic, not probability fitting or prompt selection. Comparison would use the same policy regardless of calibration quality.

The frozen scorer distinguishes:

1. **Automatic validity:** exact schema/enum/stop reason/quote length and literal Unicode substring. Invalid output is a miss, never a successful Needs review.
2. **Full-context category support:** category agrees with the proposed label on classifiable rows; every suggestion on mixed/insufficient text is an unsupported guess. Precision denominator includes all valid suggestions, including unsupported ones. Coverage denominator is all classifiable rows. Gate remains>=95% all-suggestion precision and>=80% classifiable coverage; abstain-all never qualifies.
3. **Standalone quote support separately:** a prewritten semantic proxy requires a complete approved cue for exactly the suggested category, with word boundaries. Literal name-only quotes can fail this check. A one-sided quote such as `cafe` from mixed cafe/pharmacy text can pass standalone support but still be an unsupported full-context suggestion. The proxy is not a human entailment judgment and can miss reasonable alternative evidence; independent review is pending. It never filters output or selects a policy. Joint category/quote support is also recorded.

Hand-calculated tests demonstrate those distinctions, paired losses/gains and precision denominators. They are contract fixtures, not measured model results.

## Actual local execution and resource failures

Existing offline `qwen3.5:9b-q4_K_M`, digest **56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90**, Ollama **0.34.4**, binary hash matched the historical identity and every cached model blob SHA256 was verified before each attempt. Apple M4,17,179,869,184 bytes unified RAM; Ollama Metal acceleration, not CPU-only. Dedicated cloud-disabled port11439, one loaded model/request at a time. Frozen safety rule: stop for three elevated pressure samples or>=1GiB swap growth, after the in-flight request returns, then unload.

| Attempt | Cold load | Peak pressure | Swap growth | Peak process RSS | Evaluation calls |
|---|---:|---:|---:|---:|---:|
| initial | 14.646s | 4, critical | 2,176,392,888 bytes | 6,913,867,776 bytes | 0 |
| unchanged recovery | 3.301s | 2, warning | 0 | 6,914,818,048 bytes | 0 |
| after user freed memory | 3.048s | 2, warning | 0 | 6,946,209,792 bytes | 0 |

Each attempt emitted only one original-prompt training warm-up answer, Food and dining for the existing Alder Cafe example. These responses do not establish performance or latency on new development rows; candidate warm-up was never reached. Comparison was never called. The first stop/unload returned pressure to normal; the second retry and the user-authorized third attempt were documented before further calls. No applications were closed by the agent and limits were never relaxed. App tests/builds were finished before the user-authorized timing attempt. Background/OS-cache/swap conditions differ, so no best-of-attempt latency is selected. Full raw memory/warm-up/source records: [initial](results/phase1-5/preflight-load-failure.json), [recovery](results/phase1-5/preflight-retry-failure.json), [after user freed memory](results/phase1-5/preflight-user-memory-failure.json).

The existing scorer fills missing evaluation predictions as invalid misses for completeness checks, but those placeholders **must not be interpreted as model answers or quality measurements**. [Study status](results/phase1-5/status.json) explicitly leaves quality metrics null. No paired counts or example classification failures can be reported from zero evaluation responses. This is an execution blocker, not evidence that the new prompt helps or harms. Earlier Phase1.3 successful Qwen measurements remain historical evidence under different conditions.

## Exact commands and next execution condition

Weight-free checks and verification require the unchanged locked research environment:

```bash
cd research/phase12
uv sync --locked --group dev
uv run ruff check .
uv run pytest -q
uv run python -m encoder_pilot.evidence_pilot --verify ../../docs/research/results/phase1-5/preflight-load-failure.json
uv run python -m encoder_pilot.evidence_pilot --verify ../../docs/research/results/phase1-5/preflight-retry-failure.json
uv run python -m encoder_pilot.evidence_pilot --verify ../../docs/research/results/phase1-5/preflight-user-memory-failure.json
```

Actual model commands used the existing offline store and dedicated server:

```bash
OLLAMA_HOST=127.0.0.1:11439 OLLAMA_MODELS=/tmp/ledger-phase13-ollama-models OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=2048 OLLAMA_NO_CLOUD=true ollama serve
# another terminal, from research/phase12
uv run python -u -m encoder_pilot.evidence_pilot --part calibration --output results/phase15/calibration
uv run python -u -m encoder_pilot.evidence_pilot --part calibration --output results/phase15/calibration-recovered
uv run python -u -m encoder_pilot.evidence_pilot --part calibration --output results/phase15/calibration-after-user-memory
```

Those output directories intentionally cannot be reused/overwritten. Before any later attempt, obtain a machine state that passes the unchanged preflight or separately authorize and precommit an execution-policy revision; do not silently relax limits. A future explicitly recorded attempt would use new output directories, then run comparison only after complete safe calibration:

```bash
# Planned only; not executed in this phase
uv run python -u -m encoder_pilot.evidence_pilot --part calibration --output results/phase15/calibration-next
uv run python -u -m encoder_pilot.evidence_pilot --part comparison --output results/phase15/comparison-next
```

The runner alternates arm order per row, records token/cache/validation/timing metadata, includes payload/API/generation/validation in request timing, separates cold load/warm-up, and preserves errors without selective retries. The result verifier recomputes strict response validation, paired scores and frozen source hashes offline. No model download/inference in CI.

## Verification and remaining limitation

Local checks: backend86 tests/Ruff, frontend35 tests/lint/build on Node22.23.5 (`npm ci`:0 vulnerabilities), original research35 tests/Ruff, and61 research contract tests with no optional Torch/sentence-transformers installed. No focus-test flake occurred. Tests cover deterministic datasets, group/descriptor isolation, exact prompt options/training example reuse, literal contract, semantic-versus-context distinction, hand-counted paired metrics, fake API payloads and zero-row artifact preservation. Historical/production diffs are empty. [Verification record](results/phase1-5/verification.json).

Remaining blocker is the preflight under current machine conditions. No measured abstention change is recommended from this phase. The evidence-required prompt remains a frozen hypothesis ready for a properly recorded execution, not an empirically supported improvement. No prompt, threshold, production change or holdout claim follows from these attempts.

## Subsequent single controlled attempt

The separately authorized [follow-up attempt](PHASE1-5-POST-REBOOT.md) from2463d25 preserved every frozen input and limit. It also stopped during startup, with zero evaluation responses; measurements are separate and quality remains unmeasured. This adds evidence without replacing the three attempts documented above.
