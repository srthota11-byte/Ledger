# Phase 1 — synthetic development dataset and CPU baselines

**Decision: no candidate qualifies for product integration.** This is synthetic development evidence only. TF-IDF's aggregate improvement is driven by known merchants in unseen formats; it fails on unseen merchants. The frozen selective classifier abstains on all rows. Ledger's production behavior remains unchanged.

Started from verified Phase 0.1 `1ef65e8ad39ee48a7be5318991f010ec84d96b4e`; origin/master was `65dfb0ebdfa6f12261e0274db27dd5cfee48abfa`. Branch `codex/phase1-cpu-baselines` uses an isolated worktree. Normal checkout/personal database are untouched. No financial database is used by this research code; app tests use disposable SQLite.

## Frozen scope and data

[Plan frozen before generation/scoring](PHASE1-PLAN.md), commit `b644577`. A later wording correction identifies the challenge author as an agent, not a human; it changes no labels, taxonomy, splits, model grid or selection rule. Eight of Ledger's existing thirteen categories: Food and dining, Groceries, Utilities, Transportation, Shopping, Entertainment, Healthcare, Education. Excluded categories, mixed activity and insufficient evidence require abstention. Category is independent of financial kind; no kind is predicted. Only description and balanced direction enter predictors. No amounts, dates, accounts, notes or gold metadata are features.

All merchant names are fictional compositions. The generator records canonical merchant/alias IDs, alias text, code-point spans, format family, category intent, provenance and seed. Six wrapper families are shared across all classes. Three aliases per merchant; 48 training merchants and 16 reserved merchants; four training formats and two reserved formats. No external corpus is admitted; DoDataThings v2 remains excluded. No final holdout is created, read or scored.

| Partition | Rows | Per-category support | Merchants | Formats | SHA-256 of generated JSONL |
|---|---:|---:|---:|---:|---|
| challenge | 20 | 8 in-scope (1/class), 12 excluded | 16 | 20 | `dfb89cd4f4b065ad99da57e2080ab7097c3c1d2b08a0cb02adfe7b44a6885764` |
| joint | 96 | 12 | 16 | 2 | `b21104637216259018cdd1c94f4fad0239da39b30fb2a5890bfe7b11d4de4fc7` |
| train | 576 | 72 | 48 | 4 | `915701ee3e7d4de17ad84f5c7e7e1120e9d56cfaa5c62c3fec29dcfbb07f20d6` |
| unseen_formats | 288 | 36 | 48 | 2 | `e19d140051957aad934387e20c62a3972c18895d19860bbf2e43d337a0c6bbab` |
| unseen_merchants | 192 | 24 | 16 | 4 | `b209be057f2ed30ab6fa1c049b13affe2b9ef8fef9c161f5642819ccd016e885` |

Total: **576 train / 596 development**, including 584 in-scope development rows (73/class) and 12 excluded challenge rows. [Full manifest](results/phase1/manifest.json) includes every class, merchant, alias group, alias, family, direction and review-status support count. Generated JSONL is ignored and reproducible, not committed.

[Twenty separately agent-authored challenge cases](../../research/phase1/challenge.json) contain 8 in-scope examples, 4 ambiguous, 4 out-of-scope and 4 insufficient-evidence cases. Agent author checked rationale, taxonomy and literal original-text span; automated validation checks schema, bounds and exact observed alias. **Every challenge label still needs independent human review.** Generator labels are author intent, not independently verified labels. No two-annotator agreement or adjudication is claimed.

## Isolation and overlap

Raw exact, NFC/casefold/whitespace exact, description-plus-direction exact and character 3–5-gram Jaccard >=.85 overlap counts are **zero** across every pair of partitions and within each partition (distinct unordered pairs). No development candidates were excluded by the frozen pre-scoring duplicate gate. The implementation still enforces that gate before scoring; tests deliberately inject exact and near matches.

Unseen-merchant/train intersections: 0 merchants/alias groups, 4 shared formats/masked templates. Unseen-format/train: 48 intentionally shared merchants/alias groups, 0 shared formats/masked templates. Joint/train: 0 merchants/alias groups and 0 formats/masked templates. Development slices share intended groups: unseen-formats/joint share 2 formats; unseen-merchants/joint share 16 merchants. These rows are correlated, not independent replications.

The full merchant–format graph is connected, so a useful connected-component joint partition is infeasible. The joint slice is explicitly a **reserved synthetic factorial challenge**, not an independently sourced or component-disjoint final evaluation. [Manifest](results/phase1/manifest.json) records all pairwise intersections, masked-template intersections, duplicate counts and pre-scoring exclusions.

## Fitting and selection

Untuned rules import only `backend/app/categorization.py`; its SHA-256 is recorded. No application startup, user merchant rules or database is loaded. Direction becomes +/-1 solely for the existing category function; no actual amounts are supplied.

TF-IDF combines word (1,2), char_wb (3,5), min_df=2, sublinear TF, 50,000-feature caps and direction one-hot, then L2 LogisticRegression. Vocabulary, IDF and models fit only training rows. Three-fold StratifiedGroupKFold keeps every canonical merchant and its aliases together. Fold IDs/support are recorded. Training OOF macro-F1 selects C from .1/1/10, then training OOF accepted accuracy selects a threshold from .50–.95 in .05 steps plus .99. No development rows tune C, features or thresholds. Threshold probabilities are uncalibrated.

All seeds **17,29,43** select **C=10**. OOF macro-F1 grid: **0.0000 / 0.0110 / 0.0202**. No threshold attains 95% accepted accuracy (thresholds with coverage have 0 correct accepted OOF predictions), so sentinel 1.01 implements the preregistered abstain-all fallback. Multinomial lbfgs is deterministic here: all three seeds yield identical scores and predictions, not three independent data replications.

The preserved protocol's later encoder, LLM, adapter and merchant span-ranker arms are **not implemented**. No weights downloaded, encoder/LLM trained or app integration added. Description-only ablation and direction-only diagnostic are scored on the same development rows. See the frozen plan for all deviations from the broader 13-class protocol.

## Category results

Combined scores use 584 in-scope rows; all 596 rows are retained in the report. Abstentions and out-of-taxonomy outputs count as in-scope misses. Raw Other is retained as a prediction and is invalid for this scoped taxonomy; it is never silently converted to abstention. Non-null outputs on excluded rows are false accepts, including Other. Accuracy among accepted predictions is always shown with coverage.

| Arm | Macro-F1 | In-scope accuracy | Coverage | Accepted accuracy | Excluded false accepts |
|---|---:|---:|---:|---:|---:|
| Untuned rules | 0.2365 | 0.1370 | 100.0% | 0.1370 | 12/12 |
| TF-IDF raw (all seeds) | 0.5345 | 0.5137 | 100.0% | 0.5137 | 12/12 |
| TF-IDF selective (all seeds) | 0.0000 | 0.0000 | 0.0% | undefined (0 accepted) | 0/12 |
| TF-IDF description-only raw | 0.5360 | 0.5137 | 100.0% | 0.5137 | 12/12 |
| Direction-only diagnostic | 0.0278 | 0.1250 | 100.0% | 0.1250 | 12/12 |

Rules without direction produce identical scores. Description-only TF-IDF accuracy is unchanged; direction-only accuracy is 12.5%, demonstrating that sign alone cannot solve this balanced synthetic task.

| Slice | In-scope N | Rules macro-F1 / accuracy | Raw TF-IDF macro-F1 / accuracy | Selective macro-F1 / coverage |
|---|---:|---:|---:|---:|
| unseen_merchants | 192 | 0.0625 / 0.0417 | 0.0303 / 0.0208 | 0.0000 / 0.0% |
| unseen_formats | 288 | 0.3534 / 0.2222 | 1.0000 / 1.0000 | 0.0000 / 0.0% |
| joint | 96 | 0.0625 / 0.0417 | 0.0250 / 0.0208 | 0.0000 / 0.0% |
| challenge | 8 | 0.5000 / 0.5000 | 0.7083 / 0.7500 | 0.0000 / 0.0% |

The 1.000 unseen-format result is recognition of training merchants/aliases in different wrappers. Unseen-merchant accuracy is **4/192** for TF-IDF versus **8/192** for rules; joint is **2/96** versus **4/96**. Do not describe the aggregate result as evidence of novel-merchant generalization.

| Category (support 73 each) | Rules precision | Rules recall | TF-IDF raw precision | TF-IDF raw recall |
|---|---:|---:|---:|---:|
| Education | 1.0000 | 0.1096 | 0.6727 | 0.5068 |
| Entertainment | 1.0000 | 0.0685 | 0.5522 | 0.5068 |
| Food and dining | 1.0000 | 0.1644 | 0.5217 | 0.4932 |
| Groceries | 1.0000 | 0.1096 | 0.7818 | 0.5890 |
| Healthcare | 1.0000 | 0.1781 | 0.6491 | 0.5068 |
| Shopping | 1.0000 | 0.0548 | 0.3776 | 0.5068 |
| Transportation | 1.0000 | 0.2329 | 0.2517 | 0.4932 |
| Utilities | 1.0000 | 0.1781 | 0.9250 | 0.5068 |

Merchant-group bootstrap (1000 resamples, seed 20261206) macro-F1 95% percentile intervals: rules [0.14801321012896757, 0.34632753009627315]; raw TF-IDF [0.412635029933011, 0.6885607004867553]. These are conditional on fixed authored formats and unchecked synthetic labels, not real-world uncertainty. Full per-category F1/support, confusion matrices, risk/coverage grid, invalid output counts, per-status false accepts, seeds and representative failures are in [cpu-baseline.json](results/phase1/cpu-baseline.json).

Representative fictional failures: `CARD / Marigold Café / ONLINE` (authored Food and dining) → Other under rules, Groceries under raw TF-IDF; `METRO ** Moonrise Transit **` (Transportation) → Food and dining under raw TF-IDF; `Fern Market Cafe` is ambiguous yet both raw approaches accept Groceries. These examples are not independently adjudicated.

## Merchant task (separate scoring)

| Slice | Supported merchant gold N | Normalizer canonical-name accuracy | Training-alias ID retrieval |
|---|---:|---:|---:|
| unseen_merchants | 192 | 0.3333 | unsupported (unseen IDs) |
| unseen_formats | 288 | 0.0000 | 0.0000 |
| joint | 96 | 0.0000 | unsupported (unseen IDs) |
| challenge | 16 | 0.2500 | unsupported (unseen IDs) |

Canonical names use minimal NFC/casefold/whitespace equality. Alias IDs never derive from category labels. Four insufficient-evidence challenge rows have no merchant gold and are excluded only from this merchant denominator. Row and merchant-macro accuracy are both recorded. The normalizer cannot return original-text spans: span exact/token-F1 are **unsupported**, not 0 and not inferred using the gold substring. A learned merchant ranker is also unsupported/not implemented. Raw-normalizer keys are heuristic outputs, not canonical truth. New wrappers remain attached to output names, causing the unseen-format/joint failures.

## CPU and environment

Pinned isolated environment: **Python 3.12.14**, scikit-learn **1.7.2**, NumPy **2.3.5**, SciPy **1.16.3**, joblib **1.5.2**, threadpoolctl **3.6.0**; pytest **9.0.2**, Ruff **0.14.8**. [Research lock](../../research/phase1/uv.lock) pins the complete graph. App locks/dependencies are unchanged. Local CPU is Apple M4 / arm64 / 10 cores (no GPU inference); BLAS is limited to one thread during the runner. No native Windows claim.

| Arm | Batch-1 p50 ms | p95 ms | Rows/second |
|---|---:|---:|---:|
| normalizer | 0.003208 | 0.003666 | 313711.7 |
| rules | 0.003583 | 0.004250 | 279470.6 |
| tfidf | 0.473750 | 0.609419 | 2039.5 |

Each arm uses the same first 100 development rows × 3 passes (300 uncached predictions), after 10 warm-ups. Timings include transformation/prediction; they do not represent app/browser/network timings. Selection plus four full fits: **2.259s**; fresh-interpreter module import: **0.933s**; in-memory artifact deserialize: **0.000412s** (not cold disk load). Model/vectorizer artifact: **243,443 bytes**, serialized only in memory. Whole-run peak RSS: **138,706,944 bytes**; shared process high-water, not per-arm memory. Timing varies with concurrent system load and is excluded from reproducibility equality.

## Reproduce and verify

From a fresh checkout of this research branch, no running app required:

```bash
cd research/phase1
uv sync --locked --group dev --python 3.12.14
uv run ruff check .
uv run pytest -q
uv run python -m ledger_research.data --output generated
uv run python -m ledger_research.run --data generated --output results/local.json
uv run python -m ledger_research.verify --data generated --result results/local.json
```

For an independent clean environment (substitute new empty temporary paths if already used):

```bash
UV_PROJECT_ENVIRONMENT=/tmp/ledger-phase1-clean-20261207 uv sync --locked --group dev --python 3.12.14
UV_PROJECT_ENVIRONMENT=/tmp/ledger-phase1-clean-20261207 uv run python -m ledger_research.data --output /tmp/ledger-phase1-reproduced-data
UV_PROJECT_ENVIRONMENT=/tmp/ledger-phase1-clean-20261207 uv run python -m ledger_research.run --data /tmp/ledger-phase1-reproduced-data --output /tmp/ledger-phase1-reproduced-scores.json
UV_PROJECT_ENVIRONMENT=/tmp/ledger-phase1-clean-20261207 uv run python -m ledger_research.verify --data /tmp/ledger-phase1-reproduced-data --result /tmp/ledger-phase1-reproduced-scores.json
```

The verifier checks all five JSONL hashes, the complete manifest, training selections/fold IDs, research-source hashes, both task metrics, per-class/slice scores and failures. It permits only numeric roundoff (1e-10 relative / 1e-12 absolute) and excludes timings/RSS. [Reproduction record](results/phase1/reproduction.json) distinguishes the initial stale-source-hash rejection while implementation was still changing from the successful frozen-source rerun. Neither run changed dataset hashes or scores. Raw score digest: `c1d3097ab6042f41d9e37c96152fcd9767a1c28fad48193c2a14092d7326faa5`.

Verification: **21 research tests**, Ruff; **86 backend tests**, Ruff; `npm ci`, **35 frontend tests**, lint, TypeScript/Vite build under Node **22.23.5**. The unchanged insight-focus test passed on the initial local run; no local flake/rerun was needed. Existing application CI jobs are preserved; a separate research job regenerates and checks development evidence. Publication scans are followed on the pushed head. Historical Phase 0/0.1 results remain intact.

For existing app checks, from repository root:

```bash
(cd backend && uv sync --locked --group dev --python 3.12 && uv run ruff check . && uv run pytest)
(cd frontend && npm exec --yes --package=node@22.23.5 --call 'npm ci && npm test && npm run lint && npm run build')
```

No production code, accounting/refund policy, overlapping-import behavior, master or personal data changes. Known research limits: sparse synthetic merchant vocabulary, no independent label adjudication, conditional bootstrap, connected-graph joint infeasibility, unsupported merchant span/ranker arms, no Windows/GPU/real-data/final-holdout evidence. The acceptance/coverage gate is not met. Retain existing rules and explicit user review; this phase makes no shipping recommendation.
