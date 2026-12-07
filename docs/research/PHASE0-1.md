# Phase 0.1 remediation

Started from Phase 0 head `e848bb8c8c51a04ff21d8b9c50e831f20be42c37` on 2026-12-07; remote master remained `65dfb0ebdfa6f12261e0274db27dd5cfee48abfa`. Work is on `codex/phase0-1-import-validation`, in the existing isolated research clone. Normal checkout and personal databases are not opened. Only temporary file-backed SQLite and fictional fixtures are used.

## CSV commit boundary

Before the fix, a single `not-a-date,Fictional Cafe,12.34` row committed with a fresh key returned HTTP 500 and left zero transactions/batches. The cause was dataclass `ImportRowError` instances inside `HTTPException.detail`, which the exception response did not serialize.

The API now applies `dataclasses.asdict` to each row error at that boundary. This leaves the parser and valid-import transaction/idempotency path unchanged. The observed response is HTTP **422**, JSON:

```json
{"detail":{"message":"Correct invalid rows before importing","errors":[{"row_number":2,"field":"date","message":"Date does not match the selected or common formats"}]}}
```

Four focused regression cases cover signed and separate debit/credit mappings, each with invalid-only and mixed valid/invalid inputs. The mixed files contain a valid row 2, invalid date on row 3 and invalid amount on row 4. Each response matches the preview's row errors, includes the correct fields/reasons, and persists **0 transactions / 0 import batches**, including the valid row. Tests use the real API router on disposable SQLite, not mocked response serialization.

The executable audit now checks 422 and the complete detail shape. Historical `results/functional-baseline.json` and all other Phase 0 JSON are **unchanged** evidence of application SHA `65dfb0e`; do not interpret their old 500 as the current response. New observations are stored separately in [phase0-1-import-remediation.json](results/phase0-1-import-remediation.json).

Re-run from `backend`:

```bash
uv sync --locked --group dev
uv run ruff check .
uv run pytest
uv run python -m benchmarks.verify_baseline --output /tmp/ledger-phase01-functional-check.json
```

The recorded remediation wrapper was generated with `benchmarks.verify_baseline.verify()` and the Phase 0/head metadata, without replacing the historical JSON. It confirms both valid modes, preserved repeated purchases, identical-byte retry row delta 0, and unchanged different-file overlap behavior. Independent mixed-kind expected/observed totals remain income **100,000¢**, expenses **13,000¢**, net **87,000¢**, unresolved **120,000¢**, with transfers excluded. The existing three-row walkthrough, re-run through the API, remains income **100,000→220,000¢ (+120,000¢)**, expenses **5,000¢** unchanged, net **95,000→215,000¢**. An unrelated edit preserves unresolved state; reopen persists explicit classification; export includes all three rows.

Full backend checks pass **86 tests** (82 existing + four new cases), including import/idempotency, ledger, credit review, export and benchmark smoke coverage. Frontend tests (35), lint and production build also pass under Node **22.23.5** / npm **11.19.1**, the existing supported Node major. This is API-level remediation verification; no new browser/mobile or native Windows pass is claimed.

Refund clamping policy, cross-statement deduplication, accounting, model downloads/training and final-holdout work are unchanged or outside this milestone.

### Publication guardrail follow-up

The import commit's application CI passed, but Gitleaks marked the fictional test's long idempotency token as a generic API key. It is not an authentication credential: it only identifies a fictional upload inside a fresh temporary database. The fixture now uses `fictional-key`. Because full-history scanning still sees the original committed test, `.gitleaksignore` records only that exact commit/file/rule/line fingerprint. No rule or whole-path exemption is added and no history is rewritten. Native Gitleaks history and directory scans are rerun with redacted findings; hosted guardrails must also pass before delivery.
