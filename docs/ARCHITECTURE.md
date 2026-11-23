# Ledger architecture

Ledger has two processes on one computer: a FastAPI service and a React web interface. The service is the source of truth. The interface displays and edits service responses, but does not recreate financial rules in the browser.

```text
Bank CSV ──> preview parser ──> row errors or normalized rows
                                      │
                                      v
React UI <── JSON API <── services <── SQLite
                           │    │
                           │    └── duplicate candidates
                           └─────── recurring candidates
```

## Backend components

- `app/imports.py` reads mapped CSV columns. It returns valid candidates and row-level errors without writing data.
- `app/money.py` converts text through Python `Decimal` to integer cents. Binary floating point never participates in stored financial values.
- `app/categorization.py` contains ordered, visible keyword rules and merchant normalization.
- `app/models.py` defines SQLAlchemy persistence. The model is compatible with a later PostgreSQL migration because API code uses SQLAlchemy sessions rather than SQLite-specific queries.
- `app/api/router.py` validates HTTP input and defines transaction boundaries. An import batch and all its rows commit together.
- `app/services/recurring.py` and `duplicates.py` compute suggestions from stored transactions.

## Frontend components

`src/lib/api.ts` is the only module that knows the API address. `App.tsx` composes the product shell and the current MVP screens. Shared financial shapes live in `types.ts`; money formatting lives in `lib/money.ts`. Tailwind is available for utilities, while the visual system is expressed in `styles.css` so a learner can inspect the palette, spacing, and responsive rules in one place.

## Import flow

1. The browser reads only the first CSV record to offer exact backend-compatible header names. Its small parser handles a UTF-8 BOM, quoted fields, embedded commas, and escaped quotes.
2. The user chooses date, description, optional account, and one explicit amount mode: a signed amount column with a positive-value convention, or separate debit and credit columns.
3. `/api/imports/preview` parses the bounded file and returns candidates and row-level errors. No database writes happen.
4. The browser associates the preview with a monotonically increasing configuration version. Changing the file, mode, mapped columns, or signed convention invalidates that version; a slow response for an older version is discarded.
5. The user can commit only a current preview with at least one valid row and no invalid rows. `/api/imports/commit` repeats the same validation inside the write request, creates an import batch, categorizes rows, and commits once.
6. The idempotency key and source-file SHA-256 prevent a retry or identical file from being processed twice. The response identifies an already-processed file so the interface can distinguish it from a new import. This is import-level deduplication; it does not delete two identical purchases inside one statement.

For `n` CSV rows, parsing and categorization are `O(n)` time and `O(n)` preview memory. Header discovery is `O(h)` for the bounded first record. Import lookup is indexed. Pagination prevents the transaction interface from loading the full table.

## Categories and merchant rules

Built-in category names remain constants. User-created names live in the additive `custom_categories` table with both their preserved display spelling and a unique case-folded key. `GET /api/categories` remains a string array built from built-in names, custom rows, and distinct category strings already stored on transactions, so categories from older databases remain selectable.

`merchant_rules` maps one exact normalized merchant to one existing category. Creation and editing reuse the same merchant normalizer stored on transactions. Assignment precedence is:

1. An explicit category supplied for a manual transaction.
2. An exact merchant-rule match.
3. The deterministic built-in categorizer.
4. `Other`.

CSV commits load the complete rule map once and apply it in memory to every validated row. Rule edits and deletes are prospective: they never rewrite existing transactions. Custom category management is creation-only until rename/delete behavior for dependent transactions and rules has a separate design.

Category assignment does not determine transaction `kind`. An explicit kind wins; otherwise the original description-and-amount inference determines income versus expense. Dashboard calculations continue to use `kind`, not category, so recategorization cannot change income, expenses, refund treatment, transfers, or net cash flow.

### SQLite upgrade path

Application startup still calls SQLAlchemy `create_all`. On a database from the prior release, existing tables are left intact and the missing `custom_categories` table and its unique index are created. No transaction or merchant-rule table is rebuilt, copied, or dropped. Deleting all local data clears transactions, imports, merchant rules, and custom categories; built-in category constants remain available after the reset.

## Insight algorithms

Recurring detection groups expenses by normalized merchant (`O(n)` space), sorts each group (`O(n log n)` worst case), and evaluates amount and interval tolerances. It needs at least three observations and returns its evidence. Calendar-month projections retain the day of month when possible.

Duplicate detection currently checks transactions ordered by date and only compares records in a one-day window. Its worst case is `O(n²)` when every record shares a date, but normal statements prune later dates immediately. A larger hosted version should move the windowing into indexed SQL.

## Financial semantics

- Stored `amount_cents` is signed: positive is money in, negative is money out.
- `kind` distinguishes income, expense, refund, and transfer.
- Dashboard income includes only positive `income` records.
- Dashboard expenses are negative `expense` records reduced by positive `refund` records.
- Transfers are excluded from income, expense, and net cash flow.

## Privacy and deployment boundary

The default commands bind both processes to `127.0.0.1`. Ledger has no trackers, bank credentials, or outbound financial-data integrations. SQLite is not encrypted by Ledger, and the MVP has no authentication. It must not be exposed as a public multi-user service without a separate security design.

