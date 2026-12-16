# Ledger

Ledger is a local-first personal finance app for understanding where money went and reviewing records that need attention. Import a bank CSV, categorize transactions, and see cash flow alongside explainable recurring-payment and potential-duplicate suggestions.

The project is designed as both a useful personal tool and a readable full-stack engineering portfolio project. It uses no paid API, bank aggregator, analytics tracker, or cloud service.

**Start here:** [Run locally](#run-locally) · [Five-minute fictional walkthrough](docs/WALKTHROUGH.md) · [Architecture and trade-offs](docs/ARCHITECTURE.md)

![Redesigned Ledger Overview with fictional data: visible All time range, $950.00 net cash flow, and a separate $1,200.00 credit awaiting classification.](docs/images/overview-desktop.webp)

The editorial workspace uses aligned amounts, visible date ranges, and a separate credit-review notice. [See the desktop transaction review and mobile screen](docs/WALKTHROUGH.md#captured-working-app).

Amounts are stored as **signed integer cents**, with decimal CSV parsing rather than floating-point money arithmetic. **Explicit credit review** keeps ambiguous positive credits outside classified totals until the user chooses a type. **Local SQLite storage** persists records and review decisions in this checkout; there is no bank login or remote financial service.

## Current features

- Two-step CSV preview and commit with explicit, synchronized column mapping
- Signed amount or separate debit/credit mapping in both the interface and API
- UTF-8 BOM and quoted CSV headers, including headers that contain commas
- Exact integer-cent storage and `Decimal` parsing
- Idempotent file import without collapsing repeated purchases within a statement
- Automatic transparent categorization and normalized merchants
- Persistent custom categories and exact normalized-merchant rules
- Searchable, filterable, paginated transaction management
- Manual transaction creation, editing, notes, and categories
- Income, expense, refund-aware cash flow, category, and monthly dashboard metrics
- Persistent review of ambiguous positive credits, including legacy positive expenses
- Explainable recurring-payment and potential-duplicate suggestions with persistent review decisions
- Local UTF-8 transaction CSV export with spreadsheet-formula protection
- Fictional demo dataset stored through the real database
- Responsive light/dark fintech interface
- Local data deletion

## Technology

The frontend uses React 19, TypeScript, Vite, Tailwind CSS, Recharts, and Lucide. The backend uses Python 3.12+, FastAPI, SQLAlchemy 2, Pydantic 2, SQLite, pytest, and Ruff.

Read [the architecture guide](docs/ARCHITECTURE.md) for the data flow, financial semantics, algorithm complexity, and trade-offs.

## Run locally

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), and Node.js 22+.

Open two terminals from the repository root.

```bash
cd backend
uv sync --locked --group dev
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
cd frontend
npm ci
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The API documentation is available locally at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

On first launch, choose **Explore demo** to populate clearly fictional data or choose **Import CSV**. For a signed amount column, explicitly choose whether positive values mean money spent or money received. For statements with separate debit and credit columns, select both columns; Ledger stores debits as negative cents and credits as positive cents. The included [`sample-data/demo-transactions.csv`](sample-data/demo-transactions.csv) uses positive amounts for spending and negative amounts for deposits, so select “positive amounts represent money spent.”

For a repeatable portfolio demo, start with a new database, skip Explore demo, and follow the [three-record credit-review walkthrough](docs/WALKTHROUGH.md). It demonstrates an exact $1,200.00 income increase after an explicit review decision, using All time rather than calendar-relative filters. Both fixture files are fictional.

The import preview is tied to the selected file, mapping mode, mapped columns, and sign convention. Changing any input invalidates the preview. Rows with invalid dates or amounts remain visible with their row number and reason, and no records are written until every row is valid and the reviewed preview is committed.

Settings can create persistent custom categories and manage merchant rules. A rule maps one exact normalized merchant to an existing category and affects only future automatic assignments. Categorization precedence is: an explicit category on a manual transaction, a matching merchant rule, the built-in categorizer, then **Other**. Manual entries can choose automatic category and type inference; editing a stored transaction preserves its category and type unless the user explicitly changes them.

Transactions combines merchant/description search, category, credit-review state, and inclusive optional start/end dates. Apply filters starts at page 1; Clear filters restores the full list. Sort choices are newest, oldest, highest signed amount, and lowest signed amount (positive money in is higher than negative money out). Changing sort starts at page 1 using the applied filters. Previous/Next retain that query, and edits refresh it, falling back to the last available page when needed. Failed requests retain the last successful results and offer Retry; older responses cannot replace newer results. Overview totals and insight alerts refresh after transaction saves.

Overview and Analytics share optional inclusive Start date and End date controls for the current app session. Apply range updates all dashboard totals, charts, recent records, and Largest expenses together; Clear range restores All time. The displayed range is separate from draft inputs and stays visible on mobile. Largest expenses lists up to five negative expense records in that range, ranked by amount with transaction ID breaking ties. Imports and transaction saves refresh the applied range. Failed requests retain the previous dashboard and range with a Retry action. Transactions has its own date controls; only the dashboard's Review credits shortcut carries the displayed bounds into that screen. Recurring, Alerts, and CSV exports keep their existing scopes.

Transaction type is independent from category and merchant rules. An explicitly selected type wins. Automatic type keeps negative amounts as expenses. Positive credits are **Needs review** unless a whole-word payroll or salary cue is present without conflicting cues. For example, `ACME PAYROLL` and `Salary deposit` infer Income; `Fictional Pay`, `Deposit`, `ACH deposit`, `Grocery refund`, and `Savings transfer` need review. `PAYROLL REFUND`, `Salary returned`, `PAYROLL REVERSAL`, `Salary transfer`, and `Payroll adjustment` also need review. Ledger does not guess refund or transfer intent from a positive sign or generic deposit wording.

Overview and Analytics show the count and exact total of unresolved credits separately from classified cash-flow and spending totals for the displayed period. **Review credits** opens Transactions with Needs review and those same inclusive date bounds applied. The Transactions **Credit review** filter also finds them directly. Edit a record and choose Income, Refund, or Transfer when its purpose is known. Income increases income; a positive Refund reduces expenses; Transfers remain outside cash flow. Saving only notes, category, or other fields preserves an unresolved type and amount. Saves refresh the applied review list and dashboard range.

On startup, Ledger adds a `kind_confirmed` flag to an existing SQLite transaction table without rebuilding it. Legacy positive rows stored as `expense` are included in Needs review and excluded from classified spending charts, but their stored kind, amount, category, and other values are preserved until classification. Existing Income, Refund, and Transfer records are unchanged. Explicit type choices made in this version are marked confirmed, including an explicitly selected Expense, and are not reinterpreted as legacy guesses. New ambiguous credits persist as `needs_review`; restarting the app retains both unresolved records and saved classifications.

Recurring suggestions can be confirmed, dismissed, or saved with an expected-amount and cadence override. The review is keyed by normalized merchant, while newly detected observations continue to update the evidence and last-seen date. Effective values and user overrides are labeled, projected dates remain estimates, and dismissed patterns can be reviewed and reset to detected values.

Potential duplicate alerts compare the two current records side by side. Dismissal is keyed by the canonical unordered transaction-ID pair, so reversing the records finds the same decision while another pair remains independent. A delete or material change to either record's description, date, amount, or account invalidates that pair's dismissal. Dismissal never changes the underlying transactions, and dismissed pairs can be viewed and restored.

Settings → **Export all transactions** downloads every stored transaction, independent of the Transactions page's current filters and pagination. The UTF-8 CSV contains ISO date, description, signed decimal amount, category, kind, account, and notes. Amounts are formatted directly from integer cents with exactly two decimal places. Unresolved rows are included with their stored `needs_review` kind; legacy positive expenses still export their stored `expense` kind until classified.

For spreadsheet safety, Ledger prefixes a risky description, category, account, or notes cell with the visible text `Text: `. Detection looks past leading whitespace and invisible controls and recognizes formula starters such as `=`, `+`, `-`, `@`, and their full-width forms. Ordinary text is unchanged, and numeric amount cells remain numeric. Re-importing an exported CSV preserves that visible prefix; this export is intended for viewing and analysis rather than a byte-for-byte restore. A complete Ledger restore would also need custom categories, merchant rules, import history, and saved review decisions, which are not included.

## Ask AI

Open **Ask AI** to see spending by category, compare two periods, or ask about one of the supported general concepts. Use `from YYYY-MM-DD to YYYY-MM-DD` for one inclusive period and join two ranges with `with` for a comparison. Ask directly for spending within those dates. Use **Spending presets** for wording that excludes dates, makes them conditional, gives alternatives, or leaves an endpoint open. Presets query the local database directly and work without a model.

For free-text questions, run Ollama locally with cloud features disabled and pull `qwen2.5:1.5b-instruct-q4_K_M`. Ledger connects to `127.0.0.1:11434` by default and checks the exact model manifest. Set `LEDGER_OLLAMA_PORT` before starting the backend to use a different local port. Ledger sends the question, routing instructions, and schema to Ollama. It calculates answers from SQLite and never sends ledger rows or balances to the model.

Ask AI reports expenses, refunds, refund reversals, transfers, and unresolved credits separately. Net spending is expenses minus refunds plus refund reversals, including when a period or category has a negative net amount. See the [Phase 1 evaluation results](docs/ASK-AI-PHASE1-RESULTS.md) for the measured routing limitations.

### Monthly budget draft

In **Ask AI**, load a completed calendar month under **Monthly budget draft**. Suggested limits use explicitly confirmed expenses before refunds. The baseline shows refunds, refund reversals, transfers, unresolved credits, and unconfirmed expenses separately. If the baseline has no confirmed expenses, add categories to start from scratch.

Enter monthly take-home income and target savings, edit the category limits, and select **Calculate budget**. To compare a scenario, choose a category and an amount to move from its limit to savings, then calculate again. Both columns show income, spending, savings, total allocated, and the amount unallocated or over budget. Moving money to savings leaves total allocated and the budget balance unchanged.

The draft works without Ollama. Ledger calculates in integer cents and keeps edits in memory while the Ask AI page is open.

## Test and verify

```bash
cd backend
uv run pytest
uv run ruff check .
```

```bash
cd frontend
npm test
npm run lint
npm run build
```

GitHub Actions runs the same checks for pushes and pull requests.

## Repository map

```text
Ledger/
├── backend/                  FastAPI service, financial logic, and tests
├── frontend/                 React interface and tests
├── sample-data/              Fictional exploration data
├── docs/ARCHITECTURE.md      Components, flow, semantics, and algorithms
├── docs/WALKTHROUGH.md       Repeatable fictional credit-review demo
├── docs/superpowers/         Product design and implementation plan
└── .github/workflows/ci.yml  Automated checks
```

## Privacy and security notes

Ledger stores transaction data in `backend/data/ledger.db`, excluded from Git. It binds to localhost in the documented commands and does not transmit financial data to external services. It does not collect bank credentials.

This initial version is **not configured for secure public multi-user hosting**. It has no authentication and does not implement database encryption. Do not expose its port to the public internet. Protect your computer account and back up or delete the local database according to your own needs.

## Known limitations

- Accessibility checks cover keyboard navigation, visible focus, dialog entry/exit and focus restoration, plus layouts at 1440 px desktop and 390 px mobile in both themes. This is a scoped browser check, not a complete WCAG conformance or screen-reader audit.
- Custom category rename and deletion are deferred until their effects on stored transactions and merchant rules are designed.
- CSV parsing currently expects UTF-8 files and comma delimiters.
- There is no authentication, encryption, budgeting, bank synchronization, or production deployment configuration.

## Next milestones

1. Split product screens into lazy-loaded bundles after the workflows stabilize.
2. Expand browser-level accessibility coverage.

All future hosted or multi-user work requires a dedicated authentication, authorization, encryption, migration, and threat-modeling phase.

