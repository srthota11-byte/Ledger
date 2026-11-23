# Ledger MVP Design

## Intent

Ledger is a local-first personal-finance workspace for importing bank CSV files and turning them into understandable, reviewable financial records. It is for a single person running it on their own computer. The product favors explicit financial semantics, explainable rules, and data ownership over automation that guesses.

## Goals

- Import heterogeneous CSV exports through an explicit preview and mapping flow.
- Persist exact money values as integer cents in SQLite.
- Make transactions searchable, editable, categorizable, and manually creatable.
- Calculate a useful dashboard from stored records.
- Surface explainable recurring-payment and potential-duplicate suggestions.
- Provide a polished responsive interface and a fictional demo path.
- Keep the code approachable for a student learning full-stack engineering.

## Non-goals

- Bank credentials, bank APIs, background synchronization, production hosting, accounts, budgets, forecasting, or machine learning.
- Claims that a recurring pattern is a confirmed subscription or that a duplicate is fraudulent.
- Security or encryption guarantees beyond a localhost-only local application.

## Constraints

- React, TypeScript, Vite, Tailwind CSS, Recharts, and Lucide on the frontend.
- FastAPI, SQLAlchemy, Pydantic, SQLite, pytest, and Ruff on the backend.
- No paid services, trackers, floating-point money arithmetic, or transmission of transaction data to third parties.
- CSV uploads are size-limited and ambiguous formats require user input.

## Approaches considered

1. **Single local API plus SPA (selected).** FastAPI owns persistence and all financial rules; React renders typed API responses. This cleanly separates financial correctness from presentation and leaves a path to PostgreSQL later.
2. **Desktop wrapper.** Packaging the same stack in Tauri would simplify launching but adds build and release complexity before the core workflow is proven.
3. **Browser-only IndexedDB app.** This would be simple to distribute, but Python is a project goal and migrations, testing, and future service boundaries are clearer in the selected architecture.

## Components and data flow

The import flow is intentionally two-step. The browser uploads a CSV and proposed column mapping to `/api/imports/preview`; the backend parses bounded bytes, returns normalized candidate rows and row-level errors, and writes nothing. The browser then sends the same file, mapping, and an idempotency key to `/api/imports/commit`. One database transaction creates an import batch and all valid transactions; retrying the key returns the original result.

Transactions use signed integer cents: positive is inflow and negative is outflow. Transfers are excluded from income/expense metrics. Refunds are positive and remain distinguishable from income. Categories and merchant rules are ordinary database records. Dashboard and insight endpoints query the same persisted transactions, so no displayed metric relies on client-side demo constants.

Recurring detection groups normalized merchants, compares amount tolerance and calendar intervals, and reports evidence. Duplicate detection compares amount, normalized merchant, account, and date proximity, while intentionally requiring stronger evidence than matching amount alone.

## Important trade-offs

- SQLite is excellent for one local user but concurrent hosted writes would require PostgreSQL.
- Rule-based categorization is transparent and easy to correct, but has lower recall than an opaque model.
- Live insight calculation is simpler and always current; very large datasets may later need cached materialized results.
- The first MVP has no authentication because it binds to localhost and is explicitly not a public-hosting configuration.

