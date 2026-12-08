# Phase 1.2 — frozen MiniLM, description-only head pilot

**Synthetic development evidence only; all labels pending independent review. No shipping or held-out claim.** On the same novel-vocabulary rows MiniLM raw macro-F1 is **0.8704 (56/64 correct)** versus description-only TF-IDF **0.2307 (17/64)**. Familiar retention drops to **61/64** from **64/64**, and both raw arms make unsupported suggestions on **64/64 opaque rows**. Neither frozen policy meets the 95% accuracy / 80% coverage gate; both abstain throughout. This does not establish a deployable winner.

Base `855da37c2bc7f381180569764683b5dcef6b6367`, branch `codex/phase1-2-minilm`. [Plan](PHASE1-2-PLAN.md), model pins and dependency lock committed **047b16e before fitting/scoring**. The normal checkout/database, master, production behavior, original fixtures/plans/scorers and Phase1/1.1 scores remain unchanged. No encoder fine-tuning, LLM work, final-holdout creation/access/scoring, merchant extraction or app integration.

## Immutable model and head-only fitting

Model: [sentence-transformers/all-MiniLM-L6-v2, revision1110a243fdf4706b3f48f1d95db1a4f5529b4d41](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41). The pinned model card declares **Apache-2.0**; there is no standalone LICENSE in this revision. Standard [Apache2.0 terms](https://www.apache.org/licenses/LICENSE-2.0). Weights are not redistributed. Model-card licensing is not an independent audit of pretraining provenance/contamination.

Safetensors SHA-256: `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`, **90,868,376 bytes**. Actual downloaded bytes match the publisher LFS hash. All tokenizer/config/module/card file hashes and lengths are in [model-manifest.json](../../research/phase12/model-manifest.json). Weight files are outside the checkout, not in Git; only metadata/code/lock are committed. Safetensors-only local loading, no remote code, no implicit network download.

BertTokenizerFast/uncased WordPiece with pinned tokenizer.json/vocab.txt, lower_case=true, maximum256 tokens. Pinned attention-mask mean pooling then L2 normalization, 384-dimensional FP32 vectors. Native SentenceTransformer modules: Transformer, Pooling, Normalize. CPU explicitly selected, never MPS/CUDA. **Only the logistic-regression head is fitted**. All encoder parameters have requires_grad=false, eval/inference mode, and encoder state SHA-256 before/after scoring and timing is unchanged: `15de32948ddab731336083b2f82930070e5d7a363b7c23614d5c196ece65d036`. Maximum observed token count16; **0 truncated rows**.

Dedicated [research/phase12 environment](../../research/phase12/pyproject.toml) and [uv lock](../../research/phase12/uv.lock): Python3.12.14, sentence-transformers5.1.2, torch2.9.1, transformers4.57.3, tokenizers0.22.1, huggingface-hub0.36.0, safetensors0.7.0; scikit-learn1.7.2/NumPy2.3.5/SciPy1.16.3 match the CPU baseline. No app or previous research dependency changes. Model packages/binaries, snapshot and embeddings are not committed.

## Selection uses training only

Original **576 training rows / 48 merchant groups / 72 rows per class** only. Description text is unmodified; no direction, amount, account, notes, class/group/pair metadata enters either primary predictor. Frozen per-row embeddings may be reused during head CV because the encoder learns no corpus statistics. They are not used in the end-to-end inference timer.

One final L2 logistic-regression head, lbfgs, seed17, max_iter2000. Three temporary heads per C for grouped training validation; C grid .1/1/10. Same original StratifiedGroupKFold seed20261206 and merchant/alias isolation. Development loader is blocked until training selection is frozen. No diagnostic rows, opaque examples or development labels tune anything.

| C | Training OOF macro-F1 |
|---|---:|
| 0.1 | 0.165091 |
| 1.0 | 0.230456 |
| 10.0 | 0.239687 |

Selected **C10**. On its training OOF predictions, none of {.50,.55,...,.95,.99} attains both >=95% valid accepted accuracy and >=80% classifiable coverage. At .85 the 100% accepted accuracy covers only **3/576** rows; at .90 it covers **1/576**. No policy qualifies, so the frozen fallback is **threshold1.01 / abstain all**. The full grid and fold IDs are recorded; probabilities are not claimed calibrated. No threshold is changed after development scoring.

Comparator: unchanged description-only TF-IDF recipe, recorded **C10, seed17, threshold1.01**, fit on original train only. Its original description-only raw metrics, bootstrap, failures and row order reproduce exactly. The missing description-only Phase1.1 result is added here separately; direction-aware Phase1.1 evidence remains intact. Both raw argmax arms are explicitly diagnostics, not replacement selected policies.

## Paired description-only results

Counts refer to identical row IDs, not datasets with different difficulty. Novel/familiar each have **64 classifiable rows, 8/class**; 64 formatted matched triplets represent only **16 underlying merchant groups**. The diagnostic opaque set has64 rows and no classifiable category targets; latent author intent is not scored. Raw outputs have 100% valid-label/non-null coverage, zero invalid outputs; their full-set accuracy equals valid accepted accuracy. Abstentions and invalid classifiable predictions remain misses in full-set eight-class macro-F1.

| Slice | N classifiable | TF-IDF correct / accuracy | MiniLM correct / accuracy | TF-IDF macro-F1 | MiniLM macro-F1 |
|---|---:|---:|---:|---:|---:|
| diagnostic/novel_vocabulary | 64 | 17 / 26.56% | 56 / 87.50% | 0.2307 | 0.8704 |
| diagnostic/familiar | 64 | 64 / 100.00% | 61 / 95.31% | 1.0000 | 0.9539 |
| original/unseen_merchants | 192 | 4 / 2.08% | 63 / 32.81% | 0.0323 | 0.3297 |
| original/unseen_formats | 288 | 288 / 100.00% | 229 / 79.51% | 1.0000 | 0.7998 |
| original/joint | 96 | 2 / 2.08% | 13 / 13.54% | 0.0250 | 0.1151 |
| original/challenge | 8 | 6 / 75.00% | 8 / 100.00% | 0.7083 | 1.0000 |

The semantic gain is **not uniform retention**: familiar drops3 cases; original unseen-format drops **59/288** cases. Original unseen-merchant and joint slices remain difficult. All figures are conditional on proposed synthetic labels. Neither classifier's selected policy accepts any classifiable row: valid-label coverage0%, full-set macro-F1/accuracy0, accepted accuracy undefined (not 100%). Both selected policies abstain on all64 opaque and all12 excluded original-challenge rows. Thus they fail the coverage gate despite abstention safety.

Raw opaque behavior: MiniLM and TF-IDF each give **64/64 valid but unsupported category suggestions**, 0 abstentions. Original challenge additionally contains12 excluded rows (4 ambiguous,4 out-of-scope,4 insufficient); both raw arms suggest categories on12/12, whereas policies abstain12/12. No OOD tuning used these rows. The report retains historical non-null metrics alongside valid-label coverage; invalid-output counts are0 for these closed-set heads.

| Raw paired comparison | Both correct | MiniLM only | TF-IDF only | Neither |
|---|---:|---:|---:|---:|
| diagnostic/novel_vocabulary | 15 | 41 | 2 | 6 |
| diagnostic/familiar | 61 | 0 | 3 | 0 |
| original/unseen_formats | 229 | 0 | 59 | 0 |

Novel paired net count is41−2=39 additional correct predictions out of64 formatted rows, not64 independent merchants. No row-independent statistical significance or across-dataset uplift claim. [Results](results/phase1-2/results.json) include every row prediction, all paired disagreements and matched triplet evidence, per-class precision/recall/F1/support, invalid/abstention counts and the complete training grid.

| Proposed category | Novel support | TF-IDF correct | MiniLM correct | Familiar MiniLM correct (support8) |
|---|---:|---:|---:|---:|
| Education | 8 | 4 | 8 | 8 |
| Entertainment | 8 | 0 | 8 | 8 |
| Food and dining | 8 | 0 | 4 | 8 |
| Groceries | 8 | 0 | 8 | 7 |
| Healthcare | 8 | 4 | 8 | 8 |
| Shopping | 8 | 0 | 6 | 7 |
| Transportation | 8 | 3 | 7 | 8 |
| Utilities | 8 | 6 | 7 | 7 |

No independent annotation submissions were supplied or found in the existing review artifacts; the original packet remains pending. Original labels are preserved and no independently reviewed subset is invented. Neither the model nor this agent supplies independent gold. Merchant extraction is excluded from this category-only pilot.

## End-to-end local CPU resources

Measured on Apple M4/arm64 (10 hardware cores), **torch intra-op4/inter-op1, BLAS1, tokenizer parallelism disabled**. Warm batch1 latency includes raw-text validation, tokenization, encoding/pooling/normalization and classification/abstention. Same first100 diagnostic rows ×3 passes (**300 predictions/arm**), 10 warm-ups each, no embedding cache. Training/scoring embeddings use batch32; those timings are separate and never substituted for inference latency.

| Arm | p50 ms | p95 ms | Batch1 rows/s |
|---|---:|---:|---:|
| encoder_end_to_end | 2.6574 | 2.7223 | 376.76 |
| tfidf_description_end_to_end | 0.3418 | 0.3527 | 2902.47 |

Training encoding: **0.2735s**; grouped head selection: **0.0692s**; final selected-head fit: **0.0137s**. Comparator final fit: 0.0381s. Cold local model load including model-library imports and checksum/load: **1.8271s**, reported separately; a fresh process does not imply cold OS disk cache. First smoke emitted a tokenizer/fork warning; final measurement explicitly disables tokenizer parallelism, without changing scores or recipe.

Pinned snapshot: **91,578,415 bytes** (safetensors 90,868,376); serialized head: **25,839 bytes**; TF-IDF/vectorizer: **242,828 bytes**. Serialized heads are measured in memory and not committed. Repeated fresh-process timing varies with host load; its full measurements are preserved separately in verification.json. These local timings are not browser/API timings, a capacity guarantee or Windows/GPU evidence.

## Reproduce locally and distinguish CI

From repository root, reproduce frozen benchmark data/checks in the original lightweight environment:

```bash
cd research/phase1
uv sync --locked --group dev --python 3.12.14
uv run ruff check .
uv run pytest -q
uv run python -m ledger_research.data --output generated
uv run python -m ledger_research.run --data generated --output results/original.json
uv run python -m ledger_research.verify --data generated --result results/original.json
uv run python -m ledger_research.phase11_data --original generated --output generated/phase11
uv run python -m ledger_research.phase11_run --original generated --diagnostic generated/phase11 --output results/history.json --verify
```

Then explicitly install the separate optional model group and download the pinned allowlist **outside Git**. No private data or remote inference:

```bash
cd ../phase12
uv sync --locked --group dev --group model --python 3.12.14
uv run --group model python -m encoder_pilot.snapshot --destination /tmp/ledger-phase12-minilm
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --group model python -m encoder_pilot.run --original ../phase1/generated --snapshot /tmp/ledger-phase12-minilm --output results/local.json
uv run --group model python -m encoder_pilot.verify --result results/local.json
```

A second invocation in a fresh process to `results/repeated.json` reproduced selections, all row predictions, metrics, pair counts, hashes and frozen encoder state; timers are excluded from equality. [Verification record](results/phase1-2/verification.json). Score hash `730bdfb5c8868000bf6a6a410fce447d52fb6e5caa817839bcb0c267d85604da`; prediction hash `6fb925bbd3d921fc68e698048453b47e589027daf2287f4cd8d35a51f9f892bf`.

Ordinary CI uses only lightweight dependencies and fake encoders:

```bash
cd research/phase12
uv sync --locked --group dev --python 3.12.14
uv run ruff check .
uv run pytest -q
```

The optional model group is excluded from this CI job; an explicit assertion checks torch and sentence-transformers are not installed. **CI does not download weights or reproduce model inference**. Local real-model verification is distinct from CI contract/metric checks. A separate local core-only environment passed all10 new tests with neither optional library installed. Existing35 research tests and both historical verifiers passed. Backend86 tests/Ruff passed. Frontend first run had34 pass/1 unchanged credit-review test timeout at5000ms and worker termination warning; a clean rerun passed35/35, lint and build under Node22.23.5. No app code/test timeout changes. App checks use disposable SQLite; no normal database is opened.

## Interpretation and next gate

This supports frozen semantic representations as a useful comparison on these authored unfamiliar phrases, **not a shipping, held-out or real-world claim**. Significant familiar/unseen-format regressions, low merchant-grouped OOF performance and unsupported raw opaque suggestions remain. The selected policy has zero useful coverage.

**The evidence does not yet justify LLM training or making an LLM the next default milestone.** First independently review classifiability/labels, inspect wrapper-retention failures and define a separately frozen abstention evaluation that meets the95/80 gate. A later separately authorized LLM comparison could target remaining confirmed errors/abstention, but these unchecked synthetic results do not establish an incremental LLM need. No such experiment is started here.

Limits: only16 correlated diagnostic merchants; authored semantic cues and pending review; pretrained English semantic knowledge/pretraining overlap not audited; known wrappers still shift embeddings; one selected head seed/one frozen encoder; confidence is uncalibrated; no independently reviewed, real-data or final-holdout result. Preserve all historical evidence and policy boundaries.
