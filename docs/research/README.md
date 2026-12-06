# Phase 0: local AI research foundation

This is an audit and a measurement baseline, not an AI release. Application baseline: **65dfb0ebdfa6f12261e0274db27dd5cfee48abfa**, current remote master when fetched on 2026-12-06. The repository remains private. No production behavior, endpoints, schema, dependencies or training stack changed. No models were run or trained; no weights or final holdout were downloaded, created or inspected.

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
