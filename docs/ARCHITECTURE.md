# Ledger architecture

Ledger has two processes on one computer: a FastAPI service and a React web interface. The service is the source of truth. The interface displays and edits service responses, but does not recreate financial rules in the browser.

```text
Bank CSV ──> preview parser ──> row errors or normalized rows
                                      │
                                      v
React UI <── JSON API <── services <── SQLite
                           │    │         └── user review decisions
                           │    └── duplicate candidates
                           └─────── recurring candidates
```

## Backend components

- `app/imports.py` reads mapped CSV columns. It returns valid candidates and row-level errors without writing data.
- `app/export.py` serializes transaction rows with Python's CSV writer, exact integer-cent amount formatting, and spreadsheet-formula neutralization.
- `app/money.py` converts text through Python `Decimal` to integer cents. Binary floating point never participates in stored financial values.
- `app/categorization.py` contains ordered, visible keyword rules and merchant normalization.
- `app/models.py` defines SQLAlchemy persistence. The model is compatible with a later PostgreSQL migration because API code uses SQLAlchemy sessions rather than SQLite-specific queries.
- `app/api/router.py` validates HTTP input and defines transaction boundaries. An import batch and all its rows commit together.
- `app/services/recurring.py` and `duplicates.py` compute suggestions from stored transactions.

## Frontend components

`src/lib/api.ts` is the only module that knows the API address. `App.tsx` composes the product shell, while `insights/InsightsPage.tsx` owns the recurring and duplicate review dialogs. Shared financial shapes live in `types.ts`; money formatting lives in `lib/money.ts`. Tailwind is available for utilities, while the visual system is expressed in `styles.css` so a learner can inspect the palette, spacing, and responsive rules in one place.

## Import flow

1. The browser reads only the first CSV record to offer exact backend-compatible header names. Its small parser handles a UTF-8 BOM, quoted fields, embedded commas, and escaped quotes.
2. The user chooses date, description, optional account, and one explicit amount mode: a signed amount column with a positive-value convention, or separate debit and credit columns.
3. `/api/imports/preview` parses the bounded file and returns candidates and row-level errors. No database writes happen.
4. The browser associates the preview with a monotonically increasing configuration version. Changing the file, mode, mapped columns, or signed convention invalidates that version; a slow response for an older version is discarded.
5. The user can commit only a current preview with at least one valid row and no invalid rows. `/api/imports/commit` repeats the same validation inside the write request, creates an import batch, categorizes rows, and commits once.
6. The idempotency key and source-file SHA-256 prevent a retry or identical file from being processed twice. The response identifies an already-processed file so the interface can distinguish it from a new import. This is import-level deduplication; it does not delete two identical purchases inside one statement.

For `n` CSV rows, parsing and categorization are `O(n)` time and `O(n)` preview memory. Header discovery is `O(h)` for the bounded first record. Import lookup is indexed. Pagination prevents the transaction interface from loading the full table.

## Transaction export

`GET /api/transactions/export` is a read-only local endpoint. It selects the complete transaction table in ascending date order with transaction ID as the deterministic tie-breaker; UI filters and listing pagination do not participate. The response is a UTF-8 `text/csv` attachment named `ledger-transactions-YYYY-MM-DD.csv` with `Cache-Control: no-store`. An empty database produces the same header and no data rows.

The columns are `date`, `description`, `amount`, `category`, `kind`, `account`, and `notes`. Dates use ISO format. Signed amounts are formatted from integer cents using integer quotient and remainder operations, never binary floating point, and always contain exactly two decimal places. Null account and notes values serialize as empty cells. Python's `csv.DictWriter` handles commas, quotes, Unicode, and multiline values.

Description, category, account, and notes are treated as untrusted spreadsheet text. Before serialization, the exporter scans past leading Unicode whitespace and control/format characters. If the first visible character is `=`, `+`, `-`, `@`, or a full-width equivalent, it prepends the visible `Text: ` marker to the original cell. Stored values are never changed. Generated date, kind, and numeric amount cells are not prefixed.

This file is a transaction export for viewing and analysis, not a complete backup. The safety prefix becomes part of the text if the CSV is imported elsewhere or re-imported into Ledger. Full restore would additionally require custom categories, merchant rules, import metadata, and recurring/duplicate review decisions; backup and restore remain outside this milestone.

## Categories and merchant rules

Built-in category names remain constants. User-created names live in the additive `custom_categories` table with both their preserved display spelling and a unique case-folded key. `GET /api/categories` remains a string array built from built-in names, custom rows, and distinct category strings already stored on transactions, so categories from older databases remain selectable.

`merchant_rules` maps one exact normalized merchant to one existing category. Creation and editing reuse the same merchant normalizer stored on transactions. Assignment precedence is:

1. An explicit category supplied for a manual transaction.
2. An exact merchant-rule match.
3. The deterministic built-in categorizer.
4. `Other`.

CSV commits load the complete rule map once and apply it in memory to every validated row. Rule edits and deletes are prospective: they never rewrite existing transactions. Custom category management is creation-only until rename/delete behavior for dependent transactions and rules has a separate design.

Category assignment does not determine transaction `kind`. An explicit kind wins. Automatic inference preserves negative expenses and uses whole-word PAYROLL/SALARY cues for positive income only when no conflicting refund, return, reversal, reimbursement, transfer, savings, peer-payment, negation, correction, or adjustment cue is present. Other positive credits persist as `needs_review`. `Salary deposit` is clear payroll; `Deposit` or `Fictional Pay` alone is unresolved. `PAYROLL REFUND` and `Salary transfer` are unresolved despite payroll cues. CSV signed-amount and separate debit/credit commits and automatic manual creation all call the same backend `infer_kind`. Merchant rules affect category only.

The transaction table gains a non-null `kind_confirmed` boolean with default false. Startup runs `create_all`, inspects the existing table, and adds that column with `ALTER TABLE ... ADD COLUMN ... DEFAULT 0` when missing. Existing rows are not rewritten or reconstructed. Explicit creation/update type choices set the flag; omitted type on an unrelated PATCH preserves it. `Transaction.needs_review` is one shared Python/SQL predicate: positive `needs_review`, or positive `expense` without a confirmed type. Thus legacy positive expense guesses remain stored as expense but are discoverable without falsely treating a new explicit Expense choice as an old guess. The upgrade is additive and repeatable, including on a prior-version file-backed database.

`GET /api/transactions?needs_review=true` combines this predicate with the existing search, category, inclusive dates, sorting, and pagination. Responses include `needs_review` independently of stored kind. The editor initializes unresolved records with a keep-unresolved option and omits kind from unrelated saves. Selecting Income, Refund, or Transfer persists that classification. `GET /api/dashboard` adds `unresolved_credit_count` and `unresolved_credit_cents` for its applied range; unresolved legacy expenses are excluded from category/monthly spending as well as the classified headline totals. Recent activity still shows them with a review label. The dashboard review action initializes the transaction query with Needs review plus the successful dashboard date bounds, not unsaved date drafts. Classification refreshes the existing applied transaction query and dashboard range with the existing stale-response guards. Export remains unfiltered and emits exact amounts and stored kinds, including `needs_review` and unmodified legacy `expense` values.

### SQLite upgrade path

Application startup still calls SQLAlchemy `create_all`. On a database from the prior release, existing tables are left intact and missing additive tables and indexes are created. The current upgrade adds `recurring_reviews` and `duplicate_reviews`; no transaction, import, category, or merchant-rule table is rebuilt, copied, or dropped. Deleting all local data clears transactions, imports, merchant rules, custom categories, and both review tables; built-in category constants remain available after the reset.

## Insight algorithms

Recurring detection groups expenses by normalized merchant (`O(n)` space), sorts each group (`O(n log n)` worst case), and evaluates amount and interval tolerances. It needs at least three observations and returns its evidence. Calendar-month projections retain the day of month when possible.

Duplicate detection currently checks transactions ordered by date and only compares records in a one-day window. Its worst case is `O(n²)` when every record shares a date, but normal statements prune later dates immediately. A larger hosted version should move the windowing into indexed SQL.

## Insight review state

Detectors remain responsible only for current evidence. User decisions are stored separately and merged into detector output by the insight routes, so reviewing a suggestion never mutates a transaction.

Recurring review identity is the normalized merchant because the detector emits at most one pattern per merchant. A saved decision survives temporary detector disqualification. When the pattern reappears, its new observations, evidence, and last-observed date are combined with the stored decision. Amount overrides remain integer cents, cadence overrides use the detector's supported cadence vocabulary, and the shared calendar-aware projection function computes the effective estimated next date.

Duplicate review identity is a canonical unordered pair of transaction IDs. The row also stores a SHA-256 fingerprint of each record's duplicate-relevant description, normalized merchant, date, amount, and account. Pair ordering therefore cannot create two decisions, while another pair involving the same merchant remains independently reviewable. Editing a relevant field or deleting either transaction removes the decision immediately; fingerprint validation on reads and mutations also prevents a changed record or reused SQLite ID from inheriting an old dismissal.

All review mutations revalidate that the current detector still emits the candidate. Unique constraints and upserts make repeating a decision safe. The interface fetches current records before showing a duplicate comparison, disables actions while saving, reports stale/missing-record errors, and refreshes active insight lists and the Alerts badge after successful reviews or transaction changes. The badge counts only active duplicate pairs.

## Financial semantics

- Stored `amount_cents` is signed: positive is money in, negative is money out.
- `kind` distinguishes income, expense, refund, transfer, and needs_review.
- Unresolved positive credits are totaled separately and excluded from classified income, expense, category/monthly spending, and net cash flow until the user classifies them.
- Dashboard income includes only positive `income` records.
- Dashboard expenses are negative `expense` records reduced by positive `refund` records.
- Transfers are excluded from income, expense, and net cash flow.

## Privacy and deployment boundary

The default commands bind both processes to `127.0.0.1`. Ledger has no trackers, bank credentials, or outbound financial-data integrations. SQLite is not encrypted by Ledger, and the MVP has no authentication. It must not be exposed as a public multi-user service without a separate security design.

