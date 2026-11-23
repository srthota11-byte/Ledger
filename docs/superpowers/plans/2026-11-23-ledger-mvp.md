# Ledger MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a locally runnable Ledger MVP with CSV import, persistent transaction management, dashboard metrics, and explainable financial insights.

**Architecture:** A localhost FastAPI service owns SQLite persistence and deterministic financial logic. A Vite React SPA consumes documented JSON APIs and performs no independent money calculations beyond formatting integer cents.

**Tech Stack:** Python, FastAPI, SQLAlchemy, Pydantic, SQLite, pytest, Ruff; React, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-23-ledger-mvp-design.md`

## Global Constraints

- Store money only as integer cents or `Decimal` during parsing.
- Bind the development API to `127.0.0.1` and make no external data requests.
- Reject ambiguous import mappings and files above 5 MiB.
- Use deterministic fictional data in tests and demo records.
- Never call a recurring suggestion confirmed or a duplicate suggestion fraudulent.

## Review Focus

- Parenthesized, comma-formatted, and separate debit/credit values preserve exact cents.
- Import retry keys cannot create duplicate records.
- Legitimate repeat purchases on different days are not flagged on amount alone.
- Transfers and refunds do not inflate expense or income totals.
- Empty, malformed, oversized, and partially invalid CSV files produce actionable errors.

---

### Task 1: Financial domain and CSV parsing

**Files:** `backend/tests/test_imports.py`, `backend/app/imports.py`, `backend/app/money.py`, `backend/app/categorization.py`

**Interfaces:** Produces `parse_csv(content, mapping, debit_sign) -> ImportPreview` and `categorize(description, amount_cents) -> str`.

- [ ] Write parsing, precision, sign-convention, row-error, and category tests.
- [ ] Run the focused tests and confirm they fail because modules are absent.
- [ ] Implement bounded CSV decoding, explicit mapping validation, Decimal-to-cents conversion, merchant normalization, and built-in rules.
- [ ] Run focused tests and the backend suite.

### Task 2: Persistence and HTTP API

**Files:** `backend/tests/test_api.py`, `backend/app/models.py`, `backend/app/schemas.py`, `backend/app/database.py`, `backend/app/api/*.py`, `backend/app/main.py`

**Interfaces:** Produces `/api/imports/*`, `/api/transactions`, `/api/categories`, `/api/dashboard`, `/api/demo`, `/api/settings/data`.

- [ ] Write API tests for idempotent commits, validation, listing, editing, manual creation, filters, dashboard semantics, demo loading, and deletion.
- [ ] Confirm focused tests fail for missing routes.
- [ ] Implement SQLAlchemy models, session boundaries, Pydantic schemas, and API routers.
- [ ] Run focused tests and the backend suite.

### Task 3: Explainable insights

**Files:** `backend/tests/test_insights.py`, `backend/app/services/recurring.py`, `backend/app/services/duplicates.py`, `backend/app/api/insights.py`

**Interfaces:** Produces `detect_recurring(transactions)` and `detect_duplicates(transactions)` plus `/api/insights/*`.

- [ ] Write tests for monthly patterns, weak patterns, close duplicate charges, and legitimate repeats.
- [ ] Confirm the tests fail because detectors are absent.
- [ ] Implement grouping and pairwise-window algorithms with evidence strings and confidence scores.
- [ ] Run focused tests and the backend suite.

### Task 4: Product interface

**Files:** `frontend/src/**/*`, `frontend/package.json`, `frontend/vite.config.ts`

**Interfaces:** Consumes the HTTP API and produces responsive overview, transaction, recurring, alert, import, and settings experiences.

- [ ] Write tests for money formatting, navigation, API error states, and transaction rendering.
- [ ] Confirm tests fail before components exist.
- [ ] Build the typed API client, design system, shell, dashboard charts, transaction table/cards, import mapping workflow, insight views, theme toggle, and empty/loading/error states.
- [ ] Run frontend tests, lint, and production build.

### Task 5: Documentation and automation

**Files:** `README.md`, `docs/ARCHITECTURE.md`, `.github/workflows/ci.yml`, `.gitignore`, `sample-data/demo-transactions.csv`

- [ ] Document installation, local operation, tests, architecture, privacy boundary, limitations, and algorithms.
- [ ] Add CI jobs for backend lint/tests and frontend lint/test/build.
- [ ] Run the same commands locally and record any environment-specific limitation.

