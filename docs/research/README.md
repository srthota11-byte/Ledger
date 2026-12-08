# Ledger research: baseline and scoped CPU development

> Historical Phase 0 baseline. The invalid-commit response and flagged frontend dependencies are remediated in [Phase 0.1](PHASE0-1.md); original result JSON remains unchanged.

**Current pilot:** [Phase 1.2 frozen MiniLM head-only comparison](PHASE1-2.md). Local real-model evidence is separate from weight-free CI; all labels remain pending review and no policy passes the coverage gate.

**Phase 1.1 diagnostic:** [Phase 1.1 matched cue diagnostic and blind review packet](PHASE1-1.md). Review is pending; the fitted policy is unchanged.

**Phase 1 research:** [Phase 1 synthetic dataset and CPU results](PHASE1.md), with its [frozen first-experiment plan](PHASE1-PLAN.md). No candidate meets the integration gate. Production behavior and master remain unchanged.

The sections below describe historical Phase 0, not Phase 1 execution. This is an audit and a measurement baseline, not an AI release. Application baseline: **65dfb0ebdfa6f12261e0274db27dd5cfee48abfa**, current remote master when fetched on 2026-12-06. The repository remains private. No production behavior, endpoints, schema, dependencies or training stack changed. No models were run or trained; no weights or final holdout were downloaded, created or inspected.

- [Application audit and verification matrix](BASELINE-AUDIT.md)
- [Measured performance and rerun instructions](BENCHMARK.md)
- [Dataset admission and five-way research protocol](RESEARCH-PROTOCOL.md)
- [Observed hardware and future GPU readiness gate](HARDWARE.md)
- [Machine-readable results](results/)

Start with the audit's known findings. Passing existing tests does not mean the invalid-import API error, overlapping-statement duplication, or refund reconciliation limitations are resolved. This phase deliberately records them rather than changing financial behavior.

The requested Documents/ChatGPT/Ledger folder was empty. A fresh remote clone was made there on `codex/ai-phase0-baseline` after managed-worktree creation did not return. The older Downloads checkout was used only for Git status/remote discovery/fetch; its application and databases were not opened. No personal statements or databases were read. There are no applicable AGENTS.md files in this clone or its ancestor directories.

Prerequisites: Python 3.12+, uv, Node 22+, and access to this private repository. The benchmark uses only the backend's locked **development** dependencies (TestClient/httpx/pytest); the app never imports `backend/benchmarks`. Raw workload bytes stay in memory, SQLite files live in automatically removed temporary directories, and tracked JSON contains fictional aggregate facts and timing samples only. Do not replace the generator with financial statements or save private paths/identifiers in results.

```bash
cd backend
uv sync --locked --group dev
uv run python -m benchmarks.verify_baseline --output ../docs/research/results/functional-baseline.json
uv run python -m benchmarks.run --sizes 1000 10000 --seed 20261206 --trials 3 --warmup 3 --repetitions 30 --output ../docs/research/results/app-baseline.json
uv run ruff check .
uv run pytest
```

In a separate terminal, from the repository root:

```bash
cd frontend
npm ci
npm test
npm run lint
npm run build
```

The test suite includes a ten-row benchmark smoke run with correctness assertions and **no timing thresholds**. Benchmarks are not model evaluation, browser-render timings, or production capacity guarantees. Research planning and public metadata inspection have no effect on Ledger's automatic categorization or explicit credit review.

## Publication guardrail verification

The repository also has `.github/workflows/secrets.yml`, alongside `ci.yml`. Gitleaks 8.30.1 scanned the full available Git history and checked-out files locally with redaction; both commands exited 0 with no recognizable leaks. The official native macOS arm64 archive was verified against its published checksum before execution; the hosted workflow uses its separately checksum-pinned Linux artifact. [Sanitized scan record](results/publication-scan.json). No raw scanner output is committed.

With the verified native 8.30.1 executable on PATH, from repository root:

```bash
gitleaks git --redact=100 --log-opts=--all --no-banner .
gitleaks dir --redact=100 --no-banner .
```

A clean scan does not override the unresolved dependency advisories, dataset permissions, or GPU readiness gates. It is not a proof that arbitrary future datasets or screenshots are safe to publish.
